---
description: |
  Turn the UI mocks into a runnable React + TypeScript frontend under generated/frontend/: Atomic
  Design components, design tokens, routing and Storybook stories.
argument-hint: '[--design-system=<name>] [--out=<path>] [--confirm-versions|--no-confirm-versions] [--refresh-versions] [--auto] [--lang=ja|en]'
model: sonnet
---

# Frontend Code Generation (React + Storybook)

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Desired Outcome

Produce one deliverable: a runnable React + TypeScript frontend scaffold under
**`generated/frontend/`** that an engineer can `npm install && npm run storybook` (or
`npm run dev`) without further wiring. It is the **implementation** of the UI mocks — the mocks show
*what each screen does and in what order*, the design system supplies *the visual language*, and this
skill turns both into reusable, story-backed React components organized by **Atomic Design**.

1. **Atomic-Design component library** — `generated/frontend/src/components/` split into
   `atoms/`, `molecules/`, `organisms/`, `templates/`:
   - Each `CMP-` from the design system's `components.md` becomes a component at the right atomic
     level (primitives → atoms; composed → molecules/organisms; page layouts → templates).
   - Per component: `Component.tsx` (typed props from the component's variants/states),
     `Component.module.css` (styling that references **design tokens only**, never raw values), and
     `Component.stories.tsx`.
2. **Pages + routing** — `src/pages/` (one page per UI-mock screen) and `src/app/router.tsx`:
   - Each `{STORY}-NN-{slug}.html` mock → a `Page` component composed from templates/organisms.
   - The story flow (`next`/`prev`) is wired with **react-router**, so the click-through path of the
     mock becomes real navigation; a missing step renders a disabled `TBD` route, never a dead end.
3. **Token theme** — `src/styles/tokens.css` (copied from the active design system's `tokens.css`)
   loaded globally and injected into Storybook via a `preview` decorator, so app and stories share
   one visual language.
4. **Storybook registration** — `.storybook/{main.ts,preview.ts}` plus a `*.stories.tsx` per
   component, with one story per **variant/state** declared in `components.md` (args/controls
   derived from the props). Pages also get a story.
5. **Runnable scaffold** — `package.json`, `vite.config.ts`, `tsconfig.json`, and an `index.html`
   entry, pinned to a coherent React 18 + Vite + Storybook 8 + TypeScript toolchain.

## Invocation

```
/product:generate-frontend [--design-system=<name>] [--out=<path>] [--confirm-versions|--no-confirm-versions] [--refresh-versions] [--auto] [--lang=ja|en]
```

| Argument/Flag | Required | Description |
|---------------|----------|-------------|
| `--design-system=<name>` | Optional | Override the active design system. Default: `options.design_system` from the progress file. |
| `--out=<path>` | Optional | Output root. Default `generated/frontend/`. |
| `--confirm-versions` / `--no-confirm-versions` | Optional | Confirm the resolved dependency versions with the user, or adopt them silently. Default: ask interactively, adopt under `--auto`; project default via `options.confirm_versions`. See @rules/delivery/dependency-versions.md. |
| `--refresh-versions` | Optional | Ignore a fresh `work/version-decisions.json` and re-resolve every version from its registry. |
| `--auto` | Optional | Generate without elicitation; resolve every ambiguity with the best-justified default and log it. |
| `--lang` | Optional | Override output language (UI copy / comments). Code identifiers stay English. |

## Decision Criteria

- **Atomic Design is the decomposition, the design system is the source of parts.** Map each `CMP-`
  to exactly one atomic level (atom/molecule/organism) and each UI-mock screen to a template + page.
  Do not invent components that have no `CMP-` or screen origin; if a screen needs a part the design
  system lacks, ask whether to reuse a named existing part or add a new one (@rules/reports/open-questions.md);
  only if that stays unanswered, generate it at the inferred level and flag it `TBD` with an Open Question.
- **Tokens only, never raw values.** Every `*.module.css` references `var(--token-*)` from
  `tokens.css`. A hard-coded color/space/type value is a defect. No active design system → copy the
  ad-hoc lo-fi styling from the mocks and note that no token theme was applied.
- **Port, do not embellish.** A component or page gets nothing its `CMP-` entry or mock screen does
  not have — no added animation, gradient, badge, icon, emoji or marketing copy
  (`@rules/product/ui-restraint.md` §3). The mock's prototype strip (trace IDs) is not ported: IDs
  go to traceability and code comments, never to rendered text.
- **The mock's click path becomes routing.** Page routes and their `next`/`prev` links follow the
  story order encoded in the mock file names (`{STORY}-NN-{slug}.html`). A gap in the story is a
  disabled/`TBD` route, never a dead end — mirroring the mock's navigability contract.
- **Every component is story-backed.** Each component has a `*.stories.tsx` with one story per
  variant/state from `components.md`; props/controls are typed. A component without a story is
  incomplete.
- **Every component is test-backed through its stories.** Each `*.stories.tsx` is also the fixture
  for a Vitest + Testing Library test that renders every story (`composeStories`) and asserts the
  role/label the design system's `components.md` states for that variant; each page has a routing
  test (`next`/`prev` lead where the story order says); and one Playwright smoke walks the mock's
  click path end to end. Tests are written next to the component **before** its implementation is
  filled in (@rules/delivery/tdd-workflow.md §2 — the story is the Red), and `vitest` coverage thresholds
  follow the Node defaults of @rules/delivery/ai-code-quality-gate.md §Test quality. A component without a
  test is as incomplete as one without a story.
- **The scaffold must actually run.** Dependency versions are mutually compatible and pinned; the
  generated `package.json` scripts (`dev`, `build`, `storybook`, `build-storybook`, `typecheck`, `test`, `test:coverage`, `test:e2e`)
  exist and are correct. Prefer a small, coherent toolchain over feature breadth.
- **Pinned versions are looked up, never recalled** (@rules/delivery/dependency-versions.md). Resolve React,
  TypeScript, Vite, Storybook, Vitest, Testing Library, Playwright, react-router and the Node engine range from their registries
  (`npm view <pkg> dist-tags --json`, `endoflife.date` for Node's LTS window), take the `latest`
  dist-tag rather than `next`/`canary`, and verify the set is mutually compatible — the newest of each
  is frequently not a working combination, and Storybook in particular gates on the Vite/React major.
  Present the version decision table for confirmation per `--confirm-versions` /
  `--no-confirm-versions` / `options.confirm_versions` (default: ask, except under `--auto`), and write
  it into the scaffold README plus `work/version-decisions.json`.
- **Trace every component** to its `CMP-`/`TOK-` and every page to its `STORY-`/screen.
- **Regeneration overwrites — say so before it does.** What this skill emits is regenerable output:
  a re-run, whether invoked directly or by `/product:adapt-change` when the mocks or the design
  system change, rewrites the files it owns under the output root. Hand-edits made there are lost.
  So before writing into an output root that already exists and holds content this skill did not
  just produce, state plainly that it will be overwritten and confirm (unless `--auto`), offering
  `--out=<path>` to regenerate alongside instead of over. Once a scaffold has graduated into a
  frontend someone maintains by hand, it no longer belongs under `generated/`: regenerate elsewhere
  and treat the maintained copy as the source of truth — mirroring why
  `/architect:implement-backlog` keeps merge-bound code out of that tree.
- **Stop condition**: every `CMP-` has a typed React component + a story covering its variants/states;
  every UI-mock screen has a page + a route in `router.tsx` + a story; `tokens.css` is wired globally
  and into Storybook's preview; `package.json`/`tsconfig`/`vite.config`/`.storybook` exist; the
  scaffold typechecks against the generated sources (logically verified); traceability is upserted.

## Prerequisites

| Input | Required/Recommended | Source | If missing/empty |
|-------|---------------------|--------|------------------|
| `reports/02_spec/ui-mocks/` | Required | `/product:generate-ui-mock` | stop and report — there are no screens to implement |
| `design-system/{active}/tokens.css` + `components.md` | Recommended | `/product:design-system` | proceed with atoms inferred from the mocks and ad-hoc CSS; note no token theme/components were available |
| `reports/02_spec/feature-list.md` | Recommended | `/product:define-features` | proceed; derive screen actions from the mocks directly, note the thinner basis |
| `work/traceability.json` | Recommended | `/product:init-output` | proceed; create `PG-` nodes without upstream edges and note it |
| Engineering standards | Optional | `/architect:define-standards` | the conventions and the software stack in force (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list`): write to them, wire in their `enforced_by` configuration, versions per §3, anything better is advice — @rules/delivery/engineering-standards.md |

## Process

1. **Read context** — UI mocks (`reports/02_spec/ui-mocks/*.html` + the per-story `*-index.html`),
   the active design system (`options.design_system` → `design-system/{name}/tokens.css`,
   `components.md`, `manifest.json`), `feature-list.md`, and `work/traceability.json`. Apply
   `@rules/product/atomic-react-storybook.md`.
2. **Classify components (Atomic Design)** — for each `CMP-` decide atom/molecule/organism from its
   composition; for each UI-mock screen decide its template (layout) and page. Record the mapping
   table (`CMP-`/screen → atomic level → file path).
3. **Resolve the token theme** — copy the active `tokens.css` to `src/styles/tokens.css`; build the
   list of available `var(--token-*)`. No system → fall back to mock-derived ad-hoc CSS (noted).
4. **Generate atoms → molecules → organisms** — for each, write `Component.tsx` (props typed from
   variants/states), `Component.module.css` (token-referencing), composing lower levels upward.
5. **Generate templates & pages** — turn each screen layout into a template (data-less) and each
   screen into a page (template + organisms + screen actions from `feature-list.md`).
6. **Wire routing** — generate `src/app/router.tsx` (react-router) following the story order from the
   mock file names; render missing steps as disabled/`TBD` routes; add `next`/`prev` navigation.
7. **Write Storybook** — `.storybook/main.ts` + `.storybook/preview.ts` (import `tokens.css`, apply a
   theme decorator); one `*.stories.tsx` per component (a story per variant/state) and per page.
7b. **Write the tests** — `Component.test.tsx` per component rendering its composed stories with
   Testing Library and asserting the stated roles/labels; `Page.test.tsx` per page for its routes;
   `e2e/story-flow.spec.ts` (Playwright) walking the mock's click path; `vitest.config.ts` with the
   coverage thresholds. Written before step 4's implementations are completed, so the first run is
   red.
8. **Emit the scaffold** — `package.json` (pinned React 18 + Vite + Storybook 8 + TS + Vitest + Testing Library + Playwright, with `dev`,
   `build`, `storybook`, `build-storybook`, `typecheck`, `test`, `test:coverage`, `test:e2e` scripts), `vite.config.ts`, `tsconfig.json`,
   `index.html`, `src/main.tsx`, `src/App.tsx`.
9. **Verify** — run `npm run typecheck && npm test`; then logically check that every `CMP-`/screen produced a component/page + story + test, imports
   resolve, props/stories are consistent, no `*.module.css` uses a raw value, and no page fails the
   audit of `@rules/product/ui-restraint.md` §4 where its mock passed. List any `TBD`.
10. **Upsert traceability** (@docs/design.md §1.5 rule 5) — add one `PG-` node per page to `work/traceability.json` (Upstream the
    `SCR-` it renders and the `STORY-` that ordered it, with `next`/`prev` route edges). Generated
    **components create no node of their own**: a React component is the implementation of a design
    system `CMP-`, so record it on that `CMP-` node (its generated path and Storybook story) rather
    than duplicating the component into the graph under a second ID.
11. **Record** — write all files; append the component-mapping decisions and every `TBD` to
    `work/context.md`.

## Output

`generated/frontend/` — a runnable React + TypeScript + Vite + Storybook scaffold:
`src/components/{atoms,molecules,organisms,templates}/`, `src/pages/`, `src/app/router.tsx`,
`src/styles/tokens.css`, `.storybook/`, `e2e/`, `package.json`, `vite.config.ts`, `vitest.config.ts`, `tsconfig.json`. Each
component/page carries a `*.stories.tsx` and a `*.test.tsx`; styling references design tokens only; routing mirrors the
mock's story flow. Code identifiers stay English; UI copy/comments use `options.output_language`.

This tree is **regenerable pipeline output** and is git-ignored alongside `reports/` and `work/`
(see @templates/output-structure.md) — which is correct here precisely because a re-run is expected
to replace it. Documentation for the emitted scaffold is written by `/architect:generate-docs` in
its scaffold mode, which marks the sections it owns so a later docs run does not disturb prose
someone added by hand.

## Reference Materials

| Resource | Purpose |
|----------|---------|
| `@rules/product/atomic-react-storybook.md` | CMP-↔Atomic-level mapping, token→CSS-variable wiring, React/Storybook conventions, routing-from-flow rule |
| `@rules/product/design-system.md` | Token/component layered model the decomposition reads from |
| `@rules/product/ui-to-domain.md` | How screens/flow were derived (upstream context) |
| `@rules/product/ui-restraint.md` | What must not be added while porting; the §4 audit |

Generation engines you may delegate to **when the session has them**: `example-skills:frontend-design`,
`example-skills:web-artifacts-builder`, `mcp__magic__21st_magic_component_builder`. They are
optional accelerators of a Claude Code session, not prerequisites: when one is absent — and under
Codex or Omnigent, where none exists — write the components directly from the rules above. The
output contract is the same either way.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| `/product:generate-ui-mock` | Upstream — its screens/flow become pages + routing |
| `/product:design-system` | Upstream — its `tokens.css`/`CMP-` become the theme + components |
| `/product:define-features` | Upstream — screen actions become page handlers |
| `/product:adapt-change` | Re-runs this skill when the mocks or design system change |
| `/architect:generate-docs` | Downstream — run after generation to write the README/docs for the emitted frontend scaffold |
