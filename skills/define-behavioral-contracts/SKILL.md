---
description: |
  Define what the target system has to do, as technology-neutral behavioral contracts, and map each
  legacy behavior to where it lands: preserved, improved, retired or undecided, many-to-many across
  services, with orphans on both sides counted and every change owned by a named person.
argument-hint: '[--behaviors=<ids>] [--dry-run] [--auto] [--lang=en|ja]'
model: opus
disable-model-invocation: true
---

# Behavioral Contracts and Mapping

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:define-behavioral-contracts [--behaviors=<ids>] [--dry-run] [--auto] [--lang=en|ja]`

## Desired Outcome

After discovery and the baseline, the project knows what the legacy system does. It does not yet
say what the new system has to do, and those are different questions: some of what the old system
does is wanted, some is a defect nobody fixed, some is unused, and some nobody has decided. This
skill writes the answer down in two artifacts under `reports/10_migration/`
(@rules/migration/system-migration-verification.md §11):

- **Behavioral contracts** (`BCT-`) — one statement per obligation of the target system, in
  given / when / then form with its side effects and how outcomes are compared, written so the same
  statement can be run against the legacy system and against the target. A contract names no
  framework, table, endpoint or class of either system.
- **Behavior mappings** (`MAP-`) — where each legacy behavior lands. Many-to-many: one behavior may
  be split across services, several may merge into one target function. Each mapping carries a
  disposition — `preserve`, `improve`, `retire` or `unknown` — the legacy seams it leaves, the
  target functions it reaches, and the requirements and design elements it corresponds to
  (`FR-`, `RULE-`, `EX-`, `AGG-`, `STM-`).
- **The target inventory** — the target functions the design names, so that a function no legacy
  behavior and no requirement accounts for is visible, the same way an unmapped behavior is.
- **Deviations** (`DEV-`) — every improvement and every retirement, proposed here and approved by a
  named owner with a reason.

## Decision Criteria

- **Observed is not approved.** A behavior the baseline observed is what the legacy system does. It
  becomes an obligation of the target only when a contract says so and a person approves the
  contract. A contract on the basis `observed_legacy` pins what was seen; one on the basis
  `approved_business` pins what a person decided. The skill never turns the first into the second.
- **A known defect is not carried over by default.** A behavior reviewed as a `defect` stays in the
  catalog as observed — that is what the legacy system does — and its mapping is `improve` or
  `retire` with a deviation, or `unknown` with a question. `preserve` on a defect is refused; if the
  business does want the behavior kept, it is reviewed again as approved, by a person.
- **A change has an owner and a reason.** `improve` and `retire` each need a deviation. The skill
  writes it as `proposed`; approving it takes a named owner, who decided, when, and why
  (@rules/reports/open-questions.md). A proposed deviation allows nothing yet.
- **Undecided is a disposition.** When nobody can say whether a behavior is kept, the mapping is
  `unknown` with an Open Question. That is a finding; guessing `preserve` hides it.
- **Count from both ends.** Every behavior ends in a mapping or is listed as an orphan, and every
  target function ends in a mapping or is listed as an orphan. An unmapped behavior is work the
  target silently drops; an unmapped target function is work nobody asked for or a behavior
  discovery missed.
- **Reuse what the project already agreed.** Where an example map (`RULE-`, `EX-`) or an acceptance
  scenario already states an outcome, the contract restates that example and cites it. A contract
  that says something different from an approved example is a conflict to raise, not a second truth.
- **A contract that changed is unverified.** Editing what a contract requires invalidates the
  verification run against its earlier content. The tool records that; do not carry a `passed`
  forward by hand.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/10_migration/behavior-catalog.json | Required | /architect:discover-behaviors |
| reports/10_migration/migration-baseline.json | Recommended | /architect:capture-baseline — which behaviors were observed, and where a run contradicted discovery |
| reports/00_requirements/requirements-definition.md | Recommended | /architect:define-requirements — `FR-`, and `RULE-` / `EX-` for requirements product did not map |
| reports/02_spec/examples/ | Recommended | /product:example-map — `RULE-` and `EX-` per feature |
| reports/03_design/target-architecture.md | Required | /architect:design-microservices — the target services |
| reports/03_design/aggregates/aggregate-manifest.json | Recommended | /architect:design-aggregate — `AGG-`, commands and events |
| reports/03_design/state-machines/state-machine-manifest.json | Recommended | /architect:design-state-machine — `STM-` |
| reports/03_design/api-specifications/ | Recommended | /architect:design-api — the target operations |
| reports/07_test-specs/ | Recommended | /architect:generate-test-specs, /architect:generate-acceptance-tests — scenarios already written |

Without a target design there is nothing to map to: stop and say which design skill to run.

## Progress Registry

Before the first step, record `define-behavioral-contracts` in the project's
`work/pipeline-progress.json` as `in_progress`; at the end, `completed` (or `failed`) with `outputs`
and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress` Contract). Both
writes go through the tool, which leaves the other pipeline's phases, options and gates as they are:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" stamp . define-behavioral-contracts in_progress
```

A project without the registry (`/architect:init-output` never ran) gets none from this skill.

## Steps

1. **Check what is there.** Validate the artifacts and bring an older project to the current schema
   version. `--behaviors` narrows the run to a comma-separated list of `BHV-` ids; a rerun updates
   the entries it finds by id and never renumbers.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" validate .
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" upgrade .
   ```

2. **Take the target inventory.** List every function the target design names — operations,
   events, jobs, data elements, screens, internal use cases — one item per function with its
   service, its kind, its name as the design writes it, and the file that names it; add the `FR-` /
   `AGG-` / `STM-` it comes from where the design says. Write it as `target_inventory` with the
   design files read in `sources`. Present it and confirm, unless `--auto`.
3. **Map each behavior.** For every behavior in scope, find the target functions that take over its
   work and write the mapping: `legacy` (one or several behaviors), `target` (one or several
   inventory items), `legacy_seams` (where the legacy system exposes it: an action, a table, a
   trigger, a job), `upstream` (the requirement and design nodes it corresponds to) and a
   `rationale`. `relation` follows the shape — `split` when one behavior lands in several
   functions, `merged` when several land in one. Allocate ids with
   `system_migration_artifacts.py next-id . MAP-`. A behavior with no counterpart is not forced
   into one: it gets a `retire` mapping if someone decided that, and otherwise stays unmapped and
   is reported as an orphan.
4. **Set the disposition** of each mapping, by the criteria above:

   | Disposition | When | Needs |
   |---|---|---|
   | `preserve` | the target does what the legacy system does | nothing more; not allowed on a `defect` |
   | `improve` | the target deliberately does something else | a deviation saying what changes and why |
   | `retire` | the target does not do it | a deviation saying why it may go |
   | `unknown` | nobody has decided | an Open Question |

   Ask the questions now in an interactive run; under `--auto` they are recorded `unasked` and the
   disposition stays `unknown`.
5. **Account for the target functions nothing maps to.** A function that exists for a requirement
   and has no legacy counterpart gets a `new` mapping citing the requirement in `upstream`. A
   function with neither is left unmapped and reported: either the design carries something nobody
   asked for, or discovery missed the behavior behind it.
6. **Write the contracts.** One per obligation: `behaviors`, `clauses` (given / when / then),
   `side_effects`, and `comparison` — `exact`, or `normalized` / `semantic` with each normalization
   named (a generated id ignored, a timestamp compared to the second, an error compared by class).
   Take the wording from the example map or acceptance scenario when one covers the case and cite
   it in `upstream` and `acceptance`; otherwise from the baseline's observed outcome. `basis` is
   `observed_legacy` for a preserved behavior that was observed and `approved_business` for an
   improvement or for a behavior nobody observed. Every contract starts `draft`, `revision` 1,
   `verification.status: unverified`. Allocate ids with `next-id . BCT-`.
7. **Propose the deviations.** One `DEV-` per improvement or retirement: what the legacy system
   does, what the target does, the reason, `status: proposed`, `applies_to` naming the behaviors,
   contracts and mappings it covers.
8. **Collect the approvals.** Present the draft contracts and the proposed deviations to the people
   who own them. Record an approval as `approved_by` / `approved_at` on a contract and as `owner`,
   `decided_by`, `decided_at` on a deviation. Under `--auto` nothing is approved.
9. **Revise, validate, measure, trace.** `revise` gives every contract whose content changed its
   next revision and fingerprint and moves a verification of the earlier content out of the way.
   Fix every violation `validate` reports before the others.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/behavior_contracts.py" revise .
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" validate .
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/behavior_contracts.py" links . out=reports/10_migration/mapping-links.json
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" trace .
   ```

10. **Report** — `reports/10_migration/behavioral-contracts.md`, from `reference/contracts-report.md`:
    the numbers exactly as `links` printed them. While `mapping_is_complete` is false the first
    paragraph says what is still open.

`--dry-run` performs steps 1–2, prints the target inventory and the behaviors it would map, and
writes nothing. The shape of a contract and a mapping is `reference/contract-shape.md`.

## Output

| File | Content |
|------|---------|
| `reports/10_migration/behavioral-contracts.json` | The contracts, each with its revision, fingerprint, basis and verification |
| `reports/10_migration/behavior-mappings.json` | The mappings with their dispositions, and the target inventory |
| `reports/10_migration/approved-deviations.json` | Proposed and approved deviations |
| `reports/10_migration/migration-manifest.json` | Updated: the artifacts now present |
| `reports/10_migration/mapping-links.json` | Orphans on both sides, dispositions, services, changes waiting — as the tool computed it |
| `reports/10_migration/behavioral-contracts.md` | The report |

Write the report in the language configured in `work/pipeline-progress.json`
(`options.output_language`). The JSON artifacts, ids and field values stay in English.

## Acceptance Criteria

- `system_migration_artifacts.py validate` reports no violation
- Every behavior in scope is in a mapping or listed as an orphan, and every target function of the
  inventory is in a mapping or listed as an orphan; the report gives both lists
- Every mapping but a `new` one has a disposition; `improve` and `retire` cite a deviation, and
  `unknown` cites an Open Question
- No behavior reviewed as a defect is mapped `preserve`, and no contract pins a defect on the basis
  `observed_legacy`
- No contract or deviation is approved without a named person; under `--auto` none is approved
- No contract names a technology of either system
- Every contract that restates an example or a scenario cites it
- After the run no contract carries a verification of content it no longer has

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:discover-behaviors, /architect:capture-baseline | Input — the behaviors, and which of them were observed |
| /architect:define-requirements, /product:example-map | Input — `FR-`, `RULE-`, `EX-`; the examples a contract restates |
| /architect:design-microservices, /architect:design-aggregate, /architect:design-state-machine, /architect:design-api | Input — the target services and functions |
| /architect:generate-test-specs, /architect:generate-acceptance-tests | Input — scenarios already written, cited in `acceptance` |
