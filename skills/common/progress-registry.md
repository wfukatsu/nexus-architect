# Pipeline Progress Registry

## JSON Schema: `work/pipeline-progress.json`

```json
{
  "$schema": "progress-registry-v1",
  "project_name": "sample-project",
  "target_path": "./target/path",
  "created_at": "ISO8601",
  "updated_at": "ISO8601",
  "options": {
    "scalardb_enabled": true,
    "workflow_type": "legacy|greenfield",
    "output_language": "en",
    "confirm_versions": true,
    "skip_phases": []
  },
  "phases": {
    "investigate": {
      "status": "pending|in_progress|completed|failed|skipped",
      "plugin": "product|architect",
      "started_at": null,
      "completed_at": null,
      "updated_at": null,
      "note": "",
      "outputs": [],
      "summary": ""
    }
  },
  "gates": {
    "validate-assumptions": { "verdict": "pending|go|no-go", "open_assumptions": [] }
  },
  "errors": [],
  "warnings": []
}
```

## Options

| Option | Values | Meaning |
|--------|--------|---------|
| `scalardb_enabled` | `true` \| `false` | Whether the ScalarDB-specific phases run. Written by the orchestrator before the first conditional phase starts (`/architect:pipeline` § ScalarDB Option, `/architect:start` § ScalarDB Usage Decision), and outside an orchestrator by `/architect:define-requirements` with its applicability decision and by `/architect:design-scalardb` / `/architect:design-data-layer` run on their own. An absent value is undecided, not `true`: the dashboard takes the applicability report's `scalardb_enabled` frontmatter, then the outputs of whichever single branch has written any, and otherwise shows both branches waiting |
| `workflow_type` | `legacy` \| `greenfield` | Which entry path the project took — written by `/architect:pipeline` and `/architect:start` before the first phase |
| `output_language` | `en` \| `ja` | Language of generated report content |
| `confirm_versions` | `true` \| `false` | Project default for confirming resolved dependency versions with the user before pinning them (see @rules/delivery/dependency-versions.md). Absent → interactive runs ask, `--auto` runs adopt. Overridden per run by `--confirm-versions` / `--no-confirm-versions`. |
| `eli5` | `technical` \| `all` \| `off` | Which Markdown reports open with the plain-language `## ELI5` section of @rules/reports/eli5-summary.md: those written for engineers (the skill list in `tools/lib/report_audience.py`; the default, also when absent), every report, or none. The frontmatter hook enforces it |
| `skip_phases` | list of phase names | Phases the user excluded |
| `profile` | `full` \| `enterprise` \| `poc` \| `analysis` | Which backbone phases the **architect** run executes — a name from the `profiles` table of `skills/common/skill-dependencies.yaml`; absent → `full`. The dashboard files the phases outside it as excluded ("outside profile …"). A value naming a product profile (`mvp`, `core-only`, `ux-to-spec`) is a registry written before 0.60.1, where the product run used this key: readers take it as `product_profile` and the architect profile as unset (`tools/lib/pipeline_status_data.py` `profile_option`), and the architect run records its own choice here |
| `product_profile` | `mvp` \| `core-only` \| `ux-to-spec` \| `full` | Which phases the **product** run executes — a name from the `profiles` table of `skills/product/common/skill-dependencies.yaml`; written by `/product:init-output` (default `full`) and by `/product:start` when the user picks one. Its own key, so the handoff to the architect pipeline never reads a product profile as an architect one |
| `depth` | `minimal` \| `standard` \| `comprehensive` | How much optional and review work the architect run does — a name from the manifest's `depths` table; absent → the profile's default. Governs the evidence-gated optional phases, the review perspectives and whether a perspective spawns independent reviewers |
| `layering_style` | `ddd` \| `clean` | Project default for `/architect:design-implementation --layering` — DDD application services, or Clean Architecture Use Case / Interactor / Presenter naming. The canonical record is `layering_style` in the frontmatter of `reports/06_implementation/api-layer-spec.md`, which the generators read; this option only seeds it |
| `learned_rules_path` | path, optional | A learned-rules store shared across projects (@rules/knowledge/learned-rules.md §1), absolute or relative to the project; absent → `work/learned-rules.json` |
| `learnings` | `true` \| `false` | Whether `review-synthesizer` proposes learned rules; `false` is what `--no-learnings` records. Absent → `true` |
| `standards_path` | path, optional | The project's engineering-standards store (@rules/delivery/engineering-standards.md §1), absolute or relative to the project; absent → `work/engineering-standards.json`. Inside the source tree it is committed and reviewed with the code |
| `company_standards_path` | path, optional | The company's store, read by many projects; absent → no company layer. A path that does not exist is an error, not an empty layer |
| `standards_asked` | `true`, optional | `/architect:start` or `/product:start` has asked whether standards exist; absent → ask |
| `claude_ship` | `true` \| `false` | Whether the delivery skills use Claude Ship on the project's GitHub pull requests — the `/steward` hand-off after `review-issue` opens one, the Code Review / Approvals / PR Steward state at the approval gate and in the merge preflight (@rules/delivery/claude-ship.md). Absent → `true`. Written only by `/architect:setup-ship --off` / `--on` or by hand; `--no-ship` turns it off for one run. It changes no gate, and has no effect on GitLab projects |
| `quality_gate` | object, optional | Project overrides for the stage-2 test-quality thresholds of @rules/delivery/ai-code-quality-gate.md §Test quality — e.g. `{ "coverage": { "domain": { "line": 90, "branch": 80 }, "other": { "line": 70 } }, "mutation": { "threshold": 80 } }`. Absent → the rule's defaults; a build-file rule wins over both |

## Workflow Plan

`work/workflow-plan.json` is not part of this registry. `/nexus:start` writes it through
`tools/lib/workflow_plan.py` — the goal, the end point, the focus areas and the ordered stages, with
the status of each step — and `/architect:start` and `/product:start` read an approved one for
the profile, depth, language and optional-phase decisions they then record under `options` here.
The plan says which skills run and in what order; this registry still says where each phase is.

## Gates

`gates` is a top-level map owned by the pipeline whose gate it is. Today it has one entry,
`gates.validate-assumptions` (`verdict`: `pending` \| `go` \| `no-go`, and `open_assumptions`),
created by `/product:init-output`, written only by `/product:validate-assumptions`, and read by
`/product:start`, `/product:report-status` and `/product:report`
(@rules/product/assumption-validation.md). Like `options`, it is covered by the additive rule
below: no writer drops the key, and no skill of the other pipeline changes a verdict.

## Phase Fields

| Field | Written when | Meaning |
|-------|--------------|---------|
| `status` | always | See Status Values below |
| `plugin` | always | `"product"` or `"architect"` — which pipeline's phase this entry is. Both pipelines write this one file and it is keyed by phase name, so for the four names both manifests define this field says whose entry the bare key holds, and the other pipeline's entry sits under `<plugin>:<phase>` (see One Registry, Two Pipelines). The token-usage hook reads it to keep the two pipelines' spend in separate ledger buckets |
| `started_at` | entering the phase | ISO8601 stamp set together with `in_progress` |
| `completed_at` | leaving the phase | ISO8601 stamp set together with `completed` |
| `updated_at` | any write | ISO8601 stamp of the last change to this entry |
| `note` | optional, during a long phase | One short line describing the step in flight (e.g. `"step 3/7: ubiquitous language"`) — surfaced verbatim by the status dashboard |
| `outputs` | on completion | The files the phase actually wrote |
| `summary` | on completion | One or two lines of what it concluded |

## Status Values

| Status | Meaning |
|--------|---------|
| pending | Not yet executed |
| in_progress | Currently running |
| awaiting_approval | Outputs written; a person's answer or approval is pending — the questions the phase recorded are not yet put to the user, or its skill asked for approval of what it wrote. Blocks dependents like `in_progress`; is never runnable; on resume it is **asked again, never skipped**. Written by interactive orchestrators only — `/architect:pipeline` has nobody to ask and never writes it |
| revising | A phase that had reached `awaiting_approval` or `completed` being reworked in place after a rejection or an answer that changes its output. Attributed tokens like `in_progress`; ends in `completed` (or `failed`). Distinct from `--rerun-from`, which resets to `pending` |
| completed | Finished successfully |
| failed | Execution failed |
| skipped | Skipped (condition not met, outside the profile or depth, dropped by the greenfield path — summary `greenfield path` — or user-specified — summary `user-specified`) |

Every transition out of `pending` is also an event in the audit log (§ Audit Log), appended by
the token-usage hook when it sees the registry change — the orchestrator writes the status, the
hook writes the history.

## The `in_progress` Contract

**Write `in_progress` before invoking the skill, not after it returns.** The registry is
the only source that can say a phase is running *while* it runs — its declared outputs do
not exist yet, so nothing else on disk shows it. `/architect:report-status` and
`/product:report-status` render this directly, and the token-usage hook attributes cost
to whichever phases are `in_progress`, so a phase that skips this step has its tokens
land in the pending bucket.

Per phase, an orchestrator (`/architect:pipeline`, `/architect:start`, `/product:start`)
therefore writes twice:

1. **Before the skill runs** — `status: "in_progress"`, `plugin`, `started_at`,
   `updated_at`. Parallel phases each get their own entry set at the same time. `plugin`
   goes in on this first write: the token-usage hook attributes cost from what the
   registry says *while* the phase runs, so a phase that names its pipeline only at the
   end has its spend recorded unattributably.
2. **After it returns** — `status: "completed"` (or `"failed"` / `"skipped"`),
   `completed_at`, `updated_at`, `outputs`, `summary`.

A skill invoked on its own does the same for its own phase. Long phases may refresh
`note` and `updated_at` between steps; nothing depends on it, and it is never required.

## The Stamp Command

An orchestrator writes its stamps with one command instead of editing the JSON (#455: 61 edits in
one run, each one generated text). One call ends the phases that returned and starts the next:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/phase_stamp.py" <project_dir> plugin=architect \
  completed evaluate-mmi outputs=reports/02_evaluation/mmi-overview.md summary='MMI 55%: needs improvement' \
  failed evaluate-ddd summary='no domain layer report' \
  in_progress integrate-evaluations
```

A group is a status, the phases it applies to (several names may share `in_progress` or
`skipped`), and the fields `outputs=` (comma separated), `summary=` and `note=`. `completed` needs
`outputs=` and `summary=`; `failed` and `skipped` need `summary=`. `warning=` and `error=` append to
the registry's lists. The command sets the times, names the `plugin`, leaves every other entry and
key alone, and uses `<plugin>:<phase>` where the rule below asks for it. It writes nothing and says
why when an output does not exist, a phase is not the pipeline's (exit 2), or a shared name has no
`plugin`. It checks that outputs exist, not that this run wrote them: that check stays the
orchestrator's.

`hooks/hooks.json` runs the token-usage hook after this command, as after an Edit. A stamp written by
any other shell command is seen only at the next firing, and the tokens in between are charged to
the wrong phase — so where the command is refused, edit the file with the Edit tool. `options`,
`gates` and `resume_point` are written with Edit; the command does not touch them.

## One Registry, Two Pipelines

`work/pipeline-progress.json` is **shared** by the product and architect pipelines — a
project that ran `/product:start` and then handed off to `/architect:define-requirements`
(@docs/design.md §1) has both pipelines' phases in one file. Two consequences bind every
orchestrator:

1. **Writes are additive.** Never re-register the whole `phases` map, never drop an entry
   whose name your manifest does not define, never reset an `options` value another
   pipeline set (notably `output_language`), and never drop or rewrite `gates` — a `--reset`
   included, which returns only its own pipeline's entries to `pending`. This is also why `init-output` merges rather
   than initializes when the file already exists.
2. **Every entry names its pipeline.** `map-domains`, `design-api`, `create-domain-story`
   and `report` are defined by **both** manifests and the map is keyed by bare phase name,
   so an entry under one of them is otherwise unattributable. Write `"plugin"` on every
   phase entry you create or stamp, and **read another pipeline's entry as none of your
   business** — not as your phase being done, and not as yours to stamp.
   - **One of these four names already held by the other pipeline** (the bare key exists and
     its `plugin` is the other pipeline's): leave that entry exactly as it is and keep yours
     under the key `<plugin>:<phase>` — `phases["architect:design-api"]`,
     `phases["product:report"]` — with the same fields. From then on that key is your entry
     for the phase: read it for resume and dependency checks, stamp it, and reset it on
     `--reset` / `--rerun-from`. The pipeline that stamped the name first keeps the bare key,
     so an existing registry reads as it always did; a bare key that is absent, or yours, is
     the one you write. Stamping `in_progress`, `completed` or `skipped` over the other
     pipeline's bare entry destroys its outputs, summary and completion time, and is the
     non-additive write rule 1 forbids. The dashboard, the token-usage hook and the audit log
     read a namespaced key as that pipeline's phase (`tools/lib/pipeline_status_data.py`
     `own_entry`); an audit event names the phase bare and the pipeline in `plugin`.
   - Where the field is missing (an entry written before this contract), fall back to the
     evidence: before treating such an entry as satisfied (resume, dependency checks,
     "already done"), **confirm it against the phase's own declared `outputs:` on disk**. A
     `completed` with none of your manifest's outputs written is the neighbour's stamp:
     run the phase. `tools/nexus-status.sh` applies exactly this — `plugin` when present,
     output corroboration when not — and flags the unresolved ones as `shared-name` drift.
   - The token-usage hook reads `plugin` too, recording a shared name's spend under
     `<plugin>:<phase>` in `work/token-usage.json` so the two pipelines' cost stays
     separable. An entry with no `plugin` leaves its spend unattributable, and the
     dashboard reports it as unassigned rather than charging it to whichever tab is open.

## Resume Behavior

- `--resume-from=<phase-name>`: Execute phases from that phase onward where status != completed
- `--rerun-from=<phase-name>`: Reset all phases from that phase onward to pending and re-execute. Each reset phase's declared outputs are moved to `work/superseded/<UTC stamp>/<phase>/` by `tools/lib/supersede_outputs.py` when it is stamped `in_progress`, so completion (outputs exist) is judged on this run's files (`/architect:pipeline` § Command-Line Options)
- Natural resume: Completed phases are automatically skipped (idempotent) — subject to the
  ambiguous-name confirmation above, and judged on your own entry for a shared name
  (`<plugin>:<phase>` when the other pipeline holds the bare key)
- A phase found `awaiting_approval` is neither skipped nor rerun: an interactive orchestrator
  puts its recorded questions (or its approval) to the user again and then stamps it; a
  non-interactive one leaves it as it is and names it in the final message

## Resume Point

A dialogue-driven phase runs in steps, and a session can end between two of them. The registry
carries one top-level `resume_point` so the next session continues where the last stopped
rather than from the phase's first question:

```json
"resume_point": { "phase": "define-requirements", "step": "3b", "note": "example map for FR-004",
                  "updated_at": "2026-11-14T09:12:00Z" }
```

`phase` is required; `step` and `note` are free text the skill chooses (its own step numbering).
Written by `/architect:start` (and `/product:start`) when an inline phase moves between steps,
cleared (set to `null`) when that phase completes; `/architect:report-status` shows it in the
header. A sub-agent phase has no resume point: it either returns or it failed. A resume point
naming a phase outside the run's profile or depth (or no phase at all) is dropped by the readers
with a warning — the run that set it had another profile — and `/architect:start` chooses its
first phase as if none were set.

## Audit Log

`work/audit/events.jsonl` is the project's append-only history — one JSON object per line, never
rewritten, both pipelines in one file. The registry says where a run is; the audit log says what
happened and who did it. Writer: `tools/lib/audit_log.py` (library and command line); reader:
`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/audit_log.py" <project_dir> list [tail=N] [event=…] [phase=…]`
(`tail=N` keeps the last N events; `0` or absent keeps them all).

| Field | Meaning |
|-------|---------|
| `ts` | ISO8601 UTC |
| `event` | One of the taxonomy below |
| `category` | `phase` / `gate` / `question` / `decision` / `delivery` / `learning` / `standard`, derived from the event |
| `phase` | The phase (or backlog item id) the event belongs to, or null |
| `plugin` | `product` / `architect` when known |
| `actor` | `git config user.name` of the project — never the email — or the value passed as `actor=` |
| `ref` | What the event points at: an `OQ-` / `ADR-` id, a PR/MR URL, a verdict file |
| `detail` | One line of free text |
| `source` | `hook` (the registry transition the token-usage hook observed) or `skill` |

| Event | Written by | When |
|-------|------------|------|
| `PHASE_STARTED` / `PHASE_COMPLETED` / `PHASE_FAILED` / `PHASE_SKIPPED` / `PHASE_AWAITING_APPROVAL` / `PHASE_REVISING` | `hooks/record_token_usage.py` under Claude Code (`source: hook`); on a runtime without hooks (Codex, Omnigent) the orchestrator itself, right after each registry stamp, with the command below (`source: skill`) — the hook reads a Claude Code payload from stdin and does nothing when run by hand | A phase's `status` changed to that value since the hook last fired (its first firing on a project baselines and emits nothing). `ts` is the registry's stamp for that status — `started_at`, `completed_at`, or `updated_at` for the human-gate statuses — not the hook's clock, which dates an event only when the entry carries no stamp; a phase that went from `pending` past `in_progress` between two firings gets its `PHASE_STARTED` reconstructed from `started_at`. The hook fires on Write / Edit / Agent / Stop and after the stamp command (§ The Stamp Command); a stamp written by another shell command is observed at the next firing, not when it is written |
| `GATE_APPROVED` / `GATE_REJECTED` / `GATE_SKIPPED` | `deliver-backlog` (stage c), `merge-issue` (Step 2), `capture-followup` (Step 3), `/product:validate-assumptions` (the go / no-go) | The user approved or rejected at the gate; `GATE_SKIPPED` when the flag that names that action (`--yes-pr`, `--yes-merge`, `--yes-issues`; `--auto` for a plan confirmation) pre-authorised it, with the flag in `detail` — and when `/product:start --auto` proceeded on a computed `go` without the business sponsor being asked (`detail="--auto: sponsor not asked"`), so the log never reads as an approval |
| `QUESTION_ASKED` / `QUESTION_ANSWERED` / `QUESTION_DEFERRED` | Every skill that asks, per `rules/reports/open-questions.md` §6; `tools/lib/workshop_sheet.py` (`render` → `QUESTION_ASKED` naming the sheet, `collect` → `QUESTION_ANSWERED` with the signer as actor, §9) | A question was put to the user (`ref` = its `OQ-`), answered, or left `deferred` / `unasked` / `external` |
| `ADR_RECORDED` | The five skills that write ADRs (`redesign`, `design-microservices`, `design-scalardb`, `design-data-layer`, `design-api`), per `rules/design/architecture-decision-records.md` §4 | A record was appended (`ref` = its `ADR-`) |
| `VERDICT_RECORDED` | `review-synthesizer` (`detail` = `PASS` / `CONDITIONAL_PASS` / `FAIL`), `/product:validate-assumptions` (`detail` = `go` / `no-go`) | A verdict was written: the design quality gate, or the validation gate |
| `PR_OPENED` / `PR_MERGED` | `review-issue` (Step 5), `merge-issue` (Step 3) | The PR/MR was raised or merged (`ref` = its URL) |
| `ITEM_CLAIMED` / `ITEM_RELEASED` | `tools/lib/backlog_claims.py`, run by `deliver-backlog`, `implement-backlog` and `merge-issue` | A backlog Issue was claimed by a person (stolen included, the previous holder in `detail`) or released (`reason` in `detail`; a steal releases the previous holder's claim first, `detail` = `stolen from <holder>`); `skills/common/backlog-claims.md` |
| `RULE_PROPOSED` / `RULE_ACCEPTED` / `RULE_REJECTED` | `tools/lib/learned_rules.py`, run by `review-synthesizer` and `review-issue` (propose; `phase=` names the proposer) and `/architect:start` (decide — the ids its synthesizer returned, and at the start of a run everything still `proposed`) | A learned rule was proposed from a recurring finding, or a person decided it (`ref` = its `LR-`, `rules/knowledge/learned-rules.md`) |
| `STANDARD_ADDED` / `STANDARD_RETIRED` / `ADVICE_RAISED` / `ADVICE_ACCEPTED` / `ADVICE_DECLINED` | `tools/lib/engineering_standards.py`, run by `define-standards` (add, retire), by every skill that reads the standards (raise; `phase` is the skill) and by whoever put the advice to the user (decide) | A convention or stack entry was added or retired (`ref` = its `STD-`), or advice on one was raised or answered by a person (`ref` = its `ADV-`, `rules/delivery/engineering-standards.md` §4) |

A skill appends with one positional command, no flags:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/audit_log.py" <project_dir> GATE_APPROVED phase=E1-I3 ref=<pr-url> detail="reviewed in session"
```

An unknown event name exits 2 and appends nothing. The log is evidence, never a gate: a failed
append is reported in the skill's output and the run continues.

Reset semantics follow the same additive rule: `--rerun-from` resets only the phases
**your** manifest defines.

## Orchestrator Usage Patterns

1. Initialize all phases as pending at pipeline start
2. Update status to in_progress before each skill execution
3. Record outputs and summary upon completion, then update to completed
4. Record details in errors upon failure and update to failed
5. Automatically skip downstream phases when a required dependency has failed; a failed `optional: true` dependency does not cascade (its dependents run without its output)
