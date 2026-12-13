# Rules: Motivated UI (design-system, generate-ui-mock, generate-frontend, review)

Reference for keeping generated interfaces from reading as machine-made. A generator left to
itself converges on the average of the templates it has seen, favours what looks finished at a
glance over what works, and lets its own instructions leak onto the screen. The result is
recognisable before a single feature is read. These rules are the counterweight.

## 1. The motivation test

Every visual or verbal element on a screen must do one of three things for the person using it:
**orient** (what this is, where they are), **communicate state** (what changed, what is wrong,
what is in flight), or **lead to the next action**. An element that does none is decoration and is
removed. "It looked plain without it" is not a motive; neither is "modern software has one".

A recorded brand fact is a motive: a color, typeface or gradient that traces to a `POS-` decision
or to an imported system (`--import`) stays, whatever it is. These rules constrain what the
pipeline *chooses*, never what the product's brand already *is*.

## 2. The smells

| # | Smell | Looks like | Do instead |
|---|-------|-----------|------------|
| 1 | Eyebrow labels | A tiny uppercase, letter-spaced, often monospace tag above a heading or card: a section number, `// CONFIGURATION`, `STATUS: OPTIMAL` | The heading alone. Monospace is for code, terminal output and identifiers a user copies |
| 2 | Context leakage | Copy that reports how the thing was built or briefed: the tech stack, "processed locally", the positioning statement as a slogan, a pipeline ID, a database field used as a label, the server's state ("queued", "not processed yet") instead of the user's | Read every string as the user. Name their object and their task; say what happened to *their* thing and what they can do next |
| 3 | Fake telemetry | `ACTIVE`, `LIVE`, `SYNCED`, `VERIFIED` pills and pulsing dots on things that are always so; invented KPI tiles | A badge marks a state that is **not the default** (disconnected, failed, 3 left to sync). Only an in-flight process animates. Numbers come from the data the story's activity involves |
| 4 | Default palette | Unprompted indigo/violet primary, diagonal gradients, blurred "aurora" blobs, glass blur | Neutrals carrying contrast plus one accent with a recorded reason. A flat color wherever a gradient has no reason |
| 5 | Card inception | Every block in a bordered, rounded, shadowed box; boxes inside boxes; a grid of identical cards; tabs or notches protruding from a card edge | Structure with spacing, type scale and a divider rule. The primary work area is large; secondary detail is compact. A card is for a repeated, self-contained item |
| 6 | Emoji as icons | An emoji in front of headings, navigation items, buttons, bullets | No emoji in controls or headings. One single-weight icon set, an icon only where it adds meaning a label lacks |
| 7 | Performative copy | Marketing verbs (elevate, supercharge, unleash, streamline, empower, unlock, transform, seamless, intuitive); "not just X — it's Y"; a greeting with a slogan; a hint that restates its button; a disabled button whose label is an instruction | Literal nouns and verbs: "Assign bugs, track progress", "Open tasks". A button is verb + object and keeps that label when disabled; the reason sits beside it. The same holds in the output language — its equivalents of these words are the same smell |
| 8 | The tasteful over-correction | Avoiding #4 by landing on the other average: cream paper background, editorial serif with a monospace pairing, terracotta or sage accents, decorative `//` | Fit the look to the medium and the domain. An inventory tracker for warehouse staff and a reading app do not share a visual language; say in one sentence why this one fits |

## 3. Where each skill applies them

**design-system (build mode)** — the choices are made here, so most smells are prevented here.

- **Color**: neutrals + one accent. The accent traces to `POS-`; with no brand evidence it is asked
  (@rules/reports/open-questions.md) and, unanswered, stays a restrained neutral-first palette with the
  accent `TBD` — not a fallback to #4 or #8. No gradient token without a recorded reason.
- **Type**: a system font stack is a legitimate choice. A named typeface carries a reason. A
  monospace family is a token only for code and copyable identifiers.
- **Motion**: durations and easings for state transitions. No looping, ambient or scroll-driven
  motion token; the one repeating animation is an in-flight indicator.
- **Radius / elevation**: few steps. Elevation separates layers (menu, dialog), it does not outline
  content.
- **Components**: `Badge`/`Status` declares variants for non-default states only. `Card` states
  what it is for and is not nestable. Icons come from one named set. There is no eyebrow component.
- **`guidelines.md`**: a "Rationale" line (why this look fits this domain and these personas, in one
  sentence) and a "Voice & tone" section carrying smell 2 and 7 as rules for whoever writes copy.
- **Incorporate mode**: normalize, do not restyle. Record a smell the imported system contains as an
  observation in `guidelines.md`; changing it is the owner's decision.

**generate-ui-mock** — lo-fi is restraint by construction; keep it that way at `mid`.

- Copy is written for the persona doing the story's activity, in their words from the domain story
  and ubiquitous language — not from the positioning statement or the vision.
- **Trace annotations are prototype chrome, not product UI.** `STORY-`/`JNY-`/`JOB-`/`CMP-` tags,
  `step N of M` and back links live in one plain strip visibly outside the screen's own frame, so
  they cannot be mistaken for eyebrows the product would ship. Inside the frame, no ID appears.
- With no design system, the ad-hoc fallback is black-on-white, system font, no accent color.
- Run the §4 audit on every screen before recording it.

**generate-frontend** — port, do not embellish. A component gets nothing its `CMP-` entry or its
mock screen does not have: no added animation, gradient, badge, icon or copy. The prototype strip
is not ported; IDs go to traceability and code comments, never to rendered text. Story names and
sample args follow smell 7 too.

**review** — when `reports/02_spec/ui-mocks/` exists, a screen failing a §4 row is a consistency
finding: `minor`, or `major` when copy leaks internals (smell 2) or a badge states something
untrue (smell 3). Location is the screen file and the row.

## 4. Audit (run per screen)

| Check | Pass | Red flag |
|-------|------|----------|
| Motivation | Every animation, gradient, border and shadow communicates state or hierarchy | Present because the screen "looked empty" |
| Eyebrows | Monospace and numbering only on real code, output or serial identifiers | A tagged, numbered label above a heading |
| Telemetry | Badges and pills only on dynamic, exceptional or non-default states | A pulsing dot on a static thing; `Verified` on an internal tool |
| Leakage | Copy is about the user's task and objects | Stack, architecture, brief, pipeline ID or field name in user-facing text |
| Voice | Plain functional nouns and verbs | Any verb or adjective from smell 7; a hint repeating its control |
| Containers | Spacing and type contrast carry the structure | Nested cards; a wall of identical bordered boxes |
| Icons | One icon set, each icon with a function | Emoji in headings, navigation or buttons |
| Fit | The look is explained by the domain and the personas | Palette or type recognisable as smell 4 or 8 with no recorded reason |

A failing row is fixed by **removing**, not by substituting another flourish. When in doubt between
two treatments, ship the quieter one.

## Sources

- birep — *LLM UI Smells & How to Avoid Them* (gist `bb865b2799d3f86d55fde62d7911afbb`): the
  "motivated move" principle, the smell taxonomy and the audit this file adapts to the pipeline
- `@rules/product/design-system.md` — the token and component layers these rules constrain
