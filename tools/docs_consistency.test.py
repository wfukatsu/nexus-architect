#!/usr/bin/env python3
"""Consistency checks for the documentation that describes the skill corpus.

The catalogue of commands lives in docs/skill-reference.md (+ _ja); AGENTS.md (the one entry doc
every runtime reads; CLAUDE.md is a stub that imports it) carries pointers, and
docs/pipeline-map.md and README.md carry a grouped summary. That split is only safe if something asserts
the pieces still agree with the registry (.claude-plugin/marketplace.json), with the manifests, and
with each SKILL.md — otherwise the summaries rot exactly the way the full lists did.

Every check here exists because the corresponding drift was found in a real review:
a flag invented by prose instead of read off the skill, a catalogue missing a command, a hardcoded
count left behind, a runtime doc that never learned about five skills.

Usage: python3 tools/docs_consistency.test.py     (exit 1 on failure)
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "lib"))
import skill_paths  # noqa: E402

failures = 0
checks = 0


def check(label, condition, detail=""):
    global failures, checks
    checks += 1
    print("  [%s] %s%s" % (
        "ok" if condition else "FAIL",
        label,
        " — " + str(detail) if detail and not condition else "",
    ))
    if not condition:
        failures += 1


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return fh.read()


def registered():
    """{plugin: [skill dir, ...]} exactly as marketplace.json ships them."""
    data = json.loads(read(".claude-plugin/marketplace.json"))
    return {p["name"]: [os.path.normpath(s) for s in p.get("skills", [])]
            for p in data["plugins"]}


def commands(reg):
    return ["/%s:%s" % (plugin, os.path.basename(d))
            for plugin, dirs in reg.items() for d in dirs]


def manifest_phases(path):
    return set(re.findall(r"^  ([a-z][a-z0-9-]*):", read(path), re.M))


def phase_set(name):
    """A dict literal's top-level keys in pipeline_status_data.py."""
    src = read("tools/lib/pipeline_status_data.py")
    block = src.split(name + " = {", 1)[1].split("\n}", 1)[0]
    return set(re.findall(r'^    "([a-z-]+)"', block, re.M))


def codegen_phases():
    src = read("tools/lib/pipeline_status_data.py")
    block = src.split("CODEGEN_PHASES = {", 1)[1].split("\n}", 1)[0]
    return set(re.findall(r'"([a-z-]+)"', block)) - {"architect", "product"}


REG = registered()
CMDS = commands(REG)
EN = read("docs/skill-reference.md")
_MARKET = json.loads(read(".claude-plugin/marketplace.json"))
_VERSIONS = {p["name"]: p.get("version") for p in _MARKET["plugins"]}
JA = read("docs/skill-reference_ja.md")
ENTRY = read("AGENTS.md")
STUB = read("CLAUDE.md")
README = read("README.md")
MAP = read("docs/pipeline-map.md")
RULES_INDEX = read("docs/rules-index.md")

# ---------------------------------------------------------------- catalogue

print("Catalogue covers every registered command")

SIG_HEADINGS = ("## Invocation signatures", "## 呼び出しシグネチャ")


def mentions(doc, cmd):
    """`/architect:update-knowledge` must not be satisfied by `…-knowledgeX`."""
    return re.search(re.escape(cmd) + r"(?![A-Za-z0-9_-])", doc) is not None


def catalogue_body(doc):
    """The described tables — everything above the signature block, which is checked separately."""
    for heading in SIG_HEADINGS:
        if heading in doc:
            return doc.split(heading, 1)[0]
    return doc


for doc_name, doc in (("skill-reference.md", EN), ("skill-reference_ja.md", JA)):
    body = catalogue_body(doc)
    missing = [c for c in CMDS if not mentions(body, c)]
    check("%s describes all %d commands" % (doc_name, len(CMDS)), not missing, missing)

def signature_block(doc):
    for heading in SIG_HEADINGS:
        if heading in doc:
            return doc.split(heading, 1)[1]
    return ""


def signatures(doc):
    block = signature_block(doc)
    return {line.split()[0]: line.strip()
            for line in block.splitlines() if line.startswith("/")}


EN_SIGS = signatures(EN)
JA_SIGS = signatures(JA)

check("signature block exists in both catalogues", bool(EN_SIGS) and bool(JA_SIGS))
check("signature block covers all %d commands" % len(CMDS),
      set(EN_SIGS) == set(CMDS),
      "missing %s / unknown %s" % (sorted(set(CMDS) - set(EN_SIGS)),
                                   sorted(set(EN_SIGS) - set(CMDS))))
check("both languages ship the same signatures", EN_SIGS == JA_SIGS,
      [c for c in EN_SIGS if EN_SIGS.get(c) != JA_SIGS.get(c)])

# ------------------------------------------------------- no invented flags

print("Every documented flag exists in the skill that would receive it")

skill_dir = {"/%s:%s" % (plugin, os.path.basename(d)): d
             for plugin, dirs in REG.items() for d in dirs}
def flag_tokens(text):
    """Flags as spelled, keeping the placeholder: --skip-{phase} stays distinct from --skip-<phase>."""
    return set(re.findall(r"--[a-z][a-z0-9-]*(?:\{[a-z]+\}|<[a-z_-]+>)?", text))


invented = []
for cmd, sig in sorted(EN_SIGS.items()):
    body = read(os.path.join(skill_dir[cmd], "SKILL.md"))
    for token in flag_tokens(sig):
        # A flag is documented only if the skill spells it the same way. Accepting a mere
        # prefix match would let prose rewrite --skip-{phase} into --skip-<phase> unnoticed,
        # since the skill's own --skip-* wildcard would still "contain" it.
        if token not in body:
            invented.append("%s: %s" % (cmd, token))
check("no signature flag is absent from its SKILL.md", not invented, invented)

# The other direction: where a skill states its own signature, the catalogue must not quietly
# offer a different flag set (added, dropped, or renamed).
mismatched = []
for cmd, sig in sorted(EN_SIGS.items()):
    front = read(os.path.join(skill_dir[cmd], "SKILL.md")).split("---", 2)[1]
    hint = re.search(r"^argument-hint:\s*'(.*)'\s*$", front, re.M)
    if not hint:
        continue
    declared = flag_tokens(hint.group(1))
    if declared and declared != flag_tokens(sig):
        mismatched.append("%s: skill %s vs catalogue %s" % (
            cmd, sorted(declared), sorted(flag_tokens(sig))))
check("catalogue flag set == the skill's own declared set", not mismatched, mismatched)

# A skill with no `argument-hint` takes no arguments, so the catalogue lists it bare; one whose
# catalogue line has a flag or an argument states it in its own frontmatter (#222 — 41 skills had
# no hint, and nothing said whether that meant "none" or "forgotten").
undeclared = []
for cmd, sig in sorted(EN_SIGS.items()):
    front = read(os.path.join(skill_dir[cmd], "SKILL.md")).split("---", 2)[1]
    rest = sig.strip()[len(cmd):].strip() if sig.strip().startswith(cmd) else sig.strip()
    if not re.search(r"^argument-hint:", front, re.M) and rest:
        undeclared.append("%s: catalogue says %r, the skill has no argument-hint" % (cmd, rest))
check("a skill without argument-hint has an empty catalogue signature", not undeclared, undeclared)

FLAG = r"--[a-z][a-z0-9-]*(?:\{[a-z]+\}|<[a-z_-]+>)?"


def body_flags(cmd, body):
    """Flags a skill documents about itself, in the three shapes the corpus actually uses.

    Deliberately not "every --token in the file": bodies quote other skills' flags
    (`verify-implementation --gate`) and shell flags, which are not this command's surface.
    """
    found = set()
    found |= set(re.findall(r"^- `(" + FLAG + r")`", body, re.M))          # bullet list
    for line in body.splitlines():
        stripped = line.strip()
        row = re.match(r"\|\s*`(" + FLAG + r")`(?:\s*/\s*`(" + FLAG + r")`)?", stripped)
        if row:                                                            # option table row
            found |= {g for g in row.groups() if g}
        if cmd in line:                                                    # its own invocation
            found |= set(re.findall(FLAG, line[line.index(cmd):]))
    return found


# Every flag a skill documents about itself must be offered by the catalogue. A subset relation,
# not equality: these lists are often partial, so equality would fail on correct skills.
# This is what caught /architect:pipeline's --analyze-only (documented in the body, present in no
# summary) and /product:generate-frontend's three version flags (in its usage line and option
# table, missing from its own frontmatter signature and therefore from the catalogue).
# Residual gap, stated rather than implied: a flag mentioned only in free prose is not checked.
undocumented = []
for cmd, sig in sorted(EN_SIGS.items()):
    body = read(os.path.join(skill_dir[cmd], "SKILL.md")).split("---", 2)[2]
    absent = body_flags(cmd, body) - flag_tokens(sig)
    if absent:
        undocumented.append("%s: %s" % (cmd, sorted(absent)))
check("every flag a skill documents about itself is in the catalogue", not undocumented, undocumented)

# Where a skill is a thin wrapper over a shell tool, the catalogue must not offer a flag that
# tool would reject. This is the only check backed by an argument parser rather than by prose,
# and it is the one that would have caught /architect:report-status documenting --view/--exec in
# one place and not another: the tool is the arbiter. Tools with no long-flag parser (positional
# subcommands, e.g. update-okf-bundle.sh) are skipped rather than guessed at.
rejected = []
for cmd, sig in sorted(EN_SIGS.items()):
    skill = read(os.path.join(skill_dir[cmd], "SKILL.md"))
    wrapped = set(re.findall(r"tools/([a-z0-9_-]+\.sh)", skill))
    # A skill may name several tools (the status skills cross-reference each other), so the
    # arbiter is the union of what the tools it names accept, not each one separately.
    accepted, arbiters = set(), []
    for tool in sorted(wrapped):
        path = os.path.join("tools", tool)
        if not os.path.exists(os.path.join(ROOT, path)):
            continue
        src = read(path)
        flags = set(re.findall(r"(--[a-z][a-z0-9-]*)[=*]{0,2}\)", src))
        flags |= set(re.findall(r"(--[a-z][a-z0-9-]*)\|", src))
        if len(flags) < 5:             # not a flag-driven tool; nothing to arbitrate
            continue
        accepted |= flags
        arbiters.append(tool)
    if arbiters:
        unknown = {f.split("=")[0] for f in flag_tokens(sig)} - accepted
        if unknown:
            rejected.append("%s: %s not accepted by %s" % (cmd, sorted(unknown), arbiters))
check("no catalogue flag would be rejected by the tool the skill wraps", not rejected, rejected)

# The reverse gap, and the last one: a flag mentioned in a skill's prose that belongs to no
# documented surface at all. Attribution is per fenced code block rather than per line, because
# a multi-line invocation puts the tool on the first line and its flags on continuation lines —
# reading line by line leaves those orphaned and unclassifiable.
OTHER_TOOLS = (
    "git", "gh", "glab", "docker", "docker-compose", "npm", "npx", "gradle", "./gradlew",
    "curl", "helm", "kubectl", "terraform", "jq", "java", "python3", "bash", "sh", "mvn",
    "semgrep", "trivy", "gitleaks", "osv-scanner", "scalardb", "psql", "mysql", "sqlplus",
    "kustomize", "argocd", "cosign", "vault", "tflint", "checkov", "conftest",
)
# Presentation flags the terminal skills hand to the tool they wrap; the catalogue names them as
# a passthrough set instead of listing them per command (docs/skill-reference.md § signatures).
PASSTHROUGH = {"--live", "--watch", "--plugin", "--width", "--color", "--no-color", "--glyphs",
               "--debug", "--currency", "--fx", "--top", "--log-tail", "--help"}
EVERY_DOCUMENTED_FLAG = set()
for sig in EN_SIGS.values():
    EVERY_DOCUMENTED_FLAG |= {f.split("=")[0] for f in flag_tokens(sig)}


def blocks(body):
    """The body as attribution units: each fenced code block whole, and each prose line alone."""
    out, fence, buf = [], False, []
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            if fence:
                out.append("\n".join(buf))
                buf = []
            fence = not fence
            continue
        if fence:
            buf.append(line)
        else:
            out.append(line)
    if buf:
        out.append("\n".join(buf))
    return out


# Third-party CLI flags a skill names in prose, away from the invocation that would attribute
# them. The escape hatch is explicit and each entry names its owner, so the list stays auditable
# rather than becoming a place to bury genuinely undeclared flags.
EXTERNAL_TOOL_FLAGS = {
    "--coordinator": "scalardb-schema-loader",
    "--config": "scalardb-schema-loader / docker",
}


def bare(flag):
    """--skip-{phase} and --skip- both reduce to --skip, so placeholders stop being a mismatch."""
    stem = re.sub(r"(\{[a-z]+\}|<[a-z_-]+>)$", "", flag.split("=")[0])
    return stem.rstrip("-")


unattributed = []
for cmd, sig in sorted(EN_SIGS.items()):
    body = read(os.path.join(skill_dir[cmd], "SKILL.md")).split("---", 2)[2]
    own = {bare(f) for f in flag_tokens(sig)}
    for unit in blocks(body):
        names_other_tool = any(re.search(r"(?:^|[\s`|(/])" + re.escape(t) + r"\s", unit, re.M)
                               for t in OTHER_TOOLS)
        for hit in re.finditer(r"(.?)(--[a-z][a-z0-9-]*)", unit):
            prefix, token = hit.groups()
            # `var(--token-*)` is a CSS custom property, not a flag: a flag is never a call arg.
            if prefix == "(":
                continue
            if bare(token) in own or token in PASSTHROUGH or names_other_tool:
                continue
            if token in EXTERNAL_TOOL_FLAGS:
                continue
            # A flag of another registered command, quoted as a cross-reference, is fine.
            if token in EVERY_DOCUMENTED_FLAG:
                continue
            unattributed.append("%s: %s" % (cmd, token))
check("no flag is mentioned without belonging to a documented surface",
      not unattributed, sorted(set(unattributed)))

# ------------------------------------------------ translation stays in step

print("The Japanese catalogue keeps structural step with the English one")


def rows(doc):
    """Commands in table order, per section, so a dropped or reordered row is visible."""
    out, section = [], None
    for line in catalogue_body(doc).splitlines():
        if line.startswith("## "):
            section = len(out)
        hit = re.match(r"\|\s*`(/[a-z]+:[a-z-]+)`", line.strip())
        if hit:
            out.append((section, hit.group(1)))
    return out


EN_ROWS, JA_ROWS = rows(EN), rows(JA)
check("both catalogues list the same commands in the same order and sections",
      EN_ROWS == JA_ROWS,
      [p for p in zip(EN_ROWS, JA_ROWS) if p[0] != p[1]][:5]
      or "row counts %d vs %d" % (len(EN_ROWS), len(JA_ROWS)))
check("section counts match",
      len(re.findall(r"^## ", catalogue_body(EN), re.M)) ==
      len(re.findall(r"^## ", catalogue_body(JA), re.M)))

# Structure is checkable; meaning is not. A translated description can still go stale while its
# row stays in place — that is how the Japanese report-status row kept describing two dashboard
# views after there were four. What can be asserted is that a row's own machine-readable parts
# (the model tier, and any `--flag` or file path it quotes) survive translation unchanged.
drifted = []
for (_, cmd) in EN_ROWS:
    def row_of(doc):
        hit = re.search(r"^\|\s*`" + re.escape(cmd) + r"`.*$", catalogue_body(doc), re.M)
        return hit.group(0) if hit else ""
    en_row, ja_row = row_of(EN), row_of(JA)
    for pattern, what in ((r"\b(opus|sonnet|haiku)\b", "model"),
                          (r"(--[a-z][a-z0-9-]*)", "flag"),
                          (r"`(tools/[a-z0-9_.-]+)`", "tool")):
        if set(re.findall(pattern, en_row)) != set(re.findall(pattern, ja_row)):
            drifted.append("%s: %s — %s vs %s" % (cmd, what,
                                                  sorted(set(re.findall(pattern, en_row))),
                                                  sorted(set(re.findall(pattern, ja_row)))))
check("each row's model tier, flags and tool references survive translation",
      not drifted, drifted[:6])

# ------------------------------------------------------------ group counts

print("Grouped summaries partition the corpus")

core = manifest_phases("skills/common/skill-dependencies.yaml")
ext = phase_set("EXTENSION_PHASES")
backlog = {"export-backlog", "deliver-backlog", "implement-backlog", "review-issue",
           "merge-issue", "capture-followup", "report-backlog-status", "setup-ship"}
migration = {"migrate-database", "migrate-oracle", "migrate-mysql", "migrate-postgresql"}
orchestration = {"start", "pipeline", "init-output", "define-standards"}

arch = {os.path.basename(d) for d in REG["architect"]}
utility = arch - core - ext - backlog - migration - orchestration

expected = {
    # The entry point over the other four plugins: a plugin of its own, so a group of its own.
    "Workflow Entry": len(REG["nexus"]),
    "Product Direction": len(REG["product"]),
    "Orchestration & setup": len(orchestration),
    "Core pipeline": len(core & arch),
    "Extension tier": len(ext & arch),
    "Backlog Delivery": len(backlog & arch),
    "Database Migration": len(migration & arch),
    "ScalarDB Development": len(REG["scalardb"]),
    # A whole plugin is one group: infra ships no manifest phases, so nothing above claims it and
    # the partition would silently lose four commands without this row.
    "Multi-Cloud Infrastructure": len(REG["infra"]),
    "Status & utility": len(utility),
}
check("the %d groups partition all %d commands" % (len(expected), len(CMDS)),
      sum(expected.values()) == len(CMDS), expected)

for doc_name, doc in (("docs/pipeline-map.md", MAP), ("README.md", README)):
    rows = dict(re.findall(r"^\| \*\*([^*]+)\*\*[^|]*\|.*\| (\d+) \|$", doc, re.M))
    check("%s group table is present" % doc_name, len(rows) == len(expected), sorted(rows))
    wrong = {g: (rows.get(g), n) for g, n in expected.items() if rows.get(g) != str(n)}
    check("%s group counts match the registry" % doc_name, not wrong, wrong)
    check("%s states the corpus size" % doc_name,
          ("%d slash commands" % len(CMDS)) in doc or ("%d skills" % len(CMDS)) in doc)
    check("%s points at the catalogue" % doc_name, "docs/skill-reference.md" in doc)

# Counts written in prose, outside the group tables: each one is derived from the registry here,
# so adding a skill cannot leave a stale number behind a green run.
for plugin, skills in sorted(REG.items()):
    check("README.md opening list counts the %s plugin's skills" % plugin,
          "**%s** (%d skills)" % (plugin, len(skills)) in README, len(skills))
check("docs/getting-started.md states the registered-command total",
      "With %d registered commands" % len(CMDS) in read("docs/getting-started.md"), len(CMDS))
check("docs/getting-started_ja.md states the registered-command total",
      "（%dコマンド）" % len(CMDS) in read("docs/getting-started_ja.md"), len(CMDS))
check("docs/test-suites.md states the registered-command total",
      "all %d registered commands" % len(CMDS) in read("docs/test-suites.md"), len(CMDS))

# AGENTS.md is loaded into every session, so the group table and the tier prose live in
# docs/pipeline-map.md and the entry doc only says where they are.
for target in ("docs/pipeline-map.md", "docs/skill-reference.md", "docs/rules-index.md"):
    check("AGENTS.md points at %s" % target, target in ENTRY)

# The pointer must not be @-imported: an @-path in a file Claude Code loads is pulled into every
# session, which would re-add the catalogue this split exists to keep out. Nor anything else:
# seven such paths once made every session load 66 KB it mostly did not need, under a heading
# saying rules are read on demand (issue #54). A path in backticks is not an import; the notation
# itself (`@rules/...`) is described in backticks and is not one either. Codex has no imports at
# all, so an @-path in AGENTS.md would also be a sentence Codex reads and Claude Code expands.
imports = re.findall(r"(?<![`\w])@(?:skills|rules|docs|templates|tools)/[\w/.-]+", ENTRY)
check("AGENTS.md @-imports no repository file", not imports, imports)

# CLAUDE.md is the stub that gives Claude Code AGENTS.md on every version and every Project
# instructions setting (code.claude.com/docs/en/memory#agents-md): exactly one import, of that
# file, and nothing else that could drift from it. Claude Code never loads an imported AGENTS.md
# twice, so the stub is harmless where AGENTS.md is read directly.
stub_imports = re.findall(r"(?<![`\w])@\S+", STUB)
check("CLAUDE.md is a stub importing exactly AGENTS.md", stub_imports == ["@AGENTS.md"], stub_imports)
stub_prose = re.sub(r"<!--.*?-->", "", STUB, flags=re.S).replace("@AGENTS.md", "").strip()
check("CLAUDE.md carries no instructions of its own", not stub_prose, stub_prose[:80])

# Codex reads AGENTS.md whole only up to project_doc_max_bytes, 32 KiB by default, and truncates
# silently past it (developers.openai.com/codex/guides/agents-md). docs/codex-usage.md says how to
# raise the budget; this keeps the default sufficient.
CODEX_DOC_BUDGET = 32 * 1024
check("AGENTS.md fits Codex's default project_doc_max_bytes (%d bytes)" % CODEX_DOC_BUDGET,
      len(ENTRY.encode()) <= CODEX_DOC_BUDGET, len(ENTRY.encode()))

# The per-suite reference left CLAUDE.md for docs/test-suites.md, and the runner discovers suites
# by itself — so nothing but this check would notice a suite the table does not name.
import fnmatch
import subprocess
SUITES_DOC = read("docs/test-suites.md")
tracked = subprocess.run(["git", "ls-files", "*.test.py", "*.test.sh"], cwd=ROOT,
                         capture_output=True, text=True).stdout.split()
rows = re.findall(r"^\| `([^`]+?)`", SUITES_DOC, re.M)
unlisted = [s for s in tracked if not any(fnmatch.fnmatch(s, row.split(" ")[0]) for row in rows)]
check("docs/test-suites.md names every suite the runner discovers (%d)" % len(tracked),
      tracked and not unlisted, unlisted)
# The entry doc is read whole at the start of every session on every runtime: what it holds is what
# cannot be found by reading the repository, and Claude Code's memory guide puts the useful size
# under 200 lines (code.claude.com/docs/en/memory). Detail goes to docs/, read on demand.
ENTRY_LINE_BUDGET = 200
check("AGENTS.md stays within %d lines" % ENTRY_LINE_BUDGET,
      len(ENTRY.splitlines()) <= ENTRY_LINE_BUDGET, len(ENTRY.splitlines()))

check("AGENTS.md points at the per-suite reference", "docs/test-suites.md" in ENTRY)

# --------------------------------------------------------- tier enumeration

# One release number: the five plugins and the marketplace's own metadata.version (#220 — it sat
# at 1.0.0 while the plugins moved on, so nothing said which was meant).
check("the five plugins and metadata.version carry one version",
      len(set(_VERSIONS.values())) == 1
      and _MARKET.get("metadata", {}).get("version") in set(_VERSIONS.values()),
      (_MARKET.get("metadata", {}).get("version"), _VERSIONS))

print("docs/pipeline-map.md tier prose matches the code that renders it")

tier_para = MAP.split("**manual extension tier**", 1)[0].rsplit("The manifest covers", 1)[-1]
check("extension tier list == EXTENSION_PHASES",
      set(re.findall(r"`([a-z][a-z0-9-]*)`", tier_para)) == ext,
      sorted(ext ^ set(re.findall(r"`([a-z][a-z0-9-]*)`", tier_para))))

rest_para = MAP.split("The extension tier is **not** everything", 1)[1].split("Within that tier", 1)[0]
check("out-of-tier groups == the rest of the architect skills",
      set(re.findall(r"`([a-z][a-z0-9-]*)`", rest_para)) == (arch - core - ext),
      sorted((arch - core - ext) ^ set(re.findall(r"`([a-z][a-z0-9-]*)`", rest_para))))

cg = codegen_phases()
chain = MAP.split("Within that tier the codegen skills", 1)[-1].split("**Product → architect handoff.**", 1)[0]
named = set(re.findall(r"`/?(?:product:)?([a-z-]+)`", chain))
check("the codegen chain names every CODEGEN_PHASES entry", cg.issubset(named), sorted(cg - named))

# ------------------------------------------------------------ other runtimes

print("The entry doc names the model-tier sources and no retired entry doc")

# AGENTS.md once carried a hand-kept table of every skill's tier that drifted from the manifests
# (five skills missing in 0.28.0). The tier is data now; the entry doc has to say where.
for src in ("skills/common/skill-dependencies.yaml", "skills/product/common/skill-dependencies.yaml"):
    check("AGENTS.md names the tier source %s" % src, src in ENTRY)

# OMNIGENT.md was folded into AGENTS.md. A pointer to it would send a runtime to a missing file;
# the changelog and the dated plans are records and may keep the name.
import subprocess
pointing = [p for p in subprocess.run(["git", "grep", "-l", "OMNIGENT.md"], cwd=ROOT,
                                      capture_output=True, text=True).stdout.split()
            if not (p.startswith("CHANGELOG") or p.startswith("docs/plans/")
                    or p == "tools/docs_consistency.test.py")]
check("no tracked file points at OMNIGENT.md", not pointing, pointing)

# ------------------------------------------------------- DDD coverage table

print("The DDD coverage table names only real commands and declared artifacts")

COVERAGE = read("docs/ddd-coverage.md")
COVERAGE_JA = read("docs/ddd-coverage_ja.md")
unknown_cmds = sorted({c for c in re.findall(r"`(/[a-z]+:[a-z-]+)", COVERAGE) if c not in CMDS})
check("every command the coverage table names is registered", not unknown_cmds, unknown_cmds)

# Every artifact path the table cites must be one some skill or manifest declares. Placeholders
# ({domain}, {feat}, {service}) are kept as written, since the skills spell them the same way.
# The corpus is what *declares* an artifact: the skills' own bodies, the two manifests and the
# output tree. Deliberately not the rules — a rule discusses artifacts it does not produce, and
# counting its prose as a declaration would let the table cite a file no skill writes.
CORPUS = "\n".join(read(os.path.join(d, "SKILL.md")) for dirs in REG.values() for d in dirs)
CORPUS += read("skills/common/skill-dependencies.yaml") + read("skills/product/common/skill-dependencies.yaml")
CORPUS += read("templates/output-structure.md")
undeclared = sorted({p for p in re.findall(r"`((?:reports|generated)/[^`]+)`", COVERAGE) if p not in CORPUS})
check("every artifact path the coverage table cites is declared by a skill", not undeclared, undeclared)
check("the Japanese coverage table lists the same commands",
      set(re.findall(r"`(/[a-z]+:[a-z-]+)", COVERAGE)) == set(re.findall(r"`(/[a-z]+:[a-z-]+)", COVERAGE_JA)),
      sorted(set(re.findall(r"`(/[a-z]+:[a-z-]+)", COVERAGE)) ^ set(re.findall(r"`(/[a-z]+:[a-z-]+)", COVERAGE_JA))))
check("the Japanese coverage table has the same number of rows",
      len(re.findall(r"^\| [^|-]", COVERAGE, re.M)) == len(re.findall(r"^\| [^|-]", COVERAGE_JA, re.M)))

# ------------------------------------------------------- frontmatter the loader reads

print("Skill frontmatter is what Claude Code reads")

# https://code.claude.com/docs/en/skills#frontmatter-reference. A key outside this set is dropped
# at load time without an error — `user_invocable` (underscore) sat on 116 skills doing nothing.
KNOWN_KEYS = {
    "name", "description", "when_to_use", "argument-hint", "arguments",
    "disable-model-invocation", "user-invocable", "allowed-tools", "disallowed-tools", "model",
    "effort", "context", "agent", "background", "hooks", "paths", "shell", "metadata", "license",
    "compatibility",
}
# The listing of names + descriptions is capped at 1% of the context window; over the cap the
# least-used skills lose their description, and with it what the model matches a request on.
DESC_MAX = 300
LISTING_MAX = 24000
# A skill with `disable-model-invocation: true` is left out of the model's listing altogether
# (its description is shown only in the slash-command menu), so only the others compete for the
# cap. Measured in a session with ~300 skills from other plugins: 21 of this toolkit's 96
# model-invocable skills were listed with no description. This keeps the 2026-11 rewrite's gain.
MODEL_LISTING_MAX = 16000
ANCHOR = "Shared files: a path written"
AT_REF = r"@((?:rules|skills|templates|docs)/[A-Za-z0-9_./-]*[A-Za-z0-9])"


def split_skill(path):
    _, front, body = read(path).split("---", 2)
    return front, body


def description_of(front):
    m = re.search(r"^description:[ \t]*(.*?)(?=^[A-Za-z_-]+:|\Z)", front, re.S | re.M)
    return " ".join(re.sub(r"^[|>][+-]?\s*\n", "", m.group(1)).split()) if m else ""


all_skill_files = []
for dirpath, _dirs, files in os.walk(os.path.join(ROOT, "skills")):
    if "SKILL.md" in files and os.sep + "build" + os.sep not in dirpath:
        all_skill_files.append(os.path.relpath(os.path.join(dirpath, "SKILL.md"), ROOT).replace(os.sep, "/"))

unknown_keys = []
for path in sorted(all_skill_files):
    front, _ = split_skill(path)
    extra = set(re.findall(r"^([A-Za-z_-]+):", front, re.M)) - KNOWN_KEYS
    if extra:
        unknown_keys.append("%s: %s" % (path, sorted(extra)))
check("no SKILL.md carries a frontmatter key Claude Code does not read", not unknown_keys,
      unknown_keys)

# `name` is a key Claude Code reads, and that is the reason not to write it: on a plugin skill it
# also registers the bare command (`/start` beside `/architect:start` — measured, v2.1.294), which
# a skill named by its directory alone does not get. Eight names are shared between plugins
# (`start` by three), so a bare alias would go to whichever plugin loaded first.
named = [path for path in sorted(all_skill_files)
         if re.search(r"^name:", split_skill(path)[0], re.M)]
check("no SKILL.md states a `name` (the directory names the skill; `name` adds a bare alias)",
      not named, named)

too_long, in_description, usage_drift, listing, model_listing = [], [], [], 0, 0
for cmd in CMDS:
    front, body = split_skill(os.path.join(skill_dir[cmd], "SKILL.md"))
    desc = description_of(front)
    listing += len(desc)
    if not re.search(r"^disable-model-invocation:\s*true\s*$", front, re.M):
        model_listing += len(desc)
    if not desc or len(desc) > DESC_MAX:
        too_long.append("%s: %d" % (cmd, len(desc)))
    if re.search(r"(^|\s)--[a-z]", desc) or cmd + " [" in desc:
        in_description.append(cmd)
    hint = re.search(r"^argument-hint:\s*'(.*)'\s*$", front, re.M)
    if hint and hint.group(1) and "%s %s" % (cmd, hint.group(1)) not in body:
        usage_drift.append(cmd)
check("every description is present and at most %d characters" % DESC_MAX, not too_long, too_long)
check("no description carries flags or an invocation signature", not in_description,
      in_description)
check("the descriptions together stay under %d characters (now %d)" % (LISTING_MAX, listing),
      listing <= LISTING_MAX)
check("the descriptions the model sees stay under %d characters (now %d)"
      % (MODEL_LISTING_MAX, model_listing), model_listing <= MODEL_LISTING_MAX)
# `argument-hint` is shown at autocomplete and is not part of the skill's content, so the body
# has to state the same signature for the model to know its own flags.
check("a skill's argument-hint is also stated in its body", not usage_drift, usage_drift)

unanchored, dangling = [], []
for path in sorted(all_skill_files):
    _, body = split_skill(path)
    refs = set(re.findall(AT_REF, body))
    if refs and ANCHOR not in body:
        unanchored.append(path)
    dangling += ["%s: @%s" % (path, r) for r in sorted(refs)
                 if not os.path.exists(os.path.join(ROOT, r))]
check("every SKILL.md using @-paths anchors them to the plugin root", not unanchored, unanchored)
check("every @-path a SKILL.md cites exists", not dangling, dangling)

# ------------------------------------------------------------- rules index

print("Rules index is complete")

# Every rule outside the product and infra plugins' own folders, at any depth: a rule moved into
# a folder is still a rule the index has to name.
rules = [r for r in skill_paths.rule_files(ROOT) if not r.startswith(("rules/product/", "rules/infra/"))]
missing = [r for r in rules if r not in RULES_INDEX]
check("every rule outside rules/product/ and rules/infra/ is listed in docs/rules-index.md",
      rules and not missing, missing)
# One folder per area (#410): a rule directly under rules/, or two levels down, is misfiled.
misfiled = [r for r in skill_paths.rule_files(ROOT) if r.count("/") != 2]
check("every rule sits in a folder of rules/, one level down", not misfiled, misfiled)
unnamed = sorted({r.split("/")[1] for r in rules} - set(re.findall(r"`rules/([a-z-]+)/`", RULES_INDEX)))
check("docs/rules-index.md names every rule folder", not unnamed, unnamed)

# The ELI5 skill list (tools/lib/report_audience.py) names registered skills only; `infra-<name>`
# is the `skill:` value the infra templates carry for skills/infra/<name>.
sys.path.insert(0, os.path.join(ROOT, "tools", "lib"))
import report_audience  # noqa: E402
_reg = registered()
_names = {os.path.basename(d) for dirs in _reg.values() for d in dirs}
_infra = {os.path.basename(d) for d in _reg.get("infra", [])}
unknown = sorted(s for s in report_audience.TECHNICAL_REPORT_SKILLS
                 if s not in _names and not (s.startswith("infra-") and s[6:] in _infra))
check("every skill in TECHNICAL_REPORT_SKILLS is registered", not unknown, unknown)
check("rules/reports/eli5-summary.md names the list's module rather than copying it",
      "tools/lib/report_audience.py" in read("rules/reports/eli5-summary.md"))

# ------------------------------------------------------- emphatic directives

print("Instructions are stated, not shouted")

# A capitalised MUST or "Do NOT" adds nothing a current model needs and hides whether the
# instruction has a reason; the reason is what lets it be applied to a case the text did not
# foresee (issue #56). So do the other capitalised boosters — an uncalibrated second effort signal
# that makes a current model over-apply the line (claude.dev/blog/unhobbling-agent-harnesses).
# Code fences are exempt (comments in generated-code examples) unless the fence is a sub-agent
# call, whose prompt is an instruction like any other; so is the frontmatter, whose description is
# matched on by the model and changes only with an eval. Top-level rules are held to the same.
import subprocess as _sp
prose = [f for f in _sp.run(["git", "ls-files", "skills"], cwd=ROOT, capture_output=True,
                            text=True).stdout.split()
         if f.endswith("/SKILL.md") or f.startswith("skills/common/subagents/")]
prose += [r for r in skill_paths.rule_files(ROOT) if not r.startswith(("rules/product/", "rules/infra/"))]
SHOUT = re.compile(r"\b(?:MUST|NEVER|ALWAYS|EVERY|EXACTLY|IMPORTANT|MANDATORY)\b|\b[Dd][Oo] NOT\b"
                   r"|\b(?:Evaluate|Return|Read|Use|Report) ONLY\b")
shouted = []
for rel in prose:
    fenced = False
    agent_call = False
    front = None
    for number, line in enumerate(read(rel).splitlines(), 1):
        if number == 1 and line.strip() == "---":
            front = True
            continue
        if front:
            front = line.strip() != "---"
            continue
        if line.lstrip().startswith("```"):
            fenced = not fenced
            agent_call = False
            continue
        if fenced and re.match(r"\s*Agent\(", line):
            agent_call = True
        if (not fenced or agent_call) and SHOUT.search(line):
            shouted.append("%s:%d" % (rel, number))
check("no skill, rule or sub-agent prompt shouts an instruction (%d files)" % len(prose),
      prose and not shouted, shouted)

# ------------------------------------------------------------ allowed-tools

print("Pre-approved tools are one bundled script each")

# `allowed-tools` lets a skill run a command without a permission prompt. Measured on v2.1.294:
# `${CLAUDE_PLUGIN_ROOT}` expands in it; a path written in quotes is a different command from the
# same path without them, hence the two spellings; and it holds when the user types the slash
# command, not reliably when a model invokes the skill (0 of 3 in the main session, 3 of 5 inside a
# sub-agent). So it is declared where a skill's whole job is one bundled script, and it names that
# script — never a directory, never an interpreter with a free argument (issue #53).
ENTRY = re.compile(r"^Bash\((python3 )?(\"?)\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+\.(?:py|sh))\2( [a-z-]+)? \*\)$")
bad_entries, declaring = [], 0
for rel in prose:
    if not rel.endswith("/SKILL.md"):
        continue
    text = read(rel)
    front, _, body = text[4:].partition("\n---\n")
    block = re.search(r"^allowed-tools:\n((?:  - .*\n?)+)", front + "\n", re.M)
    if "allowed-tools" in front and not block:
        bad_entries.append("%s: allowed-tools is not a YAML list" % rel)
        continue
    if not block:
        continue
    declaring += 1
    entries = [e.strip()[2:].strip().strip("'") for e in block.group(1).splitlines() if e.strip()]
    scripts = set()
    for entry in entries:
        m = ENTRY.match(entry)
        if not m:
            bad_entries.append("%s: %s is not one bundled script" % (rel, entry))
            continue
        scripts.add(m.group(3))
        if not os.path.isfile(os.path.join(ROOT, m.group(3))):
            bad_entries.append("%s: %s does not exist" % (rel, m.group(3)))
        if "${CLAUDE_PLUGIN_ROOT}/" + m.group(3) not in body:
            bad_entries.append("%s: the body never runs %s" % (rel, m.group(3)))
    quoted = {ENTRY.match(e).group(3) for e in entries if ENTRY.match(e) and ENTRY.match(e).group(2)}
    plain = {ENTRY.match(e).group(3) for e in entries if ENTRY.match(e) and not ENTRY.match(e).group(2)}
    if quoted != plain:
        bad_entries.append("%s: each script needs both spellings, quoted and unquoted" % rel)
check("every allowed-tools entry names one bundled script the skill runs (%d skills)" % declaring,
      declaring and not bad_entries, bad_entries)

# ------------------------------------------------------------ skill length

print("Skills stay short enough to load whole")

# A SKILL.md is loaded in full when the skill runs; the documented ceiling is 500 lines, past which
# what a single step needs (a template, a display format, a code example) belongs in a reference
# file that step reads (issue #55). `design-aggregate` was the one exemption (579 lines, kept
# whole as a facilitated dialogue) until 0.46.1 handed its manifest shape, catalog shape and
# document template to `reference/` files its Stage 6 reads; an exemption, if one is ever needed
# again, is added here by name and dropped the moment the file is under the ceiling.
MAX_SKILL_LINES = 500
KEPT_WHOLE = set()
skill_files = [f for f in prose if f.endswith("/SKILL.md")]
long_ones = {f for f in skill_files if len(read(f).splitlines()) > MAX_SKILL_LINES}
check("no SKILL.md is over %d lines (%d files)" % (MAX_SKILL_LINES, len(skill_files)),
      skill_files and not (long_ones - KEPT_WHOLE), sorted(long_ones - KEPT_WHOLE))
check("every exemption from the length ceiling is still over it",
      not (KEPT_WHOLE - long_ones), sorted(KEPT_WHOLE - long_ones))

# A technical skill's Markdown template is what a sub-agent copies: when the template opens with
# the score table, the report opens with the score table and the hook's rejection is the first
# thing to say otherwise — which a pipeline sub-agent has been seen to ignore (0.68.0, #194). So
# every ```markdown template carrying a technical `skill:` opens with `## ELI5` as its first
# section heading, after the title if it has one; an ADR template (`decided_at`) and a declared
# opt-out (`eli5: false`) are the exemptions rules/reports/eli5-summary.md grants.
_technical = set(report_audience.TECHNICAL_REPORT_SKILLS)
unopened = []
for rel in skill_files:
    text = read(rel)
    for m in re.finditer(r"```markdown\n(.*?)```", text, re.S):
        block = m.group(1)
        if not block.startswith("---\n") or "\n---\n" not in block:
            continue
        front, body = block[4:].split("\n---\n", 1)
        skill = re.search(r"^skill:\s*\"?([\w-]+)", front, re.M)
        if not skill or skill.group(1) not in _technical:
            continue
        if re.search(r"^decided_at:", front, re.M) or re.search(r"^eli5:\s*false", front, re.M):
            continue
        headings = [l for l in body.splitlines() if l.startswith("#")]
        first_section = next((h for h in headings if not h.startswith("# ")), "")
        if not first_section.startswith("## ELI5"):
            unopened.append("%s:%d (%s) opens with %r" % (rel, text[:m.start()].count("\n") + 1,
                                                          skill.group(1), first_section))
check("every technical skill's Markdown template opens with `## ELI5`", not unopened, unopened)

# What a skill hands to a reference file has to be there: a `${PLUGIN_ROOT}/...` path naming a file
# (not a directory or a glob) is an instruction to read it.
absent = []
for rel in skill_files:
    for path in set(re.findall(r"\$\{PLUGIN_ROOT\}/([\w./-]+\.(?:md|py|sh|json|yaml|sql|env))", read(rel))):
        if not os.path.isfile(os.path.join(ROOT, path)):
            absent.append("%s -> %s" % (rel, path))
check("every ${PLUGIN_ROOT} file a skill points at exists", not absent, absent)

# ---------------------------------------------------------------------------------------------
# Orchestrator contracts (issues #210-#212). The manifest's conditions read options that
# nothing wrote; the review verdict was never read; a rerun left old outputs in place. Each
# is an instruction the orchestrators follow, so the check reads the text that states it.
def section(doc, heading):
    """The text under one `## ` heading, up to the next one."""
    start = doc.find("\n## " + heading + "\n")
    if start < 0:
        return ""
    end = doc.find("\n## ", start + 1)
    return doc[start:end if end > 0 else len(doc)]


pipeline_doc = read("skills/architect/entry/pipeline/SKILL.md")
start_doc = read("skills/architect/entry/start/SKILL.md")
registry_doc = read("skills/common/progress-registry.md")
scalardb_option = section(pipeline_doc, "ScalarDB Option")
end_state = section(pipeline_doc, "Run End State")

check("pipeline writes options.scalardb_enabled from --no-scalardb, and never leaves it absent",
      "options.scalardb_enabled" in scalardb_option and "`--no-scalardb`" in scalardb_option
      and "`false`" in scalardb_option and "absent" in scalardb_option,
      "## ScalarDB Option of skills/architect/entry/pipeline/SKILL.md")
check("start records options.scalardb_enabled where it decides the ScalarDB usage",
      "options.scalardb_enabled" in section(start_doc, "ScalarDB Usage Decision"))
check("the registry names the orchestrators that write options.scalardb_enabled",
      "/architect:pipeline` § ScalarDB Option" in registry_doc
      and "/architect:start` § ScalarDB Usage Decision" in registry_doc)
# Outside an orchestrator the decision is recorded by the skill that makes it (#303); nothing
# reads an absent value as true any more.
requirements_doc = read("skills/architect/entry/define-requirements/SKILL.md")
check("define-requirements records the applicability result in the report's frontmatter and the option",
      "scalardb_enabled: true|false" in requirements_doc and "options.scalardb_enabled" in requirements_doc)
for skill, value in (("design-scalardb", "true"), ("design-data-layer", "false")):
    standalone = section(read(os.path.relpath(skill_paths.skill_file(skill, "architect", ROOT), ROOT).replace(os.sep, "/")), "Standalone Run")
    check("%s run on its own records %s and does not overwrite the opposite decision" % (skill, value),
          "record `%s`" % value in standalone and "Do not overwrite" in standalone, skill)
check("no skill says an absent options.scalardb_enabled is read as true",
      not any("absent value as `true`" in doc or "absent value is read as `true`" in " ".join(doc.split())
              for doc in (pipeline_doc, start_doc, registry_doc)))
check("pipeline reads the review verdict from review-synthesis.json and names the perspective count",
      "`verdict`" in end_state and "review-synthesis.json" in end_state
      and "perspectives scored" in end_state)
check("pipeline defines three run end states: complete, gate failed, incomplete",
      all(label in end_state for label in ("**Complete.**", "**Gate failed.**", "**Incomplete.**")))
check("no completion criterion relies on a run-level status key the registry does not define",
      'status is "completed"' not in pipeline_doc)
check("start reads the verdict and states the same end state",
      "review-synthesis.json" in start_doc and "§ Run End State" in start_doc)
check("a rerun moves the reset phase's declared outputs aside, not its shared outputs",
      "work/superseded/" in pipeline_doc and "not `shared_outputs`" in pipeline_doc
      and "work/superseded/" in registry_doc)
check("a partial reply from a sub-agent is a failed phase, not a completed one",
      "reply is partial" in pipeline_doc and "`failed`, not `completed` on files" in pipeline_doc)
check("completion is judged on mtime against started_at, on every path that stamps completed",
      "at or after the phase's `started_at`" in pipeline_doc
      and "by the mtime test in this section" in pipeline_doc
      and "mtime is at or after it" in section(start_doc, "Error Handling"))

# ----------------------------------------------------------- product contract (#214, #215)
print("Product traceability has one upsert rule; the validation gate has one verdict rule")
# The graph is shared by both plugins, so the write rule lives once, in design.md §1.5 rule 5. A
# skill that says "append" to the graph mints a second node on every rerun (#215), so any such line
# in the product corpus or the define-requirements write-back is a failure.
design = read("docs/design.md")
check("design.md §1.5 states the upsert rule", re.search(r"^5\. \*\*Upsert, never duplicate\.\*\*", design, re.M))
product_files = [os.path.relpath(p, ROOT).replace(os.sep, "/") for p in
                 __import__("glob").glob(os.path.join(ROOT, "skills/product/**/SKILL.md"), recursive=True)]
product_files += [os.path.relpath(p, ROOT).replace(os.sep, "/") for p in
                  __import__("glob").glob(os.path.join(ROOT, "rules/product/*.md"))]
product_files += ["docs/design.md", "skills/architect/entry/define-requirements/SKILL.md"]
appending = []
for rel in product_files:
    for n, line in enumerate(read(rel).splitlines(), 1):
        if re.search(r"\bappend", line, re.I) and re.search(r"traceab|graph|nodes?\b", line, re.I):
            appending.append("%s:%d" % (rel, n))
check("no product or define-requirements step appends to the trace graph", not appending, appending)
unruled = []
for rel in product_files:
    for line in read(rel).splitlines():
        if re.search(r"\*\*Upsert traceability\*\*", line) and "rule 5" not in line:
            unruled.append(rel)
check("every upsert step cites design.md §1.5 rule 5", not unruled, sorted(set(unruled)))

print("The validation gate names its registry key, its statuses and its verdict rule")
gate = read("skills/product/validate-assumptions/SKILL.md")
rule = read("rules/product/assumption-validation.md")
start = read("skills/product/start/SKILL.md")
check("validate-assumptions names gates.validate-assumptions and its verdict key",
      "gates.validate-assumptions" in gate and "`verdict`" in gate and "`open_assumptions`" in gate)
check("the rule file defines the four statuses",
      all("`%s`" % s in rule for s in ("untested", "testing", "passed", "killed")))
check("the rule file's verdict values are pending, go and no-go",
      all("`%s`" % v in rule for v in ("pending", "go", "no-go")) and "never read as `go`" in rule)
check("a killed assumption is a no-go input",
      re.search(r"\*\*`no-go`\*\*[^\n]*`killed`", rule) is not None)
check("a no-go under --auto records an unasked Open Question",
      re.search(r"--auto`?, a `no-go`[^\n]*unasked", rule.replace("\n", " ")) is not None)
check("start branches on go, no-go and pending, and no-go also halts under --auto",
      "`pending`" in start and "`no-go`: stop forward progress, under `--auto` too" in start)
profiles = read("skills/product/common/skill-dependencies.yaml").splitlines()
ux = next((i for i, l in enumerate(profiles) if l.startswith("  ux-to-spec:")), -1)
above = []
for l in reversed(profiles[:max(ux, 0)]):
    if not l.lstrip().startswith("#"):
        break
    above.append(l)
check("ux-to-spec documents that it skips the validation gate",
      ux > 0 and any("validate-assumptions" in l for l in above), above)

print("The product review checks the three §1.5 traceability invariants")
review = read("skills/product/review/SKILL.md")
check("review traceability lens names reachability, renumbering and duplicate ids",
      "reachable from a `FEAT-`" in review and "renumbering" in review and "two nodes" in review)

print("adapt-change seeds without --type and bounds its walk")
adapt = read("skills/product/adapt-change/SKILL.md")
check("adapt-change states a text-match seed and an empty-seed stop",
      "text match" in adapt.lower() and "empty seed" in design and "Without `--type`" in design)
check("the closure walk visits each node once and the coherence check runs once",
      "Visit each node once" in adapt and "not re-run in a loop" in adapt)

print("Removed two-phase commit code carries its version bound")
# ScalarDB 3.20 removed the application-driven two-phase commit API from every surface (#319). A
# snippet of it that a skill or a rule shows must say which line it belongs to, in the heading it
# sits under or in the file's opening banner — otherwise it is emitted for 3.20 projects too.
REMOVED_2PC = re.compile(r'execute\("(?:PREPARE|VALIDATE)"\)|getTwoPhaseCommitTransactionManager\(\)'
                         r'|^\s*(?:PREPARE|VALIDATE)\s*;?\s*(?:--.*)?$|TWO_PHASE_COMMIT_TRANSACTION')
BOUND = re.compile(r"3\.19|3\.20")
unbounded = []
for base in ("skills", "rules"):
    for folder, _, names in os.walk(os.path.join(ROOT, base)):
        for name in names:
            if not name.endswith(".md"):
                continue
            path = os.path.join(folder, name)
            lines = open(path, encoding="utf-8").read().splitlines()
            banner = BOUND.search("\n".join(lines[:20])) and "2pc" in name.lower()
            heading = ""
            for number, line in enumerate(lines, 1):
                if line.startswith("#"):
                    heading = line
                near = "\n".join(lines[max(0, number - 4):number + 3])   # the sentence around it
                if REMOVED_2PC.search(line) and not (banner or BOUND.search(heading) or BOUND.search(near)):
                    unbounded.append("%s:%d" % (os.path.relpath(path, ROOT).replace(os.sep, "/"), number))
check("no two-phase commit snippet is shown without the ScalarDB line it belongs to", not unbounded, unbounded[:12])
rule_2pc = read("rules/scalardb/scalardb-cross-service-transactions.md")
rule_2pc_legacy = read("rules/scalardb/scalardb-2pc-legacy.md")
check("the cross-service rule says the 2PC interface is removed in 3.20, and the legacy rule opens by "
      "saying so, SQL statements included",
      "removed in 3.20.0 from every surface" in rule_2pc and "@rules/scalardb/scalardb-2pc-legacy.md" in rule_2pc
      and "**removed in 3.20**" in "\n".join(rule_2pc_legacy.splitlines()[:16])
      and "`PREPARE` / `VALIDATE`" in rule_2pc and "`PREPARE` / `VALIDATE`" in rule_2pc_legacy)

print("Cross-service guidance separates documentation from toolkit policy")
claimed = []
for base in ("skills", "rules"):
    for folder, _, names in os.walk(os.path.join(ROOT, base)):
        for name in names:
            if name.endswith(".md"):
                text = open(os.path.join(folder, name), encoding="utf-8").read()
                if re.search(r"documented recommendation|ScalarDB recommends such transactions", text):
                    claimed.append(os.path.relpath(os.path.join(folder, name), ROOT).replace(os.sep, "/"))
check("no skill or rule presents the shared-cluster preference or the 2-3 service limit as ScalarDB's own",
      not claimed, claimed)
check("the cross-service rule quotes the pattern guide and names its policy, the Coordinator's lack of "
      "authentication, replication, client languages and the SQL disagreement",
      all(t in rule_2pc for t in (
          "neither pattern is the right default for every system", "**Toolkit policy**",
          "does not authenticate clients", "remote-replication.md", "Java client SDK",
          "through\n  ScalarDB Cluster only", "cannot be a transaction participant", "does not\n  offer it", "replaced `end()` in **3.19.1**")))

print("The PostgreSQL interface rule follows the pinned 3.20.2 frontend")
pg_rule = read("rules/scalardb/scalardb-postgres-frontend-patterns.md")
refused = pg_rule[pg_rule.index("**Refused (error):**"):pg_rule.index("**Different without an error:**")]
check("MERGE is supported since 3.20.2 and is not in the refused list",
      "**`MERGE` is supported since 3.20.2**" in pg_rule and "sequences, `MERGE`" not in refused
      and "`COPY`, `MERGE`" not in read("rules/migration/sql-migration.md"))
check("a timestamp finer than a millisecond is a refused write, not a silent loss",
      "finer than a millisecond** (`0A000`)" in refused and "lose precision" not in pg_rule)
check("the rule gives the auth defaults of both forms, the edition, and that a session joins no global transaction",
      "`auto` is not available" in pg_rule and "| Standalone server | `none`" in pg_rule
      and "cannot take part in a transaction that spans services**" in pg_rule and "**Enterprise Premium**" in pg_rule
      and "unconfirmed" not in pg_rule)
check("the frontend rule names the pinned bundle commit and patch",
      "`975847d`" in pg_rule and "`patch_version` 3.20.2" in pg_rule)
check("migrate-postgresql points to the SQL migration and the wire protocol",
      "design-sql-migration --source=postgres" in read("skills/architect/migration/migrate-postgresql/SKILL.md")
      and "postgres_sql" in read("skills/architect/migration/migrate-postgresql/SKILL.md"))
check("postgres_sql is the interactive default only for a PostgreSQL source",
      "On an Oracle or MySQL source the default is the other way round" in read("skills/architect/migration/design-sql-migration/SKILL.md"))

print("Saga guidance follows ScalarDB Saga, not a hand-written orchestrator")
saga_rule = read("rules/scalardb/scalardb-saga-patterns.md")
check("the saga rule gives the three recovery strategies, the forward-only retry policy and the compensation rule",
      all(t in saga_rule for t in ("| `FORWARD` |", "| `MIXED` |", "exactly one step carries `\"pivot\": true`",
                                   "**forward\n  call only**", "has both `execution` and `compensation`")))
check("the saga rule states the lack of isolation, what the engine provides and where generation stops",
      all(t in saga_rule for t in ("**A saga has no isolation.**", "does **not** specify a saga state table",
                                   "No skill\ngenerates the saga definition file"))
      and "No edition or licence is involved" not in saga_rule
      and "under a licence of\nits own" in saga_rule and "unconfirmed" not in saga_rule)
design_scalardb = read("skills/architect/design/design-scalardb/SKILL.md")
check("design-scalardb designs the engine's settings and keeps hand-written orchestration as a deviation",
      "ADR-recorded deviation and must design them itself" in design_scalardb
      and "**Recovery strategy and pivot**" in design_scalardb and "**Isolation**" in design_scalardb)
check("generate-scalardb-code says the saga definition and server deployment are not generated",
      "are not generated" in read("skills/architect/codegen/generate-scalardb-code/SKILL.md"))

print("ScalarDB Analytics guidance follows the product documentation")
analytics = read("skills/architect/design/design-scalardb-analytics/SKILL.md")
check("the analytics skill states the engine, the single instance, the Core read path and READ_COMMITTED",
      all(t in analytics for t in ("currently supports Apache Spark as its query engine",
                                   "does not have\n  a clustering feature", "not through ScalarDB Cluster",
                                   "`READ_COMMITTED`", "by full scan")))
check("the analytics skill designs no timeline consistency and names the two editions",
      "Timeline-consistent" not in analytics and "do not design one" in analytics
      and "**Community**" in analytics and "**Enterprise Option**" in analytics
      and "ScalarDB Analytics Labs is a different product" in analytics
      and "| Usage metering" in read("rules/scalardb/scalardb-edition-profiles.md"))
check("requirements, infrastructure and cost read the analytics decision",
      "analytics candidate" in read("skills/architect/entry/define-requirements/SKILL.md")
      and "scalardb-analytics-design.md" in read("skills/architect/design/design-infrastructure/SKILL.md")
      and "scalardb-analytics-design.md" in read("skills/architect/estimate/estimate-cost/SKILL.md"))
sys.path.insert(0, os.path.join(ROOT, "tools", "lib"))
import pipeline_status_data as _psd
tiers = {}
for phase, spec in _psd.EXTENSION_PHASES.items():
    skill = skill_paths.skill_file(phase, "architect", ROOT)
    if skill:
        declared = re.search(r"^model:\s*(\S+)", open(skill, encoding="utf-8").read(), re.M)
        if declared and declared.group(1) != spec.get("model"):
            tiers[phase] = (spec.get("model"), declared.group(1))
check("every extension phase's dashboard model is the one its SKILL.md declares", not tiers, tiers)

print()
native_rule = read("rules/scalardb/scalardb-native-jdbc-patterns.md")
check("the Native JDBC rule gives Oracle's connection levels by layout and names no `add` command",
      "Oracle: never `REPEATABLE_READ`" in native_rule and "ORA-17030" in native_rule
      and "Decoupled tables:\n  `SERIALIZABLE`" in native_rule and "`add` registers" not in native_rule
      and "Adding a table while applications run" in native_rule and "25P02" in native_rule
      and "has not been re-read" not in native_rule)

# ScalarDB statements the 3.20 bundle settles (#341, #342). The two-phase commit interface was
# deprecated in 3.19 and removed in 3.20, so the deprecation is never stated without the removal;
# BIGINT is a full 64-bit range outside Cosmos DB and object storage; and the
# `serializable_strategy` key is in no supported release's configuration page.
def _units(text):
    for para in re.split(r"\n\s*\n", text):
        rows = [l for l in para.split("\n") if l.lstrip().startswith("|")]
        if rows and len(rows) == len(para.strip().split("\n")):
            yield from rows
        else:
            yield para


_prose = []
for top in ("skills", "rules", "workflow", "docs"):
    for dirpath, dirnames, files in os.walk(os.path.join(ROOT, top)):
        dirnames[:] = [d for d in dirnames if d != "plans"]
        _prose += [os.path.join(dirpath, f) for f in files if f.endswith(".md")]
half_said = []
for path in sorted(_prose):
    for unit in _units(open(path, encoding="utf-8").read()):
        if (re.search(r"deprecated (as of|in) (ScalarDB )?3\.19", unit, re.I)
                and not re.search(r"removed in (ScalarDB )?3\.20", unit, re.I)):
            half_said.append("%s: %s" % (os.path.relpath(path, ROOT).replace(os.sep, "/"), unit.strip()[:60]))
check("no document says 2PC is deprecated in 3.19 without saying it is removed in 3.20",
      not half_said, half_said)

narrow, stale_key = [], []
for dirpath, _dirs, files in os.walk(os.path.join(ROOT, "skills")):
    rel = os.path.relpath(dirpath, ROOT).replace(os.sep, "/")
    if not any(part.startswith("migrate-") for part in rel.split("/")[1:]):
        continue
    for name in files:
        if not name.endswith(".md"):
            continue
        text = open(os.path.join(dirpath, name), encoding="utf-8").read()
        for line in text.split("\n"):
            if "2^53" in line and "cosmos" not in line.lower():
                narrow.append("%s/%s: %s" % (rel, name, line.strip()[:60]))
        if "serializable_strategy" in text:
            stale_key.append("%s/%s" % (rel, name))
check("the migration tree restricts BIGINT to 2^53 only for Cosmos DB and object storage",
      not narrow, narrow)
if "serializable_strategy" in read("skills/common/references/configuration-reference.md"):
    stale_key.append("skills/common/references/configuration-reference.md")
check("no migration file or configuration reference writes `serializable_strategy`",
      not stale_key, stale_key)

# A phase name both manifests define holds the first pipeline's entry under the bare key; the
# second pipeline writes `<plugin>:<phase>` beside it instead of over it (#349). The rule lives
# in progress-registry.md, and every skill that stamps one of the four names points at the key.
registry_doc = read("skills/common/progress-registry.md")
check("progress-registry.md states the namespaced key for a shared name already held",
      "`<plugin>:<phase>`" in registry_doc and 'phases["architect:design-api"]' in registry_doc
      and "leave that entry exactly as it is" in registry_doc)
unpointed = [path for path, key in (
    ("skills/architect/entry/pipeline/SKILL.md", 'phases["architect:<phase>"]'),
    ("skills/architect/entry/start/SKILL.md", 'phases["architect:<phase>"]'),
    ("skills/architect/entry/init-output/SKILL.md", 'phases["architect:<phase>"]'),
    ("skills/architect/report/report/SKILL.md", 'phases["architect:report"]'),
    ("skills/product/start/SKILL.md", 'phases["product:<phase>"]'),
    ("skills/product/init-output/SKILL.md", 'phases["product:<phase>"]'),
    ("skills/product/report/SKILL.md", 'phases["product:report"]'),
    ("skills/product/map-domains/SKILL.md", 'phases["product:map-domains"]'),
    ("skills/product/design-api/SKILL.md", 'phases["product:design-api"]'),
    ("skills/product/create-domain-story/SKILL.md", 'phases["product:create-domain-story"]'),
) if key not in read(path)]
check("every skill that stamps a shared phase name names its namespaced key", not unpointed, unpointed)

# The gate hook holds a hand-off to its own item's verdict (#355); that only works while the gate
# is told to write the per-item file the hook reads, under the same name.
check("the gate rule and verify-implementation name the per-item verdict file the hook reads",
      "quality-gate-<id>.json" in read("rules/delivery/ai-code-quality-gate.md")
      and "quality-gate-<item>.json" in read("skills/architect/codegen/verify-implementation/SKILL.md")
      and '"quality-gate-%s.json"' in read("hooks/block-on-gate-fail.sh"))

# samples/README.md is the index of the sample projects; two of them were added without a row and
# the page went on saying "Four" (#362). Every sample directory has a row, and every row a directory.
SAMPLES_DOC = read("samples/README.md")
sample_dirs = sorted(d for d in os.listdir(os.path.join(ROOT, "samples"))
                     if os.path.isfile(os.path.join(ROOT, "samples", d, "README.md")))
sample_rows = sorted(set(re.findall(r"^\| \[`([a-z0-9-]+)/`\]\(", SAMPLES_DOC, re.M)))
check("samples/README.md has one row per sample directory", sample_rows == sample_dirs,
      {"no row": sorted(set(sample_dirs) - set(sample_rows)),
       "no directory": sorted(set(sample_rows) - set(sample_dirs))})
NUMBER_WORDS = ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
                "Eleven", "Twelve"]
check("samples/README.md states the number of samples it lists",
      len(sample_dirs) < len(NUMBER_WORDS)
      and SAMPLES_DOC.splitlines()[2].startswith(NUMBER_WORDS[len(sample_dirs)] + " self-contained"),
      SAMPLES_DOC.splitlines()[2][:40])

# Dated facts in rules (#392). A rule that copies a version or a support state goes stale without
# anything noticing: the review found ScalarDB 3.16 still listed as supported after its maintenance
# ended. A version comes from a lookup (rules/delivery/dependency-versions.md), a support state from the
# bundle's `maintenance` field, and the pinned bundle commit, where a rule names it, is the
# submodule's.
print("Rules carry no dated fact the bundle or a registry can contradict")
import glob as _glob
import subprocess as _subprocess
_rule_files = sorted(_glob.glob(os.path.join(ROOT, "rules", "**", "*.md"), recursive=True))
_COORDINATE = re.compile(r"""['"][A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+:\d+\.\d+[0-9A-Za-z.-]*['"]""")
_SUPPORT_STATE = re.compile(r"\b\d+\.\d+\b[^.|\n]{0,40}\b(?:is|are)\s+`?(?:unmaintained|archived|supported)`?")
_pinned, _states, _commits = [], [], set()
for _path in _rule_files:
    _rel = os.path.relpath(_path, ROOT).replace(os.sep, "/")
    for _number, _line in enumerate(read(_rel).splitlines(), 1):
        if _COORDINATE.search(_line) and "dated example" not in _line:
            _pinned.append("%s:%d" % (_rel, _number))
        if _SUPPORT_STATE.search(_line) or "Current supported lines" in _line:
            _states.append("%s:%d" % (_rel, _number))
    _commits.update(re.findall(r"bundle commit\s+`([0-9a-f]{7,40})`", read(_rel)))
check("no rule pins a dependency version in a build example (versions are looked up)", not _pinned, _pinned)
check("no rule restates which product lines are supported (the bundle's maintenance field says)",
      not _states, _states)
_bundle = os.path.join(ROOT, "knowledge", "okf-scalardb-scalardl")
_head = _subprocess.run(["git", "-C", _bundle, "rev-parse", "HEAD"], capture_output=True, text=True)
if _head.returncode == 0 and os.path.exists(os.path.join(_bundle, ".git")):
    check("a bundle commit named in a rule is the vendored bundle's HEAD",
          bool(_commits) and all(_head.stdout.strip().startswith(c) for c in _commits), sorted(_commits))

# Rules against the manifests and the skill tree (#396). The rules review found, by reading both
# sides, rule files naming ID prefixes no skill mints, skills that do not exist, an index listing
# 8 of 14 rule files, and an ID section that omitted fourteen prefixes its own later sections mint.
print("Rules agree with the manifests and the skill tree")
_MANIFEST_PREFIXES = set()
for _manifest in ("skills/common/skill-dependencies.yaml", "skills/product/common/skill-dependencies.yaml"):
    for _match in re.finditer(r"id_prefix:\s*\[([^\]]*)\]", read(_manifest)):
        _MANIFEST_PREFIXES.update(x.strip() for x in _match.group(1).split(",") if x.strip())
# IDs minted outside a pipeline phase, each with the rule file that defines it. A prefix a rule
# mentions that is neither a manifest `id_prefix` nor listed here fails: add it here, with its
# owner, only when a skill or tool really mints it.
_MIGRATION = ("BHV- BCT- MAP- EVD- DEV- BSL- MSK- ADP- VRF- RDY- STG- TXG- SEAM- WAV- DME- CUT- REH- "
              "INV- CXS- CXR- SEQ- RPL- DCM- RSK- CHAR-").split()
_OFF_MANIFEST = dict({prefix: "rules/migration/system-migration.md" for prefix in _MIGRATION}, **{
    "OQ-": "rules/reports/open-questions.md", "VER-": "rules/delivery/ai-code-quality-gate.md",
    "ASEC-": "rules/api/api-security-checks.md", "SQM-": "rules/migration/sql-migration.md",
    "EST-": "rules/delivery/effort-estimation.md", "IADR-": "rules/design/architecture-decision-records.md",
    "LR-": "rules/knowledge/learned-rules.md",
    "STD-": "rules/delivery/engineering-standards.md", "ADV-": "rules/delivery/engineering-standards.md"})
_NOT_AN_ID = {"ORA-"}   # Oracle error codes
_ID_MENTION = re.compile(r"`([A-Z][A-Z0-9]{1,5}-)(?:[0-9nN<{x]|`)")
_unknown = {}
for _path in _rule_files:
    _rel = os.path.relpath(_path, ROOT).replace(os.sep, "/")
    for _prefix in set(_ID_MENTION.findall(read(_rel))) - _MANIFEST_PREFIXES - set(_OFF_MANIFEST) - _NOT_AN_ID:
        _unknown.setdefault(_prefix, []).append(_rel)
check("every ID prefix a rule names is a manifest id_prefix or a listed off-manifest one", not _unknown, _unknown)
check("every off-manifest prefix is named by the rule file listed as defining it",
      all("`%s" % prefix in read(owner) for prefix, owner in _OFF_MANIFEST.items()),
      [p for p, o in _OFF_MANIFEST.items() if "`%s" % p not in read(o)])
check("no off-manifest prefix collides with a manifest one", not (set(_OFF_MANIFEST) & _MANIFEST_PREFIXES),
      sorted(set(_OFF_MANIFEST) & _MANIFEST_PREFIXES))
_migration_ids = read("rules/migration/system-migration.md").split("## 2. IDs", 1)[1].split("\n## 3. ", 1)[0]
check("system-migration §2 lists every prefix the migration rule mints",
      all("`%s`" % prefix in _migration_ids for prefix in _MIGRATION),
      [p for p in _MIGRATION if "`%s`" % p not in _migration_ids])
_unresolved = {}
for _path in _rule_files:
    _rel = os.path.relpath(_path, ROOT).replace(os.sep, "/")
    for _name in set(re.findall(r"(?<![\w/:-])/?((?:architect|product|scalardb|infra|example-skills):[a-z][a-z0-9-]*)", read(_rel))):
        if "/" + _name not in CMDS and _name != "architect:design-reviewer":
            _unresolved.setdefault(_name, []).append(_rel)
check("every plugin:skill name in a rule is a registered skill (or the one plugin agent)", not _unresolved, _unresolved)
_scalardb_index = read("rules/scalardb/scalardb-coding-patterns.md")
check("rules/scalardb/scalardb-coding-patterns.md lists every scalardb-*.md under rules/scalardb/",
      all(os.path.basename(p) in _scalardb_index for p in _rule_files
          if os.path.basename(p).startswith("scalardb-") and not p.endswith("scalardb-coding-patterns.md")),
      [os.path.basename(p) for p in _rule_files if os.path.basename(p).startswith("scalardb-")
       and os.path.basename(p) not in _scalardb_index and not p.endswith("scalardb-coding-patterns.md")])

# Rule size and section citations (#395). `rules/migration/system-migration.md` had grown to 650 lines that
# every migration skill read whole; it is now three files that keep one section numbering, so a
# citation has to name the file that holds its section.
print("Rule files stay readable, and a cited section exists in the file named")
RULE_LINE_CEILING = 500     # the ceiling a SKILL.md has
_too_long = ["%s (%d)" % (os.path.relpath(p, ROOT).replace(os.sep, "/"), len(read(os.path.relpath(p, ROOT).replace(os.sep, "/")).splitlines()))
             for p in _rule_files if len(read(os.path.relpath(p, ROOT).replace(os.sep, "/")).splitlines()) > RULE_LINE_CEILING]
check("no rule file is over %d lines" % RULE_LINE_CEILING, not _too_long, _too_long)
_numbered = {}
for _path in _rule_files:
    _rel = os.path.relpath(_path, ROOT).replace(os.sep, "/")
    _sections = set(re.findall(r"^## (\d+)\. ", read(_rel), re.M))
    if _sections:
        _numbered[_rel] = _sections
_CITED = re.compile(r"(rules/[A-Za-z0-9_/-]+\.md)`?\s*§+\s?(\d+)")
_dangling = []
for _base in ("skills", "rules", "docs", "tools", "hooks", ".claude", "evals"):
    for _dirpath, _dirnames, _filenames in os.walk(os.path.join(ROOT, _base)):
        _dirnames[:] = [d for d in _dirnames if d not in ("results", "node_modules", "fixtures", "__pycache__")]
        for _filename in _filenames:
            if not _filename.endswith((".md", ".py", ".sh")):
                continue
            _file = os.path.relpath(os.path.join(_dirpath, _filename), ROOT).replace(os.sep, "/")
            try:
                _text = read(_file)
            except UnicodeDecodeError:
                continue
            for _match in _CITED.finditer(_text):
                _rule, _section = _match.group(1), _match.group(2)
                if _rule in _numbered and _section not in _numbered[_rule]:
                    _dangling.append("%s cites %s §%s" % (_file, _rule, _section))
check("every `rules/<file>.md §N` citation names a numbered section that file has", not _dangling, _dangling[:12])
check("the three migration rule files share one numbering, 1 to 21 with no gap or repeat",
      sorted(int(n) for f in ("rules/migration/system-migration.md", "rules/migration/system-migration-verification.md",
                              "rules/migration/system-migration-stages.md") for n in _numbered.get(f, ())) == list(range(1, 22)))

# Narration in rules (#393). A rule file holds the rule and at most one pointer to what backs it;
# the date it was confirmed, the run that exposed it and the issue that tracked it live elsewhere
# (docs/skill-authoring.md § What a rule file holds).
print("Rules hold rules, not how they were found")
_DATED_REMARK = re.compile(
    r"\b(?:confirmed|recorded|seen|verified|observed|measured|found)\b[^.\n|]{0,60}\b20\d{2}-\d{2}-\d{2}\b")
_ISSUE_REF = re.compile(r"\(#\d{2,5}\)")
_narration = []
for _path in _rule_files:
    _rel = os.path.relpath(_path, ROOT).replace(os.sep, "/")
    for _number, _line in enumerate(read(_rel).splitlines(), 1):
        if _DATED_REMARK.search(_line) or _ISSUE_REF.search(_line):
            _narration.append("%s:%d" % (_rel, _number))
check("no rule line carries an issue number or a dated confirmed/recorded/seen remark", not _narration, _narration)
check("the authoring guide states what a rule file holds",
      "## What a rule file holds" in read("docs/skill-authoring.md"))

# Verification tables (#420). A results table has one row per ScalarDB version, and each cell links
# to the record of that version's run; a row copied from the one below kept the other version's links.
print("A verification table's row links to its own version's records")
_VERSION_ROW = re.compile(r"^\|\s*(\d+\.\d+\.\d+)\s*\|")
_RECORD_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]*?(\d+\.\d+\.\d+)(?:-[a-z0-9-]+)?\.md)\)")
_other_version, _other_text = [], []
_tables = sorted(_glob.glob(os.path.join(ROOT, "docs", "*-verification*.md"))
                 + _glob.glob(os.path.join(ROOT, "samples", "*", "README.md")))
_version_rows = 0
for _path in _tables:
    _rel = os.path.relpath(_path, ROOT).replace(os.sep, "/")
    for _number, _line in enumerate(read(_rel).splitlines(), 1):
        _row = _VERSION_ROW.match(_line)
        if not _row:
            continue
        for _text, _target, _version in _RECORD_LINK.findall(_line):
            _version_rows += 1
            if _version != _row.group(1):
                _other_version.append("%s:%d row %s links to %s" % (_rel, _number, _row.group(1), _target))
            if _text.strip("`") != os.path.basename(_target):
                _other_text.append("%s:%d [%s] leads to %s" % (_rel, _number, _text, _target))
            if not os.path.exists(os.path.join(os.path.dirname(_path), _target)):
                _other_version.append("%s:%d links to %s, which does not exist" % (_rel, _number, _target))
check("the verification tables have version rows with record links to check", _version_rows > 0)
check("a version's row links only to that version's record files, and they exist", not _other_version, _other_version)
check("a record link's text is the name of the file it leads to", not _other_text, _other_text)

print("%d check(s), %d failure(s)" % (checks, failures))
sys.exit(1 if failures else 0)
