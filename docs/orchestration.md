# Independent review and analysis with multiple agents

[日本語ガイド](orchestration_ja.md)

`/nexus:orchestrate` reviews existing Architect reports or delegates analysis, domain redesign and review to Orca workers.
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

**Analysis shares source.** By default each phase gets the supported Git-tracked working files listed in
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
unconfirmed dispatch blocks resume. The default scope stops after analysis.

## Choose scope, routing and concurrency

```bash
python3 "$runner" analysis "$project" --via=orca --lang=ja \
  --scope=review --profile=quality --jobs=2 --max-revisions=1
```

The default `--scope=analysis` produces 15 reports in the six phases above.
`--scope=design` adds the Architect `redesign` phase, with Claude as the default author.
It produces the bounded context design and context map, bringing the total to 17.
`--scope=review` also sends just those two design reports to independent reviewers.
Override them with `--reviewers=codex,antigravity`. The author cannot review their own work.
This is an advisory review. It never sets a delivery verdict, generates code or grants approval.

| `--profile` | Phase routing and inputs | Default reviewers in review scope |
|---|---|---|
| `balanced` (default) | Routes above, source and all earlier batches | One |
| `speed` | Codex for all phases, shorter answers and direct dependencies only | One |
| `quality` | Balanced routing plus source cross-checks and counterexamples | Two |
| `cost` | Balanced routing, concise answers and direct dependencies only. No source copy for `integrate-evaluations`, `map-domains` or `redesign` | One |

Each explicit assignment takes precedence. `--jobs=1` serializes a batch. Values 2 and 3
(default) cap concurrency without crossing dependency boundaries. Completed peers publish as
soon as validated. The current batches have at most two workers. Check `inputs` in the
preview. Speed and cost are preferences. Results depend on providers, load and prompt size.

## Handoffs and bounded edits

Every phase returns a separate handoff with unresolved questions and decision rationales.
The coordinator verifies that each rationale cites text in a new report, assigns one ID per
distinct question, and records `QUESTION_DEFERRED` in the audit log. Later batches receive
`work/context.md` and `work/traceability.json` even with reduced inputs. The latter links reports
to upstream reports by phase dependency. A peer in the same batch cannot affect a retry's inputs.
A changed handoff or report blocks resume. Older analysis runs remain readable through `status`.
Use a fresh preview for analysis runs created before the handoff format was introduced.

With `--scope=review`, `--max-revisions=0` (default) only reports findings. A value from 1 to 3
allows that many edits and fresh reviews. The coordinator stops for human review if any finding
is critical, refers to an open question, or lacks an explicit `[edit]` label. Decisions,
external evidence and missing upstream work stay open. For an eligible edit the author receives
the earlier analysis, previous design, handoff and findings. It receives no source copy.
Each validated candidate lives under `revisions/01/`, `revisions/02/` or `revisions/03/` beside
the original `output/`. The coordinator preserves unanswered questions and stops on unchanged
reports. Check `latest_output`, `reviews`, `review_status` and `stop_reason` in the run.
A completed run may still have findings or limited coverage.

## Monitor agents

```bash
bash tools/nexus-status.sh "$project" --view=orchestration --watch=5
bash tools/nexus-status.sh "$project" --view=orchestration --run="$id" --json
```

Use the original project path. Omitting the ID selects the most recently updated run at startup.
Use `--once` for a snapshot. This view reads local state only. Each row shows the latest
attempt's duration. Agent totals include earlier attempts, and wall time includes waits between
retries. Token counts and USD come from the provider's response when available. A question mark
or JSON `null` means unknown. A partial sum shows measured attempts over all attempts.
JSON includes the known subtotal and sample count even if the full total is unknown.
The runner leaves the standalone token ledger untouched.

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
