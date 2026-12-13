---
description: |
  Generate verification adapters for a system migration: a technology-neutral vocabulary of actions,
  state and effects, and one declarative HTTP, CLI or database adapter per system that prepares,
  executes, observes and resets, so one business scenario runs against legacy and target alike.
argument-hint: '[--system=legacy|target|both] [--dry-run] [--auto] [--lang=en|ja]'
model: sonnet
disable-model-invocation: true
---

# Migration Adapter Generation

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:generate-migration-adapters [--system=legacy|target|both] [--dry-run] [--auto] [--lang=en|ja]`

## Desired Outcome

The behavioral contracts say what has to hold in both systems. The systems cannot be asked the
same question yet: one takes a form post and keeps single-letter statuses in one table, the other
takes JSON and keeps words in three. This skill writes what stands between a contract and each
system — `reports/10_migration/migration-adapters.json` (@rules/migration/system-migration-verification.md §12):

- **The canonical model** — the actions a scenario can take, the state entities and effects it can
  observe, and the error classes it can meet, each named once in business terms and tied to the
  contracts it serves.
- **One adapter per system** — for each canonical action the calls that perform it and the
  projection of what comes back; for each entity and effect the call that reads it and its
  projection; and the calls that reset the system and load an initial state.

An adapter follows one protocol, which `tools/lib/migration_adapter.py` runs:

| Operation | What it does |
|---|---|
| **reset** | returns the system to empty |
| **prepare** | loads the scenario's initial state, then reads it back and compares it |
| **execute** | performs each step's action and projects the response or the error |
| **observe** | reads every canonical entity and effect after the last step |

The adapters are for verification. They are not the integration layer the target ships: the
anti-corruption layer translates for production traffic and may carry logic; an adapter translates
for a comparison and may not.

## Decision Criteria

- **An adapter does not compute.** It is data the runtime interprets. A call substitutes
  `${input.<field>}`, `${row.<field>}` in prepare, and `${env:NAME}`; a projection renames a field,
  casts it (`string`, `integer`, `decimal` with an optional `scale`, `boolean`) or translates a code
  through a `map`. There is no expression, condition or default, and a query that observes state is
  a plain column list. Where the two systems differ in substance — a total rounded another way, a
  row the other does not write — the adapter shows the difference; hiding it is the failure this
  skill exists to prevent.
- **No observation is left out.** Every canonical field is projected or declared `unobservable` with
  the reason, and every field a system returns is projected or put in `ignore` with the reason. A
  system that cannot show something says so; the runtime then reports it as not observed, and a
  comparison never passes over it.
- **A transport failure is not an answer.** A refused connection, a missing command, a timeout
  blocks the scenario. Only what the system itself answered is mapped to a canonical error class,
  and an answer with no class is reported `unclassified`.
- **Reset is part of the adapter and is checked.** A scenario starts from a state the adapter
  loaded and read back. An adapter with no working reset produces runs that depend on each other.
- **Deny by default.** An adapter's environment is `offline`, `test` or `staging`, never production.
  HTTP goes to this machine unless the adapter lists the host and is not `offline`. Every outbound
  effect of the system — mail, payment, messages to others — is `stub` or `blocked`; `real` needs
  the manifest's production authorization, which this skill does not set.
- **Credentials come from the environment.** A token, a password or a connection string is an
  `${env:NAME}` reference, resolved when the call is made and never written into the adapter, a
  report or the conversation. The runtime fails when the variable is unset and masks its value in
  what it returns.
- **Kept apart from production code.** An adapter's `location` is under `generated/` or a test
  tree, never under `src/main` of either system.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/10_migration/behavioral-contracts.json | Required | /architect:define-behavioral-contracts — what the actions have to make checkable |
| reports/10_migration/behavior-mappings.json | Required | /architect:define-behavioral-contracts — the legacy seams and the target functions |
| reports/10_migration/migration-baseline.json | Recommended | /architect:capture-baseline — how the legacy system is started, reset and observed |
| reports/03_design/api-specifications/ | Recommended | /architect:design-api — the target operations |
| reports/before/{project}/db-design/ or reports/03_design/ data model | Recommended | the tables each side keeps its state in |

## Progress Registry

Before the first step, record `generate-migration-adapters` in the project's
`work/pipeline-progress.json` as `in_progress`; at the end, `completed` (or `failed`) with `outputs`
and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress` Contract). Both
writes go through the tool, which leaves the other pipeline's phases, options and gates as they are:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" stamp . generate-migration-adapters in_progress
```

A project without the registry (`/architect:init-output` never ran) gets none from this skill.

## Steps

1. **Check what is there.** Validate the artifacts and bring an older project to the current schema
   version (`system_migration_artifacts.py upgrade .`). `--system` limits the run to one side; the
   canonical model is written either way.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" validate .
   ```

2. **Derive the canonical model from the contracts.** One action per thing a contract's `when` does,
   with the inputs it needs and the response fields its `then` speaks of; one entity per kind of
   state a `then` or a side effect speaks of, with a key; one effect per outbound side effect; one
   error class per refusal a contract names. Names are business words in `snake_case`, with no
   table, endpoint or class name of either system. List under each action the contracts it serves.
   Present the model and confirm, unless `--auto`.
3. **Choose the transports per system.** From the mappings' `legacy_seams` and `target` entries:
   `http` for an API, `cli` for a command or a batch entry point, `db` for state that only the
   database shows (`sqlite` natively; any other engine through a `command` that takes a statement
   as JSON on standard input and prints one JSON object per row). Addresses, paths and credentials
   are `${env:NAME}` references; list the variables in the report with what each is for, not with
   a value.
4. **Bind reset and prepare.** `reset` empties what the scenarios touch and restarts sequences.
   `prepare` has one call per canonical entity a scenario may seed, taking `${row.<field>}`, with an
   `encode` map where the system stores a code for a canonical value.
5. **Bind the actions.** For each canonical action the sequence of calls that performs it, the
   projection of the response, and the rules that turn the system's refusals — a status code, an
   exit code, a text — into canonical error classes. An action a system has no way to perform is
   `unsupported` with the reason.
6. **Bind the observations.** For each entity a read and a projection; for each effect a read of
   the stub or outbox that catches it. Declare `unobservable` with the reason where a system cannot
   show it.
7. **Declare the outbound effects** of each system — every external party it would call — as `stub`
   or `blocked`, with a note saying where the stub records what it receives.
8. **Validate and try it.** Fix every violation before running anything. Then run one scenario per
   canonical action against each adapter, in an environment this run started:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/system_migration_artifacts.py" validate .
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_adapter.py" check .
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/migration_adapter.py" run . adapter=ADP-001 scenario=work/scenarios/place-order.json out=reports/10_migration/evidence/adapters/place-order-legacy.json
   ```

   A scenario file is `{id, initial_state, steps}` in canonical terms (`reference/adapter-shape.md`);
   a later step takes an identifier from an earlier one as `${steps.<name>.response.<field>}`, so
   no scenario names an identifier of either system. A run that comes back `blocked` is fixed in
   the adapter or the environment, and reported when it cannot be. When a system cannot be started
   in-session, the adapter is still written and the report says it was never run.
9. **Report** — `reports/10_migration/migration-adapters.md`, from `reference/adapters-report.md`.

`--dry-run` performs steps 1–2, prints the canonical model, and writes nothing.

## Output

| File | Content |
|------|---------|
| `reports/10_migration/migration-adapters.json` | The canonical model and the adapters |
| `reports/10_migration/migration-manifest.json` | Updated: the artifacts now present |
| `reports/10_migration/evidence/adapters/` | The observation of each trial run |
| `reports/10_migration/migration-adapters.md` | The report |
| `generated/migration-adapters/<system>/` | What an adapter needs beside its definition: reset scripts, a stub, a database command wrapper |

Write the report in the language configured in `work/pipeline-progress.json`
(`options.output_language`). The JSON artifact, ids and field values stay in English.

## Acceptance Criteria

- `system_migration_artifacts.py validate` reports no violation
- Every canonical action is bound or declared unsupported in each adapter, and every entity and
  effect is observed or declared unobservable, each with its reason
- No adapter contains an expression, a condition or a default; every state query is a plain column
  list
- No credential, token or address of a shared system is written in the adapter, the report or the
  conversation; each is an `${env:NAME}` reference
- No adapter targets production, and no outbound effect is `real` without the manifest's
  authorization
- Each adapter that could be started was run on at least one scenario per action, and the report
  says which runs completed, which were blocked and why, and which adapters were never run
- Nothing was written under `src/main` of either system

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:define-behavioral-contracts | Input — the contracts the canonical model serves, the seams and target functions |
| /architect:capture-baseline | Input — how the legacy system is started and reset |
| /architect:design-api | Input — the target operations |
