# The human gates of a migration run

A gate is decided by a named person on the outputs of the phase before it. The orchestrator
presents the summary and the question; it does not answer for the user.

| Gate | After | Present | Ask |
|---|---|---|---|
| `catalog_review` | `discover-behaviors` | Behaviors by observation status and risk; inventory items uncovered or out of scope; sources not read; unknown scope; conflicts between sources; open questions | Is this what the system does, as far as anyone can tell — and are the risk ratings and the out-of-scope decisions right? |
| `contract_approval` | `define-behavioral-contracts` | Contracts by status and basis; mappings by disposition; deviations by status with their owners; behaviors with no mapping; target functions with no origin | Are the contracts what the target has to do, and is each deviation approved by the person who owns it? Draft contracts and proposed deviations stay unverified until they are. |
| `adapter_review` | `generate-migration-adapters` | The canonical model; per adapter, every projection and translation table, every ignored leaf with its reason, every field declared unobservable, the outbound modes | Do the adapters say what each system really returns? An adapter is the measuring instrument: a translation table that is well formed and false, or a field ignored "as display only", hides a defect from every later check. Someone who knows each system reads its adapter. |
| `readiness_decision` | `assess-migration-readiness` | The gate verdict and each criterion; coverage by dimension; the three kinds of result; behaviors not verified with reasons; every unknown | Given this, does the offline stage go on, or does work return to an earlier phase? A `not_ready` verdict can be accepted as the current state; it cannot be recorded as ready. |

## What a decision covers

A decision covers the outputs the phase completed with. It is asked again when the phase is
completed again, and when one of the phase's outputs is changed outside a phase run afterwards.

A rejection sends the phase back: the tool reports it as the next phase to run, and nothing after
it starts.

## What the orchestrator does not do

- Record a decision from an earlier conversation, an assumed default, or `--auto`.
- Approve a contract, a deviation or the readiness thresholds — those approvals live in the
  artifacts and belong to the phase skills and the people they name. A gate records that someone
  looked at the whole and decided to go on.
