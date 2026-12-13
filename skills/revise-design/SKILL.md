---
description: |
  Act on design-review findings unattended: revise in place, run missing skills, re-review.
argument-hint: '[target_path] [--rounds=<n>] [--delegate=<name>]'
model: opus
---

# Revise the Design After Review

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

**Usage:** `/architect:revise-design [target_path] [--rounds=<n>] [--delegate=<name>]`

## Desired Outcome

After `/architect:review-synthesizer` returns `FAIL` or `CONDITIONAL_PASS`, every finding has been
dealt with in the one way that fits it — revised, produced, asked, or named as beyond a run — and
the review has been repeated on what changed. The verdict that results is the reviewers', not this
skill's: nothing here changes a threshold, a severity or a score.

## Decision Criteria

**Why revise and not rerun.** `--rerun-from=<design phase>` regenerates whole documents, and a
regenerated document is a new document to review: on the `ec-monolith` sample the second review of
a regenerated design raised 45 findings that were mostly new (#376). A revision changes the
sections a finding names and leaves the rest as reviewed.

**One class per finding.** Read each finding's recommendation and ask what closing it takes:

| Class | Closing it takes | The plan item names |
|-------|------------------|---------------------|
| `edit` | A change to documents that exist: a rule made precise, a missing column, a contradiction between two documents removed, a step added to a plan | `documents` |
| `run` | An output another skill writes: an estimate, a design not yet written, generated tests, a validator's result | `skill` |
| `decision` | An answer to an open question — the recommendation says "decide", "confirm with", "approve", or cites an `OQ-` that is not `answered` | `questions`, and the `documents` to revise once answered |
| `external` | A fact or an approval no run can produce: a third party's real capability, a measurement on a system that does not exist yet, sign-off by a named person | `reason` |

A finding that needs more than one takes the class furthest down the table. Do not class a
finding `edit` because wording could be found that makes it disappear: a document that states an
unverified fact as an assumption has recorded the gap, not closed it — that finding is `external`,
and the assumption is written down as part of an `edit` to the same documents only when the
recommendation asks for it.

**Decisions stay with people unless delegated.** Without `--delegate`, a `decision` item is not
acted on: it is `waiting`. With `--delegate=<name>`, a question that has a documented default or a
recommended option among its Options offered is answered with it, by the rules of
@rules/reports/open-questions.md §6, and the Answer cell ends `(delegated: <name>)`. Never answered by
delegation: a question whose Impact opens with `design-forking:` (§5 of that rule), and a question
with no option the design itself recommends. Those stay `waiting` whatever the flag says.

## Prerequisites

| File | Required | Source |
|------|----------|--------|
| `reports/review/review-synthesis.json` | Required | `/architect:review-synthesizer` — with verdict `PASS` there is nothing to do: say so and stop |
| `reports/review/individual/*.json` | Required | the review perspectives; a finding's `source_ids` lead to the detail |
| `work/context.md` § Open Questions | Recommended | the questions a `decision` item names |
| `work/pipeline-progress.json` | Recommended | which phases ran, and their `outputs` — the owner of each document |

## Options

- `--rounds=<n>`: how many revise-and-review rounds at most; default `2`, at most `5`.
- `--delegate=<name>`: answer delegable questions with their documented default, recorded as
  delegated to this person (§ Decision Criteria). Without it no question is answered.

## Step 1: Plan

Write `work/revision-plan.json` — one item per finding of the synthesis, no finding left out:

```json
{
  "schema_version": 1,
  "round": 1,
  "review_id": "<review_id of the synthesis this plan was made from>",
  "items": [
    {"finding": "SYN-010", "class": "edit", "status": "planned",
     "documents": ["reports/03_design/api-specifications/operation-contracts.md"],
     "change": "setStock takes an expected quantity; mismatch is 409"},
    {"finding": "SYN-005", "class": "run", "status": "planned", "skill": "estimate-effort"},
    {"finding": "SYN-001", "class": "decision", "status": "waiting", "questions": ["OQ-041", "OQ-049"],
     "documents": ["reports/03_design/scalardb-transaction.md"]},
    {"finding": "SYN-002", "class": "external", "status": "unresolved",
     "reason": "the payment provider's idempotency behaviour can only be confirmed with the provider"}
  ]
}
```

Then `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/revision_plan.py" <project_dir>`: fix what it
reports before acting on the plan. It refuses an `edit` of a document that does not exist (that is
`run`), a question the store does not hold, and a design-forking question listed as `delegated`.

## Step 2: Decisions

Only with `--delegate`. For each `decision` item, answer its delegable questions in
`work/context.md` (Status `answered`, the Answer as above), append `QUESTION_ANSWERED` to the audit
log for each (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/audit_log.py" <project_dir> QUESTION_ANSWERED phase=revise-design ref=OQ-### detail="<answer> (delegated: <name>)"`),
and list the ids under the item's `delegated`. An item all of whose questions are now `answered`
goes on to Step 3 with its `documents`; any other stays `waiting`.

## Step 3: Edits

Group the `edit` items (and the `decision` items released by Step 2) by document, and revise each
document once, with every item that touches it in hand — two findings about one section are one
change. For each document:

- its owner is the phase that lists it in `outputs` in the registry; read that skill's SKILL.md for
  the document's rules (template, validators, the `Differences from …` sections) and keep to them;
- change the sections the findings name, and what those changes make untrue elsewhere in the same
  document. Do not rewrite sections no finding touches, and do not regenerate the file;
- a decision a later phase depends on that the revision changes is a new ADR superseding the old
  one (@rules/design/architecture-decision-records.md), never an edit of an accepted record;
- update `generated_at` in the frontmatter and add the finding ids to a `revised_for` list there.

Revise documents one after another when two findings span them (the schema, then the transaction
design, then the API contract), so the later edit reads the earlier one. Where sub-agents are
used — one per document that shares no finding with another — pass each the findings, the
recommendation text and this section, on the owning phase's `model` from
@skills/common/skill-dependencies.yaml.

Then run every validator the owning skills name over what changed, each as its own command:
`validate-cross-references.py <project_dir> <the revised paths>`, and for a revised schema, API
contract, state machine, aggregate or ADR its own tool (`validate-openapi-contract.py`,
`tools/lib/adr_records.py`, `state_machine_manifest.py`, `aggregate_manifest.py`,
`domain_event_catalog.py`). A finding of a validator in a revised file is fixed now.

Last, the Revision Propagation Check of `/architect:review-synthesizer` Step 5, for every claim a
revision retracted: search all of `reports/**` — OpenAPI and SDL files included — for the
retracted wording and remove it where it survives. Write that wording, as the old documents had
it, under the item's `retracted` list: `revision_plan.py` refuses to let the item close while any
of it is still in a design document.

## Step 4: Runs

After every edit of Step 3 is written, never beside them: a skill run earlier reads the documents
as they were and cites what the round is superseding. For each `run` item, invoke the named skill
with the Skill tool, unattended (it asks nothing; what it would ask becomes an `unasked`
question). A skill that is not registered, or that fails, leaves the item `unresolved` with the
reason in `note`. Several items naming one skill are one invocation. A skill invoked for an item
of another class — an estimate a `decision` item called for — is named under that item's
`skills_run`, so the plan shows everything the round ran.

## Step 5: Closure

Before the full review, check the round's own work: a fresh review renumbers and re-reads
everything, and cannot say which of these items it considers settled. For the items Steps 2–4
acted on, start read-only readers (`architect:design-reviewer`, `model: "sonnet"`, about ten items
each, the readers one after another), each given the findings — title, description, recommendation
and `source_ids` detail — and the paths of the item's `documents`, and nothing about what was
changed. For every finding it returns `resolved` or `not resolved` and the document and section
that shows it.

Write each answer as the item's `closure` (`{"verdict": "…", "where": "…"}`). `resolved` makes the
item `closed`. `not resolved` goes back to Step 3 once, with the reader's place as the thing to
fix, and is read again; still `not resolved`, the item is `unresolved` with the reader's reason in
`note`. Then `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/revision_plan.py" <project_dir> summary`.

## Step 6: Review Again

The reviews number their findings afresh, so the plan would no longer match. First keep the
synthesis this round answered: copy `reports/review/review-synthesis.json` to
`work/revision-rounds/round-<n>-synthesis.json` and write that path as the plan's `synthesis` —
`revision_plan.py` then checks the plan against it.

Re-run the review perspectives whose inputs changed — each perspective reads
`reports/03_design/**` and `reports/08_infrastructure/**`, so after any edit that is normally all
of the perspectives the synthesis scored — two at a time, waiting for both before the next two,
so their dimension readers fit under the sub-agent limit
(@skills/common/sub-agent-patterns.md § When a sub-agent cannot be started) — then
`/architect:review-synthesizer`, which marks each finding of the new synthesis `carried_from` an
id of the kept one or new. Stamp each as the
registry rules say (@skills/common/progress-registry.md): `in_progress` before, `completed` with
`outputs` and `summary` after, and move the earlier review files aside first with
`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/supersede_outputs.py" <project_dir> <phase> stamp=<UTC stamp>`.

Read the new verdict. Stop when it is `PASS` or `CONDITIONAL_PASS`, when `--rounds` is reached, or
when the round did not converge: no item closed, or the new synthesis carries over as many
findings as the round closed (more rounds will not help — say so, with both counts).
Otherwise move the plan to `work/revision-rounds/round-<n>-plan.json` and write the next one from
the new synthesis (no `synthesis` key: it answers the live file) with `round` raised by one, carrying
`waiting` and `unresolved` items over when the new synthesis still holds the finding they answer
to, and go to Step 2.

## Completion Criteria

1. `work/revision-plan.json` exists for the last round and
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/revision_plan.py" <project_dir> summary` exits 0
2. Every revised document passes its owning skill's validators, and no document was regenerated
3. `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/review_synthesis.py" <project_dir>` and
   `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/registry_check.py" <project_dir>` exit 0
4. The reply gives, per round, the verdict with its scores and counts, how many findings of the
   new synthesis are carried over and how many are new, any dimension a review scored itself, and
   four lists: closed in this run (each with its closure); waiting for a decision (each question id, its owner, and whether `--delegate` could
   have answered it); external (each with its reason); unresolved (each with what failed). When
   the last verdict is `FAIL`, it says which thresholds are still missed and whether the `external`
   and `waiting` items alone account for it

Output language: `options.output_language` of the registry, for the reply and for every revised
report; the plan file's keys and classes stay as written here (@rules/reports/output-conventions.md).

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:review-synthesizer | Input source, and re-run each round |
| /architect:pipeline | Runs this skill after a `FAIL` verdict when given `--revise` |
| /architect:start | The interactive path: asks the `waiting` questions instead of leaving them |
