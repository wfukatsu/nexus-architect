---
description: |
  Check the install, the environment and a project: plugins at a checkout's version and enabled,
  hooks guarded, Python packages, Node and the skill listing budget, the two knowledge bundles
  pinned and fresh, the project's registry and stores readable. Run it first when a command misbehaves.
argument-hint: '[project_dir] [--checkout=<path>]'
allowed-tools:
  - Bash(${CLAUDE_PLUGIN_ROOT}/tools/doctor.sh *)
  - 'Bash("${CLAUDE_PLUGIN_ROOT}/tools/doctor.sh" *)'
model: haiku
disable-model-invocation: true
---

# Doctor

**Usage:** `/architect:doctor [project_dir] [--checkout=<path>]`

Wraps `${CLAUDE_PLUGIN_ROOT}/tools/doctor.sh`, which prints one line per check — `ok`, `warn` or
`FAIL` with its detail — in up to seven sections, and exits 1 when anything failed.

## Desired Outcome

The user knows, in one screen, whether what they are about to run is what they think it is: the
installed plugins at the checkout's version and enabled (a session serves the installed copy, so
a newer checkout is the most common surprise), the optional parts of the environment that the
suites, the report, the SQL migration tools, diagram rendering and skill selection depend on, the hooks registered in the installed copy with
their scripts present and guarded, the ScalarDB and Kubernetes/Terraform knowledge bundles
populated, pinned and inside their `stale_after` dates, and the project's files in the shapes
the skills read.

## Execution

Run `"${CLAUDE_PLUGIN_ROOT}/tools/doctor.sh" <project_dir> [checkout=<path>]` — the project
directory when the user names one, otherwise the current directory when it holds
`work/pipeline-progress.json`, otherwise nothing (the repository and install checks still run).
`--checkout=<path>` becomes `checkout=<path>`: the checkout the install is compared against.
Without it the tool uses the current (or project) directory when that is a checkout of this
marketplace, else the copy it runs from — which under this command is the installed copy itself,
so the "a newer checkout exists" case cannot show; the `compared against` line says which, and
when the user is asking whether their checkout is newer than their install, ask for the path and
pass it. Pass `format=json` only when the user asks for machine-readable output.

| Section | Checks | A failure means |
|---------|--------|-----------------|
| repository | `marketplace.json` parses, the five plugins share one version, every registered skill has a `SKILL.md`, `hooks.json` names scripts that exist, `hooks/claim.sh` present and invoked by every hook script | The checkout is incomplete or mid-edit — run `bash tools/run-tests.sh` there |
| tools | `bash`, `git`, `python3` required; `gh`, `glab`, `claude`, `rtk` optional (warn); the Claude Code version against the one the toolkit's sub-agent model and hook behaviour was measured on (warn below v2.1.290); `claude`, `gh` and `git` at the versions Claude Ship's `/ship` and `/steward` need, and `CLAUDE_CODE_DISABLE_SHIP` (warn) | Install the missing tool; an optional one only limits backlog delivery, evals or condensed output; a Ship warning only withholds the `/steward` hand-off (`rules/delivery/claude-ship.md`) |
| environment | `python3` >= 3.9; each `requirements.txt` package installed for that `python3` at its pinned or minimum version; `node` >= 18 and `mmdc`; `skillListingBudgetFraction` in `~/.claude/settings.json` against the number of enabled plugins from other marketplaces | Warnings, never failures — the skills still run: `pip install -r requirements.txt` (without `sqlglot` the SQL migration suites SKIP locally and fail in CI), `npm install -g @mermaid-js/mermaid-cli`, or measure with `/skill-doctor` and set the budget to `0.02` (README § If you have many skills installed) |
| install | what the install is compared against; each `<plugin>@nexus-architect` in `~/.claude/plugins/installed_plugins.json`, its version against the checkout's, enabled in `~/.claude/settings.json` `enabledPlugins`; the installed copy's `hooks.json` registering the checkout's hooks with every script present | Warnings, never failures: update the plugin (`/plugin`), enable it, or point the run at the checkout with the plugin-directory option of the `claude` command |
| bundles | `knowledge/okf-scalardb-scalardl/okf` populated (the submodule) and its pin — tag or commit, date, each product's latest version; older than 180 days warns — `knowledge/okf-k8s-tf` present, no document past its `stale_after` | `tools/update-okf-bundle.sh ensure` / `update`; a stale document is `/architect:revise-knowledge` |
| project | `reports/` and `work/` present, the registry parses with object options, `options.claude_ship` a boolean and a known profile / depth, every phase status known, phases awaiting approval listed, the Open Questions store headed `ID`, the audit log, the learned rules (at `options.learned_rules_path` when set) and the claims parse, the engineering standards parse without conflicting entries (a conflict warns) | A hand edit broke a file the skills read; the detail names it |
| code intelligence | only when the registry's `target_path` exists: source files per language there, and for each language of 20 or more files the Claude Code code-intelligence plugin enabled (user or project settings) with its language server on `PATH`, or Serena MCP registered (`.mcp.json`, `~/.claude.json`, `~/.codex/config.toml`) | Warnings, never failures: without a provider the analysis skills match references as text and label them `text-matched` (`skills/common/code-intelligence.md`); the detail names the plugin to install |

After the summary line the tool prints `[onboarding & next steps]`: commands that fit the state it
found, not checks. Report the output as it is. When a section warns, say in one line what the user can do about it
(the table's last column); do not fix anything yourself — the doctor never writes.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:report-status | What the project is doing; the doctor is whether it can be read |
| /architect:update-knowledge | Fetches the bundle the doctor found empty |
| /architect:revise-knowledge | Re-verifies the bundle documents the doctor found past their date |
