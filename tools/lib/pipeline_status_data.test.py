#!/usr/bin/env python3
"""Executable check of the pipeline-status derivation contract.

pipeline_status_data.py encodes how the dashboard reads a project's pipeline state;
this asserts those rules as behaviour, against a scratch project it builds itself:

- the shipped skill-dependencies.yaml files parse with the built-in mini-YAML reader
  (both plugins, including wrapped inline lists and inline maps);
- status precedence: the progress registry wins, the filesystem fills the gap, and the
  two disagreeing raises drift (completed with nothing written / pending with all
  outputs present);
- invalidation: a completed phase whose upstream wrote later is `stale`, staleness
  propagates down the dependency chain, leaves the done fraction, and becomes the
  suggested next command — while an in-run write-ordering gap does not trip it;
- output counting: files, `{project}` globs, and directories (empty = not written);
- exclusion: `options.skip_phases` and `conditions:` against the project options;
- dependency state: blocked_by / runnable / the "next phase to run" pick;
- grouping: the architect extension tier is its own group and stays out of the core
  progress count;
- cost attribution: "a+b" ledger keys split evenly, `_`-prefixed keys are unassigned;
- activity heartbeat from work/token-usage.jsonl;
- the generated slash commands.

    python3 tools/lib/pipeline_status_data.test.py            # scratch fixture project
    python3 tools/lib/pipeline_status_data.test.py <project>  # a real project directory

Exit status 0 = all checks pass, 1 = at least one failed.
"""
import json
import os
import re
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pipeline_status_data as P  # noqa: E402
import skill_paths  # noqa: E402

FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           (" — " + str(detail)) if (detail and not cond) else ""))
    if not cond:
        FAILURES += 1


# --------------------------------------------------------------------- fixture project
def write(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text or "x\n")


def build_fixture(root):
    """An architect project mid-pipeline, with every rule the checks below exercise."""
    proj = "demo"
    # investigate: 4 declared outputs, 2 written -> partial (registry says in_progress)
    for name in ("technology-stack.md", "codebase-structure.md"):
        write(os.path.join(root, "reports", "before", proj, name))
    # analyze: all 4 outputs written but the registry never recorded it -> derived
    for name in ("system-overview.md", "ubiquitous-language.md",
                 "actors-roles-permissions.md", "domain-code-mapping.md"):
        write(os.path.join(root, "reports", "01_analysis", name))
    # design-microservices: 1 of 2 outputs, no registry entry -> derived in_progress
    write(os.path.join(root, "reports", "03_design", "target-architecture.md"))
    # design-implementation (extension tier): 1 of its 4 declared spec files
    write(os.path.join(root, "reports", "06_implementation", "value-objects-spec.md"))
    # generate-infra-code (extension tier): directory output with a file in it
    write(os.path.join(root, "generated", "infrastructure", "k8s", "deployment.yaml"))
    # generate-test-specs (extension tier): its declared directory exists but is empty
    os.makedirs(os.path.join(root, "reports", "07_test-specs", "bdd-scenarios"),
                exist_ok=True)
    # review-report: registry claims completed, nothing on disk -> drift. The name is
    #           architect's alone, so the claim is unambiguous and only the files refute it.
    # map-domains: the same claim under a name BOTH manifests define -> the entry may be
    #           the product pipeline's, so it is not read as this phase being done.
    # redesign: registry never left pending, both outputs present -> the other drift,
    #           and the files win over the unstamped entry
    for name in ("bounded-contexts-redesign.md", "context-map.md", "adr/index.md"):
        write(os.path.join(root, "reports", "03_design", name))

    progress = {
        "schema_version": 1,
        "project_name": proj,
        "updated_at": "2026-08-06T10:00:00Z",
        "options": {"scalardb_enabled": False, "output_language": "ja",
                    "skip_phases": ["analyze-data-model"]},
        "phases": {
            "investigate": {"status": "in_progress", "started_at": "2026-08-06T09:00:00Z",
                            "note": "step 3/4", "outputs": []},
            "review-report": {"status": "completed", "completed_at": "2026-08-06T09:30:00Z"},
            "map-domains": {"status": "completed", "completed_at": "2026-08-06T09:30:00Z"},
            "redesign": {"status": "pending"},
            # pending with nothing on disk: the entry and the files agree, no drift
            "design-api": {"status": "pending"},
            "evaluate-mmi": {"status": "failed"},
            "hand-written-phase": {"status": "completed"},
        },
        "errors": ["evaluate-mmi: sub-agent failed"],
        "warnings": [],
    }
    write(os.path.join(root, "work", "pipeline-progress.json"),
          json.dumps(progress, indent=2))

    ledger = {
        "phases": {
            "investigate": {"cost_usd": 1.0},
            "evaluate-mmi+evaluate-ddd": {"cost_usd": 3.0},
            "_unassigned": {"cost_usd": 0.5},
        },
        "total_cost_usd": 4.5,
    }
    write(os.path.join(root, "work", "token-usage.json"), json.dumps(ledger))

    now = datetime.now(timezone.utc).isoformat()
    write(os.path.join(root, "work", "token-usage.jsonl"), "\n".join([
        json.dumps({"ts": "2026-01-01T00:00:00+00:00", "attributed_to": "analyze"}),
        json.dumps({"ts": now, "attributed_to": "_pending",
                    "in_progress": ["investigate"]}),
    ]) + "\n")
    return proj


# --------------------------------------------------------------------------- the checks
def check_yaml_reader():
    print("mini-YAML reader")
    text = (
        "schema_version: 1        # trailing comment\n"
        "plugin: product\n"
        "orchestrators:\n"
        "  start: { model: sonnet, note: \"a, b # not a comment\" }\n"
        "phases:\n"
        "  one:\n"
        "    depends_on: []\n"
        "    optional: true\n"
        "    outputs:\n"
        "      - reports/a.md\n"
        "      - reports/b.md\n"
        "  two:\n"
        "    depends_on: [one]\n"
        "    outputs: [reports/c.md]\n"
        "profiles:\n"
        "  full: [one,\n"
        "         two]\n"
    )
    data = P.parse_yaml(text)
    check("scalars, booleans and comments", data.get("schema_version") == 1
          and data["phases"]["one"]["optional"] is True, data.get("schema_version"))
    check("quoted value keeps its # and comma",
          data["orchestrators"]["start"]["note"] == "a, b # not a comment",
          data["orchestrators"]["start"])
    check("block list", data["phases"]["one"]["outputs"] == ["reports/a.md",
                                                             "reports/b.md"])
    check("inline list", data["phases"]["two"]["depends_on"] == ["one"])
    check("inline list wrapped across lines", data["profiles"]["full"] == ["one", "two"])


def check_real_manifests():
    print("shipped skill-dependencies.yaml")
    arch = P.load_phase_manifest("architect")
    prod = P.load_phase_manifest("product")
    check("architect manifest parses with its core phases",
          {"investigate", "analyze", "review-synthesizer", "report"} <= set(arch),
          sorted(arch)[:5])
    check("architect deps survive",
          arch["analyze"]["depends_on"] == ["investigate", "analyze-ui"], arch["analyze"])
    check("architect conditions survive",
          arch["design-scalardb"]["conditions"] == ["scalardb_enabled"],
          arch["design-scalardb"])
    check("architect outputs survive (4 for investigate)",
          len(arch["investigate"]["outputs"]) == 4, arch["investigate"]["outputs"])
    check("extension tier is added to architect only",
          arch["design-infrastructure"]["tier"] == "extension"
          and all(s["tier"] == "core" for s in prod.values()),
          arch["design-infrastructure"]["tier"])
    check("product manifest parses (>= 20 phases, orchestrators excluded)",
          len(prod) >= 20 and "start" not in prod, len(prod))
    check("product categories survive",
          prod["generate-ui-mock"]["category"] == "spec", prod["generate-ui-mock"])
    check("product gate flag survives", prod["validate-assumptions"].get("gate") is True,
          prod["validate-assumptions"])
    order = P.order_phases(arch)
    check("dependency order: analyze after investigate, synthesizer after its reviews",
          order.index("analyze") > order.index("investigate")
          and order.index("review-synthesizer") > order.index("review-consistency"),
          order[:6])
    # Issue #213: the consumers read these manifests, so they must order after them. The
    # three are optional — listed for ordering, never blocking (blocked_by in derive_all).
    tactical = ["create-domain-story", "design-aggregate", "design-state-machine"]
    check("the tactical design phases are optional, so depending on them never blocks",
          all(arch[t].get("optional") for t in tactical),
          [t for t in tactical if not arch[t].get("optional")])
    for consumer in ("design-api", "design-scalardb", "design-data-layer", "design-implementation"):
        missing = [t for t in tactical if t not in arch[consumer]["depends_on"]]
        check("%s depends on the tactical design phases it reads" % consumer,
              not missing, missing)
        check("%s is ordered after design-aggregate and design-state-machine" % consumer,
              order.index(consumer) > order.index("design-aggregate")
              and order.index(consumer) > order.index("design-state-machine"), order)
    # design-microservices completes the Domain Event Catalog that design-aggregate writes.
    check("design-microservices orders after design-aggregate, the catalog's writer",
          "design-aggregate" in arch["design-microservices"]["depends_on"],
          arch["design-microservices"]["depends_on"])
    check("design-microservices is ordered after design-aggregate",
          order.index("design-microservices") > order.index("design-aggregate"), order)
    # It shares the aggregate manifest and its decisions with design-state-machine: never together (#462).
    check("design-microservices depends on design-state-machine and is ordered after it",
          "design-state-machine" in arch["design-microservices"]["depends_on"]
          and order.index("design-microservices") > order.index("design-state-machine"),
          arch["design-microservices"]["depends_on"])

    marketplace_path = os.path.join(P.plugin_root(), ".claude-plugin", "marketplace.json")
    with open(marketplace_path, encoding="utf-8") as fh:
        marketplace = json.load(fh)
    architect = next(p for p in marketplace["plugins"] if p["name"] == "architect")
    check("Claude marketplace discovers both GraphQL skills",
          {"./skills/architect/design/design-graphql", "./skills/architect/codegen/generate-graphql-code"}
          <= set(architect["skills"]), architect["skills"])


# The manual extension tier as docs/pipeline-map.md and README describe it. The dashboard claims to
# cover the tier, so a skill added there must be added here too — that is what this pins.
DOC_EXTENSION_TIER = [
    "investigate-security", "select-scalardb-edition", "design-scalardb-analytics",
    "design-implementation", "generate-test-specs", "generate-characterization-tests",
    "discover-behaviors", "capture-baseline", "define-behavioral-contracts", "generate-migration-adapters", "verify-behavioral-equivalence", "assess-migration-readiness", "migrate-system", "design-migration-bridge", "design-data-migration", "design-cutover", "verify-coexistence", "design-replay-shadow", "plan-decommission", "generate-scalardb-code",
    "generate-api-code", "generate-graphql-code", "generate-contract-tests",
    "generate-acceptance-tests",
    "generate-infra-code", "generate-docs", "verify-implementation",
    "design-sql-migration", "implement-sql-migration", "verify-sql-migration",
    "design-infrastructure", "design-security", "design-scalardb-access-control",
    "design-observability", "design-disaster-recovery", "estimate-cost",
    "estimate-token-cost", "report-token-cost",
    "estimate-effort", "estimate-backlog", "estimate-ai-effort",
    "collect-delivery-metrics", "analyze-estimate-variance",
]


def check_extension_tier():
    print("extension tier coverage")
    root = P.plugin_root()
    arch = P.load_phase_manifest("architect")
    missing = [n for n in DOC_EXTENSION_TIER if n not in arch]
    check("every documented extension-tier skill is known to the dashboard",
          not missing, missing)
    extra = [n for n, s in arch.items()
             if s["tier"] == "extension" and n not in DOC_EXTENSION_TIER]
    check("the dashboard invents no extension phase the docs do not list", not extra,
          extra)
    unshipped = [n for n in DOC_EXTENSION_TIER
                 if not skill_paths.skill_file(n, "architect", root)]
    check("every extension-tier phase has a SKILL.md", not unshipped, unshipped)

    # A declared output is a path this tool globs against a real project, and a filename
    # the skill itself has to write. `architect:investigate-security.md` shipped as one
    # for a while: a colon in a filename, off-convention, and unmatchable in practice.
    bad = []
    for name in DOC_EXTENSION_TIER:
        for pattern in arch[name]["outputs"]:
            base = os.path.basename(pattern.rstrip("/"))
            # kebab-case is the rule for the reports/ tree (@rules/reports/output-conventions.md);
            # generated code keeps its ecosystem's names (Dockerfile, build.gradle).
            kebab = not pattern.startswith("reports/") or re.match(
                r"^[a-z0-9*{}][a-z0-9*.{}-]*$", base)
            if ":" in pattern or not kebab:
                bad.append("%s -> %s" % (name, pattern))
    check("declared extension outputs are colon-free, kebab-case under reports/",
          not bad, bad)

    # Each extension phase's outputs must appear in its own SKILL.md Output table, or the
    # dashboard measures progress against files the skill never promised to write. The
    # skills spell their placeholders out ({service}); this tool globs them.
    def variants(pattern):
        stem = pattern.rstrip("/")
        return {stem, stem.replace("*", "{service}"), stem.replace("*", "{project}")}

    undocumented = []
    for name in DOC_EXTENSION_TIER:
        try:
            with open(skill_paths.skill_file(name, "architect", root) or "",
                      encoding="utf-8") as fh:
                body = fh.read()
        except OSError:
            continue
        for pattern in arch[name]["outputs"]:
            if not any(v in body for v in variants(pattern)):
                undocumented.append("%s -> %s" % (name, pattern))
    check("every declared extension output is named in its SKILL.md", not undocumented,
          undocumented)

    # Each extension phase stamps its own registry entry (progress-registry.md § The
    # `in_progress` Contract): nothing else tells the dashboard, the token ledger or the audit
    # log that it ran. The 2026-11-15 reference run of ec-monolith-implementation lost two
    # sessions' spend to `_unassigned` because generate-test-specs and verify-implementation
    # never said so, while five sibling skills stamped on their own initiative.
    unstamped = []
    for name in DOC_EXTENSION_TIER:
        try:
            with open(skill_paths.skill_file(name, "architect", root) or "",
                      encoding="utf-8") as fh:
                body = fh.read()
        except OSError:
            continue
        if "in_progress" not in body or "progress-registry.md" not in body:
            unstamped.append(name)
    check("every extension-tier SKILL.md records its phase in work/pipeline-progress.json",
          not unstamped, unstamped)


# ------------------------------------------------------- invalidation (stale) fixture
# A finished stretch of the architect pipeline, written in dependency order an hour ago:
# investigate -> analyze -> evaluate-mmi / evaluate-ddd -> integrate-evaluations.
STALE_CHAIN = [
    ("investigate", ["reports/before/demo/technology-stack.md",
                     "reports/before/demo/codebase-structure.md",
                     "reports/before/demo/issues-and-debt.md",
                     "reports/before/demo/ddd-readiness.md"]),
    ("analyze", ["reports/01_analysis/system-overview.md",
                 "reports/01_analysis/ubiquitous-language.md",
                 "reports/01_analysis/actors-roles-permissions.md",
                 "reports/01_analysis/domain-code-mapping.md"]),
    ("evaluate-mmi", ["reports/02_evaluation/mmi-overview.md",
                      "reports/02_evaluation/mmi-by-module.md"]),
    ("evaluate-ddd", ["reports/02_evaluation/ddd-strategic-evaluation.md",
                      "reports/02_evaluation/ddd-tactical-architecture-evaluation.md"]),
    ("integrate-evaluations", ["reports/02_evaluation/integrated-evaluation.md",
                               "reports/02_evaluation/unified-improvement-plan.md"]),
]


def build_stale_fixture(root, base):
    """Write the chain with each phase's files older than the phase that consumed them."""
    for step, (_, paths) in enumerate(STALE_CHAIN):
        for path in paths:
            full = os.path.join(root, path)
            write(full)
            os.utime(full, (base + step * 60, base + step * 60))
    # The last phase is left out of the registry, so derived-completed is covered too.
    write(os.path.join(root, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "demo",
        "options": {"scalardb_enabled": False},
        "phases": {name: {"status": "completed"} for name, _ in STALE_CHAIN[:-1]},
    }))


def check_staleness(root):
    print("invalidation of completed phases")
    proj = os.path.join(root, "stale")
    base = time.time() - 3600
    build_stale_fixture(proj, base)

    phases = P.derive_all(proj)["phases"]
    check("a chain written in dependency order is not stale",
          not any(p["stale"] for p in phases.values()),
          [n for n, p in phases.items() if p["stale"]])
    check("and its phases still read completed",
          phases["analyze"]["display_status"] == "completed"
          and phases["integrate-evaluations"]["display_status"] == "completed")

    # An upstream output written a hair later than its consumer — same-run ordering,
    # not a change — must stay inside the grace window.
    edited = os.path.join(proj, STALE_CHAIN[0][1][0])
    nudged = base + 60 + P.STALE_GRACE - 1
    os.utime(edited, (nudged, nudged))
    phases = P.derive_all(proj)["phases"]
    check("an upstream write inside the grace window does not invalidate",
          not phases["analyze"]["stale"], phases["analyze"]["stale_by"])

    # Now the real thing: the first phase of the chain is fixed after the fact.
    os.utime(edited, None)
    state = P.derive_all(proj)
    phases = state["phases"]
    check("the phase reading the edited output goes stale",
          phases["analyze"]["stale"] and phases["analyze"]["stale_by"] == ["investigate"],
          phases["analyze"])
    check("the edited phase itself stays completed",
          not phases["investigate"]["stale"]
          and phases["investigate"]["display_status"] == "completed")
    check("staleness propagates down the chain",
          phases["evaluate-mmi"]["stale_inherited"] == ["analyze"]
          and phases["integrate-evaluations"]["stale_inherited"] == ["evaluate-mmi",
                                                                    "evaluate-ddd"],
          phases["integrate-evaluations"])
    check("a derived-completed phase is invalidated too (no registry entry)",
          phases["integrate-evaluations"]["source"] == "derived"
          and phases["integrate-evaluations"]["stale"])
    check("the status column reads stale, the recorded status is untouched",
          phases["analyze"]["display_status"] == "stale"
          and phases["analyze"]["status"] == "completed")
    check("the change timestamp is carried for display",
          phases["analyze"]["stale_at"] and phases["analyze"]["stale_at"] > base + 3000,
          phases["analyze"]["stale_at"])

    print("what the invalidation does to the summary and the next command")
    stale = {"analyze", "evaluate-mmi", "evaluate-ddd", "integrate-evaluations"}
    check("every invalidated phase is listed on the state",
          set(state["stale"]) == stale and state["summary"]["stale"] == 4,
          state["stale"])
    check("stale phases leave the done fraction",
          state["summary"]["by_status"]["stale"] == 4
          and state["summary"]["completed"] == sum(
              1 for p in phases.values()
              if p["tier"] == "core" and p["display_status"] in ("completed", "skipped")),
          state["summary"])
    check("next = the earliest stale phase, not the first pending one",
          state["next"] == "analyze", state["next"])
    check("a stale phase is runnable again",
          phases["analyze"]["runnable"] and not phases["analyze"]["blocked_by"])
    check("but does not block its dependents",
          "analyze" not in phases["evaluate-mmi"]["blocked_by"],
          phases["evaluate-mmi"]["blocked_by"])
    cmd = P.default_action(state, phases["analyze"])
    check("its default action is a rerun, not opening the output",
          cmd == ("rerun phase", "/architect:analyze"), cmd)
    rows = P.flatten(state, status_filter="stale")
    check("the stale filter selects exactly those phases",
          {r[0]["key"] for r in rows if r[0]["kind"] == "phase"} == stale, rows)
    group = next(g for g in state["groups"] if g["key"] == "evaluation")
    check("group counts drop the invalidated phases",
          P.group_counts(group) == (0, len(group["phases"])), P.group_counts(group))

    print("invalidation is not claimed where it cannot be known")
    check("a pending upstream invalidates nothing",
          not phases["redesign"]["stale"] and not phases["map-domains"]["stale"])
    check("a phase that declares outputs but wrote none is drift, not stale",
          not any(p["stale"] for p in phases.values() if p["declared"]
                  and not p["written"]),
          [n for n, p in phases.items() if p["stale"] and not p["written"]])


_HOOK = []


def check_optional_dependency(root):
    """design-state-machine depends on design-aggregate, which is optional: it must order
    after it, take its rerun as invalidation, and never wait on it when nobody ran it."""
    print("optional dependencies order and invalidate, but do not block")
    proj = os.path.join(root, "optdep")
    base = time.time() - 3600
    docs = os.path.join(proj, "reports", "03_design")
    for path in ("bounded-contexts-redesign.md", "context-map.md", "adr/index.md"):
        write(os.path.join(docs, path))
        os.utime(os.path.join(docs, path), (base, base))
    os.utime(os.path.join(docs, "adr"), (base, base))
    write(os.path.join(proj, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "optdep", "options": {"scalardb_enabled": False},
        "phases": {"redesign": {"status": "completed"}}}))
    state = P.derive_all(proj)
    phases = state["phases"]
    # Shared outputs (the ADR log) are declared, not counted and not a staleness source: a
    # later append by design-api must not make redesign's dependents stale, and redesign's bar
    # is 2/2 whether or not the log exists yet.
    check("shared outputs are declared on the phase", "reports/03_design/adr/" in
          P.load_phase_manifest("architect")["redesign"]["shared_outputs"])
    check("…but not counted toward the bar", phases["redesign"]["declared"] == 2, phases["redesign"]["declared"])
    write(os.path.join(docs, "target-architecture.md")); write(os.path.join(docs, "transformation-plan.md"))
    for path in ("target-architecture.md", "transformation-plan.md"):
        os.utime(os.path.join(docs, path), (base + 30, base + 30))
    write(os.path.join(docs, "adr", "adr-004-late.md")); write(os.path.join(docs, "adr", "index.md"), "y\n")
    write(os.path.join(proj, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "optdep", "options": {"scalardb_enabled": False},
        "phases": {"redesign": {"status": "completed"}, "design-microservices": {"status": "completed"}}}))
    late = P.derive_all(proj)["phases"]
    check("…and a later append to a shared output does not stale the dependents",
          not late["design-microservices"]["stale"], late["design-microservices"])
    os.remove(os.path.join(docs, "adr", "adr-004-late.md"))
    for path in ("target-architecture.md", "transformation-plan.md"):
        os.remove(os.path.join(docs, path))
    write(os.path.join(proj, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "optdep", "options": {"scalardb_enabled": False},
        "phases": {"redesign": {"status": "completed"}}}))
    order = list(phases)
    check("design-state-machine is ordered after design-aggregate",
          order.index("design-aggregate") < order.index("design-state-machine"))
    check("a pending optional dependency does not block",
          "design-aggregate" not in phases["design-state-machine"]["blocked_by"]
          and phases["design-state-machine"]["runnable"],
          phases["design-state-machine"])
    check("a design-state-machine that never ran does not block design-microservices",
          "design-state-machine" not in phases["design-microservices"]["blocked_by"],
          phases["design-microservices"]["blocked_by"])
    check("the required dependency still does",
          "redesign" not in phases["design-state-machine"]["blocked_by"]
          and "design-microservices" in phases["design-scalardb"]["blocked_by"]
          or "design-microservices" in phases["design-data-layer"]["blocked_by"],
          phases["design-data-layer"]["blocked_by"])

    # Now the aggregate phase runs and the machine phase is written after it — then the
    # aggregate manifest is rewritten: the machine goes stale, as any consumer would.
    agg = os.path.join(docs, "aggregates", "aggregate-manifest.json")
    stm = os.path.join(docs, "state-machines", "state-machine-manifest.json")
    write(agg, "{}"); write(stm, "{}")
    os.utime(agg, (base + 60, base + 60)); os.utime(stm, (base + 120, base + 120))
    write(os.path.join(proj, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "optdep", "options": {"scalardb_enabled": False},
        "phases": {"redesign": {"status": "completed"},
                   "design-aggregate": {"status": "in_progress"}}}))
    phases = P.derive_all(proj)["phases"]
    check("a running optional dependency blocks",
          "design-aggregate" in phases["design-state-machine"]["blocked_by"])
    # A failed optional phase is ordering-only (#213): its failure must not cascade through the
    # design phases, every review and the report. A failed *required* dependency still blocks.
    write(os.path.join(proj, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "optdep", "options": {"scalardb_enabled": False},
        "phases": {"redesign": {"status": "completed"},
                   "design-aggregate": {"status": "failed"},
                   "design-microservices": {"status": "failed"}}}))
    phases = P.derive_all(proj)["phases"]
    check("a failed optional dependency does not block its dependents",
          "design-aggregate" not in phases["design-state-machine"]["blocked_by"]
          and "design-aggregate" not in phases["design-api"]["blocked_by"],
          (phases["design-state-machine"]["blocked_by"], phases["design-api"]["blocked_by"]))
    check("... while a failed required dependency still does",
          "design-microservices" in phases["design-api"]["blocked_by"],
          phases["design-api"]["blocked_by"])
    write(os.path.join(proj, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "optdep", "options": {"scalardb_enabled": False},
        "phases": {"redesign": {"status": "completed"},
                   "design-aggregate": {"status": "completed"},
                   "design-state-machine": {"status": "completed"}}}))
    os.utime(agg, None)
    phases = P.derive_all(proj)["phases"]
    check("a rewritten optional dependency invalidates its consumer",
          phases["design-state-machine"]["stale"]
          and "design-aggregate" in phases["design-state-machine"]["stale_by"],
          phases["design-state-machine"])


def check_id_prefix_registry():
    """`id_prefix` in the manifests is the ID namespace's single source of truth.

    Every skill that appends to `work/traceability.json` mints IDs under a prefix, and the
    whole traceability contract (docs/design.md §1.3/§1.5, and adapt-change's blast radius)
    assumes those prefixes are known and distinct. They used to live only in each SKILL.md's
    prose, where three skills turned out to declare none at all — a screen or a market
    finding with no ID is a node nothing downstream can cite.
    """
    print("ID prefix registry")
    root = P.plugin_root()

    def skill_path(plugin, name):
        # A path even when the skill is not registered: the caller reports the missing file.
        return (skill_paths.skill_file(name, plugin, root)
                or os.path.join(root, "skills", plugin, name, "SKILL.md"))

    claims, missing_decl, unused, malformed = {}, [], [], []
    for plugin in ("product", "architect"):
        for name, spec in P.load_phase_manifest(plugin).items():
            prefixes = spec.get("id_prefix") or []
            if not prefixes:
                continue
            path = skill_path(plugin, name)
            body = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
            for prefix in prefixes:
                if not (prefix.endswith("-") and prefix[:-1].isupper()):
                    malformed.append((name, prefix))
                claims.setdefault(prefix, []).append((plugin, name))
                if body and prefix not in body:
                    unused.append((name, prefix))

    check("declared prefixes are UPPERCASE and end in '-'", not malformed, malformed)
    check("every declared prefix appears in its own SKILL.md", not unused, unused)

    # The inverse: a skill that writes to the graph must say under which prefix.
    for plugin in ("product", "architect"):
        for name, spec in P.load_phase_manifest(plugin).items():
            if spec.get("id_prefix"):
                continue
            path = skill_path(plugin, name)
            if not os.path.exists(path):
                continue
            body = open(path, encoding="utf-8").read()
            if "Append traceability" in body:
                missing_decl.append((plugin, name))
    check("every skill that appends to the graph declares a prefix", not missing_decl,
          missing_decl)

    # Distinct within a manifest; NFR-, RULE- and EX- are the deliberate cross-manifest claims (§1.5):
    # one meaning, one graph, allocated max + 1 by whichever skill mints next.
    dupes = {p: c for p, c in claims.items()
             if len({(pl, n) for pl, n in c}) > 1 and len({pl for pl, _ in c}) == 1}
    check("no two skills in one manifest claim the same prefix", not dupes, dupes)
    crossing = sorted(p for p, c in claims.items() if len({pl for pl, _ in c}) > 1)
    check("NFR-, RULE- and EX- are the only prefixes both manifests claim — the §1.5 carry-over",
          crossing == ["EX-", "NFR-", "RULE-"], crossing)

    # The three that had none, and the edge that closes the journey->feature chain.
    for name, prefix in (("research-landscape", "MKT-"), ("generate-ui-mock", "SCR-"),
                         ("generate-frontend", "PG-")):
        check("%s mints %s" % (name, prefix),
              prefix in (P.load_phase_manifest("product")[name].get("id_prefix") or []))
    check("define-features cites the screen it came from",
          "SCR-" in open(skill_path("product", "define-features"), encoding="utf-8").read())


def check_conditional_outputs_and_gate(root):
    """Two things an end-to-end run surfaced that a synthetic fixture had not.

    `define-requirements` writes `scalardb-applicability.md` only when ScalarDB is in play,
    but the manifest listed it unconditionally — so a ScalarDB-free project sat at 3/4
    outputs forever, reading as an unfinished phase rather than one with nothing to write.
    And the validation gate belongs to *product*, yet an unlabelled `gate: no-go` was
    printed over the architect tree as if architect had rendered that verdict.
    """
    print("conditional outputs and gate ownership")
    spec = P.load_phase_manifest("architect")["define-requirements"]
    check("the conditional output is declared apart from the unconditional ones",
          "reports/00_requirements/scalardb-applicability.md" not in (spec.get("outputs") or [])
          and any("scalardb-applicability.md" in e
                  for e in spec.get("conditional_outputs") or []), spec)

    proj = os.path.join(root, "conditional")
    for name in ("requirements-definition.md", "data-transaction-requirements.md",
                 "open-questions.md"):
        write(os.path.join(proj, "reports", "00_requirements", name))
    reg = {"project_name": "demo", "options": {"scalardb_enabled": False},
           "phases": {"define-requirements": {"status": "completed", "plugin": "architect"}},
           "gates": {"validate-assumptions": {"verdict": "no-go",
                                              "open_assumptions": ["ASM-001"]}}}
    write(os.path.join(proj, "work", "pipeline-progress.json"), json.dumps(reg))

    off = P.derive_all(proj, plugin="architect")
    state = off["phases"]["define-requirements"]
    check("ScalarDB off: the conditional output is not counted (3 of 3)",
          (state["written"], state["declared"]) == (3, 3), state["outputs"])
    check("and the phase reads completed with no drift",
          state["status"] == "completed" and state["drift"] is None, state)

    reg["options"]["scalardb_enabled"] = True
    write(os.path.join(proj, "work", "pipeline-progress.json"), json.dumps(reg))
    on = P.derive_all(proj, plugin="architect")["phases"]["define-requirements"]
    check("ScalarDB on: it is counted and missing (3 of 4)",
          (on["written"], on["declared"]) == (3, 4), on["outputs"])

    check("the gate carries its owning pipeline",
          off["gate"]["plugin"] == "product", off["gate"])
    check("the product gate is still surfaced on the architect view",
          off["gate"]["verdict"] == "no-go")


def check_graphql_condition(root):
    """GraphQL detailed design runs only after design-api selected that surface."""
    print("GraphQL API-style condition")
    spec = P.load_phase_manifest("architect")["design-graphql"]
    check("design-graphql follows design-api and is condition-gated",
          spec["depends_on"] == ["design-api"]
          and spec["conditions"] == ["api_style_graphql"], spec)

    proj = os.path.join(root, "graphql-condition")
    write(os.path.join(proj, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "demo",
        "options": {"scalardb_enabled": False, "api_style_graphql": False},
        "phases": {},
    }))
    off = P.derive_all(proj)["phases"]["design-graphql"]
    check("REST-only: GraphQL design is conditionally skipped",
          off["status"] == "skipped" and off["excluded"] == "condition", off)

    write(os.path.join(proj, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "demo",
        "options": {"scalardb_enabled": False, "api_style_graphql": True},
        "phases": {},
    }))
    on = P.derive_all(proj)["phases"]["design-graphql"]
    check("GraphQL/hybrid: GraphQL design is enabled",
          on["status"] == "pending" and on["excluded"] is None, on)

    decision_path = os.path.join(proj, "reports", "03_design", "api-style-decisions.json")
    surface = {
        "surface_id": "customer", "scalardb_backed": False,
        "access_surface": "external", "application_framework": "Spring for GraphQL",
        "consumers": ["web"], "operations": ["Query.customer"],
        "selected_style": "graphql", "client_variability": "variable projections",
        "cache_needs": "application", "security_model": "OIDC",
        "transport": "HTTP", "execution_model": "Spring MVC", "data_access": "JDBC",
        "transaction_model": "local", "operational_readiness": "ready",
        "rejected_alternatives": ["REST"], "requirement_ids": ["FR-001"],
        "rationale": "consumer projections",
    }
    write(decision_path, json.dumps({"surfaces": [surface]}))
    write(os.path.join(proj, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "demo",
        "options": {"scalardb_enabled": False, "api_style_graphql": False},
        "phases": {},
    }))
    canonical_graphql = P.derive_all(proj)
    graphql_phase = canonical_graphql["phases"]["design-graphql"]
    check("canonical GraphQL overrides a stale false option",
          graphql_phase["status"] == "pending" and graphql_phase["excluded"] is None,
          graphql_phase)
    check("canonical/legacy disagreement is visible",
          any("ignored stale options.api_style_graphql" in warning
              for warning in canonical_graphql["warnings"]), canonical_graphql["warnings"])

    surface["selected_style"] = "rest"
    write(decision_path, json.dumps({"surfaces": [surface]}))
    write(os.path.join(proj, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "demo",
        "options": {"scalardb_enabled": False, "api_style_graphql": True},
        "phases": {},
    }))
    canonical_rest = P.derive_all(proj)["phases"]["design-graphql"]
    check("canonical REST overrides a stale true option",
          canonical_rest["status"] == "skipped" and canonical_rest["excluded"] == "condition",
          canonical_rest)

    write(decision_path, "{broken")
    invalid = P.derive_all(proj)
    invalid_phase = invalid["phases"]["design-graphql"]
    check("invalid canonical decision blocks GraphQL design as a condition failure",
          invalid_phase["excluded"] == "condition-error"
          and invalid_phase["status"] == "failed" and not invalid_phase["runnable"],
          invalid_phase)
    check("invalid canonical decision surfaces an actionable error",
          any("invalid canonical API-style decision" in error for error in invalid["errors"]),
          invalid["errors"])

    # Restore the GraphQL contract for output-ownership fixtures below.
    surface["selected_style"] = "graphql"
    write(decision_path, json.dumps({"surfaces": [surface]}))

    # design-api owns this inventory directory. Its presence must not complete
    # the detailed design phase.
    write(os.path.join(proj, "reports", "03_design", "api-specifications", "graphql",
                       "inventory.md"), "inventory")
    inventory_only = P.derive_all(proj)["phases"]["design-graphql"]
    check("GraphQL inventory alone does not complete detailed design",
          inventory_only["status"] == "pending" and inventory_only["written"] == 0,
          inventory_only)

    graphql_dir = os.path.join(proj, "reports", "03_design", "api-specifications", "graphql")
    for name in ("customer.graphqls", "resolver-contracts.md", "authorization-matrix.md",
                 "batch-loading-plan.md", "query-governance.md", "transport-design.md"):
        write(os.path.join(graphql_dir, name), "contract")
    artifact = lambda name: os.path.relpath(os.path.join(graphql_dir, name), proj).replace(os.sep, "/")
    manifest = {"surfaces": [{
        "surface_id": "customer", "schema": artifact("customer.graphqls"),
        "resolver_contracts": artifact("resolver-contracts.md"),
        "authorization_matrix": artifact("authorization-matrix.md"),
        "batch_loading_plan": artifact("batch-loading-plan.md"),
        "query_governance": artifact("query-governance.md"),
        "transport_design": artifact("transport-design.md"),
    }]}
    write(os.path.join(graphql_dir, "graphql-design-manifest.json"), json.dumps(manifest))
    complete = P.derive_all(proj)["phases"]["design-graphql"]
    check("validated GraphQL design manifest completes detailed design",
          complete["status"] == "completed" and complete["written"] == 1,
          complete)

    second = dict(surface, surface_id="orders")
    write(decision_path, json.dumps({"surfaces": [surface, second]}))
    partial_multi = P.derive_all(proj)
    partial_phase = partial_multi["phases"]["design-graphql"]
    check("one of two GraphQL services cannot complete detailed design",
          partial_phase["status"] == "failed"
          and partial_phase["excluded"] == "condition-error",
          partial_phase)
    check("multi-service manifest mismatch is visible",
          any("surface set mismatch" in error for error in partial_multi["errors"]),
          partial_multi["errors"])
    write(decision_path, json.dumps({"surfaces": [surface]}))

    codegen = os.path.join(root, "graphql-codegen-ownership")
    # The generator is conditioned on the same canonical decision as its design phase,
    # so a project that ran it necessarily carries a GraphQL surface.
    write(os.path.join(codegen, "reports", "03_design", "api-style-decisions.json"),
          json.dumps({"surfaces": [surface]}))
    write(os.path.join(codegen, "generated", "demo", "src", "main", "resources",
                       "graphql", "schema.graphqls"), "schema")
    write(os.path.join(codegen, "generated", "demo", "src", "main", "java",
                       "Controller.java"), "class Controller {}")
    write(os.path.join(codegen, "reports", "06_implementation", "api-contract-map.md"), "map")
    write(os.path.join(codegen, "reports", "06_implementation", "api-contract-map.json"), "{}")
    shared_only = P.derive_codegen(codegen, "architect")["phases"]["generate-graphql-code"]
    check("shared source and map outputs do not complete GraphQL code generation",
          shared_only["status"] == "pending" and shared_only["written"] == 0,
          shared_only)
    write(os.path.join(codegen, "reports", "06_implementation",
                       "graphql-code-generation.md"), "evidence")
    owned = P.derive_codegen(codegen, "architect")["phases"]["generate-graphql-code"]
    check("unique generation evidence completes GraphQL code generation",
          owned["status"] == "completed" and owned["written"] == 1, owned)

    # The extension tier used to hardcode conditions=[] when folding EXTENSION_PHASES into
    # the manifest, which silently disarmed every condition an extension phase declared.
    manifest = P.load_phase_manifest("architect")
    check("the extension tier keeps the conditions its phases declare",
          manifest["generate-graphql-code"]["conditions"] == ["api_style_graphql"],
          manifest["generate-graphql-code"])
    surface["selected_style"] = "rest"
    write(os.path.join(codegen, "reports", "03_design", "api-style-decisions.json"),
          json.dumps({"surfaces": [surface]}))
    rest_codegen = P.derive_codegen(codegen, "architect")["phases"]["generate-graphql-code"]
    check("a REST-only decision withdraws the GraphQL generator from the codegen view",
          rest_codegen["excluded"] == "condition" and not rest_codegen["runnable"],
          rest_codegen)


def hook_module():
    """hooks/record_token_usage.py, imported by path — it is not on sys.path."""
    if not _HOOK:
        import importlib.util
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        path = os.path.join(root, "hooks", "record_token_usage.py")
        spec = importlib.util.spec_from_file_location("record_token_usage", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _HOOK.append(mod)
    return _HOOK[0]


def check_shared_phase_names(root):
    """Both pipelines write one registry keyed by bare phase name.

    So a `completed` entry under a name both manifests define carries no evidence of
    which pipeline wrote it, and the architect tab used to render the product pipeline's
    `map-domains` as its own — which `/architect:pipeline --resume-from` would then skip.
    An entry is only distrusted when this phase has nothing on disk to corroborate it.
    """
    print("phase names shared by both manifests")
    shared = P.shared_phase_names()
    check("the shared set is exactly the four colliding names",
          shared == {"map-domains", "design-api", "create-domain-story", "report"}, shared)
    check("shared and exclusive partition each manifest",
          not (shared & P.exclusive_phases("architect"))
          and not (shared & P.exclusive_phases("product")))

    # The main fixture's registry: `map-domains` completed, no architect output on disk.
    phases = P.derive_all(root)["phases"]
    check("a shared completed entry with nothing written is not read as done",
          phases["map-domains"]["status"] == "pending"
          and phases["map-domains"]["source"] == "derived", phases["map-domains"])
    check("and it is reported as drift, named for the reason",
          phases["map-domains"]["drift"] == "shared-name", phases["map-domains"])
    check("a shared pending entry is left alone, as before",
          phases["design-api"]["status"] == "pending"
          and phases["design-api"]["drift"] is None, phases["design-api"])

    # Same registry claim, but this pipeline's own output exists: the claim is corroborated.
    corroborated = os.path.join(root, "shared-ok")
    write(os.path.join(corroborated, "reports", "03_design", "domain-analysis.md"))
    write(os.path.join(corroborated, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "demo", "options": {"scalardb_enabled": False},
        "phases": {"map-domains": {"status": "completed"},
                   # in_progress is exempt: the registry is the only thing that can say a
                   # phase is running, and a running phase has written nothing yet.
                   "design-api": {"status": "in_progress"},
                   "create-domain-story": {"status": "skipped"}},
    }))
    phases = P.derive_all(corroborated)["phases"]
    check("a shared entry backed by this pipeline's own output keeps its status",
          phases["map-domains"]["status"] == "completed"
          and phases["map-domains"]["source"] == "progress"
          and phases["map-domains"]["drift"] is None, phases["map-domains"])
    check("in_progress under a shared name is never demoted",
          phases["design-api"]["status"] == "in_progress"
          and phases["design-api"]["source"] == "progress", phases["design-api"])
    check("an unexplained shared skipped is distrusted like completed",
          phases["create-domain-story"]["status"] == "pending"
          and phases["create-domain-story"]["drift"] == "shared-name",
          phases["create-domain-story"])

    # The registry entry naming its own pipeline settles the question outright — no
    # output corroboration needed, and it holds for every status including in_progress.
    labelled = os.path.join(root, "shared-labelled")
    write(os.path.join(labelled, "reports", "03_domain", "domain-map.md"))
    write(os.path.join(labelled, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "demo", "options": {"scalardb_enabled": False},
        "phases": {"map-domains": {"status": "completed", "plugin": "product"},
                   "design-api": {"status": "in_progress", "plugin": "product"}},
    }))
    phases = P.derive_all(labelled, plugin="architect")["phases"]
    check("an entry labelled for the other pipeline is not this phase's status",
          phases["map-domains"]["status"] == "pending"
          and phases["design-api"]["status"] == "pending", phases["map-domains"])
    phases = P.derive_all(labelled, plugin="product")["phases"]
    check("and it is that phase's status on its own pipeline",
          phases["map-domains"]["status"] == "completed"
          and phases["design-api"]["status"] == "in_progress", phases["design-api"])
    check("a labelled entry raises no shared-name drift — it is not ambiguous",
          phases["map-domains"]["drift"] is None
          and P.derive_all(labelled, plugin="architect")["phases"]["map-domains"]["drift"]
          is None)

    # The second pipeline to reach a shared name writes `<plugin>:<phase>` instead of over the
    # first one's entry (#349), so both records survive and each tab reads its own.
    both = os.path.join(root, "shared-both")
    write(os.path.join(both, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "demo", "options": {"scalardb_enabled": False},
        "phases": {"design-api": {"status": "completed", "plugin": "product"},
                   "architect:design-api": {"status": "in_progress"},
                   "report": {"status": "completed", "plugin": "architect"},
                   "product:report": {"status": "failed"},
                   "investigate": {"status": "completed", "plugin": "architect"}},
    }))
    arch = P.derive_all(both, plugin="architect")["phases"]
    prod = P.derive_all(both, plugin="product")["phases"]
    check("a namespaced key is this pipeline's entry for a shared name",
          arch["design-api"]["status"] == "in_progress" and prod["report"]["status"] == "failed",
          (arch["design-api"], prod["report"]))
    check("and the bare key stays the first pipeline's, untouched by the second",
          prod["design-api"]["status"] == "completed" and arch["report"]["status"] == "completed",
          (prod["design-api"], arch["report"]))
    check("a namespaced entry is not ambiguous: no shared-name drift",
          arch["design-api"]["drift"] != "shared-name" and prod["report"]["drift"] != "shared-name")
    # The namespaced keys are entries of phases the trees already show, not extra phases
    # (#409): both orders of arrival, both views.
    names = ("map-domains", "design-api", "create-domain-story", "report")
    for first, second in (("product", "architect"), ("architect", "product")):
        order = os.path.join(root, "shared-order-" + first)
        registry = {}
        for name in names:
            registry[name] = {"status": "completed", "plugin": first}
            registry["%s:%s" % (second, name)] = {"status": "completed"}
        registry["hand-written"] = {"status": "completed"}
        registry["other:report"] = {"status": "completed"}
        write(os.path.join(order, "work", "pipeline-progress.json"), json.dumps({
            "project_name": "demo", "options": {"scalardb_enabled": False}, "phases": registry}))
        for view in (first, second):
            data = P.derive_all(order, plugin=view)
            stray = sorted(n for n in data["phases"] if P.split_registry_key(n)[0])
            check("%s first, %s view: no namespaced key is listed as a phase" % (first, view),
                  not stray, stray)
            check("%s first, %s view: the four shared phases are completed" % (first, view),
                  all(data["phases"][n]["status"] == "completed" for n in names),
                  [(n, data["phases"][n]["status"]) for n in names])
            check("%s first, %s view: a key no manifest explains is still shown" % (first, view),
                  "hand-written" in data["phases"] and "other:report" in data["phases"],
                  sorted(data["phases"]))
    check("split_registry_key reads only a pipeline prefix as a namespace",
          (P.split_registry_key("architect:report"), P.split_registry_key("report"),
           P.split_registry_key("other:report"), P.split_registry_key("product:"))
          == (("architect", "report"), (None, "report"), (None, "other:report"), (None, "product:")))
    check("own_entry prefers the namespaced entry and falls back to the bare one",
          P.own_entry({"report": {"status": "completed"}, "product:report": {"status": "failed"}},
                      "report", "product") == {"status": "failed", "plugin": "product"}
          and P.own_entry({"report": {"status": "completed"}}, "report", "product")
          == {"status": "completed"})
    check("a namespaced key counts for its bare name when the pipeline is detected",
          P.detect_plugin({"phases": {"architect:design-api": {}, "investigate": {}}}, both)
          == "architect")
    check("the hook keeps a namespaced registry key as the ledger bucket, not doubled",
          hook_module().read_progress(os.path.join(both, "work", "pipeline-progress.json"))[1:3]
          == (["architect:design-api"], ["architect:report", "investigate", "product:design-api"]),
          hook_module().read_progress(os.path.join(both, "work", "pipeline-progress.json"))[1:3])

    print("token-usage buckets under a shared phase name")
    check("the hook's fallback shared set matches the manifests",
          set(hook_module().SHARED_PHASE_NAMES) == shared,
          hook_module().SHARED_PHASE_NAMES)
    check("the hook namespaces a shared name and leaves the rest bare",
          (hook_module().phase_key("map-domains", "product", shared),
           hook_module().phase_key("investigate", "architect", shared),
           hook_module().phase_key("map-domains", None, shared))
          == ("product:map-domains", "investigate", "map-domains"))

    ledger = os.path.join(root, "shared-cost")
    write(os.path.join(ledger, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "demo", "options": {"scalardb_enabled": False}, "phases": {}}))
    write(os.path.join(ledger, "work", "token-usage.json"), json.dumps({
        "phases": {"architect:map-domains": {"cost_usd": 1.5},
                   "product:map-domains": {"cost_usd": 2.5},
                   "investigate": {"cost_usd": 4.0},
                   "map-domains": {"cost_usd": 8.0},      # legacy, un-namespaced
                   "_unassigned": {"cost_usd": 0.5}},
        "total_cost_usd": 16.5}))
    costs, total, unassigned = P.load_cost(ledger, "architect")
    check("a namespaced bucket is charged only to its own pipeline",
          costs.get("map-domains") == 1.5, costs)
    check("an unshared name still resolves without a prefix",
          costs.get("investigate") == 4.0, costs)
    check("a legacy bare bucket under a shared name is unassignable, not either side's",
          unassigned == 8.5 and total == 16.5, (unassigned, total))
    check("the neighbour's bucket is not unassigned either — it is charged on its own tab",
          P.load_cost(ledger, "product")[0].get("map-domains") == 2.5,
          P.load_cost(ledger, "product")[0])

    # ...but a skip this project actually asked for is this pipeline's own decision.
    excluded = os.path.join(root, "shared-skip")
    write(os.path.join(excluded, "work", "pipeline-progress.json"), json.dumps({
        "project_name": "demo",
        "options": {"scalardb_enabled": False, "skip_phases": ["create-domain-story"]},
        "phases": {"create-domain-story": {"status": "skipped"}},
    }))
    phases = P.derive_all(excluded)["phases"]
    check("a shared skipped with a skip_phases reason is honoured",
          phases["create-domain-story"]["status"] == "skipped"
          and phases["create-domain-story"]["drift"] is None,
          phases["create-domain-story"])


def check_hostile_inputs(root):
    """The registry is agent-written mid-run: a loose shape must degrade, not crash."""
    print("malformed inputs degrade instead of raising")
    bad = os.path.join(root, "bad")
    write(os.path.join(bad, "work", "pipeline-progress.json"), json.dumps({
        "phases": {"investigate": "completed",          # bare string status
                   "analyze": {"status": "weird"},      # unknown status value
                   "report": None},                     # no entry at all
        "options": ["scalardb_enabled"],                # wrong type
        "errors": "boom",                               # wrong type
    }))
    state = P.derive_all(bad)
    check("a bare string phase entry is read as that status",
          state["phases"]["investigate"]["status"] == "completed",
          state["phases"]["investigate"]["status"])
    check("an unknown status value falls back to derivation",
          state["phases"]["analyze"]["status"] == "pending"
          and state["phases"]["analyze"]["source"] == "derived")
    check("a null entry does not crash", state["phases"]["report"]["status"] == "pending")
    check("non-dict options are ignored", state["options"] == {})
    check("a scalar errors field becomes a list", state["errors"] == ["boom"])

    write(os.path.join(bad, "reports", "backlog", "backlog-manifest.json"),
          json.dumps({"nodes": [{"level": "issue"}]}))   # node without a local_id
    check("a malformed backlog manifest yields no summary line, not an exception",
          P.backlog_summary(bad) is None)

    write(os.path.join(bad, "work", "token-usage.jsonl"), "{not json\n[]\n")
    per_phase, latest = P.load_activity(bad)
    check("unparseable jsonl lines are skipped", (per_phase, latest) == ({}, 0.0))

    empty = os.path.join(root, "empty")
    os.makedirs(empty, exist_ok=True)
    state = P.derive_all(empty)
    check("a project with no registry at all still renders",
          state["has_progress"] is False
          and state["summary"]["by_status"]["completed"] == 0
          and state["summary"]["total"] > 0, state["summary"])
    # The progress fraction counts skipped as resolved — a conditional branch that will
    # never run (the ScalarDB-disabled path here) is not outstanding work.
    check("skipped counts toward the progress fraction",
          state["summary"]["completed"] == state["summary"]["by_status"]["skipped"],
          state["summary"])


def check_profiles(root):
    """The `profiles` / `depths` tables of the architect manifest, and the dashboard's reading
    of a project's `options.profile` / `options.depth` (skills/architect/entry/pipeline/SKILL.md § Profile and
    Depth)."""
    print("profiles and depths")
    manifest = P.load_phase_manifest("architect")
    core = {n for n, s in manifest.items() if s["tier"] == "core"}
    profiles = P.load_manifest_section("architect", "profiles")
    depths = P.load_manifest_section("architect", "depths")
    check("the four profiles are defined",
          set(profiles) == {"full", "enterprise", "poc", "analysis"}, sorted(profiles))
    check("the three depths are defined",
          set(depths) == {"minimal", "standard", "comprehensive"}, sorted(depths))
    check("the product manifest keeps its bare-list profiles readable",
          P.load_manifest_section("product", "profiles").get("mvp") == [
              "define-vision", "define-scope", "validate-assumptions"])
    check("a section the manifest lacks is an empty mapping",
          P.load_manifest_section("product", "depths") == {})

    perspectives = set()
    for name, spec in depths.items():
        listed = set(P._as_list(spec.get("review_perspectives")))
        perspectives |= listed
        check("depth %s names review phases only" % name,
              listed and all(manifest[p]["category"] == "review" for p in listed
                             if p in manifest) and listed <= core, sorted(listed))
        check("depth %s has a description, an optional_phases mode and the reviewer flag" % name,
              spec.get("description") and spec.get("optional_phases") in ("none", "evidence", "all")
              and isinstance(spec.get("independent_reviewers"), bool), spec)
    review_phases = {n for n in core if manifest[n]["category"] == "review"
                     and n != "review-synthesizer"}
    check("standard and comprehensive run every review perspective",
          set(depths["standard"]["review_perspectives"]) == review_phases
          and set(depths["comprehensive"]["review_perspectives"]) == review_phases,
          sorted(review_phases))
    check("minimal keeps the consistency and the adversarial perspective",
          {"review-consistency", "review-risk"} <= set(depths["minimal"]["review_perspectives"]))
    gated = {n for n in core if manifest[n].get("evidence_gated")}
    optional = {n for n in core if manifest[n].get("optional")}
    check("every evidence-gated phase is optional, and every optional phase but the "
          "greenfield entry is evidence-gated",
          gated <= optional and optional - gated == {"define-requirements"},
          sorted(optional ^ gated))

    backbone = core - gated - perspectives
    for name, spec in profiles.items():
        phases = P._as_list(spec.get("phases"))
        check("profile %s names core phases only" % name, set(phases) <= core,
              sorted(set(phases) - core))
        check("profile %s lists backbone phases only — optional phases and perspectives "
              "are the depth's" % name, set(phases) <= backbone,
              sorted(set(phases) - backbone))
        check("profile %s names a defined depth and carries a description" % name,
              spec.get("depth") in depths and bool(spec.get("description")), spec.get("depth"))
        # The guarantee the pipeline relies on: no listed phase waits on a phase the
        # profile never runs. Optional and conditional dependencies may be absent (they
        # are satisfied when skipped); a required, unconditional one must be listed.
        unmet = sorted(
            (ph, dep) for ph in phases for dep in manifest[ph]["depends_on"]
            if dep in manifest and dep not in phases and dep in backbone
            and not manifest[dep]["conditions"] and not manifest[dep].get("optional"))
        check("profile %s runs every required dependency of what it lists" % name,
              not unmet, unmet)
    check("full runs the whole backbone", set(profiles["full"]["phases"]) == backbone,
          sorted(backbone ^ set(profiles["full"]["phases"])))
    check("enterprise is full at comprehensive depth",
          set(profiles["enterprise"]["phases"]) == backbone
          and profiles["enterprise"]["depth"] == "comprehensive")
    check("poc ends in a report without a data-layer design",
          "report" in profiles["poc"]["phases"]
          and not {"design-scalardb", "design-data-layer"} & set(profiles["poc"]["phases"])
          and profiles["poc"]["depth"] == "minimal")
    # Issue #211: a profile that synthesizes a reduced review must say so. The final message
    # names the perspectives the synthesizer scored (skills/architect/entry/pipeline/SKILL.md § Run End State),
    # so the depth must list them: poc synthesizes two of the seven standard perspectives.
    poc_perspectives = P._as_list(depths[profiles["poc"]["depth"]]["review_perspectives"])
    standard_perspectives = P._as_list(depths["standard"]["review_perspectives"])
    check("poc synthesizes two perspectives, a strict subset of the standard seven",
          "review-synthesizer" in profiles["poc"]["phases"]
          and len(poc_perspectives) == 2 and len(standard_perspectives) == 7
          and set(poc_perspectives) < set(standard_perspectives),
          (poc_perspectives, len(standard_perspectives)))
    check("every profile that runs review-synthesizer names the perspectives it scores",
          all(P._as_list(depths[spec["depth"]]["review_perspectives"])
              for spec in profiles.values() if "review-synthesizer" in P._as_list(spec.get("phases"))))
    check("analysis stops before redesign and runs no review",
          not {"redesign", "review-synthesizer", "report"} & set(profiles["analysis"]["phases"])
          and "integrate-evaluations" in profiles["analysis"]["phases"])

    # These projects record no ScalarDB decision, which is its own warning since #303; the checks
    # below are about what a profile or a depth warns of.
    def about_profile(state):
        return [w for w in state["warnings"] if not w.startswith("the ScalarDB decision")]

    def project(options, name):
        d = os.path.join(root, "profile-" + name)
        write(os.path.join(d, "work", "pipeline-progress.json"),
              json.dumps({"phases": {}, "options": options}))
        return P.derive_all(d)

    st = project({"profile": "poc"}, "poc")
    ph = st["phases"]
    check("poc: a backbone phase outside the profile is excluded as such",
          ph["design-scalardb"]["excluded"] == "profile"
          and ph["design-scalardb"]["status"] == "skipped", ph["design-scalardb"]["excluded"])
    check("poc: minimal depth drops an evidence-gated phase and a perspective as depth",
          ph["design-aggregate"]["excluded"] == "depth"
          and ph["review-operations"]["excluded"] == "depth", ph["review-operations"])
    check("poc: what the profile runs is not excluded",
          not any(ph[n]["excluded"] for n in ("investigate", "redesign", "design-api",
                                             "review-consistency", "review-risk", "report")))
    check("poc: the excluded dependency does not block its dependent",
          "design-scalardb" not in ph["review-synthesizer"]["blocked_by"]
          and "design-aggregate" not in ph["design-state-machine"]["blocked_by"])
    check("poc: the manual extension tier is untouched",
          not ph["design-infrastructure"]["excluded"])
    check("the private exclusion map is not reported as an option",
          "_profile_excluded" not in st["options"] and st["options"] == {"profile": "poc"},
          st["options"])
    check("no warning for a defined profile", not about_profile(st), st["warnings"])

    st = project({"profile": "full", "depth": "minimal"}, "full-min")
    ph = st["phases"]
    check("--depth overrides the profile's default",
          ph["review-business"]["excluded"] == "depth" and ph["analyze-ui"]["excluded"] == "depth"
          and not ph["design-scalardb"]["excluded"], ph["review-business"]["excluded"])
    st = project({"profile": "full"}, "full")
    check("full at its default depth excludes nothing",
          not any(p["excluded"] == "profile" or p["excluded"] == "depth"
                  for p in st["phases"].values()))
    st = project({"profile": "analysis"}, "analysis")
    check("analysis: every perspective and the synthesizer are outside the profile",
          st["phases"]["review-consistency"]["excluded"] == "profile"
          and st["phases"]["review-synthesizer"]["excluded"] == "profile"
          and not st["phases"]["map-domains"]["excluded"])
    check("analysis: an evidence-gated phase whose dependency the profile skips is outside the "
          "profile at standard depth (design-aggregate -> redesign; state-machine -> aggregate)",
          all(st["phases"][n]["excluded"] == "profile"
              for n in ("design-aggregate", "design-state-machine", "create-domain-story")),
          {n: st["phases"][n]["excluded"] for n in ("design-aggregate", "design-state-machine",
                                                    "create-domain-story")})
    check("analysis: an evidence-gated phase whose dependencies the profile runs stays admitted",
          not any(st["phases"][n]["excluded"] for n in ("analyze-ui", "analyze-data-model", "evaluate-ux")),
          {n: st["phases"][n]["excluded"] for n in ("analyze-ui", "analyze-data-model", "evaluate-ux")})
    # One registry, two pipelines: the product run's profile is `options.product_profile`
    # (before 0.60.1 it was `profile`), never an architect profile, never a warning.
    check("a product profile under the legacy shared key is not an architect profile and not a warning",
          P.resolve_profile("architect", {"profile": "mvp"})[0] is None
          and P.resolve_profile("architect", {"profile": "mvp"})[4] == [],
          P.resolve_profile("architect", {"profile": "mvp"}))
    st = project({"profile": "mvp"}, "handoff")
    check("a handoff registry excludes nothing and warns nothing for the architect",
          not about_profile(st) and not any(p["excluded"] in ("profile", "depth") for p in st["phases"].values()),
          st["warnings"])
    check("the product manifest's bare-list profile resolves for the product run, from its own key "
          "or the legacy one, with no depth",
          P.resolve_profile("product", {"product_profile": "mvp"})[1] == {
              "phases": ["define-vision", "define-scope", "validate-assumptions"]}
          and P.resolve_profile("product", {"profile": "full"})[0] == "full"
          and P.resolve_profile("product", {"profile": "full"})[2:] == (None, None, []),
          P.resolve_profile("product", {"profile": "full"}))
    check("an architect profile is not the product run's",
          P.profile_option("product", {"profile": "enterprise"}) == ("product_profile", None)
          and P.resolve_profile("product", {"profile": "enterprise"})[4] == [])
    check("a product name the product manifest lacks is still reported, under its key",
          P.resolve_profile("product", {"product_profile": "huge"})[4]
          == ["options.product_profile 'huge' is not a profile of the product manifest; no phase excluded for it"])
    check("the product run excludes nothing on the dashboard (no tier partition, no depths)",
          P.profile_exclusions("product", {"product_profile": "mvp"}, P.load_phase_manifest("product"))[0] == {})
    st = project({"profile": "nope", "depth": 7}, "bad")
    check("an unknown profile and a non-string depth exclude nothing and are reported",
          not any(p["excluded"] in ("profile", "depth") for p in st["phases"].values())
          and len(about_profile(st)) == 2, st["warnings"])
    st = project({"depth": "comprehensive"}, "depth-only")
    check("a depth without a profile excludes nothing at comprehensive",
          not any(p["excluded"] for p in st["phases"].values()
                  if p["tier"] == "core" and not p["conditions"]), )
    check("resolve_profile falls back to the profile's depth",
          P.resolve_profile("architect", {"profile": "poc"})[2] == "minimal"
          and P.resolve_profile("architect", {})[2] is None)


def check_human_gate(root):
    """`awaiting_approval` / `revising` (skills/common/progress-registry.md § Status Values)
    and the top-level `resume_point`."""
    print("human-gate statuses and the resume point")
    d = os.path.join(root, "gate")
    write(os.path.join(d, "work", "pipeline-progress.json"), json.dumps({
        "phases": {
            "investigate": {"status": "completed", "plugin": "architect"},
            "analyze": {"status": "awaiting_approval", "plugin": "architect"},
            "evaluate-mmi": {"status": "revising", "plugin": "architect"},
        },
        "resume_point": {"phase": "analyze", "step": "3", "note": "actor matrix"},
    }))
    st = P.derive_all(d)
    ph = st["phases"]
    check("both statuses are recorded statuses the registry wins on",
          ph["analyze"]["status"] == "awaiting_approval" and ph["analyze"]["source"] == "progress"
          and ph["evaluate-mmi"]["status"] == "revising", (ph["analyze"]["status"], ph["analyze"]["source"]))
    check("an awaiting phase blocks its dependents and is not runnable",
          "analyze" in ph["map-domains"]["blocked_by"] and not ph["analyze"]["runnable"]
          and not ph["evaluate-mmi"]["runnable"], ph["map-domains"]["blocked_by"])
    check("the awaiting phases are listed for the header", st["awaiting"] == ["analyze"], st["awaiting"])
    check("a revising phase is the current one", st["current"] == "evaluate-mmi", st["current"])
    check("the resume point is carried through",
          st["resume_point"] == {"phase": "analyze", "step": "3", "note": "actor matrix"}
          and P.resume_text(st["resume_point"]) == "analyze · step 3 · actor matrix",
          st["resume_point"])
    check("the status cell shortens awaiting_approval only",
          P.status_label("awaiting_approval") == "awaiting" and P.status_label("revising") == "revising")
    check("glyphs and styles cover both statuses in both glyph sets",
          all(k in P.PHASE_GLYPHS_UNICODE and k in P.PHASE_GLYPHS_ASCII and k in P.PHASE_STYLE
              for k in ("awaiting_approval", "revising")))
    check("the summary counts them as outstanding, not done",
          st["summary"]["by_status"]["awaiting_approval"] == 1
          and st["summary"]["by_status"]["revising"] == 1
          and st["summary"]["completed"] == 1 + st["summary"]["by_status"]["skipped"],
          st["summary"])
    write(os.path.join(d, "work", "pipeline-progress.json"), json.dumps({
        "phases": {}, "resume_point": "analyze step 3"}))
    st = P.derive_all(d)
    check("a resume point that is not a dict naming a phase is dropped",
          st["resume_point"] is None and st["awaiting"] == [], st["resume_point"])
    # A profile's exclusions beat stale stamps from a run with another profile (#151).
    write(os.path.join(d, "work", "pipeline-progress.json"), json.dumps({
        "options": {"profile": "poc"},
        "phases": {
            "redesign": {"status": "completed", "plugin": "architect"},
            "design-data-layer": {"status": "in_progress", "plugin": "architect"},
            "design-aggregate": {"status": "awaiting_approval", "plugin": "architect"},
        },
        "resume_point": {"phase": "design-data-layer", "step": "2"},
    }))
    st = P.derive_all(d)
    ph = st["phases"]
    check("a live status on a phase outside the profile is shown as skipped, not current",
          ph["design-data-layer"]["status"] == "skipped" and ph["design-data-layer"]["excluded"] == "profile"
          and ph["design-data-layer"]["excluded_live"] == "in_progress"
          and ph["design-aggregate"]["status"] == "skipped" and ph["design-aggregate"]["excluded"] == "depth"
          and st["current"] is None and st["awaiting"] == [], (ph["design-data-layer"]["status"], st["current"]))
    check("the overridden stamps are warnings",
          [w for w in st["warnings"] if "design-data-layer is recorded in_progress" in w]
          and [w for w in st["warnings"] if "design-aggregate is recorded awaiting_approval" in w], st["warnings"])
    check("a resume point into an excluded phase is dropped with a warning",
          st["resume_point"] is None
          and any("resume_point names design-data-layer" in w for w in st["warnings"]), st["warnings"])
    check("the next phase is inside the profile", st["next"] and not ph[st["next"]]["excluded"], st["next"])
    write(os.path.join(d, "work", "pipeline-progress.json"), json.dumps({
        "options": {"profile": "full", "scalardb_enabled": False},
        "phases": {
            "redesign": {"status": "completed", "plugin": "architect"},
            "design-microservices": {"status": "completed", "plugin": "architect"},
            "design-data-layer": {"status": "skipped", "plugin": "architect", "summary": "outside profile poc"},
            "design-aggregate": {"status": "skipped", "plugin": "architect", "summary": "depth minimal"},
            "analyze-ui": {"status": "skipped", "plugin": "architect", "summary": "no presentation layer"},
        },
        "resume_point": {"phase": "no-such-phase"},
    }))
    st = P.derive_all(d)
    ph = st["phases"]
    check("a skip recorded for a profile or depth that no longer applies is pending again",
          ph["design-data-layer"]["status"] == "pending" and ph["design-data-layer"]["stale_skip"]
          and ph["design-aggregate"]["status"] == "pending", (ph["design-data-layer"]["status"], ph["design-aggregate"]["status"]))
    check("a skip with its own reason stays skipped",
          ph["analyze-ui"]["status"] == "skipped" and not ph["analyze-ui"]["stale_skip"], ph["analyze-ui"]["status"])
    check("the re-derived phase is runnable when its dependencies are met",
          ph["design-data-layer"]["runnable"] or ph["design-data-layer"]["blocked_by"], ph["design-data-layer"]["blocked_by"])
    write(os.path.join(d, "work", "pipeline-progress.json"), json.dumps({
        "options": {"profile": "full", "scalardb_enabled": False},
        "phases": {
            "redesign": {"status": "failed", "plugin": "architect"},
            "design-microservices": {"status": "skipped", "plugin": "architect",
                                     "summary": "dependency redesign failed"},
        },
    }))
    cascade = P.derive_all(d)["phases"]["design-microservices"]
    check("a phase skipped because its dependency failed is pending again, blocked by that phase",
          cascade["status"] == "pending" and cascade["stale_skip"]
          and "redesign" in cascade["blocked_by"] and not cascade["runnable"],
          (cascade["status"], cascade["blocked_by"]))
    check("its default action is to run the phase that blocks it",
          P.default_action(P.derive_all(d), cascade) == ("run blocking phase", "/architect:redesign"),
          P.default_action(P.derive_all(d), cascade))
    check("a resume point naming no phase is dropped with a warning",
          st["resume_point"] is None and any("resume_point names no-such-phase" in w for w in st["warnings"]),
          st["warnings"])


def scalardb_decision_checks(root):
    """#303: an unrecorded `options.scalardb_enabled` is not read as true."""
    print("the ScalarDB decision")
    branches = ("design-scalardb", "design-data-layer", "review-scalardb", "review-data-integrity")

    def project(name, options, files=()):
        d = os.path.join(root, "sdb-" + name)
        write(os.path.join(d, "work", "pipeline-progress.json"), json.dumps({
            "options": options,
            "phases": {n: {"status": "completed", "plugin": "architect"}
                       for n in ("redesign", "design-microservices", "design-aggregate",
                                 "design-state-machine", "create-domain-story")}}))
        for rel, text in files:
            write(os.path.join(d, rel), text)
        return P.derive_all(d)

    st = project("none", {})
    ph = st["phases"]
    check("with nothing recorded, neither branch is excluded and neither is runnable",
          all(ph[n]["undecided"] and not ph[n]["excluded"] and not ph[n]["runnable"]
              and ph[n]["status"] == "pending" for n in branches),
          {n: (ph[n]["status"], ph[n]["excluded"], ph[n]["runnable"]) for n in branches})
    check("... the dashboard says the decision is missing",
          any(w.startswith("the ScalarDB decision is not recorded") for w in st["warnings"]), st["warnings"])
    check("... and the default action of either branch is to decide",
          P.default_action(st, ph["design-scalardb"]) == ("decide ScalarDB usage", "/architect:define-requirements")
          and P.default_action(st, ph["design-data-layer"])[0] == "decide ScalarDB usage",
          P.default_action(st, ph["design-data-layer"]))
    check("... a phase with no such condition is unaffected",
          not ph["design-api"]["undecided"] and not ph["redesign"]["undecided"])
    check("the undecided state is not reported back as an option",
          "_undecided_conditions" not in st["options"] and "scalardb_enabled" not in st["options"], st["options"])

    report = "reports/00_requirements/scalardb-applicability.md"
    front = "---\ntitle: \"Applicability\"\nschema_version: 1\nscalardb_enabled: %s\n---\n\n# Applicability\n"
    st = project("report-false", {}, [(report, front % "false")])
    ph = st["phases"]
    check("an applicability report that says false selects the relational branch",
          ph["design-scalardb"]["excluded"] == "condition" and not ph["design-data-layer"]["excluded"]
          and ph["design-data-layer"]["runnable"] and not ph["design-data-layer"]["undecided"],
          (ph["design-scalardb"]["excluded"], ph["design-data-layer"]["runnable"]))
    check("... and the dashboard says where the value came from",
          any("taken from " + report in w for w in st["warnings"]), st["warnings"])
    st = project("report-true", {}, [(report, front % "true")])
    check("an applicability report that says true selects the ScalarDB branch",
          st["phases"]["design-scalardb"]["runnable"]
          and st["phases"]["design-data-layer"]["excluded"] == "condition")
    st = project("report-silent", {}, [(report, "---\ntitle: \"Applicability\"\n---\n\nScalarDB: yes\n")])
    check("a report without the frontmatter key decides nothing",
          st["phases"]["design-scalardb"]["undecided"] and st["phases"]["design-data-layer"]["undecided"])
    st = project("option-wins", {"scalardb_enabled": True}, [(report, front % "false")])
    check("a recorded option wins over the report, with no warning",
          st["phases"]["design-scalardb"]["runnable"]
          and st["phases"]["design-data-layer"]["excluded"] == "condition" and not st["warnings"], st["warnings"])
    st = project("not-bool", {"scalardb_enabled": "false"})
    check("a value that is not a boolean is not a decision",
          st["phases"]["design-scalardb"]["undecided"])

    st = project("outputs", {}, [("reports/03_design/data-layer-design.md", "---\ntitle: x\n---\n")])
    ph = st["phases"]
    check("outputs written by one branch only decide it, and say so",
          ph["design-scalardb"]["excluded"] == "condition" and not ph["design-data-layer"]["undecided"]
          and any("design-data-layer wrote its outputs" in w for w in st["warnings"]), st["warnings"])
    st = project("both", {}, [("reports/03_design/data-layer-design.md", "x"),
                              ("reports/03_design/scalardb-schema.md", "x")])
    check("outputs from both branches decide nothing",
          st["phases"]["design-scalardb"]["undecided"] and st["phases"]["design-data-layer"]["undecided"])


def run(root, plugin=None):
    state = P.derive_all(root, plugin=plugin)
    phases = state["phases"]

    print("plugin detection")
    check("architect detected from the phase names", state["plugin"] == "architect",
          state["plugin"])
    check("product detected from a gates block",
          P.detect_plugin({"gates": {"validate-assumptions": {}}, "phases": {}}, root)
          == "product")
    check("product detected from its phase names",
          P.detect_plugin({"phases": {"define-vision": {}, "map-journey": {}}}, root)
          == "product")

    print("status precedence")
    check("registry wins: investigate stays in_progress",
          phases["investigate"]["status"] == "in_progress"
          and phases["investigate"]["source"] == "progress", phases["investigate"])
    check("no registry entry -> derived from outputs (analyze completed)",
          phases["analyze"]["status"] == "completed"
          and phases["analyze"]["source"] == "derived", phases["analyze"])
    check("partial outputs -> derived in_progress (design-microservices 1 of 2)",
          phases["design-microservices"]["status"] == "in_progress"
          and phases["design-microservices"]["source"] == "derived",
          phases["design-microservices"])
    check("registry entry unknown to the manifest is still shown",
          "hand-written-phase" in phases)
    check("failed status survives", phases["evaluate-mmi"]["status"] == "failed")

    print("drift")
    check("completed with no output written -> outputs-missing",
          phases["review-report"]["drift"] == "outputs-missing", phases["review-report"])
    check("and the recorded completed still wins, because the name is unambiguous",
          phases["review-report"]["status"] == "completed"
          and phases["review-report"]["source"] == "progress", phases["review-report"])
    check("pending with every output present -> outputs-present",
          phases["redesign"]["drift"] == "outputs-present", phases["redesign"])
    check("an unstamped pending entry loses to the files that exist",
          phases["redesign"]["status"] == "completed"
          and phases["redesign"]["source"] == "derived", phases["redesign"])
    check("a pending entry with nothing written stays pending",
          phases["design-api"]["status"] == "pending"
          and phases["design-api"]["drift"] is None, phases["design-api"])
    check("agreement raises no drift", phases["investigate"]["drift"] is None)

    print("output counting")
    check("{project} glob resolves (2 of 4 investigate outputs)",
          (phases["investigate"]["written"], phases["investigate"]["declared"]) == (2, 4),
          phases["investigate"]["outputs"])
    check("extension outputs are counted per declared file (1 of 5 specs)",
          (phases["design-implementation"]["written"],
           phases["design-implementation"]["declared"]) == (1, 5),
          phases["design-implementation"]["outputs"])
    codegen = P.derive_codegen(root)["phases"]
    check("directory with a file counts as written",
          codegen["generate-infra-code"]["written"] == 1,
          codegen["generate-infra-code"]["outputs"])
    check("empty directory does not count",
          phases["generate-test-specs"]["written"] == 0,
          phases["generate-test-specs"]["outputs"])
    check("output bar reflects the fraction",
          P.output_bar(phases["investigate"]) == "[==..]",
          P.output_bar(phases["investigate"]))
    check("nothing declared -> blank bar",
          P.output_bar(codegen["generate-docs"]).strip() == "")

    print("exclusion")
    check("skip_phases excludes analyze-data-model",
          phases["analyze-data-model"]["status"] == "skipped"
          and phases["analyze-data-model"]["excluded"] == "option",
          phases["analyze-data-model"])
    check("scalardb_enabled=false skips the ScalarDB branch",
          phases["design-scalardb"]["status"] == "skipped"
          and phases["design-scalardb"]["excluded"] == "condition")
    check("and keeps the non-ScalarDB branch runnable",
          phases["design-data-layer"]["excluded"] is None)

    print("dependencies")
    check("unmet dependencies are listed (failed and pending both count)",
          phases["integrate-evaluations"]["blocked_by"] == ["evaluate-mmi",
                                                            "evaluate-ddd"],
          phases["integrate-evaluations"]["blocked_by"])
    check("skipped dependency counts as satisfied",
          "design-scalardb" not in phases["review-synthesizer"]["blocked_by"],
          phases["review-synthesizer"]["blocked_by"])
    check("runnable = pending/failed with every dependency met",
          phases["evaluate-ddd"]["runnable"] and not phases["redesign"]["runnable"],
          (phases["evaluate-ddd"]["runnable"], phases["redesign"]["blocked_by"]))
    check("next = the first runnable required phase, not an optional entry point",
          state["next"] == "evaluate-mmi"
          and phases["define-requirements"]["runnable"], state["next"])
    check("current = the in_progress core phase", state["current"] == "investigate")

    print("grouping")
    keys = [g["key"] for g in state["groups"]]
    check("extension tier is its own group", "extension" in keys, keys)
    check("extension group holds only extension phases",
          all(p["tier"] == "extension"
              for g in state["groups"] if g["key"] == "extension"
              for p in g["phases"]))
    check("core progress count excludes the extension tier",
          state["summary"]["total"] == sum(
              1 for p in phases.values() if p["tier"] == "core"),
          state["summary"]["total"])
    rows = P.flatten(state)
    check("flatten emits group headers and phase rows",
          rows[0][0]["kind"] == "group" and any(r[0]["kind"] == "phase" for r in rows))
    collapsed_rows = P.flatten(state, collapsed={keys[0]})
    check("a collapsed group hides its phases", len(collapsed_rows) < len(rows))
    core_rows = P.flatten(state, tier_filter="core")
    check("tier filter drops the extension group",
          all(r[0]["key"] != "extension" for r in core_rows))
    filtered = P.flatten(state, status_filter="failed")
    check("status filter keeps only matching phases",
          all(r[0]["phase"]["status"] == "failed"
              for r in filtered if r[0]["kind"] == "phase"))

    print("cost & activity")
    check("joined ledger key splits evenly across its phases",
          phases["evaluate-mmi"]["cost_usd"] == 1.5
          and phases["evaluate-ddd"]["cost_usd"] == 1.5,
          phases["evaluate-mmi"]["cost_usd"])
    check("_-prefixed ledger key is unassigned, not a phase",
          state["summary"]["unassigned_cost_usd"] == 0.5
          and state["summary"]["total_cost_usd"] == 4.5, state["summary"])
    check("recent token event marks the phase active",
          phases["investigate"]["active"], phases["investigate"]["last_activity"])
    check("an old event does not", not phases["evaluate-ddd"]["active"])
    check("rel_time formats an age", P.rel_time(
        datetime.now(timezone.utc).timestamp() - 125).endswith("m"))

    print("actions")
    cmd = P.default_action(state, phases["evaluate-ddd"])
    check("runnable phase defaults to running it",
          cmd[1] == "/architect:evaluate-ddd", cmd)
    cmd = P.default_action(state, phases["integrate-evaluations"])
    check("blocked phase defaults to its blocker",
          cmd[1] == "/architect:evaluate-mmi", cmd)
    acts = dict(P.actions_for(state, phases["investigate"]))
    check("architect offers resume/rerun from the phase",
          acts.get("resume from here") == "/architect:pipeline --resume-from=investigate"
          and "rerun from here" in acts, acts)
    prod_state = dict(state, plugin="product")
    acts = dict(P.actions_for(prod_state, phases["investigate"]))
    check("product commands use the /product: prefix and its orchestrator",
          acts["run phase"].startswith("/product:")
          and acts.get("resume pipeline") == "/product:start", acts)

    print("errors surface")
    check("registry errors are carried through", state["errors"], state["errors"])
    check("gate is None for architect", state["gate"] is None)
    gate = P.read_gate({"gates": {"validate-assumptions": {"verdict": "go",
                                                           "open_assumptions": ["A1"]}}})
    check("product gate verdict is read, carrying the pipeline that owns it",
          gate == {"verdict": "go", "plugin": "product", "open_assumptions": ["A1"]}, gate)


def check_sections(root):
    """product / architect / codegen are three separate trees, not one detected tree."""
    print("pipeline / codegen split")
    arch = P.load_phase_manifest("architect")
    prod = P.load_phase_manifest("product")
    check("every codegen phase is named in its manifest",
          all(n in arch for n in P.CODEGEN_PHASES["architect"])
          and all(n in prod for n in P.CODEGEN_PHASES["product"]),
          P.CODEGEN_PHASES)
    check("the manifests mark exactly those phases as codegen",
          {n for n, s in arch.items() if s["section"] == "codegen"}
          == set(P.CODEGEN_PHASES["architect"])
          and {n for n, s in prod.items() if s["section"] == "codegen"}
          == set(P.CODEGEN_PHASES["product"]),
          [n for n, s in arch.items() if s["section"] == "codegen"])
    check("generate-test-specs writes specs, so it stays in the pipeline",
          arch["generate-test-specs"]["section"] == "pipeline")

    pipeline = P.derive_all(root, plugin="architect")
    check("the pipeline tree holds no codegen phase",
          not any(n in pipeline["phases"] for n in P.CODEGEN_PHASES["architect"]),
          sorted(pipeline["phases"]))
    check("but the whole manifest is still there for dependencies to resolve against",
          all(n in pipeline["all_phases"] for n in P.CODEGEN_PHASES["architect"]))

    codegen = P.derive_codegen(root)
    check("the codegen tree holds only codegen phases",
          set(codegen["phases"]) <= (set(P.CODEGEN_PHASES["architect"])
                                     | set(P.CODEGEN_PHASES["product"])),
          sorted(codegen["phases"]))
    check("codegen groups by plugin, not by category",
          [g["key"] for g in codegen["groups"]] == ["architect"],
          [g["key"] for g in codegen["groups"]])
    check("a plugin that never ran gets no codegen group",
          "product" not in [g["key"] for g in codegen["groups"]])
    check("codegen dependencies still point at the design phases that feed them",
          codegen["phases"]["generate-scalardb-code"]["depends_on"]
          == ["design-implementation"],
          codegen["phases"]["generate-scalardb-code"]["depends_on"])
    check("codegen counts every phase, since the whole tier is manual",
          codegen["summary"]["total"] == len(codegen["phases"]),
          codegen["summary"])

    both = P.derive_codegen(root, plugins=["product", "architect"])
    check("asking for both plugins puts product first",
          [g["key"] for g in both["groups"]] == ["product", "architect"],
          [g["key"] for g in both["groups"]])
    frontend = both["phases"]["generate-frontend"]
    infra = both["phases"]["generate-infra-code"]
    check("each codegen phase carries the plugin it came from",
          (frontend["plugin"], infra["plugin"]) == ("product", "architect"),
          (frontend["plugin"], infra["plugin"]))
    check("and offers that plugin's slash command, not the view's",
          dict(P.actions_for(both, frontend))["run phase"]
          == "/product:generate-frontend"
          and dict(P.actions_for(both, infra))["run phase"]
          == "/architect:generate-infra-code",
          [P.actions_for(both, frontend)[0], P.actions_for(both, infra)[0]])
    check("the tier filter does not apply to the codegen tree",
          len(P.flatten(both, tier_filter="core")) == len(P.flatten(both)),
          len(P.flatten(both, tier_filter="core")))

    print("which pipelines this project ran")
    check("architect has evidence, product does not",
          P.derive_all(root, plugin="architect")["evidence"]
          and not P.derive_all(root, plugin="product")["evidence"])
    check("so only architect is offered a codegen group",
          P.codegen_plugins(root) == ["architect"], P.codegen_plugins(root))
    check("shared phase names are no evidence on their own",
          "design-api" not in P.exclusive_phases("product")
          and "define-vision" in P.exclusive_phases("product"))

    bare = tempfile.mkdtemp(prefix="nx-bare-")
    try:
        write(os.path.join(bare, "work", "pipeline-progress.json"),
              json.dumps({"gates": {"validate-assumptions": {}}, "phases": {}}))
        check("a freshly initialized project still falls back to its detected pipeline",
              P.codegen_plugins(bare) == ["product"], P.codegen_plugins(bare))
    finally:
        shutil.rmtree(bare, ignore_errors=True)


def check_backlog_strip(root):
    """The backlog tab's pipeline strip must agree with the pipeline tab beside it."""
    print("backlog view's pipeline strip")
    import backlog_status_data as B
    strip = B.load_pipeline(root)
    state = P.derive_all(root)
    registry_entries = len((P.load_progress(root) or {}).get("phases") or {})
    check("strip totals the manifest's phases, not the registry's entries",
          strip["total"] == state["summary"]["total"]
          and strip["total"] > registry_entries,
          (strip, registry_entries))
    check("strip's completed count matches the pipeline view",
          strip["completed"] == state["summary"]["completed"], strip)
    check("strip carries the current phase and the stale count",
          strip["current"] == state["current"]
          and strip["stale"] == state["summary"]["stale"], strip)
    bare = tempfile.mkdtemp(prefix="nx-no-pipeline-")
    try:
        check("a project with no pipeline gets no strip at all",
              B.load_pipeline(bare) is None)
    finally:
        shutil.rmtree(bare, ignore_errors=True)


def check_parallel_groups():
    """`parallel_with` in the two manifests, and placeholders in declared outputs (#471)."""
    for plugin in ("architect", "product"):
        manifest = P.load_phase_manifest(plugin)

        def upstream(phase, seen=()):
            for dep in manifest[phase].get("depends_on") or []:
                if dep in manifest and dep not in seen:
                    seen = upstream(dep, tuple(seen) + (dep,))
            return seen

        pairs = [(a, b) for a, spec in manifest.items() for b in spec.get("parallel_with") or []]
        one_way = [(a, b) for a, b in pairs
                   if b not in manifest or a not in (manifest[b].get("parallel_with") or [])]
        check("%s: parallel_with is declared on both sides" % plugin, not one_way, one_way)
        ordered = [(a, b) for a, b in pairs if b in manifest and b in upstream(a)]
        check("%s: no phase is declared parallel with one it depends on" % plugin, not ordered, ordered)
    manifest = P.load_phase_manifest("architect")
    for a, b in (("integrate-evaluations", "map-domains"), ("create-domain-story", "design-aggregate")):
        check("%s runs beside %s by declaration, not by each run's judgement" % (a, b),
              b in (manifest[a].get("parallel_with") or []))
    project = tempfile.mkdtemp(prefix="nx-placeholder-")
    try:
        declared = manifest["create-domain-story"]["outputs"][0]
        check("a placeholder output nothing matches is not written",
              not P.resolve_output(project, declared)[0])
        write(os.path.join(project, "reports/04_stories/domain-story-ordering.md"))
        check("a placeholder output is written once a file matches it",
              P.resolve_output(project, declared)[0::2]
              == (True, "reports/04_stories/domain-story-ordering.md"), P.resolve_output(project, declared))
    finally:
        shutil.rmtree(project, ignore_errors=True)


def main():
    check_yaml_reader()
    check_real_manifests()
    check_parallel_groups()
    check_extension_tier()
    if len(sys.argv) > 1:
        root, cleanup = os.path.abspath(sys.argv[1]), None
        print("checking %s" % root)
        state = P.derive_all(root)
        print("  plugin=%s phases=%d completed=%d/%d" % (
            state["plugin"], len(state["phases"]), state["summary"]["completed"],
            state["summary"]["total"]))
        check("the project has a progress registry or derivable outputs",
              state["has_progress"] or any(p["written"]
                                           for p in state["phases"].values()))
    else:
        root = tempfile.mkdtemp(prefix="nx-pipeline-status-")
        cleanup = root
        print("checking scratch fixture project at %s" % root)
        build_fixture(root)
        run(root)
        check_sections(root)
        check_backlog_strip(root)
        check_staleness(root)
        check_optional_dependency(root)
        check_id_prefix_registry()
        check_conditional_outputs_and_gate(root)
        check_graphql_condition(root)
        check_shared_phase_names(root)
        check_hostile_inputs(root)
        check_profiles(root)
        check_human_gate(root)
        scalardb_decision_checks(root)
    if cleanup:
        shutil.rmtree(cleanup, ignore_errors=True)
    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
