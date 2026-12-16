# Skill Authoring

Contributor reference for writing and changing `skills/**/SKILL.md`. `AGENTS.md` § Repository
Mechanics states the rules; this page holds the measurements and history behind them, read on
demand. Every measurement names the Claude Code version it was taken on — re-measure before
relying on one after an upgrade.

## Anatomy of a skill

Each skill is a single self-contained `SKILL.md` in its own directory under `skills/<plugin>/`
(`docs/pipeline-map.md` § Where a Skill Lives), with YAML frontmatter and a body in
the house structure: Desired Outcome → Decision Criteria → Prerequisites table → steps. The body
references shared knowledge via `@rules/...`, `@templates/...`, `@skills/common/...` and `@docs/...`
paths. That notation is this repository's, not Claude Code's: `@` imports work in CLAUDE.md only, so
in a SKILL.md it is plain text, and an installed skill runs with the user's project as its working
directory. Every SKILL.md that uses the notation therefore opens with the `Shared files:` line that
anchors it to `${CLAUDE_PLUGIN_ROOT}`:

```
Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.
```

`tools/docs_consistency.test.py` checks the line is there and that every cited file exists.

All SKILL.md prose, rules and embedded prompts are **English**; the per-project `output_language`
governs generated report content only.

A skill that is a phase outside the pipeline manifests — the extension tier, `EXTENSION_PHASES` in
`tools/lib/pipeline_status_data.py` — carries a `## Progress Registry` section telling it to record
its own `in_progress` and `completed` in `work/pipeline-progress.json`
(`skills/common/progress-registry.md` § The `in_progress` Contract). The orchestrators stamp the
manifest phases; nobody stamps a skill invoked on its own, and the dashboard, the token ledger and
the audit log read nothing else. `tools/lib/pipeline_status_data.test.py` checks the section is there.

### Frontmatter keys

| Key | Rule | Why |
|-----|------|-----|
| `description` | What the skill does and when to use it, ≤ 300 characters. No flags or usage notes | This is the text the model matches a request on. The listing that carries every skill's description is capped at 1 % of the context window; past the cap Claude Code drops descriptions, least-used skills first. On a machine with about 300 skills from other plugins, 54 of this toolkit's 95 listed skills had lost theirs — every `/scalardb:*` and `/infra:*` skill among them (`/skill-doctor`, v2.1.294). The test sums all descriptions against a listing budget, and separately the ones the model sees: a skill with `disable-model-invocation: true` is left out of the model's listing altogether, so only the others compete for the cap. Keep a description to what the skill does in concrete words and when to use it — the request it answers, or the skill it follows when that is what tells it apart. No filler ("used as one perspective within…"), no capitalised warnings, no Markdown |
| `argument-hint` | Present when the skill takes an argument or a flag of its own; a skill that takes none has no hint and an empty signature in the catalogue (`tools/docs_consistency.test.py` checks the two agree). The argument signature (`'[target_path] [--auto]'`), repeated in the body — a `**Usage:**` line or the invocation code block (`tools/docs_consistency.test.py` checks the body states it) | `argument-hint` is an autocomplete hint, not part of the skill's content |
| `model` | `opus` \| `sonnet` \| `haiku`, or `inherit` on the two interactive orchestrators | See § Where `model` takes effect |
| `disable-model-invocation: true` | On skills that run only when explicitly called | |
| `allowed-tools` | On the nine skills whose whole job is one bundled script (status dashboards, the two report builders, `update-knowledge`, `infra:start`, `investigate-db-design`). Each entry names that one script under `${CLAUDE_PLUGIN_ROOT}` (which expands here), in a quoted and an unquoted spelling, because a quoted path is a different command from an unquoted one | Measured on v2.1.294: it holds when the user types the slash command, and not reliably when a model invokes the skill — 0 of 3 in the main session, 3 of 5 inside a sub-agent. So it does nothing for the pipeline's phases, and a non-interactive run still needs its permissions from whoever starts it. Skills that connect to a database, generate code or fetch from the network are left to ask |

There is deliberately **no `name`**: the directory names the skill. On a plugin skill `name`
additionally registers the bare command (`/start` beside `/architect:start` — measured on
v2.1.294), and eight names are shared between plugins, `start` by three, so the alias would go to
whichever plugin loaded first. The Agent Skills specification asks for the field; the Codex and
omnigent runtimes resolve skills by path and do not need it. The test rejects it.

A registered skill is a slash command by default; there is no key to opt in (`user-invocable`
exists only to opt *out* with `false`). The test rejects any frontmatter key outside the set Claude
Code documents — an unrecognised key is silently ignored at load time, which is how
`user_invocable` survived on 116 skills while doing nothing.

### Size

A SKILL.md is loaded whole when the skill runs, so it stays under 500 lines: what one step alone
needs — a file template, a display format, a long code example — goes in a `reference/` file beside
it that the step says to read. What must not be skipped (the order of steps, stop conditions,
exception rules) stays in the body. The test enforces the ceiling. `design-aggregate` was the one
exemption until its manifest shape, catalog shape and document template moved to
`skills/architect/design/design-aggregate/reference/`, which is the pattern to follow: the step that writes a file
names the reference file that gives its shape, and the judgment rules the validator cannot check
stay in the body.

### Wording

An instruction is stated with its reason, not shouted. A capitalised MUST, NEVER, ALWAYS, EVERY,
EXACTLY, IMPORTANT or MANDATORY, a "Do NOT", or an `Evaluate ONLY`-style verb is a second,
uncalibrated effort signal: a current model follows the plain sentence and over-applies the loud
one (claude.dev/blog/unhobbling-agent-harnesses, read 2026-12-11; the same article's other
anti-patterns — scripted reasoning, verification rituals, mandatory delegation — are the reason a
skill gives a goal and a completion check rather than "think step by step" or "double-check").
`tools/docs_consistency.test.py` checks the wording in every SKILL.md, every rule outside `rules/product/` and `rules/infra/` and
every sub-agent prompt, including a prompt written inside an `Agent(` code fence. Other code
fences and the output templates a skill fills in are not instructions and are exempt; severity
labels such as `CRITICAL` and table cells such as `NOT SUPPORTED` are data.

### Registration

`.claude-plugin/marketplace.json` lists the skill directories each plugin ships. Adding a skill is
two edits: create the skill's directory with its `SKILL.md` under the plugin's folder (an architect
skill inside its stage folder) **and** register that path in the plugin's `skills` array. The last
directory names the command; the folders above it are not commands, and nothing resolves a skill
by a path pattern: tools and other runtimes ask `tools/lib/skill_paths.py`, which reads the array.
An unregistered SKILL.md will not surface as a slash command. The one deliberate exception is the
ten migration sub-skills nested under `skills/architect/migration/migrate-{oracle,mysql,postgresql}/`: the parent router
reads them by `${CLAUDE_PLUGIN_ROOT}/skills/...` path, so leaving them unregistered is intentional
there and a bug anywhere else.

## Where `model` takes effect

Measured on Claude Code v2.1.293–294 (issue #52). A skill's `model` applies when the user types its
slash command, for that turn. It does **not** apply when another skill invokes it in the same turn —
the phase then runs on the invoking skill's model — and it does not apply inside a sub-agent, which
runs on the `model` passed on the call or, with none, on the user's sub-agent default. Two rules
follow, and `skills/common/subagent-model.test.py` enforces both:

- **Every sub-agent call names its `model`**, the calling skill's own tier unless it says otherwise
  (`skills/common/sub-agent-patterns.md` § Always pass `model`).
- **`/architect:pipeline` runs every phase as a sub-agent on the manifest's `model`**, never inline
  (`skills/architect/entry/pipeline/SKILL.md` § Phase Execution). The price is that a phase cannot ask the user:
  what it would have asked is recorded `unasked` in the Open Questions store. Phase calls pass
  `run_in_background: false` and tell the phase to do the same for its own sub-agents: a
  non-interactive run otherwise launches parallel calls in the background and loses the ones still
  running when a turn ends. A parallel group goes out three phases at a time, because Claude Code
  runs 20 sub-agents at once and counts the ones each phase spawns. And no phase output is a Markdown
  file named `report*`, `summary*` or `findings*`: a sub-agent's Write of one is refused.

**The interactive orchestrators declare `model: inherit`.** `/architect:start` and `/product:start`
run dialogue-driven phases inline, because only the main conversation can ask the user, and an
inline phase runs on what the conversation runs on — a tier on the orchestrator would be the tier of
every one of them. Inline phases therefore run on the session's model (the orchestrators suggest
`/model opus` when it is smaller); `/architect:start` sends every phase that is not dialogue-driven
to a sub-agent on its manifest model and then asks the user what that phase could not, and
`/product:start --auto` does the same for all of its phases. In an interactive session those
sub-agents run in the background whatever the skill asks — on v2.1.295 the main session's Agent tool
has no `run_in_background` parameter, and all 21 phase calls of a full `/architect:start` run were
launched that way — so both orchestrators say what to do then: end the turn, resume on the
completion notice, and settle a phase's questions before starting what depends on it.

**`effort` behaves as `model` does, and no phase sets it.** Measured on v2.1.294, reading the level
each request actually ran at from the transcript: a skill's `effort` applies when the user types its
command; it does not apply when a model invokes the skill, in the main session or inside a
sub-agent; an `effort` passed on the Agent call does apply. So a per-phase level would have to live
in the manifest and be passed on the call, exactly as `model` is. None is declared: every phase of
the full runs completed at the session's level, and nothing observed gives a reason to raise or
lower one. (`${CLAUDE_EFFORT}` in a skill body prints the skill's declared value even when it is
not in effect — do not use it to check.)

### Tier criteria per plugin

The **architect** tiers are the manifest's (`skills/common/skill-dependencies.yaml`); the
extension-tier and utility skills carry theirs in frontmatter. The **product** plugin follows the
same tiers in its own manifest (`skills/product/common/skill-dependencies.yaml`): opus for
strategy and judgment, sonnet for structured generation, `inherit` for `start`, and haiku for
`report-status` — the one product skill the manifest does not list, since it is not a phase. The
**infra** plugin has no manifest — a router plus three modes — so every `model` lives in its own
frontmatter: opus for `design` and `review`, sonnet for `implement` and `start`. Its criterion
differs from the tiers above and is stated in `skills/infra/start/SKILL.md` § Model Policy: how
hard the error is to undo, times how many tokens it generates. Design and review emit little and
cost much when wrong; implementation emits the most and is held by written conventions plus
verification commands.

## Plugin agents

The architect plugin ships one custom agent, `skills/common/agents/design-reviewer.md`, listed in
the plugin's `agents` array in `.claude-plugin/marketplace.json`; the dimension reviewers of the
seven design-review skills spawn it as `architect:design-reviewer`. Its `tools` are Read, Grep and
Glob, so a reviewer cannot write: the skill that spawned it writes the report. Measured on Claude
Code v2.1.345 with a one-agent probe plugin: spawned from inside a `general-purpose` sub-agent
(the position a review phase's reviewers are in under `/architect:pipeline`), the agent listed
exactly those three tools and could not create a file. The same holds for the released plugin,
loaded through this marketplace's own entry with no `plugin.json` (v0.75.0, measured the same
way): `claude plugin details` lists the agent under architect and under none of the other three
plugins. The review skills still say to repeat the call with `general-purpose` when the type is
not registered, for runtimes without plugin agents.

An agent file goes anywhere but a root `agents/` directory. The five plugins share one source
root, and a plugin entry that lists no `agents` scans the default directory, so a file there would
register once per plugin. `skills/common/subagent-model.test.py` checks that every plugin agent
type a skill spawns is registered, that a reviewer's tools are read-only and that no root
`agents/` directory exists.

## Hooks: one copy per enabled plugin

`hooks/hooks.json` is loaded by every enabled plugin, because the five plugins share one source
root, and Claude Code keeps a plugin's copy of a handler separate: unguarded, one Write ran each
hook four times and the model read the same error four times. `hooks/claim.sh` (and its Python half
in `record_token_usage.py`) lets exactly one copy per `tool_use_id` do the work. Keep that guard in
any hook you add.

`validate-frontmatter.sh` is filtered to `reports/` by the handler's `if` (one handler per tool —
an `if` rule matches one tool's calls) and is inert outside a pipeline project: with no
`work/pipeline-progress.json` at or above the file, as the recorder is, because the plugins are
enabled per user and `reports/` is a common directory name (issue #60). In hook mode a failure
exits 2 (feeds the error back for self-correction); the same scripts exit 1 when run from the CLI
with file-path arguments. Besides the frontmatter it checks the plain-language `## ELI5` section
of `rules/reports/eli5-summary.md`: required when `options.eli5` of the project's progress file (default
`technical`) and the skill list in `tools/lib/report_audience.py` say so, never on an ADR
(`decided_at`) or a document declaring `eli5: false`. `record_token_usage.py` runs after Write/Edit/Agent, and after the Bash
call that runs `tools/lib/phase_stamp.py`, in the background (`async`) and, waiting, at Stop/SubagentStop — `claude -p` kills a background hook at teardown, and
the turn-end firing is the one that flushes the pending bucket.

`record_review_dimension.py` runs at the `SubagentStop` of `architect:design-reviewer` and saves the
dimension it returned under `work/review-dimensions/`, for `tools/lib/review_assemble.py`.

`block-on-gate-fail.sh` is the one `PreToolUse` hook. It runs before every Bash call and stands down
before parsing anything unless the event mentions a push or a PR/MR; then it refuses `git push` (not
`--dry-run`), `gh pr create|merge`, `glab mr create|merge` and the `gh api` / `glab api` calls that
open or merge one, with exit 2 while a pipeline project has a
`reports/09_verification/quality-gate.json` whose verdict is FAIL. Every simple command of the line
is judged — after `;`, `&&`, a pipe, inside `bash -c '…'` or `eval`, behind a path or a wrapper such
as `env` or `timeout` — and the project is looked up for each hand-off's own directory (`cd X &&`,
`git -C X`) as well as for the working directory, at or above it, or above the main checkout from a
git worktree. Without `python3` a command that looks like a hand-off passes with a warning that the
verdict was not checked. Issues delivered in their own worktrees share `reports/`, so the
hook reads the item a hand-off belongs to from `reports/backlog/claims.json` (the active claim whose
worktree or branch is that checkout) and holds it to `quality-gate-<item>.json`; the shared file
decides when there is no claim or no per-item verdict, and its FAIL is set aside only when it names a
different item (measured in #355: with one file, a failing item was pushed once another item's gate
had passed). No pipeline project, no verdict
file, an unreadable one, PASS or CONDITIONAL: silent. One blocking copy is enough to refuse the call,
so the `claim.sh` guard holds here too. It reads the command text, so a push made by a script the
command runs is not seen, and the verdict file is per project, not per item: a FAIL left by another
item holds this one until the gate runs again.

**What the validators do not see.** They match Write and Edit. A report written by a script or a
shell redirection (`tools/build-report.py`, `> reports/x.md`) reaches no `PostToolUse` matcher and
is not checked. A skill that writes Markdown under `reports/` through Bash runs the three
validators on the file itself afterwards, in CLI mode (`hooks/validate-frontmatter.sh <file>`,
`validate-mermaid.sh`, `validate-security-masking.sh`; non-zero means fix) — the same thing a
runtime without hooks does (`AGENTS.md` § Runtimes). The consolidated report is checked by
`/architect:review-report` instead.

**The ledger is never discarded.** The recorder reads each transcript up to its last complete
line, so a line still being written is counted at the next firing. A `token-usage.json` that
does not parse is moved to `token-usage.json.bad-<stamp>`, and the new ledger carries a warning
naming it and starts at the end of each transcript rather than re-reading the session into the
phase that happens to be running.

## What a rule file holds

A file under `rules/` holds rules: what to do, what holds, and the one reason that decides an edge
case. How a rule was found does not go in it. The run that exposed a defect, the date something
was confirmed, an issue number and a revision's history belong in the commit, the changelog, an
Issue, or the result files of the sample that measures the behaviour. A claim that rests on a
measurement carries one pointer to it: a probe id (`tools/lib/probe_citations.py` ties those to
the samples), a version ("confirmed on the 3.20.2 release"), or a bundle path. A skill reads the
whole rule on every run, so narration is paid for each time and hides the rule beside it.
`tools/docs_consistency.test.py` refuses a rule line that carries an issue number in parentheses
or a dated "confirmed / recorded / seen on" remark.

A suite that guards a rule asserts the rule: a key term, a table row, a value. A check that pins a
sentence of narration makes the narration impossible to remove, and is rewritten when found.

## Checks that own these rules

`tools/docs_consistency.test.py` (frontmatter keys, description length and listing budget, the
`Shared files:` anchor and every `@`-path, the 500-line ceiling, `allowed-tools` entries,
`argument-hint` restated in the body), `skills/common/subagent-model.test.py` (every sub-agent call
names `model`), `hooks/hooks.test.py` (the matchers and the once-per-call guard). The per-suite
reference is `docs/test-suites.md`.

Three things to know before a change that looks unrelated fails:

- **A push to a feature branch runs no CI.** `contracts.yml` runs on pushes to `main`, on pull
  requests and on `workflow_dispatch`; open the pull request, or start the workflow by hand on
  the branch (`gh workflow run contracts.yml --ref <branch>`), before trusting a green tree.
  Its actions are pinned to commit SHAs with the tag in a trailing comment — raise both together.

- **`AGENTS.md` stays short.** Since 0.74.2 it is about 160 lines and 15 KB, under a 200-line
  ceiling and Codex's 32 KiB `project_doc_max_bytes`, both of which `tools/docs_consistency.test.py`
  enforces. A new command, rule row or runtime translation goes in the page the entry document
  points at — `docs/pipeline-map.md`, `docs/rules-index.md`, a rule — never in `AGENTS.md` itself.
- **`claude plugin validate . --strict` is judged on the pinned version.** CI runs it on Claude
  Code 2.1.345 (`CLAUDE_CODE_VERSION` in `.github/workflows/contracts.yml`), raised from 2.1.293 in
  0.75.2 together with the fix for the warning the newer versions added: `${CLAUDE_PLUGIN_ROOT}` is
  quoted in every command of `hooks/hooks.json`, which `hooks/hooks.test.py` keeps. A newer local
  Claude Code may add warnings `--strict` turns into failures on an unchanged tree; reproduce CI
  with `npx --yes "@anthropic-ai/claude-code@2.1.345" plugin validate . --strict`, and resolve
  newer warnings in the change that raises the pin, not in an unrelated one.
- **A report check that cannot run fails.** `validate-security-masking.sh` exits non-zero, under
  the message "SECURITY MASKING CHECK DID NOT RUN", when `python3` is missing or the scanner
  crashes — a report nobody scanned is not a report that passed. The hooks fire on Write and Edit
  only, so a report a tool writes from the shell is scanned by the tool: `tools/build-report.py`
  runs the same scanner on the compiled report and writes nothing when it finds a secret. A new
  tool that writes under `reports/` from the shell does the same.
