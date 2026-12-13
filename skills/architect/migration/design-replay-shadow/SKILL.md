---
description: |
  Design production-derived verification for a migration: capture of approved, sanitized business
  sequences with their initial state, clock and watermark, replay in an isolated target compared
  by cause, and traffic mirroring to a shadow with separate stores and sinks and denied egress.
argument-hint: '[--dry-run] [--auto] [--lang=en|ja]'
model: opus
disable-model-invocation: true
---

# Record/Replay and Shadow Testing Design

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:design-replay-shadow [--dry-run] [--auto] [--lang=en|ja]`

## Desired Outcome

Written scenarios cover what someone thought of. Real sequences cover the rest. This skill
produces `reports/10_migration/replay-shadow.json` (@rules/migration/system-migration-stages.md §20) and a report:

- **Production** — the databases, topics and outbound endpoints that exist, so that the design
  can be checked against them.
- **Capture** — which flows, sampled how, sanitized by which rule per field, kept how long, read
  by whom, stored where; approved by a named person.
- **Sequences** — each captured sequence with the state version it started from, its clock and
  its logical watermark, and how each dependency is stood in for.
- **Replay** — in an isolated target with egress denied, compared by cause.
- **Shadow** (optional) — how traffic is mirrored without touching the live response; the
  shadow's own database, topics and sinks; egress denied; the lag limit and what makes state
  comparable.

This skill designs and judges. It does not capture traffic, mirror it, or read production: the
team's own tooling does, after the approval the design records.

## Decision Criteria

- **Approval before capture.** No sequence is listed while the capture is `proposed`. Who
  approves is a question for the user (@rules/reports/open-questions.md), and under `--auto` it is
  recorded `unasked` and the design stops at `proposed`.
- **Sanitize at the source, verify in the project.** Every personal or secret field has a rule:
  `drop`, `mask`, `tokenize` (stable, so one customer's sequences stay linked) or `synthesize`.
  Raw captures stay outside the repository; a file enters the project only after
  `migration_replay.py scan` passes. Nothing personal or secret is committed.
- **A sequence is replayable only with its start.** State version, watermark and clock are part
  of the sequence. A replay from anything else is `inconclusive`.
- **Compare causes, not arrival order.** Two steps with no causal link may arrive either way
  round; a step that lost a cause, gained one, or changed content is a difference.
- **The shadow has no way out.** Egress is denied by default; every production endpoint — payment,
  mail, events, webhooks — is replaced by a stub, a sandbox, a dropped sink or a separate topic;
  the shadow has its own database, topics and credentials. A run that delivers anything to
  production, or anywhere the design does not allow, has failed whatever else it shows; a run
  that did not observe its egress is `inconclusive`.
- **Lag and state decide comparability.** Over the lag limit, or on a state nobody confirmed
  compatible, the result is `inconclusive`, not a pass.
- **Mirroring never slows or changes the live path.** Asynchronous, droppable, sampled.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/10_migration/behavior-catalog.json, migration-adapters.json | Required | flows and the canonical form replays are compared in |
| reports/03_design/security-design.md | Recommended | /architect:design-security — data classification, access roles |
| reports/10_migration/migration-waves.json | Recommended | which side serves what, when |

## Progress Registry

Before the first step, record `design-replay-shadow` in the project's
`work/pipeline-progress.json` as `in_progress`; at the end, `completed` (or `failed`) with `outputs`
and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress` Contract):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" stamp . design-replay-shadow in_progress
```

A project without the registry (`/architect:init-output` never ran) gets none from this skill.

## Steps

1. **Read** the behaviors and their inputs (which fields are personal), the adapters, the
   security design's classification. List production's databases, topics and outbound endpoints;
   ask for the ones no document names.
2. **Capture design.** Scope, sampling, one sanitization rule per sensitive field, retention,
   access, storage. Present it and ask for the approval; record the answer.
3. **Replay design.** Environment, denied egress with its allow list, how dependencies are stood
   in for, how the clock is controlled.
4. **Shadow design**, when the team wants one: mirroring, isolation (database, topics, a sink per
   production endpoint, egress, credentials), comparison, sampling, retention, access. Use
   `reference/replay-shadow-shape.md`.
5. **Check.**

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_replay.py" check .
   ```

   `--dry-run` stops here.
6. **Sequences.** When the team has captured and sanitized sequences, scan each before listing it:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_replay.py" scan . file=reports/10_migration/replay/SEQ-001.json
   ```

   A file that does not pass is not copied in; say what was found and where the rule is missing.
7. **Runs.** A replay or shadow harness writes a run file (`reference/replay-shadow-shape.md`
   § Run file) with its events and its egress log. Record it:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_replay.py" record . run=reports/10_migration/replay/runs/run-1.json environment=test
   ```

   An isolation breach is reported to the user at once, before anything else.
8. **Report** — `reports/10_migration/replay-shadow.md` from `reference/replay-shadow-report.md`.

## Output

| File | Content |
|------|---------|
| `reports/10_migration/replay-shadow.json` | The design, the sequences and the runs |
| `reports/10_migration/replay/` | Sanitized sequences and run files |
| `reports/10_migration/evidence/replay/` | Each run with its verdict, indexed as evidence |
| `reports/10_migration/replay-shadow.md` | The report |

Write the report in the language configured in `work/pipeline-progress.json`
(`options.output_language`). The JSON artifact, ids and field values stay in English.

## Acceptance Criteria

- `migration_replay.py check` reports no violation
- The capture names who approved it, or is `proposed` with no sequence listed
- Every production endpoint has a sink in the shadow; egress is denied by default in replay and shadow
- Every listed sequence passed `scan`; no raw capture is in the project
- Every run's verdict comes from `record`; inconclusive runs are reported as such
- This skill captured nothing, mirrored nothing and read nothing from production

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:verify-behavioral-equivalence | Written scenarios; this skill adds recorded ones |
| /architect:generate-migration-adapters | The canonical form events are compared in |
| /architect:design-security | Classification and access roles the capture follows |
