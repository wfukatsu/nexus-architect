# Behavioural evals

The contract suites (`bash tools/run-tests.sh`) check what a skill *says*. These cases check what
Claude *does* with it: given a request in a user's own words, naming no command, is the right entry
point chosen — and is none chosen for a request the toolkit has nothing to do with.

```bash
tools/eval-plugin.sh architect                  # that plugin's cases, three runs each
tools/eval-plugin.sh product --runs 1           # any `claude plugin eval` option follows
tools/eval-plugin.sh architect --case migrate-database --runs 6 -j 6
```

**A run does not fail on a low score by itself.** `claude plugin eval` exits non-zero only when a
`--threshold` is given, and `tools/eval-plugin.sh` passes none — add it to the command line
(`tools/eval-plugin.sh architect --threshold <score>`) when the exit code has to mean something;
otherwise read the report.

One plugin per run, because a case is a statement about one plugin: with only `product` loaded,
`product:start` is the right answer to a product idea; with all four it would compete with
`architect:start` and the case would be measuring something else.

Each run is a full Claude session on your own credential. All seven cases at three runs each cost
about USD 3.3 on Opus (measured 2026-10-08, Claude Code v2.1.294); `--model sonnet` and `--runs 1`
make an iteration loop cheaper. That is why this is **not** in CI: it needs a credential and it
spends money on every push. Run it when a `description` changes — that field is what decides
whether a skill is chosen.

## Why a runner, not `claude plugin eval .`

`claude plugin eval` loads a plugin from a directory holding `.claude-plugin/plugin.json`. This
repository has none: the five plugins are entries in `marketplace.json` that share one source
directory and differ in their `skills` list. Measured on v2.1.294:

- pointed at the repository, the eval loads one plugin named `nexus-architect` with the 101 skills
  directly under `skills/` — no product or infra skill, every name under the wrong prefix;
- pointed at an installed plugin (`product@nexus-architect`), it loads no plugin at all.

`tools/eval-plugin.sh` therefore stages what Claude Code builds at install time: a temporary copy
of the tree with a `plugin.json` carrying the marketplace entry's name and skill list, and with the
other plugins' `SKILL.md` files removed — `skills` in `plugin.json` adds to the default scan of
`skills/` rather than replacing it. Skills are then invoked as `<plugin>:<skill>`, as an installed
user's are. It always passes `--ablation none`: every grader here asks whether a skill fired, which
a no-plugin baseline cannot pass by construction.

## Writing a case

One directory per case under `triggers/`: `prompt.md` (the request, plus run limits and tags in
frontmatter) and `graders/*.md`.

- Tag the case with exactly one plugin name; that is how the runner selects it. Do not set
  `plugins:` — the runner stages the plugin.
- Phrase the prompt as a user would, never naming the skill.
- Grade the skill the request *should* reach, as `<plugin>:<skill>`. A specific request may rightly
  reach a more specific skill than the entry point — "help me work out the vision" goes to
  `product:define-vision`, not `product:start` — so either ask for the whole journey or accept
  the alternatives (`architect:migrate-(?:database|oracle|mysql|postgresql)`).
- Run a new case more than three times before trusting it. The migration case passed 3/3 twice and
  then 2/3: half the time Claude chose `architect:start` for "move our legacy systems to ScalarDB".
  That was the descriptions' fault, not the case's, and it was the descriptions that changed.

`evals/evals.test.py` (run by `tools/run-tests.sh`, no model involved) keeps the cases loadable:
each has a prompt naming no slash command, one plugin tag, a typed grader, and a `skill-fired`
grader naming skills that plugin registers; and every plugin has at least one case.

Results are written to `evals/results/`, which is git-ignored.

## Outcome evals

The trigger cases above ask whether the right skill fired. The outcome evals ask what a run
left behind, and read the project directory only — never the transcript — so a run of this
toolkit, a rerun after a skill change, and a run of another toolkit on the same brief are
scored by one yardstick.

```bash
tools/eval-outcomes.sh list                                   # the tasks
tools/eval-outcomes.sh grade <project_dir> [<task>]           # free: score a project that already ran
tools/eval-outcomes.sh compare <a> <b> [<task>]               # free: two scorecards or projects side by side
tools/eval-outcomes.sh run ec-monolith-legacy --permission-mode bypassPermissions   # paid
tools/eval-outcomes.sh run greenfield-brief --permission-mode bypassPermissions --model opus
```

A headless `claude -p` run stops at its first permission prompt, so `run` needs
`--permission-mode bypassPermissions` (or `--dangerously-skip-permissions`) after the task name;
the scratch project under `evals/results/` is the only thing the run writes to, and it is its own
git repository (one commit holding the input), so a skill that reads `git log` or `git status` —
`verify-implementation`'s test-first record, `implement-backlog`'s git-ignore gate — sees the
project and not this toolkit's history. `run` also turns the installed plugins of this marketplace
off for the scratch project (`.claude/settings.local.json`, git-ignored there): `--plugin-dir`
replaces only the installed `architect`, and the hooks of the others would act on the run with the
released code — on 2026-12-16 an installed 0.95.0 left seven of nine advisor calls, USD 6.45, out
of the ledger (#470). Every other
`claude -p` option passes through the same way, and `run` records them in the scorecard as
`claude_options`. `--max-budget-usd` caps each session, not the run: the full pipeline alone costs
about USD 65 on `samples/ec-monolith` at list price, and under a lower cap it degrades its method
to fit — narrower reviewer reads, no per-axis sub-agents — and says so under `warnings` in the
registry (the 2026-11-15 reference run of `ec-monolith-implementation` did, at USD 60), so give
the pipeline session USD 100 or more.

### Permissions for a headless run

`bypassPermissions` lets a session do anything the account can; it is the documented way to keep a
headless run from stalling, and Claude Code's own guidance is that it belongs in a disposable
container. On a workstation there is a narrower way to pass after the task name:

```bash
tools/eval-outcomes.sh run greenfield-brief --permission-mode dontAsk \
  --settings evals/permissions/headless-run.settings.json --setting-sources project,local
```

- **`--permission-mode dontAsk`** refuses a tool call that would have prompted and goes on, so the
  run cannot stall; `--output-format json` lists every refusal under `permission_denials`.
- **`evals/permissions/headless-run.settings.json`** is the allow list: reading anywhere (the staged
  plugin is outside the project), writing under the project only, sub-agents and skills,
  `python3`, a few read-only shell commands; `curl`, `wget`, `git push` and `.env` files are denied.
  `Bash(python3 *)` is as wide as Python is — this narrows a run, it is not a sandbox.
  The list does not decide everything: a shell command naming a path outside the session's working
  directories is refused even when its pattern is listed. `ls <staged plugin>/rules/x.md` was
  refused under `Bash(ls *)` and allowed once the staged plugin was passed with `--add-dir`
  (measured in isolation, #373), so both runners pass `--add-dir "$STAGE"`. A phase that met the
  refusal reported the knowledge bundle as unreachable and designed without it.
- **`--setting-sources project,local`** leaves the user's own settings out. It matters twice:
  a user-level PreToolUse hook that rewrites or pre-approves shell commands makes the allow list
  meaningless (measured on v2.1.345: with user settings loaded, `curl` ran under `dontAsk` with a
  deny rule in place; without them it was refused and recorded), and the user's other plugins
  otherwise sit in the context being measured.

Measured so far on the review stage only — the seven sessions of `evals/review-recall/run.sh six`
and the two of `single`, see § Review-recall eval for the refusals. **Not measured on a full
pipeline run**: code generation, Gradle and the quality gate need commands this list does not
allow, and a refused command there is a degraded phase, not a stalled one. Until a full run under
it is recorded as a reference, the examples above keep `bypassPermissions` and the thresholds of
the three tasks describe runs made with it.

**A scorecard PASS is not a quality-gate PASS.** `ec-monolith-implementation` accepts any of
`PASS`, `CONDITIONAL_PASS` and `FAIL` for `quality_gate.verdict` on purpose: the check is that the
gate ran and recorded a verdict, and the verdict itself is the result to read in the scorecard.
The sessions under test never see a task's answer key: `run` leaves `expected.json`,
`reference-scorecard.json`, `task.json` and `task.md` out of the scratch project.

A task is `outcomes/<task>/`: `task.json` (the input directory, its `input_sha256` — the
fingerprint `tools/lib/outcome_graders.py fingerprint <dir>` prints, so a changed input is
noticed: `run` warns and records both hashes in the scorecard, `evals/evals.test.py` fails until
the pin is updated — the commands, the thresholds file), `task.md` (the brief, what each threshold
means, the reference run's numbers), `expected.json` (`{"<metric>.<field>": {"min" | "max" | "in" |
"equals": …, "required": true|false}}`) and, once a run exists, `reference-scorecard.json` — the
committed example of a scorecard. Three ship: `ec-monolith-legacy` (the sample monolith through
`--profile=full`; its reference scorecard grades the first runner run of 2026-11-15 — 23 phases,
46 open questions, 20 ADRs, USD 71.55 in 75 minutes — which replaced the by-hand 2026-11-01 card),
`ec-monolith-implementation`
(the same input through the pipeline, the codegen chain and `verify-implementation --gate` — the
task that measures `quality_gate` and `test_results`; its reference scorecard grades the
2026-11-15 `run`: eight sessions, 4 h 43 min, USD 187 at list price) and
`greenfield-brief` (a one-page brief through `define-requirements` and `--profile=poc`; its
reference scorecard grades the 2026-11-15 `run`: two sessions, 40 min, USD 21 at list price).

The graders are `tools/lib/outcome_graders.py`, one per question a reader of the run would ask:

| metric | reads | answers |
|--------|-------|---------|
| `requirement_coverage` | `work/traceability.json` | the share of `FR-`/`NFR-` nodes a **design-tier** node cites — a `RULE-`/`EX-` example citing its `FR-` is requirements work, not coverage, and is listed apart as `cited_only_by_requirement_tier` — the uncovered ones, dangling upstream ids |
| `open_questions` | `work/context.md` § Open Questions | rows by status; `unasked` is what the run never asked |
| `adrs` | `reports/03_design/adr/` | records, validator errors, accepted records naming an approver |
| `report_validity` | `reports/**/*.md` | failures of the two output validators (frontmatter and ELI5, Mermaid) |
| `quality_gate` | `reports/09_verification/quality-gate.json` | verdict, stages by status, unit tests, mutation score, blocking ids |
| `test_results` | `generated/**/test-results/<suite>/*.xml` | pass rate per JUnit suite (`test`, `contractTest`, `acceptanceTest`, …); a file that does not parse counts as one error in its suite and is listed under `unparsed` |
| `phase_completion` | `work/pipeline-progress.json` | phases by status, the profile, warnings |
| `cost` | `work/token-usage.json` | USD total and per phase (the hook records them), and `advisor`: the calls to Claude Code's advisor per model and the seconds spent waiting. The advisor comes from the settings of whoever runs, and changes time and cost, so compare two cards only with this in view. Cards from before it was recorded hold none, and their USD total leaves the advisor out |
| `duration` | the registry's stamps | wall clock from the first `started_at` to the last `completed_at`, phase time summed |
| `time_split` | `work/token-usage.json` | where the time went, as the recorder measured it during the run: model generation (`model_s`), tool execution (`tool_s`, by tool in `tool_s_by_tool`), waiting on sub-agents (`agent_wait_s`), `turns`, `output_tokens`, tool calls of 120 s or more (`slow_calls`), the same per phase bucket (`per_phase`) and per transcript (`per_transcript`, which tells the members of a parallel batch apart). Not measured on a ledger written before the recorder kept timing |
| `human_effort` | `work/audit/events.jsonl` | questions asked / answered / deferred, gates rejected, phases revised — the review rounds |
| `orchestration` | `work/token-usage.jsonl`, `work/audit/events.jsonl` | how the run was driven: the most phases in progress at once (`max_concurrent_phases`), completed phases with no tokens on their manifest model (`model_mismatches`), phases started before a required dependency completed (`dependency_violations`) |

`orchestration` is where the orchestrators' rules are measured rather than read: the skill-text
suite (`skills/common/subagent-model.test.py`) can only say the instruction is still written.
Its limits are in the grader's docstring — the ledger ticks when a tool call returns, and tokens
are attributed to every phase in progress at a tick — so a clean figure is evidence, not proof.

An input that does not exist is **not measured**, never a zero that reads as a result. A
threshold over an unmeasured metric **fails** — the run was expected to produce that artifact —
unless the rule says `"required": false`, which lists it as unmeasured and moves on (the
pipeline-only task marks `quality_gate.verdict` so, since no codegen runs there). A thresholds
file with a misspelled key, a non-numeric bound or no comparison is refused before anything is
graded (`validate_expected`, exit 2), and a value its rule cannot compare is a failed check
carrying the error, never a traceback. The verdict is PASS when no check fails. `grade` exits 0 on
PASS, 1 on FAIL, 2 on a usage error. `run` records each session's exit code in the scorecard
(`sessions`, `sessions_failed`), grades even when a session exited non-zero, and then exits 1.

#### Whole pipeline under the allow list (2026-12-11, toolkit 0.75.3, Claude Code 2.1.345, one run)

`greenfield-brief` end to end with `--permission-mode dontAsk --settings
evals/permissions/headless-run.settings.json --setting-sources project,local`:

| | reference (`bypassPermissions`, 2026-11-15) | this run (`dontAsk` + allow list) |
|---|---|---|
| Thresholds | PASS 9/9 | **FAIL 8/9** — `phase_completion.failed` = 1 |
| Phases | 8 completed, 0 failed | 7 completed, `report` failed |
| Requirement coverage | 12/12 | 14/17 |
| Report validity | 31 files, 0 failures | 29 files, 0 failures |
| Cost | USD 20.63 | USD 16.32 |
| Wall clock | 2413 s | 4320 s (two review-recall runs shared the machine) |

The allow list does not carry the whole pipeline, so the default stays `bypassPermissions`:

- 12 of 25 shell calls were refused (3 of 4 in the main thread, 9 of 21 in sub-agents). Eleven
  were chained commands (`find … && cat …`, `P=…; wc -l …`); the twelfth was
  `python3 …/adr_records.py <project>; echo exit=$?` — a validator the list allows, refused
  because of the trailing `; echo`.
- After a refusal the sessions treated the shell as unavailable rather than retrying the command
  alone. `report` never attempted `tools/build-report.py` and stamped itself failed;
  `init-output`, `adr_records.py`, the API-style validator and renderer, `example_chain.py`,
  `learned_rules.py` and most `audit_log.py` events did not run (the registry's warnings say so,
  and `api-style-decisions.md` carries `source_sha256: not-computed`).
- What would have to change before the list can be the default: the skills call each tool alone
  (no `&&`, `;`, pipe or `$?` echo), or the list is widened to the read-only commands the chains
  use (`find`, `cat`, `grep`, `head`) — and a rerun shows `report` built.

**Widening the list did not fix it (second run, same day).** With `find`, `cat`, `grep`, `head`,
`tail`, `sort` and `echo` added (and `find … -delete` / `-exec` denied), the rerun did worse:
FAIL 7/9, the pipeline stopped at `design-api` (3 phases completed, the reviews and `report`
skipped as dependents), 8 ADR validator errors, USD 13.55 in 1620 s. Only 8 shell calls were made
in the whole run, 4 of them refused — each a chain opening with a variable assignment
(`P=/…/plugin; pwd; ls …`), a `2>&1 | head` tail or `find … -exec`. The sessions then reported
"Bash was denied in this session" and stopped calling the shell at all; `design-api` never tried
the renderer that writes `api-style-decisions.md`, and its missing output failed the phase.

So the limit is not which commands the list names: one refused chain makes the model treat the
shell as gone. An allow list is workable for the pipeline only if the sessions are told its shape
up front.

**Telling the sessions the rule fixed it (third run, same day): PASS 9/9.** Two changes: the
runner appends `evals/permissions/headless-shell-rule.txt` to the system prompt (one command per
call, no assignment, chain, pipe or redirection; a refusal is of that command line, so issue it
again alone; pass the rule to every sub-agent), and `/architect:pipeline`'s phase prompt says the
same about the tools a skill names.

**What inside a quoted pattern is refused (measured 2026-12-13, six one-command sessions, #389).**
Under `Bash(grep *)`, `grep -n -E "foo|bar" f.md`, `grep -n "^#" f.md` and
`grep -n -E "^#{2,4} " f.md` ran. `` grep -n "`a_b`" f.md `` was refused, and so was the full
pattern of the original report in double quotes; the same pattern in single quotes ran. It is the
backtick inside double quotes, which the shell would run as a command substitution, and not the
`|` or the `#`. The rule file now says so and names the Grep tool for such a pattern.

| | reference (`bypassPermissions`) | run 1 (list) | run 2 (wider list) | run 3 (wider list + rule) |
|---|---|---|---|---|
| Thresholds | PASS 9/9 | FAIL 8/9 | FAIL 7/9 | **PASS 9/9** |
| Phases completed / failed | 8 / 0 | 7 / 1 | 3 / 1 | 8 / 0 |
| Shell calls (refused) | — | 25 (12) | 8 (4) | 271 (30) |
| ADR validator errors | 0 | 0 (not run) | 8 | 0 |
| Cost, wall clock | USD 20.63, 2413 s | USD 16.32, 4320 s | USD 13.55, 1620 s | USD 21.04, 2055 s |

The 30 refusals left are single read commands (`ls`, `grep`, `find`, `head`) on the staged plugin
directory, outside the project; the sessions read those files with Read instead and carried on. No
write was refused in this run, though it did not pass the absolute write rule the review-recall
runner now does (§ Third measurement) — pass it too. The command that passed:

```bash
tools/eval-outcomes.sh run greenfield-brief --permission-mode dontAsk \
  --settings "$PWD/evals/permissions/headless-run.settings.json" --setting-sources project,local \
  --disallowedTools ScheduleWakeup \
  --append-system-prompt "$(cat evals/permissions/headless-shell-rule.txt)" \
  --max-budget-usd 40 --output-format json
```

One passing run, on the smallest task. The tasks that generate code and run Gradle have not been
tried under the list, so `bypassPermissions` remains what the reference scorecards were made with;
for `greenfield-brief` the command above is a measured alternative.

### Comparing with another toolkit (the AI-DLC protocol)

1. **Same brief, same model, same harness.** Give the other toolkit `greenfield-brief/brief.md`
   (or the sample monolith) and ask it for the same deliverables the task's commands ask for:
   requirements, architecture, API contract, review. Run both on the same model and the same
   Claude Code version; record them in the write-up.
2. **Same yardstick.** Grade both output directories with `tools/eval-outcomes.sh grade <dir>
   <task>`, then put them side by side with `tools/eval-outcomes.sh compare <a> <b> <task>` (a
   scorecard JSON or a project directory on each side): one row per headline field and per
   threshold, with `not comparable` on every row one side did not measure. The graders read the
   shapes this toolkit writes; another toolkit's output is comparable on a metric only when it
   holds that shape — `cost`, `duration` and `test_results` need only a token ledger, timestamps
   and JUnit XML; `requirement_coverage`, `open_questions` and `adrs` need the traceability graph,
   the store and the ADR directory. A metric the other run cannot be measured on is **reported as
   not comparable**, not scored against it.
3. **Say which numbers are comparable.** The write-up carries the scorecards side by side, the
   list of comparable metrics, and what was converted (a toolkit that records questions in
   another shape and was mapped onto the store by hand says so).
4. **Run more than once.** A single run is a sample; the trigger cases taught that (3/3, 3/3,
   then 2/3). Three runs per side before a claim.

Results of `run` land under `evals/results/outcomes-<task>-<timestamp>/` with the scratch project,
the transcript, `scorecard.json` and `scorecard.txt`; the directory is git-ignored. The card carries a
`run_manifest` — the toolkit's commit, whether its tree had uncommitted changes, its version, the
`claude` CLI version, the task's commands and input — beside `input_sha256` and `claude_options`,
so a card says what produced it. A run worth
keeping as the task's reference is copied to `outcomes/<task>/reference-scorecard.json` with its
`project` path made relative and a `reference_run` note on how it was produced — `method`, `toolkit_version`, `caveats`;
`historical: true` when the toolkit has moved on from that version (the card is then the record
of that run, not a statement about the current templates), `regradable: false` with
`regradable_reason` when the project directory is not in the repository, which is every card from
`evals/results/`;
`not_from_runner: true` marks a card graded from a run `run` did not drive (none ships that way any
more: every task's card is a runner run). A card may also carry a `regrade`: the same project
directory graded again, on the machine that still holds it, with a later version's graders and
thresholds — its `toolkit_version`, verdict, checks, what changed since the run, and the
`orchestration` metric the original card predates. A regrade measures the old run by the current
yardstick; a reference for the current templates still takes a new run.

## Review-recall eval

Does the review find what is wrong? `evals/review-recall/` holds one frozen set of design documents
(`input/`, from the ec-monolith-legacy reference run) and twelve defects planted into a copy of
them (`defects.json`: two per design-review perspective, each an exact find/replace with a
one-sentence summary). A second, harder key is `defects-hard.json` (ten defects), selected with
`REVIEW_RECALL_DEFECTS=defects-hard.json` for `run.sh`, `stage.py` and `grade.py`. Two review configurations review the planted copy, and `grade.py` reports
which defects each named.

```bash
evals/review-recall/run.sh six       # paid: the six review skills, six sessions at once, then the synthesizer
evals/review-recall/run.sh single    # paid: one opus reviewer with the same criteria, two rounds
evals/review-recall/grade.py <dir>   # free: score a run's project again
python3 evals/review-recall/review_recall.test.py   # free: the contract, part of tools/run-tests.sh
```

`single` is the alternative the Claude Code guidance on verification suggests — one reviewer over
several rounds with a checklist, rather than stacked fixed-role reviewers. Its checklist is not
written by hand: `checklist.py` prints the six skills' own `## Review Dimensions` sections, so both
sides are held to the same criteria. Round 2 starts with a fresh context, verifies each round-1
finding against the document and rereads what round 1 covered thinly.

The grader's match is a candidate, not a verdict: the patterns are loose, so each match is read
against the defect's summary before it is counted. Findings that match no planted defect are
counted, never called false positives — the frozen documents have real defects of their own.

### First measurement (2026-12-11, toolkit 0.75.0, Claude Code 2.1.345, one run each)

| | `six` | `single` |
|---|---|---|
| Planted defects found (confirmed by reading) | 12 / 12 | 12 / 12 — all in round 1 |
| Findings | 358 across six files; 119 after the synthesizer | 31 after round 1; 37 after round 2 (1 dropped, 7 corrected, 7 added) |
| Cost | USD 22.21 | USD 8.19 (4.46 + 3.73) |
| Wall clock | 458 s (perspectives in parallel) | 731 s (rounds in sequence) |
| Mechanical validators | ran (a chained call was refused, the single calls ran) | did not run: the one chained call was refused and not retried |
| Verdict, score, per-perspective JSON | yes — what the quality gate and the report read | no |

What this does and does not show:

- **Recall did not separate the two.** Both found every planted defect, so this fixture cannot say
  which configuration finds more; the defects are single-sentence contradictions, and both read
  every document whole. A harder set (defects that need two documents and a rule file, or an
  omission rather than a contradiction) is what would separate them.
- **Cost did**: `single` cost 37% of `six` and took 60% longer. Round 2 found no planted defect that
  round 1 had missed; it added seven findings and dropped one.
- **One run each.** Variance is unmeasured; treat the cost ratio as an order of magnitude and the
  recall tie as "no difference visible at n=1".
- **Volume was not judged.** Whether `six`'s 119 findings contain more real defects than `single`'s
  37, or more repetition, was not read.
- `single` is a prompt in this directory, not a skill: it writes no verdict, no scores and none of
  the files `/architect:review-synthesizer`, the quality gate and the report consume. Nothing in
  the plugin changed on this result.

Refusals under `dontAsk` (§ Permissions for a headless run): 8 in `six`, 4 in `single`, every one a
shell command chaining `find`, `cat` or a `for` loop — none stopped a session. `python3 <tool>` on
its own ran; the same call chained with `cat` or `ls` was refused, which is how `single` lost its
validators. A skill that wants a validator's output under this list has to call it alone.

### Second measurement: the harder set (2026-12-11, toolkit 0.75.3, Claude Code 2.1.345, one run each)

`defects-hard.json` plants ten defects of the kinds the first set lacked: a rule violation written
consistently in two places (an unknown commit status retried under a new `order_id`), three
cross-document contradictions, three numeric or guarantee relations (assumed clock skew above the
grace window, a dedup key that changes per publish attempt) and three omissions (no write freeze,
no retry bound, one checklist row removed).

| | `six` | `single` |
|---|---|---|
| Planted defects found (confirmed by reading) | 9 / 10 — missed H10 | 8 / 10 — missed H08, H10; 7 in round 1, H07 added in round 2 |
| Grader's candidate recall | 10 / 10 (H10 a false candidate) | 9 / 10 (H10 a false candidate) |
| Findings | 201 across six files | 17 after round 1; 27 after round 2 (8 corrected, 10 added) |
| Cost | USD 22.60 | USD 7.94 (2.70 + 5.24) |
| Wall clock | 449 s | about 530 s of work; round 2 then sat idle for 22 minutes on a pending wakeup and was stopped by hand |

- **H10, the removed checklist row, was found by neither.** Nothing in either run says the
  expiring-state checklist lacks its catch-up point; the findings that mention a checkpoint are
  about other things. A silent omission with no contradicting text left behind is the one kind
  neither configuration caught.
- **H08 separates them, by coverage, not by judgement.** `single` recorded
  `aggregates/aggregate-order.md` as not read in both rounds, and the defect is in that file.
  Three of `six`'s perspectives found it. One reviewer with a budget skips documents; six
  reviewers each choosing what to read covered all of them.
- **Round 2 earned something this time**: it found H07 and corrected eight round-1 findings.
- **Cost ratio unchanged**: `single` at 35% of `six`.
- **Still one run each**, and a one-defect difference at n=1 is not a ranking. The grader's loose
  patterns produced a false candidate for H10 in both runs — read the match before counting it.
- Nothing in the plugin changed on this result. If `single` were ever made a skill, the two things
  it needs first are a coverage rule (every document read, or the unread ones named in the
  verdict) and the verdict files the gate consumes.

**Why round 2 did not exit.** It launched four background sub-agents and, beside them, called
`ScheduleWakeup` with `delaySeconds: 1800` as a "fallback heartbeat". The agents finished in three
minutes and the result was written, but `claude -p` does not exit while a wakeup is pending, so the
process waited for 10:12 with nothing left to do. The first measurement's round 2 also scheduled
one (1200 s) but ended it with a `stop` call after writing its result, and exited 13 seconds
later — whether a run hangs depended on the model remembering to cancel. `run.sh` now passes
`--disallowedTools ScheduleWakeup`; a probe session confirmed the tool is then absent and the
session ends on its last turn. `tools/eval-outcomes.sh` takes its options from the caller, so add
the same flag there when a task's sessions use background agents.

### Third measurement: the harder set, three more runs each (2026-12-11, same versions, widened allow list)

Matches confirmed by reading, as before. Together with the second measurement this is four runs
of each configuration.

| Run | `six` found | `six` cost | `single` found | `single` cost |
|---|---|---|---|---|
| second measurement | 9 / 10 (H10) | USD 22.60 | 8 / 10 (H08, H10) | USD 7.94 |
| 1 | 9 / 10 (H10) | USD 22.65 | 9 / 10 (H10) | USD 5.87 |
| 2 | 8 / 10 (H06, H10) — **partial run**, see below | USD 23.92 | 9 / 10 (H10) | USD 9.08 |
| 3 | 9 / 10 (H10) | USD 23.28 | 9 / 10 (H10) | USD 8.52 |

- **No ranking.** Over four runs `six` found 9, 9, 8 (partial), 9 and `single` 8, 9, 9, 9. The
  one-defect gap of the second measurement did not repeat: `single` found H08 in all three new
  runs (in round 1 twice, in round 2 once). What a single run showed as a difference was variance.
- **H10 was found in none of the eight runs.** A checklist row removed without leaving a
  contradiction is invisible to both configurations; the grader's loose patterns reported it as
  a candidate every time. If omissions matter, neither more reviewers nor more rounds is the fix —
  a structural check is (for example, the saga and expiring-state checklists validated for their
  numbered points by a script).
- **Cost is the stable difference**: `single` USD 5.87–9.08 against `six` USD 22.60–23.92, about a
  third. `six` returns six to eight times as many findings; whether those hold more real defects
  was again not judged.
- **Run 2 of `six` is partial, and the cause is the allow list.** Three perspectives (business,
  operations, scalardb) had their `Write` of `reports/review/individual/<name>.json` refused and
  ended asking for write permission; only three result files exist, and H06 is among what the
  missing three would have carried. The same sessions wrote that file in the other three runs
  under the same settings.
  **Cause, found afterwards:** the list's `Edit(./**)` is relative to the session's current
  directory. Each refused session had first run an allowed `cd reports/03_design && grep …`, which
  moved the directory for the rest of the session; a `Write` to `reports/review/…` was then
  outside `./**`. Over the 36 sessions of the hard-set runs, 5 changed directory and the same 5
  had a write refused; none of the other 31 did. Two probe sessions reproduce it (write after
  `cd sub/deep`: refused; without: written), and a third shows the fix: an absolute rule,
  `--allowedTools "Edit(//abs/project/**)"`, still matches after the `cd`. `run.sh` now passes
  it. `tools/eval-outcomes.sh` callers have to add the same option for the scratch project.
- Nothing in the plugin changed on this result.

### After the checklist validator (2026-12-11, toolkit 0.76.1, one `six` run)

One more `six` run on the harder set, with `tools/lib/transaction_checklists.py` wired into
`/architect:review-scalardb` and both runner fixes in place: **10 / 10**. H10 is in
`review-scalardb.json` as a `major` finding that names the validator ("TCC / expiring-state
checklist is missing point 2 (catch-up)") — the defect no reviewer found in the eight earlier runs
is found by the script, not by reading. All six result files were written, no `Write` was refused
(7 refusals, each a chained shell command), every session ended on its last turn; USD 22.00, 450 s.

