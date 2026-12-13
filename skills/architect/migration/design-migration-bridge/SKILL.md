---
description: |
  Design how a legacy system and its replacement coexist while behavior moves over in waves: the
  seams, the bridge at each, who writes each piece of shared state in every wave, routing,
  cross-boundary transactions, prerequisites, stop criteria and rollback.
argument-hint: '[--dry-run] [--auto] [--lang=en|ja]'
model: opus
disable-model-invocation: true
---

# Migration Bridge and Wave Design

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:design-migration-bridge [--dry-run] [--auto] [--lang=en|ja]`

## Desired Outcome

Verification says the target does what the legacy system did. This skill designs how to get there
while both are in service: `reports/10_migration/migration-waves.json` (@rules/migration/system-migration-stages.md
§16) and a report a team can plan from.

- **State groups** — the pieces of state that change hands, and the key any of them can be split by.
- **Transaction groups** — the transactions the legacy system runs across several state groups.
- **Seams** — where requests enter: API, UI, batch, message, and other programs reading or writing
  the database directly. Each seam says what it reads and writes and what bridge stands at it.
- **Waves** — for each: the behaviors that move, who writes every state group, where every seam is
  routed, the prerequisites, the stop criteria, the rollback, and how each transaction that now
  crosses the boundary is handled and what that assumes.
- **Strategy** — strangler, branch by abstraction, parallel run or one cut — and the alternatives
  that were rejected, with reasons.

## Decision Criteria

- **One writer per state group, in every wave.** Legacy, target, or both split by a declared
  partition key. A write is routed to the side that owns the state — never by percentage or
  cohort. A handler on the other side writes only through a bridge.
- **A transaction that crosses the boundary is named.** Where a wave leaves one legacy
  transaction's state on both sides, the wave says how it is handled — saga, outbox, reservation,
  idempotent retry — and writes down the assumption that makes it safe. An unstated assumption is
  asked, not filled in (@rules/reports/open-questions.md).
- **Direct database access is a seam.** Reports, exports, other applications and operators reading
  or writing the tables are found from the catalog's `table` dependencies and asked about; each one
  gets a seam and a bridge, or the owning wave is blocked by it.
- **Incremental only when it is safe.** When state cannot be partitioned and its transactions
  cannot be handled across the boundary, say so: choose one wave, record
  `incremental_unsafe_because`, and name who decided. Do not design waves that need two writers.
- **The bridge is production code; an adapter is not.** The verification adapters of
  `migration-adapters.json` drive systems for tests. A bridge is designed, reviewed and deployed
  as part of the product, at its own location, and is never an adapter reused.
- **Every wave can stop.** Stop criteria are observable conditions with a threshold, not
  intentions. Rollback is either a method with the fate of the data written during the wave, or a
  statement that the wave is irreversible, why, and what roll-forward means.
- **The tool checks; the skill designs.** `tools/lib/migration_waves.py` holds the rules. A
  violation is fixed in the design, not worded around.
- **This skill does not approve.** A wave is `approved` only on a named person's decision in this
  conversation; under `--auto` every wave stays `proposed`.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/10_migration/behavior-catalog.json, behavior-mappings.json | Required | /architect:discover-behaviors, /architect:define-behavioral-contracts |
| reports/10_migration/migration-adapters.json | Recommended | /architect:generate-migration-adapters — to keep bridge and adapters apart |
| reports/03_design/ (context map, transaction design, API design) | Recommended | the design phases |

## Progress Registry

Before the first step, record `design-migration-bridge` in the project's
`work/pipeline-progress.json` as `in_progress`; at the end, `completed` (or `failed`) with `outputs`
and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress` Contract):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" stamp . design-migration-bridge in_progress
```

A project without the registry (`/architect:init-output` never ran) gets none from this skill.

## Steps

1. **Read** the catalog (behaviors, `dependencies`, the inventory), the mappings (where each
   behavior lands, `legacy_seams`), and the target design. Validate first:
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" validate .`
2. **State groups.** Group the tables and stores by what changes together and by which target
   service takes them. Record a `partition_key` only where rows can be divided cleanly by it.
3. **Transaction groups.** From behaviors of kind `transaction` and from the code: every
   transaction that touches more than one state group.
4. **Seams.** One per way in. For each, the behaviors behind it, the state groups it reads and
   writes, and the bridge: `facade`, `acl`, `proxy`, `event_relay`, `batch_handoff`, `db_view`, or
   `none`. Ask about direct database consumers the code does not show.
5. **Strategy.** Compare at least two; record the rejected ones with reasons. When no safe split
   exists, design one wave.
6. **Waves.** Order them by dependency. For each wave fill every field of
   `reference/waves-shape.md`: ownership of every state group, routing of every seam, and a
   `cross_boundary` entry for every transaction group or seam whose state is on both sides.
7. **Check, and fix what it reports.**

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_waves.py" check .
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_waves.py" plan .
   ```

   `--dry-run` shows the design and the check's result and writes nothing.
8. **Report** — `reports/10_migration/migration-waves.md` from `reference/waves-report.md`.
   Present each wave for approval; record only the decisions given.

## Output

| File | Content |
|------|---------|
| `reports/10_migration/migration-waves.json` | Strategy, state groups, transaction groups, seams, waves |
| `reports/10_migration/migration-waves.md` | The report, with the dependency graph and the ownership matrix |

Write the report in the language configured in `work/pipeline-progress.json`
(`options.output_language`). The JSON artifact, ids and field values stay in English.

## Acceptance Criteria

- `migration_waves.py check` reports no violation
- Every wave states ownership, dependencies, routing, prerequisites, stop criteria and rollback
- No seam that writes is routed by percentage or cohort
- Every cross-boundary transaction has a handling and a written assumption
- No bridge location is a verification adapter's
- No wave is `approved` without a named approver from this conversation
- Nothing was deployed, routed or written to either system by this skill

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:define-behavioral-contracts | Input — where each behavior lands |
| /architect:assess-migration-readiness | A wave's prerequisite is a ready gate for its behaviors |
| /architect:design-microservices, /architect:design-scalardb | The target's boundaries and transaction design |
