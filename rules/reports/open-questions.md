# Rules: Open Questions (all skills)

Applies to **every skill that would write `TBD`** — product, architect, scalardb alike.

An Open Question is a decision the run needs and does not have. The default response is to **ask
the user through `AskUserQuestion`**, with free text available for whatever the options cannot
express. `TBD` is what remains *after* asking — never the first move.

## 1. Resolution order

1. **Resolve it yourself** from what is already available: `--input` documents, existing
   `reports/**`, `work/context.md`, `work/traceability.json`, the version-pinned OKF bundle
   (@rules/knowledge/okf-knowledge-bundle.md), a registry lookup (@rules/delivery/dependency-versions.md). Never ask
   for something an input document already answers — re-asking is a defect, not diligence.
2. **Ask the user** with `AskUserQuestion` (interactive runs). This is the premise: an unknown that
   the user owns gets asked, in the run that needs it.
3. **Record what is left** as a `TBD` plus an Open Questions entry with a status saying *why* it is
   still open (§6).

In an interactive run, writing `TBD` for an item that was never asked is a defect. Guessing a value
is always a defect.

## 2. What to ask — and what never to ask

| Ask the user | Do not ask |
|--------------|------------|
| Decisions the user owns: scope in/out, priority, target numbers, budget, naming, tradeoffs, terminology, ownership, which of two designs to take | Facts you can look up — dependency versions, ScalarDB behavior, config keys, API shapes. Look them up |
| Confirmations that change the artifact: a consistency class, an SLO, a bounded-context boundary | Anything an input document or an upstream report already states |
| A choice between candidates you derived and can describe the consequences of | Verification the user cannot perform in-session — trademark clearance, vendor quotes, legal review, a security audit. These are `external` entries with an owner, not questions |

Two adjacent contracts are **not** Open Questions and keep their own rules: confirming a resolved
dependency-version set (@rules/delivery/dependency-versions.md §4 — looked up first, then confirmed per
`--confirm-versions`) and the validation gate's assumption tests (@rules/product/assumption-validation.md
— an `ASM-` is tested against reality, not answered in chat). Do not convert either into an `OQ-`.

**Budget the asking.** Prioritize by collapse impact — ask what changes the artifact, defer what is
cosmetic. Target at most 3–4 questions per stage and 2 rounds per skill; a long interrogation gets
abandoned, and an abandoned interview yields worse answers than a short one.

## 3. Question shape

- **1–4 questions per `AskUserQuestion` call.** Batch related ones into a single call rather than
  firing them one at a time.
- `header` ≤ 12 characters; `question` is one sentence, ending in a question mark.
- **2–4 options**, mutually exclusive, each a *candidate answer the skill derived from context* —
  not a generic placeholder. Each `description` states the downstream consequence of choosing it
  ("Strong consistency — pulls this process into a single ScalarDB transaction"), so the user is
  choosing an outcome, not a word.
- Put the recommendation **first**, labelled `(Recommended)`, when the skill has one.
- Use `multiSelect: true` when the answers are not exclusive (which channels are in scope, which
  personas to model).
- Use `preview` when the options are concrete artifacts to compare — mock layouts, schema
  fragments, token sets, naming candidates. `preview` works on single-select questions only, so a
  question that needs previews cannot also be `multiSelect`.
- Add an explicit **"Defer — record as TBD"** option only where deferral is a legitimate answer.
  Choosing it creates the Open Questions entry (`deferred`) with owner and impact; it does not
  discard the question.
- **Never author an "Other" option.** The harness always appends one, and it is the free-text path
  (§4). Authoring one duplicates it and eats an option slot.

## 4. Free text is always available — and must be usable

The appended "Other" option accepts arbitrary text. Design every question so that path stays open:

- When the option set is plausibly incomplete, say so in a `description` — "choose Other to enter
  the exact figure" / "choose Other to name a different owner".
- For an **inherently free-form answer** (an exact numeric target, a product name, a URL, a
  rationale, a list), take one of two shapes:
  1. `AskUserQuestion` whose options are **representative bands or candidates** — `p95 < 100 ms` /
     `< 500 ms` / `< 1 s` — so a user with a precise number reaches it through Other; **or**
  2. a plain chat question, when no meaningful bands exist. Ask it in prose and wait — do not skip
     straight to `TBD` because the answer would not fit a menu.
- **Record free text verbatim** and mark it as free text. It was not constrained by the options, so
  downstream skills must not treat it as if it had selected one. Never round a free-text answer to
  the nearest option — that silently discards the user's actual answer.
- Normalize only units, formats and IDs (`"about half a second"` → `p95 ≤ 500 ms`), and echo the
  normalization back for confirmation when the value becomes a requirement.
- A free-text answer that reveals the question was wrong (wrong framing, wrong granularity)
  supersedes the question: re-ask the corrected one rather than filing the answer under the old.

## 5. `--auto` and non-interactive runs

Do not ask. Every unresolved item becomes an Open Questions entry with status `unasked`, carrying
**the question text and the options that would have been offered**, so a later interactive pass — or
the user reading the report — can answer it directly instead of rediscovering it. `report` and
`review` surface these prominently, both reading the one store (§6) —
`/product:report` renders them into its HTML header (@rules/product/review-and-report.md), and
`define-requirements` renders the architect-relevant rows into
`reports/00_requirements/open-questions.md` as a first-class deliverable.

**A design-forking question is not answered by assuming.** Most unasked questions are cheap to
revisit: the answer changes a value or a paragraph. A few decide the shape of everything written
after them, and an unattended run that picks one spends its whole design and review budget on
the pick before anyone hears of it. These are design-forking:

- the transaction model of a flow that crosses aggregates or services — one transaction, or a
  saga with compensation;
- what the caller observes: a synchronous result against asynchronous acceptance, a changed status
  code, a new intermediate state a client has to handle;
- which system owns a piece of state during a migration.

For these the unattended default is fixed, not chosen: **keep what the existing system does** — on
the legacy path, the behaviour its callers observe today (a flow that is one local transaction and
answers synchronously stays atomic and synchronous in the target); on the greenfield path, what
the requirements state, and where they are silent the option that adds no behaviour a client must
handle. Record the question `unasked` as usual, open its Impact cell with `design-forking:` and
the default taken, and write the alternative as the option not taken. A skill that wants the other
branch — a saga because the services cannot share a transaction, asynchronous acceptance because
the charge is slow — says why in the same entry and still designs the default: the alternative is
adopted when a person answers, and that answer reruns the design from the skill that recorded it.
An orchestrator lists the `design-forking:` entries first in its final message.

## 6. Recording

### The store is one file

**`work/context.md` § Open Questions is the store — for every plugin, for the whole project.**
Not one per plugin: a question the product run recorded and the architect run answers is the same
question, and two files cannot hold one answer without drifting. This is the same rule
`work/traceability.json` follows (@docs/design.md §1.5 — never start a second graph).

`reports/00_requirements/open-questions.md` remains a **deliverable**, but it is a *view*: the rows
from the store that the architect run needs a reader to see, rendered at the point
`define-requirements` writes its reports. It is regenerated from the store, never edited as a
source. An artifact's own `## Open Questions` section is a view in the same sense — the rows that
artifact's `TBD`s point at.

Consequences that are easy to get wrong:

- **Allocate IDs from the store, never from a view.** The next ID is `max(OQ-###) + 1` over the
  whole store. Both pipelines write it, so an ID chosen by scanning only your own reports collides:
  product minting `OQ-004` and architect minting `OQ-004` for different questions produces two
  questions with one ID and no way to tell them apart afterwards.
- **Allocate at the moment of writing, and re-read first.** Skills run in parallel (the review
  phase, two design skills side by side), and two of them reading `max + 1` in the same window mint
  the same ID. Read the store immediately before appending, append at once, and re-read after your
  last write of the run: an ID that another skill took meanwhile is **yours to renumber** (the
  entry you wrote later), with every view you rendered re-rendered. No skill holds a reservation.
- **A band answer leaves a number open.** When the recorded answer is a band or a condition ("a
  grace period, length TBD"), the question is `answered` and the concrete value is a **new** entry
  that cites it (`OQ-023: the grace period in minutes — follows OQ-011`); a later skill writes
  `TBD (OQ-023)`, never `TBD (OQ-011)` for an answered question.
- **Answer in the store, then re-render the views.** Updating a view alone loses the answer the
  moment anything reads the store — which is what the next skill does at its read-context step (§7).
- **A view never holds a row the store does not.** If a skill has a question worth writing into its
  own `## Open Questions` section, the row goes into the store first.

One row per question:

| Field | Meaning |
|-------|---------|
| `OQ-###` | Stable ID, allocated once and reused when the question is re-asked later |
| Question | The question as it was (or would be) asked |
| Status | `answered` \| `deferred` \| `unasked` \| `external` |
| Answer | The chosen option, or the free-text answer verbatim marked `(free text)`. Empty unless `answered` |
| Options offered | The options presented (or that would have been) — lets a later pass re-ask without re-deriving |
| Owner | Who must answer — required for `deferred` / `unasked` / `external` |
| Impact | Which downstream phases / IDs are blocked or are proceeding on an assumption |
| Asked at | ISO8601, when it was put to the user |
| Role | The decision role whose answer the question needs — one of @docs/decision-roles.md (`product owner`, `architect`, `operations`, …). `Owner` is the person, `Role` the seat; a question with an owner and no role is a question nobody can route when the owner leaves |

The store's table opens with exactly this header, and every row follows its column order:

```
| ID | Question | Status | Answer | Options offered | Owner | Impact | Asked at | Role |
```

A store written before the `Role` column existed has eight columns; the first skill that writes
to it (or `workshop_sheet.py collect`, when a signed role arrives) appends `| Role |` to the header and an empty cell to every existing row rather than
starting a second table. Readers find columns by the header, so both shapes read.

The first column is headed `ID`, not `OQ-###`: the report builder and the UI views find the table
by that cell, and a store headed otherwise read as empty — a report whose summary said "0 open
questions" beside 52 recorded ones.

Rules:

- A `TBD` written into an artifact **carries its question ID** — `TBD (OQ-012)` — so review and
  report can join placeholder to question.
- `answered` means the artifact no longer says `TBD` for it: substitute the answer at the
  placeholder and keep the entry as the decision record.
- `external` items are never presented as cleared (trademark, availability, audit) — they stay open
  with an owner until evidence arrives.
- **A user answer that contradicts an input document or an upstream artifact wins** — but the
  contradiction is recorded in the entry (what the document said, what the user answered) and
  surfaced to the artifact that carried the old value. Never overwrite it silently.
- **Every question is also an event in the audit log** (@skills/common/progress-registry.md
  § Audit Log), so who answered what, and when, survives outside the store: when a question is
  put to the user, `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/audit_log.py" <project_dir> QUESTION_ASKED phase=<phase> ref=OQ-###`; when its row becomes
  `answered`, `QUESTION_ANSWERED` with the answer in `detail=`; when it is recorded `deferred`,
  `external` or `unasked`, `QUESTION_DEFERRED` with the status and owner in `detail=`. One
  command per question, after the store write; a batch of questions is a batch of commands.

## 7. Carrying questions forward

At its "read context" step, every skill loads the store (§6) and picks up any `deferred` /
`unasked` entry **in its own domain that it now needs an answer to**. It re-asks that entry in its
own first `AskUserQuestion` batch — reusing the recorded options, refined by what is now known —
and updates the entry **in place in the store, under the same `OQ-` ID**, then re-renders any view
that shows it. Answering never creates a duplicate entry, and a question already `answered` is
never re-asked.

This is what makes the store single-file rather than per-plugin: the entry `/product:define-scope`
recorded `unasked` is the entry `/architect:define-requirements` answers, and the entry a later
`/product:adapt-change` reads back as answered. Questions cross the plugin boundary in both
directions — product asks what architect resolves, and an architect answer changes what a product
rerun may assume — so neither side owns the file.

## 8. Other runtimes

Codex and the omnigent loader have no `AskUserQuestion` tool. They present the identical content as
a numbered list, followed by an explicit "or type your own answer" line, and wait for the reply — a
typed answer matching no number is a free-text answer and is recorded per §4. See `AGENTS.md`
§ Runtimes.

## 9. Workshop mode — several people answer

`AskUserQuestion` reaches one person in one session. The questions of a requirements, scope,
aggregate or validation phase belong to a room — the product owner, a domain expert, the
architect, operations — who are rarely the one typing. A skill that offers `--workshop` runs the
same elicitation and hands the questions to that room as a sheet instead of asking the session:

1. Derive the questions and their options exactly as §2–§3 say, and record each in the store
   (§6) with status `unasked`, its options, its `Owner` and its `Role`.
2. Render the sheet: `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/workshop_sheet.py" <project_dir>
   render <phase> ids=OQ-###,OQ-### plugin=<plugin>` writes `work/workshop/<phase>.md` — one
   section per question with its role, tick-box options and `Answer:` / `Answered by:` / `Role:`
   lines — and appends one `QUESTION_ASKED` per question to the audit log.
3. Stamp the phase `awaiting_approval` in `work/pipeline-progress.json`, write the resume point
   (@skills/common/progress-registry.md § Resume Point), tell the user where the sheet is and who
   it is for (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/open_questions.py" <project_dir> by=role`
   lists it), and **stop**. Nothing downstream starts on a `TBD` the room has not seen.
4. People answer in the sheet — tick one option, or write under `Answer:`, and sign
   `Answered by:` — in any editor, in any order, over any number of days.
5. The next run of the phase (with or without `--workshop`) finds the sheet and collects it:
   `… workshop_sheet.py <project_dir> collect <phase> plugin=<plugin>` writes each answer into
   its store row (`answered`, the answer, the role when signed), appends `QUESTION_ANSWERED` with
   the signer as the actor — once per row it changed — and prints what was answered, what the
   store had already settled (`superseded`: the row was `answered` before the sheet came back,
   so the sheet's value is not written; `overwrite=true` when the room's answer is the one that
   should stand) and what is still pending. Substitute
   the answers at their `TBD (OQ-###)` placeholders (§6) and continue from the resume point. A
   question still pending stays `unasked` and the phase stays `awaiting_approval` — say so, name
   the role it waits on, and stop again rather than guess.

The sheet is a view (§6): the store is updated from it, never the other way round, and a sheet
whose questions were answered in-session meanwhile is simply superseded by the store — the tool
enforces this, so collecting the same sheet twice changes nothing the second time. Under
`--auto` there is no workshop: `--auto --workshop` is an error, the two mean opposite things.
