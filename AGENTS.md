# AGENTS.md

The one entry document for every runtime that drives this repository: Claude Code (as five
plugins with slash commands), Codex (reading this file at the repository root) and Omnigent (a
generic orchestrator, through `tools/omnigent/load-skill.sh`). All three run the same
`skills/**/SKILL.md` files; only the translation in § Runtimes differs.

## What This Is

A five-plugin system-architecture toolkit:

- **nexus** — the one entry point: `/nexus:start` asks by selection what the work is for and how deep each area goes, has the plan approved, then runs the other plugins' skills in order
- **product** — product direction: a validation-driven, dialogue-based pipeline from product vision to SLA/NFR; hands off to architect
- **architect** — system architecture for legacy refactoring, greenfield design and consulting deliverables
- **scalardb** — ScalarDB application development toolkit
- **infra** — multi-cloud (AWS / Azure / GCP) × four-environment (local / test / staging / production) infrastructure: design, implementation and review of Terraform / Kubernetes / GitOps, grounded in the vendored OKF `okf-k8s-tf` bundle

Commands are `/nexus:start`, `/product:<name>`, `/architect:<name>`, `/scalardb:<name>`,
`/infra:<name>`. Entry points: `/nexus:start` (any goal, chosen by selection), `/product:start` (product direction), `/architect:start` (interactive analysis/design),
`/architect:pipeline` (automated), `/infra:start` (infrastructure). Every command with its model,
prerequisites and flags is `docs/skill-reference.md` (`_ja` for Japanese); what each group does and
how the pipelines connect is `docs/pipeline-map.md`. Both are read on demand, never imported here.

## Runtimes

**Claude Code** installs the five plugins from `.claude-plugin/marketplace.json`; a registered
skill is a slash command, `hooks/hooks.json` fires automatically, and a skill's `model` /
`allowed-tools` apply as `docs/skill-authoring.md` measures. `CLAUDE.md` is a stub holding `@AGENTS.md`, so
this file is read once on every version; edit this file, never the stub.

**Codex** reads this file at the repository root and truncates it silently past
`project_doc_max_bytes` (32 KiB by default) — `tools/docs_consistency.test.py` keeps it under
that, and `docs/codex-usage.md` says how to raise the budget. It has no `@` imports, no plugins
and no hooks: everything it needs is below.

**Omnigent** calls the loader, which resolves a command to its file, prints a translation
preamble and emits the body with `${CLAUDE_PLUGIN_ROOT}` expanded to the absolute root (`bash
tools/omnigent/load-skill.sh architect:investigate`; `--list` enumerates; see
`tools/omnigent/README.md`). Kiro, Copilot and Cursor: `docs/runtimes-assessment.md`, unmeasured.

**Command → file.** The directory `.claude-plugin/marketplace.json` registers for the command, plus
`SKILL.md`: `python3 tools/lib/skill_paths.py resolve <plugin> <name>` prints it. `/architect:<name>`
→ `skills/architect/<stage>/<name>/`, `/scalardb:<name>` → `skills/scalardb/<name>/` (a bare `<name>`
is one of these two), `/product:<name>` → `skills/product/<name>/`, `/infra:<name>` →
`skills/infra/<name>/`, `/nexus:<name>` → `skills/nexus/<name>/` (prefix required). The migration routers read nested sub-skills by path
(`skills/architect/migration/migrate-oracle/migrate-oracle-to-scalardb/SKILL.md`); they are not commands. A skill
that does not exist is reported as unavailable, with the closest documented fallback. Outputs
go to `reports/`, `generated/` and `work/` of the project being worked on; `${CLAUDE_PLUGIN_ROOT}`
and the `@rules/…` notation are the repository root (`Shared files:` line in each skill). Legacy
path spellings and the migration tree's `.claude/configuration/` compatibility paths are
translated in `docs/codex-usage.md` § Runtime Paths.

**Skill vocabulary.** Skill bodies name Claude Code tools. Translate:

| In a skill | Claude Code | Codex | Omnigent |
|------------|-------------|-------|----------|
| `Read`, `Write`, `Edit` (`MultiEdit`) | the tools | `sed`/`cat`/`rg`; `apply_patch` | `sys_os_read`, `sys_os_write`, `sys_os_edit` |
| `Bash`, `Grep`, `Glob`, `LS` | the tools | shell, `rg`, `rg --files`/`find`, `ls` | `sys_os_shell` |
| `WebFetch` / `WebSearch` | the tools | web access, Context7 or `curl` when approved | orchestrator web capability |
| `AskUserQuestion` | the tool (harness appends "Other") | numbered list + an explicit "or type your own answer" line; wait; an answer matching no number is free text, recorded verbatim | the same, surfaced through the orchestrator's human gate; `--auto` picks the documented default and records the question `unasked` |
| `Agent(...)` with `model`, `run_in_background` | the tool; `model` on every call (`skills/common/sub-agent-patterns.md`) | run the prompt bodies in sequence in the main thread unless the user asks for sub-agents | sequential in one worker, or orchestrator dispatch; composite scores computed after all results are in |
| `Skill` | the tool | open the named `SKILL.md` and follow it | the loader |
| `model:` frontmatter, `disable-model-invocation`, `allowed-tools` | honoured as measured | ignored — choose an equivalent session model (opus: architecture, strategy, risk; sonnet: analysis, generation, reviews; haiku: templating) | ignore, or map the tier per dispatch |
| report hooks | fire on Write/Edit under `reports/` | run by hand after write: `hooks/validate-frontmatter.sh`, `validate-mermaid.sh`, `validate-security-masking.sh <file>`; non-zero means fix | the same |
| gate verdict hook | refuses a push, PR/MR create or merge on a FAIL verdict | before each of those: `hooks/block-on-gate-fail.sh <project>`; non-zero means stop | the same |
| `PHASE_*` audit events | the token-usage hook | after each registry stamp: `tools/lib/audit_log.py <project> PHASE_STARTED|PHASE_COMPLETED phase=<name>` | the same |
| `work/token-usage.json` | written by the token-usage hook | never written: `report-token-cost`, `estimate-token-cost` and `report-status` find no actuals and say so — do not invent figures | the same |
| code intelligence (`skills/common/code-intelligence.md`) | the `LSP` tool where the language's plugin is installed, Serena MCP where configured, else Grep and Read | `rg` and targeted reads, Serena MCP where configured; nothing depends on either | the same |
| named agent types (`subagent_type: "Explore"`, `"general-purpose"`, `architect:design-reviewer`) | the built-in or plugin agent | the same prompt in the main thread, read-only where the type is | orchestrator dispatch, or the same |
| `/ship`, `/steward` | user-typed; a skill only prints the hand-off | absent; hosted Ship still acts on the PR | the same |
| `TodoWrite`, `ExitPlanMode` | the tools | a local todo file if needed; ignore | ignore |

`/architect:pipeline` is non-interactive on every runtime: a question a phase would ask is
recorded `unasked` (`rules/reports/open-questions.md` §5). Under Claude Code each phase is a sub-agent on
the manifest's `model`; elsewhere run the phases in manifest order on the session model.

## Repository Mechanics

This repo is not an application — it is a **plugin marketplace** whose product is a corpus of
skill instruction files (each registered as a command, plus the ten nested migration sub-skills).
There is no build step. The authoring rules, with the measurements behind them, are
`docs/skill-authoring.md`. In brief:

- **Packaging.** `.claude-plugin/marketplace.json` defines the five plugins, each with its version, and lists the skill directories it ships. Adding a skill is `skills/<plugin>/…/<name>/SKILL.md` (an architect skill inside its stage folder, `docs/pipeline-map.md` § Where a Skill Lives) **and** its path in the plugin's `skills` array, then the counts and lists that name it — the checklist is `.claude/skills/add-skill/SKILL.md` (`/add-skill` under Claude Code). Only the migration sub-skills stay unregistered, by design.
- **Anatomy.** One self-contained `SKILL.md` per skill, under 500 lines (a step's template or long example goes in `reference/` beside it), with frontmatter `description` (≤ 300 characters, no flags), `argument-hint` when it takes arguments (restated in the body), `model`, and where needed `disable-model-invocation` / `allowed-tools`. No `name` key, no key Claude Code does not document. Body: Desired Outcome → Decision Criteria → Prerequisites → steps, opening with the `Shared files:` line when it cites `@rules/…`-style paths. English only; `output_language` governs generated reports, never the skills.
- **Hooks** (`hooks/hooks.json`; fire automatically under Claude Code, never bypass). `block-on-gate-fail.sh` before a Bash `git push`, PR/MR create or merge, refusing it while the pipeline project's `quality-gate.json` says FAIL; `validate-mermaid.sh` on every Write/Edit of Markdown; `validate-frontmatter.sh` (frontmatter/ELI5) and `validate-security-masking.sh` (secrets) on `reports/**` inside a pipeline project (one with `work/pipeline-progress.json` above the file); `record_token_usage.py` after Write/Edit/Agent, after `tools/lib/phase_stamp.py` and at Stop/SubagentStop, appending to `work/token-usage.json` (`rules/delivery/token-pricing.md`) and the `PHASE_*` events of `work/audit/events.jsonl` (`skills/common/progress-registry.md` § Audit Log; skills append the gate, question, decision and PR events through `tools/lib/audit_log.py`). `record_review_dimension.py` at the SubagentStop of `architect:design-reviewer` saves its findings for `tools/lib/review_assemble.py`. Every enabled plugin loads its own copy, so `hooks/claim.sh` lets one copy per `tool_use_id` act — keep that guard in any hook you add. Hook mode exits 2 (fed back for self-correction); CLI mode with file arguments exits 1.
- **Tests.** No unit-test framework; each suite is an executable contract that exits 1 on failure. `bash tools/run-tests.sh` runs them all (`-v` streams, a substring selects); it discovers any `*.test.py` / `*.test.sh`. Run it before calling a change done and show its summary line — a commit or pull request says how it was verified, or that it was not; under Claude Code a Stop hook (`.claude/hooks/contracts-on-stop.sh`) runs it when sources changed. The SQL migration suites print SKIP without `sqlglot` — put a venv with `requirements.txt` on `PATH`, since CI fails where a local run skips. `.github/workflows/contracts.yml` runs the same on every push and pull request, then `claude plugin validate . --strict` and `tools/validate-skill-folders.sh` (the same check over every folder of skills) on a pinned version (which do not catch unknown frontmatter keys — the suites own those). What each suite guards is `docs/test-suites.md`; a new suite gets its row in the same commit, or `tools/docs_consistency.test.py` fails. Behavioural evals (`evals/`, `tools/eval-plugin.sh <plugin>`) cost money and run on demand when a `description` changes; outcome evals (`tools/eval-outcomes.sh run|grade`) score what a run produced. Not in the runner: `samples/scalardb-transaction-tests/` (`./gradlew integrationTest`, after a ScalarDB bump). The weekly `refresh-okf-k8s-tf.yml` workflow is not a gate: it collects the k8s-tf bundle's public upstream and opens a pull request; revising the documents is `/architect:revise-knowledge`.
- **Release.** Git-flow by hand, all five plugins on one version number. The steps are `.claude/skills/release/SKILL.md` (`/release` under Claude Code; other runtimes open the file and follow it).

## Pipelines

Phase order, declared outputs, `model`, `id_prefix` and `conditions` are data, not prose:
`skills/common/skill-dependencies.yaml` (architect) and
`skills/product/common/skill-dependencies.yaml` (product). `docs/pipeline-map.md` holds what the
manifests do not: the command groups and their counts, the manual extension tier
(`EXTENSION_PHASES` in `tools/lib/pipeline_status_data.py`), the codegen follow-on order, the
product → architect handoff and the infra ↔ architect boundary. Read it before adding, moving or
regrouping a skill. What holds everywhere:

- **Two pipelines, one project directory.** Product and architect share `work/pipeline-progress.json`,
  `work/traceability.json` and `work/context.md`, so **every write to them is additive**: never
  re-register the registry, drop another manifest's entry, reset another pipeline's `options`,
  write a second traceability file or overwrite `context.md`. Stamp `"plugin": "product"|"architect"`
  on every phase entry — four phase names exist in both manifests, and the second pipeline to
  reach one writes `<plugin>:<phase>` beside the first one's entry
  (`skills/common/progress-registry.md` § One Registry, Two Pipelines; `docs/design.md` §1).
- **`/architect:pipeline` is non-interactive and core-only.** It runs the manifest's phases, narrowed
  by `--profile` / `--depth`; the extension tier, Backlog Delivery, Database Migration and the
  utilities are invoked individually.
- **`/product:adapt-change` reports architect nodes in its blast radius and stops**; it never
  re-runs an architect skill (`docs/design.md` §7.5).
- **Backlog Delivery writes merge-bound code into the project's real source tree**, never
  `generated/`, and stops at every human gate. `/infra:implement` does the same for the real
  infrastructure repository.
- **The infra plugin is outside both pipelines** — no manifest, not a phase, not on the dashboard.
- **`/nexus:start` is above the pipelines, not a third one.** It writes `work/workflow-plan.json`
  (`tools/lib/workflow_plan.py` over `skills/common/workflow-goals.json`) and starts each stage's own
  skill; the two `start` skills read an approved plan in place of their scoping questions. A skill
  that runs only when typed is handed to the user as a command.

## Model Assignment

**opus** for architecture decisions, tradeoffs, risk and strategy; **sonnet** for standard
analysis, generation, reviews and implementation; **haiku** for templating, status checks and
simple transforms. The per-skill tier is data: the two manifests for pipeline phases, each
SKILL.md's `model` for everything else. Where the assignment takes effect is measured in
`docs/skill-authoring.md` § Where `model` takes effect; two rules follow, enforced by
`skills/common/subagent-model.test.py`:

- **Every sub-agent call names its `model`**, the calling skill's own tier unless it says otherwise.
- **`/architect:pipeline` runs every phase as a sub-agent on the manifest's `model`**, never inline, in the foreground, three phases at a time.

`/architect:start` and `/product:start` declare `model: inherit` (dialogue-driven phases inline on
the session's model, every other phase a sub-agent on its manifest model). No phase declares
`effort`.

## Output Conventions

All outputs are git-ignored in the project being worked on: `reports/` (analysis and design
documents), `generated/` (code per service), `work/` (pipeline state, intermediate files). Naming
and frontmatter: `rules/reports/output-conventions.md`. Report prose follows the project's
`options.output_language` (`en` default, or `ja`); frontmatter keys, Mermaid node IDs, skills and
rules stay English. Files are kebab-case with YAML frontmatter carrying `schema_version`, every
diagram is Mermaid, and each step writes its file on completion. An unknown a skill cannot resolve
is asked, not written as `TBD` (`rules/reports/open-questions.md`). The other house rules — ELI5,
dependency versions, the two knowledge bundles, API contract, quality gate — are one line each in
`docs/rules-index.md` § House Rules in Brief.

## Tool Priority

By the question, not by a fixed rank (`skills/common/code-intelligence.md`): Glob/Grep and Read for
text facts and small modules; a structural provider — the Claude Code `LSP` tool, or Serena MCP —
for resolved references, implementations and call hierarchy; a sub-agent for sweeps over many files.

## Rules & References

Read on demand when the condition applies, never as a set: a SKILL.md names the rule it needs, and
ScalarDB rules stay unread for non-ScalarDB work. `docs/rules-index.md` lists every rule and
reference with its condition; under Claude Code `.claude/rules/` loads the pointer for the files
being edited. By area:

| Editing or deciding | Read |
|---------------------|------|
| A SKILL.md, its frontmatter, hooks or model tier | `docs/skill-authoring.md` |
| Anything a suite guards, or a new suite | `docs/test-suites.md` |
| The handoff or `adapt-change` | `docs/design.md` §1, §7 |
| A `/product:*` skill | the one file under `rules/product/` its SKILL.md names |
| A `/infra:*` skill, or any infrastructure decision | `rules/knowledge/okf-k8s-tf-bundle.md`, `rules/infra/*.md`, `docs/infrastructure.md` |
| Any ScalarDB / ScalarDL / Saga decision | `rules/knowledge/okf-knowledge-bundle.md` first, then the `rules/scalardb/*.md` the index names |
| An API surface, API code or contract tests | `rules/api/*.md` |
| What a skill emits under `reports/` | `rules/reports/`: `output-conventions.md`, `eli5-summary.md`, `open-questions.md` |
| Merge-bound or generated code, or a pinned version | `rules/delivery/`: `tdd-workflow.md`, `ai-code-quality-gate.md`, `dependency-versions.md` |
| Phases, sub-agents, the progress registry | `skills/common/sub-agent-patterns.md`, `skills/common/progress-registry.md` |
