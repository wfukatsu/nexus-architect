---
description: |
  Design how data moves from a legacy system to its replacement and how the two are reconciled:
  consistent snapshot, change capture, ordering, idempotent apply, deletes, identity mapping, field
  transformations, schema drift, lag. Exercises the design on sample streams before real data moves.
argument-hint: '[--dry-run] [--auto] [--lang=en|ja]'
model: opus
disable-model-invocation: true
---

# Data Migration and Reconciliation Design

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:design-data-migration [--dry-run] [--auto] [--lang=en|ja]`

## Desired Outcome

A wave cannot hand a state group to the target until the target holds the same data. This skill
designs how it gets there and how anyone would know: `reports/10_migration/data-migration.json`
(@rules/migration/system-migration-stages.md §17) and a report.

- **Approach** — the snapshot and what marks its point (the watermark); the capture of changes
  after it, their ordering, the key that makes a redelivered change recognizable, the lag limit,
  and how a restart resumes.
- **Entities** — per entity: source and target store and key, how identities map, every field's
  transformation and whether it loses information, the fields dropped and why, how deletes
  travel, and the counts and sums that are compared.
- **Schema drift** — how a change the design does not describe is detected, and whether the
  pipeline stops or quarantines it.
- **Reconciliation** — record level and aggregate level, at one logical point, and what a mismatch
  blocks.

The design is exercised with `tools/lib/migration_reconcile.py` on sample streams and exports
before it is built: the applier and the reconciliation are a reference for the semantics, and are
not the production pipeline.

## Decision Criteria

- **Compare at one point or not at all.** Source and target are reconciled only at the same
  watermark and within the lag limit. Anything else is `inconclusive`, which is not a pass.
- **Nothing lost is ignored.** A change that cannot be transformed stops the pipeline or goes to
  quarantine; a quarantined change and a gap in a row's versions are findings until resolved. The
  design has no option to skip.
- **Order and idempotency are designed, not assumed.** Say what orders changes (per key or
  global), by which source position, and what identifies a change so that a redelivery, a replay
  after restart and a late arrival do no harm. A delete outlives late updates to the same row.
- **Numbers keep their precision.** A decimal field states its scale; a value that does not fit
  is refused, never rounded. A transformation that loses information needs an approved deviation.
- **Identity is mapped on purpose.** `preserved`, `prefixed`, or `mapped` with a table that lives
  as long as both systems do. Other entities' references follow the same mapping.
- **Reuse the database skills.** Target schema and DDL come from `/architect:migrate-database` and
  its routers; the current schema and its hazards from `/architect:investigate-db-design`;
  statement-level SQL from `/architect:design-sql-migration`. This skill designs the movement and
  the proof, not the schema.
- **No production data in the design.** Sample streams and exports are synthetic or sanitized;
  credentials are references, never values (@rules/migration/system-migration.md §4).

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/10_migration/behavior-catalog.json, migration-adapters.json | Required | the canonical entities and both schemas |
| reports/10_migration/migration-waves.json | Recommended | /architect:design-migration-bridge — the state groups |
| reports/01_analysis/ or the database investigation | Recommended | /architect:investigate-db-design |

## Progress Registry

Before the first step, record `design-data-migration` in the project's
`work/pipeline-progress.json` as `in_progress`; at the end, `completed` (or `failed`) with `outputs`
and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress` Contract):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" stamp . design-data-migration in_progress
```

A project without the registry (`/architect:init-output` never ran) gets none from this skill.

## Steps

1. **Read** both schemas (the adapters' state projections name every column on each side), the
   waves' state groups, and any database investigation. Ask what the source can offer for change
   capture — a log, triggers, an outbox — and what marks a consistent point.
2. **Approach.** Choose the snapshot method and the watermark; the change capture, its ordering
   and idempotency key; the lag limit; the restart procedure.
3. **Entities.** For each state group's stores: keys, identity mapping, one entry per field with
   its transformation, the dropped fields with reasons, the delete handling, and at least a count
   and one sum where a money or quantity field exists. Use `reference/data-migration-shape.md`.
4. **Drift and reconciliation.** Choose `stop` or `quarantine`; state the common point and what a
   mismatch blocks.
5. **Check.**

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_reconcile.py" check .
   ```

6. **Exercise the design.** Write a small synthetic change stream and a source export under
   `reports/10_migration/data/` that include, for at least one entity: a redelivered change, an
   out-of-order pair, a delete followed by a late update, a change with an unknown field, and a
   value on the edge of a decimal's scale. Then:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_reconcile.py" apply . stream=reports/10_migration/data/stream.json state=reports/10_migration/data/target.json
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_reconcile.py" reconcile . source=reports/10_migration/data/source.json target=reports/10_migration/data/target.json
   ```

   Read every finding. A finding the design should have prevented is a change to the design; a
   finding that is correct stays in the report. `--dry-run` stops before this step.
7. **Report** — `reports/10_migration/data-migration.md` from
   `reference/data-migration-report.md`.

## Output

| File | Content |
|------|---------|
| `reports/10_migration/data-migration.json` | The design |
| `reports/10_migration/data/` | The sample stream, export and store the design was exercised on |
| `reports/10_migration/evidence/reconciliation/` | Each reconciliation result, indexed as evidence |
| `reports/10_migration/data-migration.md` | The report |

Write the report in the language configured in `work/pipeline-progress.json`
(`options.output_language`). The JSON artifact, ids and field values stay in English.

## Acceptance Criteria

- `migration_reconcile.py check` reports no violation
- Every entity has an identity mapping, a transformation per field, a delete handling and aggregates
- The design was exercised on a stream containing a redelivery, an out-of-order pair, a delete
  with a late update and a drifted change, and the report shows what each produced
- No reconciliation at different watermarks is reported as a match
- No sample file holds production data or a credential
- Nothing was read from or written to a production database by this skill

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:design-migration-bridge | The state groups whose data moves, wave by wave |
| /architect:migrate-database, /architect:investigate-db-design, /architect:design-sql-migration | Schema, DDL and SQL — reused, not repeated |
| /architect:verify-behavioral-equivalence | Behavior; this skill is about the data underneath |
