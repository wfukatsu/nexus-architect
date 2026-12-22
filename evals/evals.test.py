#!/usr/bin/env python3
"""The eval cases stay loadable, offline.

The evals run on demand and cost money (tools/eval-plugin.sh), so a case broken by a renamed skill
would go unnoticed until someone next paid for a run. This checks what can be checked without a model.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "evals"

failures = []
checks = 0


def check(ok, message):
    global checks
    checks += 1
    if not ok:
        failures.append(message)


def frontmatter(path):
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return None, text
    head, sep, body = text[4:].partition("\n---\n")
    return (head, body) if sep else (None, text)


import json

with open(ROOT / ".claude-plugin" / "marketplace.json", encoding="utf-8") as fh:
    OWNED = {entry["name"]: {Path(skill).as_posix().removeprefix("./") for skill in entry["skills"]}
             for entry in json.load(fh)["plugins"]}

TOOLKIT_VERSION = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))["plugins"][0]["version"]

cases = sorted(p.parent for p in EVALS.rglob("prompt.md") if "results" not in p.parts)
check(cases, "no eval case found under evals/")
covered = set()

for case in cases:
    rel = case.relative_to(ROOT)
    head, body = frontmatter(case / "prompt.md")
    check(head is not None, f"{rel}/prompt.md has no frontmatter")
    check(body.strip() and "TODO" not in body, f"{rel}/prompt.md has no prompt")

    # tools/eval-plugin.sh runs a plugin's cases by tag; a case with no plugin tag never runs.
    tags = re.search(r"^tags:\s*\[(.*)\]", head or "", re.M)
    plugins = [t.strip() for t in (tags.group(1).split(",") if tags else []) if t.strip() in OWNED]
    check(len(plugins) == 1, f"{rel}/prompt.md: tag exactly one plugin, found {plugins}")
    covered.update(plugins)
    # The runner stages the plugin; a path written here would point the case somewhere else.
    check(not re.search(r"^plugins:", head or "", re.M), f"{rel}/prompt.md sets `plugins`")

    # The prompt is a user's request: it must not name the command it is meant to reach.
    check(not re.search(r"/(architect|scalardb|product|infra|nexus):", body),
          f"{rel}/prompt.md names a slash command")

    graders = sorted((case / "graders").glob("*.md"))
    check(graders, f"{rel} has no grader")
    for grader in graders:
        ghead, _ = frontmatter(grader)
        check(ghead and re.search(r"^type:\s*\S+", ghead, re.M), f"{grader.relative_to(ROOT)} has no type")
        if grader.name != "skill-fired.md":
            continue
        named = re.search(r'"([a-z]+):([a-z0-9-]+)(?:\(\?:([a-z0-9|-]+)\))?"\'\s*$', ghead or "", re.M)
        check(named, f"{grader.relative_to(ROOT)}: input_match names no `<plugin>:<skill>`")
        if named:
            plugin, stem, alternatives = named.groups()
            check(plugins == [plugin], f"{grader.relative_to(ROOT)}: expects {plugin}:, the case is tagged {plugins}")
            registered = {path.rsplit("/", 1)[-1] for path in OWNED.get(plugin, ())}
            # `migrate-(?:database|oracle)` — any of several skills is a right answer.
            for skill in ([stem + a for a in alternatives.split("|")] if alternatives else [stem]):
                check(skill in registered,
                      f"{grader.relative_to(ROOT)}: {plugin} registers no skill named {skill}")

# A trigger case asks whether the model reaches a skill from a request. A plugin whose every skill
# carries `disable-model-invocation: true` (nexus: its one entry point is typed) has nothing a
# request can reach, so it needs no case — and gets one the day a skill of it becomes invocable.
def model_invocable(skill):
    head, _ = frontmatter(ROOT / skill / "SKILL.md")
    return not re.search(r"^disable-model-invocation:\s*true\s*$", head or "", re.M)


REACHABLE = {plugin for plugin, skills in OWNED.items() if any(model_invocable(s) for s in skills)}
check(REACHABLE <= covered, f"no case for: {sorted(REACHABLE - covered)}")

# The outcome tasks (evals/README.md § Outcome evals): each names an input that exists, at least one
# command that is a slash command of a registered plugin, and thresholds over metrics the graders
# define, so `tools/eval-outcomes.sh run` cannot start a paid run on a task that cannot be graded.
sys.path.insert(0, str(ROOT / "tools" / "lib"))
import outcome_graders  # noqa: E402
import host_shell  # noqa: E402

METRICS = {g.__name__ for g in outcome_graders.GRADERS}
tasks = sorted(p.parent for p in (EVALS / "outcomes").glob("*/task.json"))
check(tasks, "no outcome task under evals/outcomes/")
for task in tasks:
    rel = task.relative_to(ROOT)
    spec = json.loads((task / "task.json").read_text(encoding="utf-8"))
    check(spec.get("title"), f"{rel}/task.json has no title")
    check((ROOT / str(spec.get("input", ""))).is_dir(), f"{rel}/task.json input does not exist: {spec.get('input')}")
    # The input is pinned: a changed fixture or brief must come with a new fingerprint, so the
    # thresholds and the reference run are known to belong to what is there.
    if (ROOT / str(spec.get("input", ""))).is_dir():
        actual = outcome_graders.fingerprint(str(ROOT / str(spec["input"])))
        check(spec.get("input_sha256") == actual,
              f"{rel}/task.json input_sha256 is not the input's fingerprint ({actual[:12]}): run "
              f"`python3 tools/lib/outcome_graders.py fingerprint {spec['input']}` and update it")
    commands = spec.get("commands") or []
    check(commands and all(re.match(r"^/(architect|product|scalardb|infra|nexus):[a-z0-9-]+", c) for c in commands),
          f"{rel}/task.json commands must be slash commands of a plugin: {commands}")
    for c in commands:
        plugin, skill = re.match(r"^/([a-z]+):([a-z0-9-]+)", c).groups()
        registered = {path.rsplit("/", 1)[-1] for path in OWNED.get(plugin, ())}
        check(skill in registered, f"{rel}/task.json: {plugin} registers no skill named {skill}")
    check((task / "task.md").is_file(), f"{rel} has no task.md")
    expected_path = task / str(spec.get("expected", "expected.json"))
    check(expected_path.is_file(), f"{rel}: thresholds file missing: {expected_path.name}")
    if expected_path.is_file():
        expected = json.loads(expected_path.read_text(encoding="utf-8"))
        for problem in outcome_graders.validate_expected(expected):
            check(False, f"{rel}/{expected_path.name}: {problem}")
    reference = task / "reference-scorecard.json"
    if reference.is_file():
        card = json.loads(reference.read_text(encoding="utf-8"))
        check(isinstance(card.get("metrics"), dict) and isinstance(card.get("thresholds"), dict)
              and not str(card.get("project", "")).startswith("/"),
              f"{rel}/reference-scorecard.json must be a graded scorecard with a relative project path")
        # A card says what it is evidence of (#221). One produced by another toolkit version is the
        # record of that run, not a statement about this one; and one whose project directory is
        # not in the repository cannot be graded again, which the card states with the reason.
        run = card.get("reference_run") or {}
        produced_by = run.get("toolkit_version")
        check(isinstance(produced_by, str) and produced_by,
              f"{rel}/reference-scorecard.json: reference_run.toolkit_version is missing")
        check(produced_by == TOOLKIT_VERSION or run.get("historical") is True,
              f"{rel}/reference-scorecard.json: produced by {produced_by}, the toolkit is {TOOLKIT_VERSION} — "
              "reference_run.historical must be true")
        # evals/results/ is git-ignored: a directory there exists on the machine that ran it only.
        project = str(card.get("project", ""))
        tracked = not project.startswith("evals/results/") and (ROOT / project).is_dir()
        check(isinstance(run.get("regradable"), bool) and (run.get("regradable") is False) == (not tracked)
              and (run.get("regradable") or run.get("regradable_reason")),
              f"{rel}/reference-scorecard.json: reference_run.regradable must say whether the project "
              "directory is in the repository, with regradable_reason when it is not")

        # A regrade is the old run by the current yardstick: it names the version that graded it and
        # carries the orchestration metric, which the run's own card predates.
        regrade = card.get("regrade")
        if regrade is not None:
            check(isinstance(regrade.get("toolkit_version"), str) and regrade.get("verdict") in ("PASS", "FAIL")
                  and isinstance(regrade.get("checks"), list)
                  and (regrade.get("orchestration") or {}).get("measured") is True,
                  f"{rel}/reference-scorecard.json: regrade needs toolkit_version, verdict, checks and a measured orchestration metric")
            graded = {c["metric"] for c in regrade.get("checks") or []}
            check(graded == set(expected),
                  f"{rel}/reference-scorecard.json: regrade.checks and expected.json differ: {sorted(graded ^ set(expected))}")

# The runner writes what produced a card next to its scores.
runner_text = (ROOT / "tools" / "eval-outcomes.sh").read_text(encoding="utf-8")
check('card["run_manifest"]' in runner_text and "rev-parse HEAD" in runner_text
      and "toolkit_tree_dirty" in runner_text and "claude --version" in runner_text,
      "tools/eval-outcomes.sh must record run_manifest (toolkit commit, dirty tree, version, CLI, commands)")

# The runner issues each command in its own `claude -p`. A non-TTY stdin is read into the prompt, so
# the call must not inherit the loop's stdin, or the first session swallows the rest of the list.
runner = (ROOT / "tools" / "eval-outcomes.sh").read_text(encoding="utf-8")
invocation = re.search(r'^.*claude -p "\$command".*$', runner, re.M)
check(invocation is not None and "< /dev/null" in invocation.group(0),
      'tools/eval-outcomes.sh: the `claude -p "$command"` call must redirect stdin from /dev/null')

# --plugin-dir replaces only the installed plugin of the same name. The others' hooks would act on
# the run with released code, so the runner turns every plugin of this marketplace off (#470).
import subprocess
import tempfile

disable = runner.find('stage_plugin.py" disable-installed "$ROOT/.claude-plugin/marketplace.json" "$PROJECT"\n')
check(0 <= disable < runner.find('claude -p "$command" --plugin-dir'),
      "tools/eval-outcomes.sh must turn the installed plugins off before the first session")
check(".claude/settings.local.json" in runner[:disable],
      "tools/eval-outcomes.sh: the settings file it writes must be git-ignored in the scratch project")
with tempfile.TemporaryDirectory() as tmp:
    local = Path(tmp, ".claude", "settings.local.json")
    local.parent.mkdir()
    local.write_text('{"model": "opus", "enabledPlugins": {"other@elsewhere": true}}', encoding="utf-8")
    market_file = ROOT / ".claude-plugin" / "marketplace.json"
    subprocess.run([sys.executable, ROOT / "tools/lib/stage_plugin.py", "disable-installed", market_file, tmp], check=True)
    written = json.loads(local.read_text(encoding="utf-8"))
    market = json.loads(market_file.read_text(encoding="utf-8"))
    ours = {f"{p['name']}@{market['name']}": False for p in market["plugins"]}
    check(written == {"model": "opus", "enabledPlugins": {"other@elsewhere": True, **ours}},
          f"stage_plugin.py disable-installed: unexpected settings {written}")

# The staged plugin is the repository without its top-level answer and output directories, and nothing
# else is missing: an exclude that matched at any depth left rules/knowledge/ and rules/reports/ out of
# every eval for three days (#445). Run over empty files with the names of the tracked ones.
tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\0")
tracked = [name for name in tracked if name]
LEFT_OUT = ("knowledge/", "samples/", "reports/", "generated/", "work/")
for script, extra in (("tools/eval-plugin.sh", "/evals/results"), ("tools/eval-outcomes.sh", "/evals"),
                      ("evals/review-recall/run.sh", "/evals")):
    text = (ROOT / script).read_text(encoding="utf-8")
    check(f'"$ROOT/tools/lib/stage_tree.sh" "$ROOT" "$STAGE" {extra}\n' in text,
          f"{script}: must stage the tree through tools/lib/stage_tree.sh with {extra} left out")
    with tempfile.TemporaryDirectory() as tmp:
        source, stage = Path(tmp, "source"), Path(tmp, "stage")
        stage.mkdir()
        for name in tracked + ["evals/results/run/scorecard.json", "work/state.json", "reports/a.md"]:
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        subprocess.run([host_shell.bash(), ROOT / "tools/lib/stage_tree.sh", source, stage, extra], check=True)
        staged = {p.relative_to(stage).as_posix() for p in stage.rglob("*") if p.is_file()}
        expected = {n for n in tracked if not n.startswith(LEFT_OUT + (extra[1:] + "/",))}
        check(staged == expected, f"{script}: the stage differs from the repository: "
              f"missing {sorted(expected - staged)[:5]}, extra {sorted(staged - expected)[:5]}")

if failures:
    print(f"FAIL: {len(failures)} of {checks} checks")
    for message in failures:
        print(f"  - {message}")
    sys.exit(1)
print(f"PASS: {checks} checks over {len(cases)} eval cases")
