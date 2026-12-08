---
description: |
  Generate navigable HTML UI mocks of the key screens from the domain stories and the design system,
  after comparing 2 to 3 approaches per priority job.
argument-hint: '[--fidelity=lo|mid] [--auto] [--lang=ja|en]'
model: sonnet
---

# UI Mocks

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

Produce one deliverable:

1. **Navigable UI mocks** — `reports/02_spec/ui-mocks/` (one self-contained HTML file per screen,
   inline CSS, wired into a clickable prototype):
   - A short **solution-exploration note** per priority job: 2–3 approaches compared, one selected
     with rationale
   - The screens the selected approach needs, **derived from the domain story for that persona×job**
     — each numbered activity in the story becomes a screen interaction — each annotated with the
     `STORY-`/`JNY-`/`JOB-` it serves and the `CMP-` components it uses
   - **Wired for screen transitions**: each screen's flow-advancing action is a real `<a href>` to
     the screen for the next activity in the story, so a reader can **click through the whole story
     end to end**. Story sequence is encoded in the file name (`{STORY}-NN-{slug}.html`); each screen
     carries a back link and a step indicator. Branches/alternate paths from the story link to their
     target screens; a missing step is a disabled `TBD` link, never a dead end
   - A per-story **flow index** (`{STORY}-index.html`) that lists the activity sequence and links to
     step 1 — the entry point for clicking through that story
   - **Styled by the active design system**: the system's `tokens.css` is injected into each screen
     so all mocks share one visual language (color/space/type). At **mid** fidelity, component
     styles are applied too; at **lo** fidelity, only tokens
   - Fidelity per `--fidelity` (default `lo`) — readable function and data over visual polish

## Invocation

```
/product:generate-ui-mock [--fidelity=lo|mid] [--auto] [--lang=ja|en]
```

| Argument/Flag | Required | Description |
|---------------|----------|-------------|
| `--fidelity=lo\|mid` | Optional | `lo` (default) = tokens only; `mid` = tokens + design-system component styles. Capped by the active system's `fidelity_support`. |
| `--auto` | Optional | Generate without elicitation; pick the best-justified approach automatically |
| `--lang` | Optional | Override output language (UI copy) |

## Decision Criteria

- **The domain story is the axis, and the screens are wired to it.** When a domain story exists for
  the persona×job, the screen flow follows the story's numbered activities (one activity ≈ one screen
  interaction), and the activity *order* becomes the **click path**: each screen's flow-advancing
  action links (`<a href>`) to the next activity's screen so the reader can step through the story.
  Do not invent a flow that contradicts the story; if the story is missing a step, render the link as
  a disabled `TBD` (never a dead end) and note it.
- **Navigation is part of the mock, not a separate concern.** Every screen is reachable by clicking
  from the story's flow index through to the end. File names encode the story and step
  (`{STORY}-NN-{slug}.html`) so links are deterministic; every screen has a back link and a
  step-N-of-M indicator; story branches link to their target screens. A mock that can't be clicked
  through in story order is incomplete.
- **The design system is the visual language.** Resolve the active system from
  `work/pipeline-progress.json` → `options.design_system`; inject its `tokens.css` into every screen
  and reference tokens (never hard-coded values). No system configured → fall back to ad-hoc lo-fi
  styling and note it. Never silently invent a competing palette.
- **Explore before drawing.** Each priority job gets 2–3 approaches compared and one selected with
  an explicit rationale — the mock is a rendering of a *chosen* solution for the story's flow.
- **Readability over fidelity.** A reader must be able to tell what function and what data each
  screen involves. Lo-fi is fine; ambiguous is not.
- **Nothing unmotivated on a screen.** Each element orients, shows state or leads to the next
  action; decoration is removed, not swapped (`@rules/product/ui-restraint.md`). Copy is the
  persona's words for their task — literal verbs and nouns, never the positioning statement, the
  tech stack or a pipeline ID. No status badge on a default state, no emoji as icons, no cards in
  cards. The trace annotations, step indicator and back link are **prototype chrome**: one plain
  strip outside the screen's own frame, so no ID appears inside the product UI.
- **Trace every screen** to a `STORY-` activity (when present) / `JNY-` opportunity / `JOB-`.
- **Stop condition**: each priority job has a selected approach and its screens rendered as
  self-contained HTML, each screen annotated with its `STORY-`/`JNY-`/`JOB-`, **and the whole story
  is clickable from its flow index through to the last activity** (every flow-advancing action links
  to the next screen; gaps are `TBD` links, not dead ends).

## Prerequisites

| Input | Required/Recommended | Source | If missing/empty |
|-------|---------------------|--------|------------------|
| `reports/01_ux/domain-stories/` | Recommended | `/product:create-domain-story` | proceed; derive the screen flow from journey opportunities directly, note the thinner basis |
| `design-system/{active}/tokens.css` | Recommended | `/product:design-system` | proceed with ad-hoc lo-fi styling; note no design system was applied |
| `reports/01_ux/journey-maps.md` | Required | `/product:map-journey` | block with a message — screens derive from opportunities |
| `reports/01_ux/positioning.md` | Recommended | `/product:design-positioning` | proceed; note positioning gaps as `TBD` |
| `reports/01_ux/personas.md` | Recommended | `/product:generate-persona` | proceed with the primary persona only |

## Process

1. **Read context** — domain stories, journey opportunities, positioning, personas, and the active
   design system (`options.design_system` → `design-system/{name}/tokens.css` + `components.md`),
   `work/traceability.json`.
2. **Explore solutions** — per priority job, sketch 2–3 approaches, compare, select with rationale.
   Apply `@rules/product/ui-to-domain.md`.
3. **Enumerate screens & order them** — walk the domain story's numbered activities and map each to a
   screen interaction (one activity ≈ one screen step), preserving the activity order as the screen
   sequence; fall back to journey opportunities for any persona×job without a story. Assign each
   screen a deterministic file name `{STORY}-NN-{slug}.html` (NN = zero-padded step). Note any
   branches/alternate paths and any missing steps (→ `TBD`).
4. **Lay out & render** — element placement → self-contained HTML per screen, injecting the design
   system's `tokens.css` inline and referencing tokens. At `--fidelity=mid`, also apply the `CMP-`
   component styles; at `lo`, tokens only. No active system → ad-hoc inline CSS (noted): black on
   white, system font, no accent color. Write UI copy from the domain story's wording.
5. **Wire the flow** — in each screen, make the flow-advancing action a real `<a href>` to the next
   activity's screen; add a back link to the previous screen and a `step N of M` indicator; link
   branches to their target screens; render any missing step as a disabled `TBD` link. Write a
   per-story flow index `{STORY}-index.html` that lists the activity sequence and links to step 1.
6. **Annotate** — tag each screen with `STORY-` (when present) / `JNY-` / `JOB-` and the `CMP-` used,
   in the prototype strip outside the screen frame.
6b. **Audit** — run the eight checks of `@rules/product/ui-restraint.md` §4 on every screen and fix
   each failing row by removing the element or rewriting the string. Note in the exploration note
   that the audit ran and what it removed.
7. **Verify navigability** — confirm every screen is reachable by clicking from its flow index to the
   last activity, with no dead ends (gaps appear only as `TBD` links).
8. **Upsert traceability** (@docs/design.md §1.5 rule 5) — add one `SCR-` node per screen to `work/traceability.json` with
   Upstream `STORY-`/`JNY-`/`CMP-` references, the `next`/`prev` screen edges, and the
   selected-approach rationale. The `SCR-` ID is what `define-features` cites as each `FEAT-`'s
   upstream, so the chain from journey through story to feature runs through these IDs — a screen
   without one breaks it exactly here.
9. **Record** — write the HTML files + the flow indexes + the exploration note; append decisions to
   `work/context.md`.

## Output

`reports/02_spec/ui-mocks/` — one self-contained HTML file per screen (named `{STORY}-NN-{slug}.html`),
a per-story flow index `{STORY}-index.html` linking the activity sequence, plus a solution-exploration
note. Each screen is annotated with `STORY-`/`JNY-`/`JOB-`, carries back/next navigation, and is
reachable by clicking through the story in order from its flow index.

## Reference Materials

| Resource | Purpose |
|----------|---------|
| `@rules/product/ui-to-domain.md` | Solution exploration, screen derivation, lo-fi fidelity rule |
| `@rules/product/ui-restraint.md` | The motivation test, the smells to keep out of a screen, and the per-screen audit (§4) |

## Related Skills

| Skill | Relationship |
|-------|-------------|
| `/product:create-domain-story` | Upstream — its activities are the screen-flow axis |
| `/product:design-system` | Upstream — supplies the tokens/components (visual language) |
| `/product:map-journey` | Upstream — opportunities drive the screens |
| `/product:design-positioning` | Upstream — positioning informs the screens |
| `/product:define-features` | Downstream — extracts features from these mocks |
| `/product:define-data-model` | Downstream — derives entities from these mocks |
| `/product:adapt-change` | Re-runs this skill when the solution changes |
