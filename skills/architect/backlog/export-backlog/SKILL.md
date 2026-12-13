---
description: |
  Turn the reports into Epics, Sub-Epics and Issues on GitLab or GitHub, after a plan the user
  approves.
argument-hint: '[--target=gitlab|github] [--project=<path>|--repo=<owner/name>] [--group=<gitlab-group>] [--dry-run] [--update] [--lang=en|ja]'
model: opus
disable-model-invocation: true
---

# Backlog Export (Reports → GitLab / GitHub)

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:export-backlog [--target=gitlab|github] [--project=<path>|--repo=<owner/name>] [--group=<gitlab-group>] [--dry-run] [--update] [--lang=en|ja]`

## Desired Outcome

Convert the artifacts under `reports/` into a three-level work-item hierarchy on the user's
issue tracker:

- **Epic — What / Why.** The initiative and the reason it exists (product/system + business
  rationale). Usually one Epic; several only when scope or a phased transformation defines
  distinct initiatives.
- **Sub-Epic — What / Key Results.** A coherent capability area (bounded context / domain /
  migration wave) plus the measurable results that prove it is done.
- **Issue — How.** A concrete, buildable unit of work with acceptance criteria and traceability
  back to the source report.

The export is **review-first and idempotent**: a human-readable plan is written and approved
before anything is created remotely, and re-runs update existing items instead of duplicating
them.

## Decision Criteria

- **Target platform** — GitLab or GitHub. Take from `--target`; otherwise infer from the git
  remote (`git remote -v`) and confirm with the user via AskUserQuestion. Never guess silently.
- **Epic granularity** — Default to **one Epic** for the whole initiative. Create multiple Epics
  only when `scope-definition.md` splits the product into distinct initiatives, or
  `transformation-plan.md` defines phased migration waves that each warrant their own Epic.
- **Sub-Epic axis** — Prefer **bounded contexts / domains** (`Core` → `Supporting` → `Generic`).
  Fall back to major feature groups when no domain map exists, or transformation phases on the
  legacy-refactoring path.
- **Issue sizing** — Each Issue must be independently buildable and reviewable. Split anything
  that mixes unrelated aggregates, spans multiple services, or has more than ~5 acceptance
  criteria.

## Prerequisites

At least one of the two report trees must exist. Read whatever is present; do not require all of it.

| File / directory | Level it feeds | Source pipeline |
|------------------|----------------|-----------------|
| `reports/00_core/vision-mission-value.md`, `pr-faq.md`, `scope-definition.md`, `success-metrics.md` | Epic (Why), Sub-Epic (KR) | product |
| `reports/00_requirements/requirements-definition.md` | Epic (What/Why) | architect (greenfield) |
| `reports/01_analysis/system-overview.md`, `reports/02_evaluation/unified-improvement-plan.md` | Epic (What/Why, legacy) | architect (legacy) |
| `reports/03_domain/bounded-contexts.md`, `domain-map.md` · `reports/03_design/bounded-contexts-redesign.md`, `context-map.md`, `domain-analysis.md` | Sub-Epic (What) | product / architect |
| `reports/04_quality/sla.md`, `nfr.md` · `reports/00_core/success-metrics.md` | Sub-Epic (Key Results) | product |
| `reports/02_spec/feature-list.md`, `reports/03_domain/api-design.md`, `reports/02_spec/data-model.md` | Issue (How) | product |
| `reports/06_implementation/`, `reports/03_design/api-specifications/`, `reports/03_design/scalardb-*.md`, `transformation-plan.md` | Issue (How) | architect |
| `reports/review/review-synthesis.md` (+ `review-synthesis.json`) | Issue (How — remediation) | architect review |

Read the output language from `work/pipeline-progress.json` (`options.output_language`, default
`en`); `--lang` overrides it. All generated issue titles/bodies use that language; label keys and
traceability IDs stay in English.

## Mapping Model

Build each node with these fields. Carry **traceability IDs** (`FEAT-`, `CTX-`, `API-`, `NFR-`,
`SLO-`, `JOB-`, `PER-`, `ENT-`, review finding IDs like `CON-`/`RSK-`) through every level so the
backlog stays linked to the design.

### Epic — What / Why
- **What**: one sentence naming the product/system and the outcome it delivers.
- **Why**: the problem, business rationale, and target success metrics / North Star.
- **Body sections**: `## What`, `## Why`, `## Success Metrics` (from `success-metrics.md` or
  requirements NFR), `## Sub-Epics` (task list of children), `## Delivery Status` (per the
  Checklist Contract — status line + `Implemented`/`Merged` stages, unticked), `## Source reports`.

### Sub-Epic — What / Key Results
- **What**: the capability area / bounded context and its responsibility.
- **Key Results**: 2–4 measurable outcomes, each tied to an SLO/NFR/input-metric with a target
  value (e.g. "p95 latency < 200ms (NFR-03)", "checkout conversion +5pt (MET-02)"). Never invent
  numbers — if the reports give none, write the KR as a `TBD` to be filled, and say so.
- **Body sections**: `## What`, `## Key Results`, `## Issues` (task list of children),
  `## Delivery Status` (status line + `Implemented`/`Merged` stages, unticked), `## Traceability`,
  `## Source reports`.

### Issue — How
- **How**: the implementation approach — components/classes/endpoints/schema to build or change.
- **Acceptance Criteria**: a markdown checkbox per criterion (`- [ ] …`), each verifiable. A
  Given/When/Then scenario goes *inside* one box, so every criterion stays individually tickable
  downstream (see Checklist Contract). When an example map exists for the feature
  (`reports/02_spec/examples/example-map-{feat}.md`) or for the requirement
  (`reports/00_requirements/examples/example-map-{fr}.md`), each `RULE-` is one criterion and its `EX-` scenarios go inside that
  box, cited by ID — the Issue's acceptance criteria are the agreed rules, not a paraphrase.
- **Body sections**: `## How`, `## Acceptance Criteria`, `## Delivery Status` (status line +
  `Implemented`/`Reviewed`/`Merged` stages, unticked), `## References` (source report path +
  traceability IDs), and suggested `size` (S/M/L).
- - **Bake in past lessons**: when a `review-knowledge.md` rule applies to an Issue's area, fold it
  into that Issue's acceptance criteria or a `## Known pitfalls` note (cite the `KN-` id), so the
  next implementation avoids the finding up front.
- **Issue seams** (one Issue each): a feature/Command from `feature-list.md`; an endpoint from
  `api-design.md` / `api-specifications/`; a schema or migration unit from `data-model.md` /
  `scalardb-*.md`; a service/repository/value-object spec from `reports/06_implementation/`; a
  transformation step; each **High/Critical** review finding from `review-synthesis.md`.
- **The walking skeleton is an Issue, and the first one.** For every new service (or every Epic
  that starts one), one Issue whose `## How` is the thinnest end-to-end slice — one operation from
  the API through the application service and aggregate to the repository and real storage, with
  the test harness, the Fakes, the `integrationTest` / contract / acceptance tasks and the CI gate
  wired — labelled `walking-skeleton`, numbered first in its Sub-Epic, and cited by every sibling
  as its prerequisite. On the product path its content is the User Story Map's Must row
  (`/product:define-features`); on the architect path it is the first operation of the first
  service in `transformation-plan.md`. `/architect:implement-backlog` implements it before anything
  else (@rules/delivery/tdd-workflow.md §3).

## Checklist Contract (shared with the backlog family)

Read @skills/common/backlog-checklists.md — the single source of truth for the two checklists
(parent child-task-list, Issue acceptance criteria), who ticks each, and the in-place edit mechanics.
This skill is the **author** of all three: it must emit the child task lists and acceptance
criteria as unticked `- [ ]` boxes (one per criterion, one per child), because a criterion written
as prose can never be ticked by the downstream skills — and it writes every item's
`## Delivery Status` section (status line `Status: \`status::todo\`` plus the unticked stage
checklist). It never ticks anything — at creation time nothing is done yet.

## Steps

### Step 0 — Resolve target and destination
1. Determine platform (see Decision Criteria) and the destination:
   - GitLab: project path (`glab repo view` or the remote) and, for native Epics, the group
     (`--group`, else the project's top-level group).
   - GitHub: `owner/name` (`gh repo view --json nameWithOwner`).
2. Verify auth non-destructively: `glab auth status` / `gh auth status`. If not authenticated,
   stop and ask the user to run `! glab auth login` / `! gh auth login`.
3. Probe capability once, read-only, and record it for Step 5:
   - GitLab Epics need a group and a Premium/Ultimate tier. Probe with
     `glab api "groups/<group>/epics?per_page=1"`; a 403/404 means fall back to the label scheme.
   - GitHub has no native Epics; default to the label + task-list scheme (native sub-issues are an
     optional enhancement, attempted only if the first `addSubIssue` GraphQL call succeeds).

### Step 1 — Ingest reports
Read every present Prerequisites file. Extract the initiative summary, the domain/bounded-context
list with their tiers, the measurable targets (metrics/SLO/NFR), the feature/API/data units, and
the High/Critical review findings. If **no** report tree exists, stop and tell the user to run the
product or architect pipeline first.

Also read the project review knowledge base if it exists
(`reports/backlog/shared-context/review-knowledge.md`, maintained by `/architect:review-issue`): its
accumulated lessons from past reviews feed the next round of planning — recurring findings should be
pre-empted in the Issues you synthesize (see Step 2).

### Step 2 — Synthesize the hierarchy
Apply the Mapping Model. Assign stable local IDs: `E1`, `SE1.1`, `I1.1.1` … (Epic → Sub-Epic →
Issue). These **positional IDs** are the only namespace this skill owns: follow-up nodes added
later by `/architect:capture-followup` carry `F`-suffixed IDs (`I1.2.F1`) and an `origin` field —
never assign, renumber, or reassign those, here or on a re-run. Attach labels: `type:epic|sub-epic|issue`, a domain label per Sub-Epic
(`domain:<context>`), `tier:core|supporting|generic` where known, and an initial **status label**
`status::todo` (GitHub form: `status:todo`) on every node so the downstream
`/architect:implement-backlog` skill can select in-progress work. Keep every node traceable to at
least one source report path.

**Status taxonomy (shared with `/architect:implement-backlog`).** Use scoped labels on GitLab and
plain labels on GitHub, seeded here at `todo` and advanced by the implement skill:
`status::todo` · `status::doing` · `status::review` · `status::done` · `status::blocked`
(GitHub: `status:todo` …). The labels are created on the remote in Step 5, after the approval gate —
never here, and never on `--dry-run`.

### Step 3 — Write the review-first plan (immediate output)
Write two files under `reports/backlog/` **before creating anything remotely** — on a real run only,
the manifest through `shared-update`. On `--dry-run` neither is written: the plan is shown in the
conversation.
- `reports/backlog/backlog-plan.md` — human-readable, in the output language, with the full tree,
  each node's What/Why/KR/How and acceptance criteria, and a Mermaid diagram of the hierarchy.
  Include the required YAML frontmatter (`title`, `schema_version: 1`, `phase`, `skill:
  export-backlog`, `generated_at`, `input_files`).
- `reports/backlog/backlog-manifest.json` — machine-readable array of nodes:
  `{ local_id, level, title, body, labels, parent_local_id, source_reports, traceability,
  remote: null }`. This is the source of truth for creation and idempotency.
  `/architect:estimate-backlog` later adds an `estimate` object to a node; leave it in place.

  **`labels` is the creation seed, not live state.** It records what was attached when the item was
  created (`status::todo` and the type/domain labels) and is *never* advanced afterwards — status
  moves on the tracker and, for the pipeline's own bookkeeping, in the node's `impl.status` written
  by `/architect:implement-backlog` and `/architect:merge-issue`. So a node whose Issue is long
  since `status::done` still shows `status::todo` here, by design. Anything deciding what to work on
  next must read the tracker label or `impl.status` — never this array. `--update` never pushes it
  back over the remote either: it only adds the seed labels the remote item lacks, leaving every
  `status::*` and `claim::*` label there as it is (Step 5).

### Step 4 — Confirmation gate (required — do not skip)
Creating remote work items is outward-facing and hard to reverse. Present a concise summary
(counts per level, target project, whether native Epics or the label fallback will be used) and
**ask for explicit approval** via AskUserQuestion before any create **or update** call — `--update`
included: the summary states how many existing Issues and Epics would have their title or body
rewritten or a missing seed label added, and which of them, and the labels to be created. No flag skips this gate. On `--dry-run`, write nothing (not the plan, not
the manifest): show the plan and the summary in the conversation and report what *would* be created or
updated. Never create or update items the user has not approved.

### Step 5 — Create the hierarchy (idempotent)
First create the labels the plan attaches (the `status::*` taxonomy above, GitHub `status:*`, and the
`type:`, `domain:` and `tier:` labels) that do not exist yet, once — this is the
first remote write, after the Step 4 approval, and never on `--dry-run`.
Process the manifest top-down (Epics → Sub-Epics → Issues). For each node, if
`remote.url` is already set (or an item with the same title + `type:` label already exists on the
target), **skip creation** and, with `--update`, sync the title and body and **add** the seed labels
the remote item lacks (add-only: `gh issue edit --add-label`, `glab issue update --label`, the Epic
API's `add_labels`) — never `status::*` or `claim::*`, which are live state another skill moves (on
GitLab a scoped `status::todo` added would replace `status::done`), and never a remove or a replace
of the label set. A body sync
**carries over the remote item's `## Delivery Status` section and every ticked checkbox** rather
than overwriting them with the manifest's creation-time body (per the Checklist Contract). Nodes
with an `F`-suffixed `local_id` or an `origin` field belong to `/architect:capture-followup`:
preserve them verbatim in the manifest and never re-synthesize, renumber, or `--update` them from
reports. Write
`remote: { id, iid, url, created_at }` back into `backlog-manifest.json` immediately after each
successful create so an interrupted run resumes cleanly — through `shared-hash` / `shared-update`
(@skills/common/backlog-claims.md § Shared files), never a plain edit.

Titles, bodies and comments are **never written into the command line**: they hold tracker and report text other people wrote, and a `$(…)` or a backtick inside double quotes runs in the user's shell. Write the text to a file with the Write tool and pass the file (`<title-file>`, `<body-file>` below):
`-F field=@<file>` on `glab api` / `gh api`, `--body-file` on `gh issue`, and `"$(cat <file>)"`
where a tool takes only a string (a command substitution's output is not expanded again).

**GitLab**
- Native path (Epics available):
  - Epic: `glab api --method POST "groups/<group>/epics" -F title=@<title-file> -F description=@<body-file> -f labels=…`
  - Child Sub-Epic: create it as an Epic, then link via the Epic Links API
    `glab api --method POST "groups/<group>/epics/<parent_iid>/epics" -f child_epic_id=<child_id>`.
  - Issue: `glab issue create -R <project> -t "$(cat <title-file>)" -d "$(cat <body-file>)" -l "…"`, then attach to its Sub-Epic with
    `glab api --method POST "groups/<group>/epics/<subepic_iid>/issues/<issue_id>"`.
- Fallback path (no group / not Premium): create **every** level as an issue with scoped labels
  (`type::epic`, `type::sub-epic`, `type::issue`, `Epic::<name>`); after children exist, edit each
  parent's description to list them as a task list (`- [ ] #<iid>`).

**GitHub**
- Default (label + task-list): `gh issue create -R <owner/name> --title "$(cat <title-file>)" --body-file <body-file> -l "type:epic"`
  (then `type:sub-epic`, `type:issue`). After children are created, `gh issue edit <parent> --body-file <body-file>`
  to append the child task list (`- [ ] #<num>`). Optionally group Sub-Epics under a milestone
  (`gh api repos/<owner>/<name>/milestones`).
- Native sub-issues (enhancement): if the org supports them, link child→parent with the
  `addSubIssue` GraphQL mutation; on any error, silently fall back to the task-list scheme.

### Step 6 — Write the result report (immediate output)
Write `reports/backlog/backlog-export-result.md` (frontmatter required): a table of every created
item with its level, title, URL, and source traceability, plus any nodes skipped/failed and why.
Print the Epic URL(s) to the user.

## Acceptance Criteria

- Every new service has exactly one `walking-skeleton` Issue, first in its Sub-Epic's order, and no
  sibling Issue that depends on the wiring it establishes is ordered before it.

- A `backlog-plan.md` + `backlog-manifest.json` are written and approved **before** any remote
  create call.
- Every Issue has at least one verifiable acceptance criterion and a source-report reference, and
  every criterion is written as an unticked `- [ ]` checkbox so downstream skills can tick it.
- Every parent created on the task-list scheme lists its children as `- [ ] #<iid>` boxes (the
  native Epic/sub-issue path uses the links instead — no duplicate list).
- Every created item carries a `## Delivery Status` section (status line `status::todo`, unticked
  stage checklist), so downstream skills render delivery state in place instead of adding it later.
- Every node traces to a source report; Key Results cite a metric/SLO/NFR ID (or are marked `TBD`).
- Re-running does not create duplicates; created URLs are recorded in the manifest.
- No fabricated numbers, endpoints, or requirements — everything derives from the reports.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:design-microservices | Input source (target architecture) |
| /architect:design-implementation | Input source (How → Issues) |
| /architect:review-synthesizer | Input source (remediation Issues) |
| /product:map-domains | Input source (Sub-Epic axis) |
| /product:define-features | Input source (feature Issues) |
| /product:design-sla, /product:define-nfr | Input source (Key Results) |
