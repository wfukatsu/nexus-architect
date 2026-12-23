# Independent review and analysis with multiple agents

[日本語ガイド](orchestration_ja.md)

`/nexus:orchestrate` reviews existing Architect reports or assigns six analysis phases to Orca workers.
`/nexus:start`, `/architect:pipeline`, standalone Codex and Claude Code sessions and the Omnigent
loader keep their existing behaviour. No provider discovery runs on those paths.

## Run the analysis profile

Use the [local Orca setup](#local-orca) below. From the coordinator worktree, preview a Git project
outside that tree. Use absolute paths to the runner and project.

```bash
python3 "$runner" analysis "$project" --via=orca --lang=ja
```

The equivalent skill command is `/nexus:orchestrate analysis /path/to/app --via=orca --lang=ja`.
English is the default. The scope is the Architect manifest's `analysis` profile at minimal depth.
Each row waits for every phase in the preceding row to pass.

| Batch | Phase and default agent |
|---|---|
| 1 | `investigate` → Codex |
| 2 | `analyze` → Claude Code |
| 3 | `evaluate-mmi` → Codex, `evaluate-ddd` → Claude Code |
| 4 | `integrate-evaluations` → Antigravity, `map-domains` → Claude Code |

Override a route with `--assign=analyze:codex`. Repeat once per changed phase, choosing
`claude`, `codex` or `antigravity`. Check the preview and cost before repeating the **same**
command with `--approve=<approval>`. Changing the files, instructions, language, routing,
coordinator or timeout invalidates approval. The default timeout is 900 seconds per operation.

**Analysis shares source.** Each worker gets the supported Git-tracked working files listed in
`files` (up to 1 MiB of UTF-8 text), the phase skill with bundled references and the reports
from completed batches. The allowlist in `tools/orchestration/analysis.py` covers source and
selected build and configuration files. Hidden paths, generated outputs, untracked files and
common credential filenames are excluded. Detected secret lines are replaced and listed in
`redactions`. Check the actual source before approval. Detection is incomplete and even
redacted code can be confidential. The shared Orca host must be trusted.

The coordinator validates each phase's declared reports before publishing them to
`work/orchestration/<id>/output/reports/`. Its own registry, context and audit trail live in
`output/work/`. Existing project reports, gates and registries stay untouched. Use
`status "$project" --run=<id>` to see task and dispatch IDs, or pass the output directory
as the project to `review`. Retry a settled failure with the approved analysis command plus
`--resume=<id>`. The runner checks the saved reports and skips completed phases. An
unconfirmed dispatch blocks resume. This profile does not run design, code generation or delivery.

## Try a review

In Claude Code, enable the nexus plugin. In Codex, request the same command from this
checkout. Use an existing project with completed Architect phases.

```text
/nexus:orchestrate review ./app --phase=investigate --reviewers=codex,antigravity
/nexus:orchestrate review ./app --phase=analyze --via=orca --reviewers=claude,codex
/nexus:orchestrate status ./app --run=<id>
```

The skill shows the file list, providers and timeout before asking to send the text.
A provider can charge for use and retain data. Use only approved accounts and hosts.
The masking check catches known secret patterns. It cannot decide whether a project may
share its design, identifiers or customer information with a provider.

For a reproducible command-line run use the runner directly. From the toolkit root:

```bash
runner="$PWD/tools/orchestration/runner.py"
project="/absolute/path/to/app"
python3 "$runner" review "$project" --phase=investigate --reviewers=codex,antigravity
```

Inspect the JSON preview. No agent starts and nothing is written to the project.
After reviewing the paths, set `approval` to the exact `approval` value from that preview:

```bash
python3 "$runner" review "$project" --phase=investigate --reviewers=codex,antigravity \
  --approve="${approval:?review the preview first}"
```

The digest ties the request to the project, report contents, scope, language, reviewers,
transport and timeout. It detects changes between preview and dispatch. Treat it as a
confirmation of those inputs, not authentication. Keep access to the host and project trusted.

## Inputs and results

- Use the [Architect manifest](../skills/common/skill-dependencies.yaml) phase names.
  Repeat `--phase` to combine phases. Without it the runner selects completed Architect
  core phases except the duplicate consolidated `report` output. Use `--phase=report`
  to request that output explicitly. An analysis-only project needs no design verdict.
- The runner checks the progress registry and declared report outputs, including freshness
  relative to the phase start. It runs the usual frontmatter, Mermaid and masking checks
  and verifies the snapshot again. Only text reports are sent. Source trees, the registry,
  chat histories and generated code are excluded. The input limit is 1 MiB per review.
  Select a smaller phase set if the provider's context window is smaller.
- Each reviewer returns a summary, paths read, limitations and findings. The runner
  checks coverage and exact evidence excerpts, combines identical findings and retains
  the independent responses. A missing result or unverifiable citation is a failed review.
  Check limitations before relying on the findings.
- The authoritative plan, registry, reports and gate remain unchanged. The saved JSON at
  `work/orchestration/<id>/execution.json` includes per-agent status and original design
  verdict when available. A successful review of a failed design still shows `FAIL`.
  The command returns 0 for preview, status or completed review, 1 for a failed check or
  incomplete review, and 2 for command syntax errors.

## Direct CLIs

The default `--via=cli` requires only the named programs on PATH and their prior sign-in.
The runner starts at most three processes concurrently in separate temporary directories.
It passes reports on stdin to [Claude Code](https://code.claude.com/docs/en/headless)
and [Codex](https://developers.openai.com/codex/noninteractive/).
[Antigravity](https://antigravity.google/docs/cli/headless/) reads a private temporary
`review.json` through `agy`. Use a dedicated account with restricted filesystem access
and no unrelated connectors. A temporary directory alone does not enforce isolation.
The CLI adapters require structured output support. They never request a permissions bypass.

## Local Orca

Use an [Orca coordinator](https://orca.dev/docs/cli/orchestration) in a **separate, trusted,
dedicated worktree**. Start at its root. The project being reviewed must be outside that
tree. Keep this workspace free of other projects, hooks that run untrusted code and secrets.
Set absolute paths for `runner` and `project` as above. Check `orca status --json`,
`orca worktree current --json` and `orca agent installed --json` there. Enable orchestration
if required by your Orca build. The integration targets the local runtime and requires
the coordinator identity from an Orca terminal or chat.

```bash
python3 "$runner" review "$project" --via=orca --phase=analyze --reviewers=claude,codex
```

Preview first and then repeat with the approved digest. The runner creates a new Run,
launches one supervised worker per agent with its own input directory, and polls the
Run's tasks by ID. Orca controls worker permissions. Workers return JSON in their task
result or designated answer file. The coordinator workspace is shared between the local
workers. They are independent reviewers, not mutually isolated security principals.
Temporary copies are removed after monitoring. Orca can retain prompts and task results.

## Monitoring and recovery

From another terminal, list run IDs under the project's `work/orchestration/`, then run:

```bash
python3 "$runner" status "$project" --run="${id:?use the review ID}"
```

This reads the latest saved state without starting providers. The timeout defaults to 900
seconds per CLI or Orca launch and monitoring operation. Use `--timeout=300` for a shorter
limit. An Orca timeout or uncertain dispatch is marked `unconfirmed`. Inspect the recorded
Run and Dispatch in Orca with `orca orchestration task-list --run <run-id> --full --json`
and `orca orchestration worker-show --dispatch <dispatch-id> --json`. Resolve any outstanding
worker before starting fresh. The runner never assumes that a lost connection stopped it.

For a settled failure repeat the approved review command with `--resume=<id>`.
Only failed reviewers run again. A changed input requires a fresh preview and run.
A lock permits one active orchestrated review per project. It does not block standalone
sessions, so avoid editing reports during a review. No new pipeline phases, recurring jobs,
approvals for handoff or automatic retries are configured.
