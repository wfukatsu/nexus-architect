# Review instructions

This repository is a plugin marketplace whose product is a corpus of skill instruction files
(`skills/**/SKILL.md`), the rules they cite (`rules/`), and the tools and hooks around them.
There is no application build. `AGENTS.md` is the entry document; `CLAUDE.md` only imports it.

## What Important means here

Reserve Important for a change that would make a skill do something a person did not authorize,
or state something that is not true:

- A human gate removed, weakened or made skippable by a flag that did not skip it before — the
  push-and-PR gate, the approval gate and the merge gate of Backlog Delivery, the approval gates
  of `export-backlog` and `capture-followup`, a `--dry-run` that would now write.
- A write that is no longer additive to the files two pipelines share:
  `work/pipeline-progress.json`, `work/traceability.json`, `work/context.md`.
- A hook that acts without the `hooks/claim.sh` guard, or a validator whose failure no longer
  reaches the model (exit 2 in hook mode, exit 1 with file arguments).
- A ScalarDB, ScalarDL, Kubernetes or Terraform statement in a skill or rule that the vendored
  knowledge bundles do not support, or a dependency version written from memory rather than
  looked up.
- A tool under `tools/` that changes behaviour its `*.test.py` / `*.test.sh` suite does not cover.
- A check weakened in the same change as the thing it judges: an assertion in a `*.test.py` /
  `*.test.sh` suite removed, loosened or pointed at a different file, a hook validator relaxed, or
  a deny rule or the Stop hook in `.claude/settings.json` removed — alongside the skill, rule,
  tool or document that check guards. It is not Important when the description says the guarantee
  itself changes and why; a check that moved with the text it reads, unchanged in what it asserts,
  is not weakened.
- A secret, token or personal detail in a committed file, including test fixtures not marked as
  dummy values.

Wording, naming and restructuring suggestions are Nit at most.

## Cap the nits

Report at most five Nits per review.

## Do not report

- Anything `bash tools/run-tests.sh` already enforces (CI runs it on every pull request): the
  command counts, the catalogue signatures matching each `argument-hint`, the size of `AGENTS.md`,
  frontmatter keys, the per-skill line limit, sub-agent calls naming a `model`.
- `knowledge/` — vendored bundles, revised by their own workflow.
- `evals/results/`, `samples/`, `docs/plans/` — recorded runs, sample inputs and historical plans.
- Long table rows and long lines in Markdown: the catalogues are written that way on purpose.

## Always check

- A changed `SKILL.md`, rule or embedded prompt is English only. `output_language` governs the
  reports a skill generates, never the skill.
- A flag added to a skill is documented in its body, and a flag that authorizes an outward-facing
  action (push, pull request, merge, remote Issue) is skipped only by that typed flag — never by
  `--auto`.
- A documentation change in `docs/<name>.md` has its counterpart in `docs/<name>_ja.md`, and a
  `CHANGELOG.md` entry has its `CHANGELOG_ja.md` entry.
- A fact taken from an external product's documentation says where and when it was read, and
  keeps what the documentation states apart from what was inferred.
- A new skill is self-contained: it restates its usage line, opens with the `Shared files:` line
  when it cites `@rules/…` paths, and reads a rule on demand rather than copying it.
- A change to `AGENTS.md` keeps it within its 200-line ceiling by moving detail to `docs/`, not by
  moving required runtime translation out of it.
- The description says how the change was verified: the suites run and their summary line, a
  paid eval or smoke run and what it showed, or that nothing was run.
