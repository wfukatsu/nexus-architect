# Changelog

All notable changes to Nexus Architect are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
Version numbers refer to the per-plugin versions in `.claude-plugin/marketplace.json`;
all five plugins (`nexus`, `product`, `architect`, `scalardb`, `infra`) are released together under one number.

## [1.6.0] - 2026-12-25

The optional Orca workflow now shows how answers change a design, what an independent review verified and which evidence supports a delivery decision (#553).

### Added

- Use `/nexus:orchestrate questions --interactive` to answer priority questions and resume an interview. Preview `rerun` to see which phases a change affects, which results can be reused and what will be sent. See `docs/orchestration.md`.
- Use `compare --design-only` to compare two designs or compare independent audits with cited evidence. Use `triage` to separate edits, skill reruns and decisions requiring a person. The dashboard in `tools/nexus-status.sh` shows review coverage, disagreements, unanswered questions and usage by model.
- Use the read-only `backlog`, `publish` and `ci` stages of `delivery` to check Issue hierarchy, tests, review, existing PRs and job results against the selected repository and commit. `docs/orchestration-evidence.md` describes the required records and approvals.

### Fixed

- `tools/orchestration/consistency.py` flags conflicting identity, replay and rate limit decisions and warns when recovery time exceeds the availability budget. Missing review evidence leaves prior findings unverified.
- Changing an Issue’s approved requirements invalidates its delivery evidence. Optional local usage reconciliation accepts matching Antigravity final events, preserves provider charges and keeps missing totals unknown.

## [1.5.0] - 2026-12-24

The optional Orca workflow now connects independent design reviews to human-approved backlog delivery (#538).

### Added

- Use `/nexus:orchestrate questions` to group repeated questions from a full design, retain the original IDs and record answers with `--answers`. Use `audit` to send each report to a reviewer other than its actual author. Set `--max-revisions` to allow bounded corrections and another review. See `docs/orchestration.md`.
- Use `delivery` to prepare an isolated Git worktree after a clear review with every question answered. The `prepare`, `implement`, `test` and `pr` stages hand off to the existing Architect skills. PR review checks the destination and passing test evidence for the selected Issue and commit. Tracker writes, pushes and PRs retain their human approvals.
- Run a single installation check with `--scope=investigate`. Use `schedule --resume` with a fresh preview and approval to recover a confirmed failed occurrence without duplicating completed runs.

### Fixed

- Full-design workers receive the investigation, improvement plan and data design where needed, including in the cost profile. The coordinator checks references before publishing each phase. `tools/validate-cross-references.py` recognizes explicit Markdown file aliases in reports.
- The orchestration dashboard attributes locally matched usage to completed workers whose output failed validation. Retries receive diagnostic categories without raw validator output. The standalone Claude Code and Codex checks are documented in `docs/orchestration.md`.

## [1.4.0] - 2026-12-24

The optional Orca workflow now covers API, data, security and infrastructure design, with bounded recovery and scheduling (#536).

### Added

- Use `/nexus:orchestrate analysis <project> --via=orca --scope=full-design` to run 13 phases. The coordinator validates the API contracts and records the individual files passed to security design. The default six phases and standalone Claude Code and Codex workflows are unchanged. See `docs/orchestration.md`.
- Set `--retries` and `--fallback=phase:agent` to recover from confirmed failures. Use `/nexus:orchestrate schedule` for a fixed number of runs or `--tick` with a local scheduler. The runner checks the approved inputs again before each run and stops on an unconfirmed dispatch.
- Add `--local-usage=<coordinator>` to the orchestration view in `tools/nexus-status.sh` to match local Claude Code and Codex counters. Claude cost estimates and provider-reported charges are shown separately.
- Maintainers can use `tools/release_macos.py` to record local portability results for an unassigned macOS job during a confirmed hosted runner shortage.

### Fixed

- `tools/validate-openapi-contract.py` and `tools/validate-cross-references.py` now recognize the documented problem type URI table as well as numbered slugs. After a rejected API contract, a retry receives validation guidance without copying raw worker output.

## [1.3.0] - 2026-12-23

Orca can now carry an Architect analysis through domain redesign, independent review and optional revisions (#534).

### Added

- Choose `--profile=balanced|speed|quality|cost` and set the concurrency limit with `--jobs=1|2|3` on `/nexus:orchestrate analysis`. The preview shows which sources and reports each worker will receive. See `docs/orchestration.md` and `tools/orchestration/profiles.py`.
- Use `--scope=design` for the bounded context design and context map, or `--scope=review` to have other agents review those two reports. Set `--max-revisions=1` through `3` to allow document corrections and fresh reviews. The default is zero. Critical findings and decisions requiring human input stop automatic edits. `tools/orchestration/design_review.py` keeps the original and each revision separate.
- Open `/architect:report-status --view=orchestration --once` to see progress, failures and measured usage by agent. Add `--run=<id>` to select a run. `tools/nexus-status.sh` shows which token counts and costs are unavailable.

### Changed

- `tools/orchestration/handoff.py` checks evidence against the reports and passes unanswered questions, decision rationales and report dependencies to later phases. Runs created before 1.3.0 remain available through `status`. To use the new handoff format for an older analysis, start with a fresh preview.
- The default scope still runs six analysis phases. Standalone Claude Code and Codex workflows are unchanged.

## [1.2.0] - 2026-12-23

You can now assign the six Architect analysis phases to Claude Code, Codex and Antigravity through local Orca (#531).

### Added

- `/nexus:orchestrate analysis <project> --via=orca` runs the Architect analysis profile at minimal depth. Choose a different agent for any phase with `--assign=analyze:codex` and set the report language with `--lang=ja` or `--lang=en`. The two evaluations run in parallel, followed by evaluation synthesis and domain mapping in parallel. See `skills/nexus/orchestrate/SKILL.md` and `docs/orchestration.md`.
- `tools/orchestration/analysis.py` previews the tracked source files, lines masked by the secret scanner and phase assignments before you approve sharing source with the selected providers. Check the file list and contents before approving. Secret detection can miss sensitive information.
- `tools/orchestration/runner.py` validates each phase's reports and keeps them under `work/orchestration/<id>/output/`. Use `status` to check progress and `--resume=<id>` to retry a confirmed failure with unchanged inputs. Completed phases are preserved. Existing reports, standalone Claude Code and Codex workflows, and independent review commands continue to work as before.

## [1.1.0] - 2026-12-23

This release adds independent report reviews (#530), improves Windows and Python portability (#510, #523, #526, #527), checks property-test evidence and dependencies (#528), and refreshes the infrastructure references (#508, #529).

### Added

- `/nexus:orchestrate review` sends selected completed Architect reports to Claude Code, Codex or Antigravity, directly or through local Orca. Preview the scope before approval, inspect progress with `status` and retry failed reviewers. The original reports and gate verdict stay intact. See `docs/orchestration.md` and `tools/orchestration/runner.py`.
- `rules/delivery/python-portability.md` and `samples/python-portability/` give generated Python a cross-platform baseline. `samples/property-testing/` demonstrates the property-test workflow with jetCheck.

### Changed

- `rules/delivery/property-testing.md` describes properties independently of the test library. `tools/lib/property_evidence.py` and `tools/lib/dependency_policy.py` check what the build actually ran and resolved.
- The Kubernetes, GitLab CI/CD, external secrets and design checklist documents in `knowledge/okf-k8s-tf/` have been checked against their upstream sources.

### Fixed

- Shared state updates use `tools/lib/file_lock.py` across operating systems. Git Bash paths, UTF-8 output, plugin staging and Gradle process cleanup now work on native Windows. The Windows job in `.github/workflows/contracts.yml` runs the full contract suite.

## [1.0.1] - 2026-12-21

Fixes for what code scanning and Dependabot found once they were enabled on the repository, and a security policy (pull requests #505 and #506).

### Added

- **`SECURITY.md`.** Where to report a vulnerability (GitHub private vulnerability reporting, now enabled on the repository), what is in and out of scope, and that the credential-shaped values in `tools/lib/security_masking.test.py` are dummies.

### Fixed

- `tools/validate-cross-references.py` no longer hangs on a report line where a standard's name is followed by a run of hyphens before a `§` (`RFC-----… §3`). The pattern that recognises an external standard backtracked exponentially: 13 seconds at 18 hyphens, no result at 22. Which references it accepts is unchanged.
- `tools/lib/report_review.py` leaves `<script>` and `<style>` content out of the text it measures in any letter case and with any end-tag form (`<SCRIPT>`, `</script >`); before, only the lower-case exact form was dropped, so such content counted as report prose.

### Security

- `tools/docs-site/package.json` pins `zod` 4.6.6 (was 4.5.2), which fixes GHSA-mrhx-c7xc-m3w5. An existing docs-site checkout takes it with `npm install`.

## [1.0.0] - 2026-12-18

Code analysis chooses its tool by the question instead of ranking Serena MCP first, and `/architect:doctor` checks the environment and the code-intelligence providers (pull request #502).

### Added

- **`skills/common/code-intelligence.md`.** The capabilities a skill needs to read a target codebase — symbol discovery, definition, reference analysis, implementations, call hierarchy, diagnostics, semantic edit — and which of the Claude Code `LSP` tool, Serena MCP and text search provides each. Text facts (configuration, manifests, SQL, templates) and modules under about twenty source files are read with Glob, Grep and Read; resolved references go to a structural provider, the `LSP` tool first where the language's plugin is installed, Serena where it is not. A reference-based claim found by text search is labelled `text-matched`, and a provider that fails mid-run is replaced by the text route instead of stopping the skill. The thresholds come from published comparisons and are not measured on this toolkit; the file says so.
- **`/architect:doctor`, environment section** (`tools/lib/doctor.py`). `python3` >= 3.9, each `requirements.txt` package at its pinned or minimum version, `node` >= 18 and `mmdc`, and `skillListingBudgetFraction` when five or more plugins from other marketplaces are enabled. Warnings only.
- **`/architect:doctor`, code intelligence section.** When the registry's `target_path` exists: source files per language there, and for each language of 20 or more files the Claude Code code-intelligence plugin enabled with its language server on `PATH`, or Serena MCP registered (`.mcp.json`, `~/.claude.json`, `~/.codex/config.toml`). Without either it warns and names the plugin to install. Warnings only.

### Changed

- `/architect:investigate`, `/architect:analyze`, `/architect:analyze-ui` and `/architect:explain` name the capability they need and point at `skills/common/code-intelligence.md`; Serena is no longer "preferred".
- `AGENTS.md` § Runtimes and § Tool Priority describe the choice by question on Claude Code, Codex and Omnigent.
- `README.md` and `docs/getting-started.md` (and `_ja`) list the Claude Code code-intelligence plugins beside Serena, and add Serena's operating notes: its application is GPL-3.0-or-later since v2 (SolidLSP stays MIT), the individual tools are used and not the REPL mode, which `read_only` does not constrain, and `.serena/` stays out of commits.
- `docs/analysis-mechanism_ja.md` §3 and §7.1 describe tool selection by question.
- `docs/architecture.md`, `docs/usage-by-goal.md`, `docs/skill-reference.md` (and `_ja`) and `docs/test-suites.md` describe the doctor's new sections.

## [0.99.3] - 2026-12-18

Documentation only: two new guides explain how the toolkit is built and what to run for a given objective (pull request #500).

### Added

- **`docs/architecture.md`** (Japanese: `docs/architecture_ja.md`). The components and their responsibilities (plugins, skills, rules, dependency manifests, hooks, scripts, the plugin agent, knowledge bundles, contract suites), the execution model of a skill and of a pipeline, the content and writers of each state file under `work/`, hook events and exit codes, how rules and knowledge are resolved, and how generated code is held to the design. Eleven Mermaid diagrams.
- **`docs/usage-by-goal.md`** (Japanese: `docs/usage-by-goal_ja.md`). Twelve objectives, each with its deliverables, inputs and commands in execution order, an entry-point diagram, and a troubleshooting table. Six Mermaid diagrams.

### Changed

- `README.md` has a "How It Fits Together" section and shows the pipeline dependency graph as a Mermaid diagram.
- `README.md` and `docs/getting-started.md` (and `_ja`) say that `generate-scalardb-code` copies the transaction kit, and link to the new guides.

### Fixed

- The pipeline dependency graph in `README.md` did not show `review-api-security`.

## [0.99.2] - 2026-12-18

The transaction kit reports a ScalarDB Cluster it cannot reach as unavailable, and the outbox rules of 0.99.1 are confirmed on more databases and in generated code (pull requests #496 and #498).

### Fixed

- **An unreachable ScalarDB Cluster.** The transaction template now throws `ServiceUnavailableException`, which an API answers with 503, also when the host name is unknown, the connection is dropped or no answer comes in time. Before, only a refused connection was recognised; the others were a `TransactionFailedException`.
- **A read whose commit is lost** is run again, since it wrote nothing. It used to end as `TransactionStatusUnknownException`. A write whose commit is lost still does.

### Changed

- `skills/common/references/transaction-kit.md` says what a Cluster client reports when a node is stopped, killed or paused, or its database is down, measured on ScalarDB Cluster 3.20.2. A call waits for `scalar.db.cluster.grpc.deadline_duration_millis`, 60 seconds by default: set it below the operation's time budget.

### Added

- `samples/scalardb-transaction-tests/run-storages.sh` runs the sample's integration tests on PostgreSQL, Cassandra, DynamoDB Local and Azurite (Azure Blob Storage), each in a container. All pass.
- `UnreachableClusterIT` in the same sample holds the kit to these exceptions with a real Cluster client. It needs no cluster and no license.

### Notes

- **Services generated with 0.99.0 or 0.99.1 keep the old template.** `tools/transaction-kit.py` does not overwrite a file that is there; it names the ones that differ.
- The outbox rules of 0.99.1 were followed in one generation run: pending rows are selected in the scan, published rows are deleted after 7 days, and the tests drain with more finished rows than the limit.
- Not run: Cosmos DB, a Cluster client in `direct-kubernetes` mode, and a real node killed while a call is under way.

## [0.99.1] - 2026-12-17

Generated outbox relays could stop finding new events; the rules and skills that led to it are corrected (pull request #491).

### Fixed

- **Finding the pending rows of an outbox.** Generated relays read a bucket's oldest rows with a `limit` and dropped the published ones in Java. Published rows were never removed, so once a bucket held as many as the limit, new events were never found, with no error. `rules/scalardb/scalardb-crud-patterns.md` now puts the condition in the scan's `where()`, which is applied before the limit.

### Changed

- `rules/scalardb/scalardb-schema-design.md` covers outboxes and other tables a worker drains, and `design-scalardb` writes the answers into `scalardb-schema.md`: how pending rows are found, how long finished rows stay and what removes them, and the largest bucket that follows.
- `generate-scalardb-code` tests each such worker with more finished rows than the scan's limit, and `/scalardb:review-code` looks for a `limit` followed by a filter in Java.

### Added

- `PendingRowScanIT` in `samples/scalardb-transaction-tests` shows both ways of reading on a real ScalarDB engine.

### Notes

- **Code generated earlier is not changed.** Check an existing outbox for a `Scan` with a `limit` whose result is filtered in Java.
- On Cassandra, DynamoDB, Cosmos DB and object storage, that `where()` comes before the limit was read from the ScalarDB 3.20.0 library, not executed. No generation run has been made with the new rules yet.

## [0.99.0] - 2026-12-17

`generate-scalardb-code` copies a tested transaction template and test kit into each service in place of writing them (pull requests #486 and #487).

In one paid run each way on the same design, it wrote 271 K instead of 308 K output tokens (-12 %) and cost USD 17.72 instead of 19.93, with the same number of Java files. That is more than the 7 % estimated for the kit alone; the rest may be variation between runs.

### Added

- **The transaction kit**, described in `skills/common/references/transaction-kit.md`: the transaction template with its retry policy, deadline and exceptions; the boundary for one service, on ScalarDB Core or Cluster, and the one for a transaction across services; and the Fakes behind in-memory repositories. It is for services on the CRUD API of ScalarDB 3.19 or later. Its source is `com.example.platform` in `samples/scalardb-transaction-tests`, where each Fake scenario also runs on a real ScalarDB engine and must end the same.
- **`tools/transaction-kit.py <service_dir> package=<package>`** copies it under the service's own package. `boundary=global` adds the boundary across services. A file already there is never overwritten; a changed one is named.

### Changed

- **`generate-scalardb-code` uses the kit** and no longer writes its own template, boundary and fake transactions. A project whose engineering standards or code have another transaction convention keeps that, and one on JDBC, SQL or Spring Data gets its own template as before.
- **`design-implementation` references the kit** and specifies only the retry policy and time budget per operation. `generate-api-code` maps the kit's exceptions to problem types.
- A ScalarDB failure that is not a conflict is now retried too, under the same limit, as the ScalarDB API guide says (`rules/scalardb/scalardb-exception-handling.md`). Generated templates retried conflicts only.
- `rules/scalardb/scalardb-crud-patterns.md` says that a scan over the transaction's own writes is refused.

### Fixed

- `tools/java-imports.py` no longer imports a nested type the class inherits.

### Notes

- How a ScalarDB Cluster client reports a cluster it cannot reach is unverified. The kit reports such a failure as `TransactionFailedException`, not as `ServiceUnavailableException`.

## [0.98.0] - 2026-12-17

The code-generation skills leave Java import lines to a tool, and write the applications the design asks for (pull requests #479, #482 and #484).

In one paid run each way on the same design, `generate-scalardb-code` wrote 304 Java files with 308 K instead of 353 K output tokens (-13 %) and cost USD 19.93 instead of 22.37. About 9-10 points of that are the import lines, estimated from characters; the rest may be variation between runs.

### Added

- **`tools/java-imports.py <service_dir>`** adds the imports a Java service uses and does not have, from the project's own types, the JDK and the compile classpath of each source set. It never changes an import that is there. A name it cannot decide is listed with its candidates; `prefer=<class>` settles it for every file. `generate-scalardb-code`, `generate-api-code`, `generate-graphql-code`, `generate-contract-tests` and `generate-acceptance-tests` leave imports out and run it before each build (`rules/delivery/tdd-workflow.md` §6). `implement-backlog` does not use it.

### Changed

- **`generate-scalardb-code` settles its applications before the first file**: those already generated, then the migration order the design states, then one per target service. A design that plans a modular monolith first now gives one application, even when the target architecture lists several services. The run summary names the document that decided it. The API, GraphQL and contract-test skills write into the applications that exist (#480).

### Fixed

- A code-generation skill that gives a service to a sub-agent now shows the whole call, with its `model` and `run_in_background: false`. Without them the code was written on the user's sub-agent default, and the rest of the phase ran on the session's model (#481).
- `tools/gradle-summary.py` no longer crashes when the build runs `clean`. It and `tools/java-imports.py` refuse a folder that is no Gradle project and leave no `build/` in it (#483).

## [0.97.0] - 2026-12-17

Coding conventions, naming rules and the software stack a company or a project has decided can be recorded once, and the skills that design, write and review code follow them (pull request #475).

### Added

- **`/architect:define-standards`** records conventions and the software stack, from documents (`--input`) or an interview. A convention is `must` or `should`, with examples and the linter configuration that enforces it. A technology is `required` (must be used) or `allowed` (one of the choices), with an optional version and an optional part of the system it applies to. `--show` prints what is in force.
- **A company layer and a project layer** (`rules/delivery/engineering-standards.md`). `options.company_standards_path` names one file many projects read; the project's own is `work/engineering-standards.json`, or the file `options.standards_path` names, which can be committed. A project narrows the company's choices freely and overrides an entry only by its id and with a reason. Anything else is reported as a conflict.
- **Advice on what was specified.** When something suits the project better, a skill uses what was specified and records advice with its evidence: end of support, a vulnerability, a licence, a requirement it cannot meet, an incompatibility, cost, or a clearly better fit. A person accepts or declines it. Accepting writes a project entry and never changes the company file; a declined advice is not raised again unless something changed.
- `tools/lib/engineering_standards.py` is the store behind these, with an audit event for each change. `/architect:doctor` reports a store that cannot be read and entries that conflict.

### Changed

- 33 design, code-generation, implementation and review skills read the standards in force. A review reports a broken `must` or `required` entry as a major finding.
- `/architect:start` and `/product:start` ask once whether standards exist, and settle the advice left open. `/architect:pipeline`, which has nobody to ask, lists it in its final message.
- `/architect:define-requirements` records a technology the materials or the user fix as a project standard.
- `rules/delivery/dependency-versions.md` says where standards come before its own choice. Where nothing is specified, or no version is, the newest stable release is looked up, as before.

### Notes

- The store and the wiring are covered by the test suites. How the skills behave with standards set has not been exercised in a paid run.

## [0.96.0] - 2026-12-17

The architect pipeline writes less by hand, consults the advisor at most once per phase and runs its design phases in a declared order, and the token ledger counts what the advisor costs (pull requests #438, #451–#454, #458–#461, #467–#469, #472, #473).

### Added

- **`tools/lib/phase_stamp.py`** records in one call which phases ended and which start. The orchestrators edited `work/pipeline-progress.json` by hand before. A wrong stamp writes nothing, and the entries of the other pipeline stay as they are (#455).
- **`tools/lib/review_assemble.py`** writes a design-review report from the reviewers' own findings, which the new hook `hooks/record_review_dimension.py` saves when a reviewer finishes. The skill gives only its decisions (drop, severity, not designed), so findings are no longer reworded on the way into the report (#457).
- **`advisor` in `work/token-usage.json`**: how often Claude Code's advisor was asked, per model, and how long the run waited for it. The outcome scorecard shows it under `cost.advisor` (#466).

### Changed

- **At most one advisor consultation per phase**, after the outputs are written, and none by the reviewers. This applies to `/architect:pipeline`, `/architect:start` and `/product:start`, and changes nothing for a user who has no advisor (#465).
- **`evaluate-mmi` has its four axes scored by separate sub-agents whatever the size of the codebase**; an axis it had to score itself is named in `self_scored_layers` (#463).
- **The order of the design phases is in the manifest.** `design-state-machine` runs before `design-microservices` (#462). `integrate-evaluations` runs beside `map-domains`, and `create-domain-story` beside `design-aggregate`, which leaves the stories unread while they are being written (#471).
- The review perspectives go out in two fixed batches, with the three slowest together (#457).
- `design-state-machine` writes and validates its manifest first, then writes the documents from it once (#456).
- A phase that must correct its output is started again in the foreground; the pipeline no longer waits with a fixed `sleep` (#471).
- The Kubernetes / Terraform knowledge bundle (`knowledge/okf-k8s-tf/`) has its weekly upstream refresh, and its GitLab CI/CD, Argo CD, Kubernetes, Terraform and technology-stack documents were verified again.

### Fixed

- **The ledger left out the advisor's tokens**, about a quarter of a measured run's cost. They are charged to the phase that asked (#466). Recorded costs are higher than before for a user who has an advisor.
- A session that began in another directory and entered a project charged all its earlier spend to that project; it now pays only for its visit (#464).
- `--rerun-from=create-domain-story` left the earlier stories in place, and the dashboard never counted them as written: both took the `{domain}` in the file name literally (`tools/lib/supersede_outputs.py`, `tools/lib/pipeline_status_data.py`, #471).
- `tools/eval-outcomes.sh run` let the hooks of the installed plugins act on the run being measured; it now turns those plugins off for the scratch project (#470).

### Notes

- **The pipeline as a whole was not measured to be faster.** A paid run on ec-monolith with everything but #470 and #471 took about 101 minutes against 96 before, one run each, and it was interrupted and resumed. Advisor waits fell from 1,532 to 634 seconds and calls from 19 to 9, and the three parallel evaluation phases from 207 to 100 seconds, but other phases took longer by more than that.
- #470 and #471 pass the test suites and have not been exercised in a paid run.
- Update the five plugins together: an older copy of the ledger hook in one of them can still leave the advisor out.

## [0.95.0] - 2026-12-16

Code generation no longer waits on a build that never returns and no longer finishes below its coverage threshold, reports written by a script are checked like the others, and a run records where its time went (pull requests #433–#436, #439, #441–#443, #446, #447, #449).

### Added

- **`tools/gradle-summary.py`** runs a Gradle build with a time limit (300 seconds unless `limit=` says otherwise). It stops the build at the limit, prints the failing tests in place of the log, and keeps the whole log under the service's `build/gradle-summary/`. `generate-scalardb-code`, `generate-api-code`, `generate-graphql-code`, `generate-contract-tests` and `generate-acceptance-tests` run their builds through it (#430).
- **An inner loop and an evidence run** in `rules/delivery/tdd-workflow.md` §6: while a unit is written, only the class under change runs, with property tests at a reduced count (`-PpropertyTries`); before the phase is stamped the whole suite runs once at the specified count, and only that run is evidence for the quality gate.
- **`tools/validate-reports.py`** runs the frontmatter, Mermaid and secret checks over the files under `reports/`, however they were written. The hooks fire only on Write and Edit, so a report that a shell command or a script wrote passed unchecked. `/architect:pipeline` runs it after each phase, and the sub-agents of `/architect:start` and `/product:start` and `review-synthesizer` run it on what they wrote. In the pipeline, a secret that remains makes the phase `failed` (#437).
- **`timing` in `work/token-usage.json`**: model time, tool time, waiting on sub-agents, turns and the tool calls of 120 seconds or more, per phase and per transcript (`hooks/record_token_usage.py`, `docs/token-usage-recording.md`). The outcome scorecard reports it as `time_split` (#427).
- `tools/validate-openapi-contract.py` prints a note when two files declare one schema name with different definitions.

### Changed

- **`/architect:generate-scalardb-code` ends with the coverage check.** The closing build includes `jacocoTestCoverageVerification`, which reads the data of both the unit and the integration tests. A package below its threshold is a failed build and is fixed by adding tests. Only configuration, DTO records and mappers without logic may be excluded, and the run summary lists them (#448).

### Fixed

- The secret check finds a value whose quotes are escaped, as in a JSON report that quotes `password = \"…\"` (`tools/lib/security_masking.py`).
- The evaluation runners staged the plugin without `rules/knowledge/` and `rules/reports/`; they now share `tools/lib/stage_tree.sh`, which leaves out only the top-level folders it names (#445).

### Notes

- Splitting one skill's work across sub-agents was measured for `design-api` and `generate-scalardb-code` and is not in this release: neither became faster, and the code generation split cost USD 53.01 against 22.37. `skills/common/sub-agent-patterns.md` has the numbers, and `docs/pipeline-map.md` says why the code generation steps do not run side by side.
- The suites pass. No generation run has been made with the coverage check in the closing build, so the time and cost it adds are not known; the run before it took 52.9 minutes and USD 22.37. The full pipeline has not been run with all of these changes together.

## [0.94.0] - 2026-12-15

One command now begins any kind of work: `/nexus:start` asks by selection what the work is for and how deep each area goes, shows the plan for approval, and runs the other plugins' skills in order (pull request #425).

### Added

- **A fifth plugin, `nexus`, with `/nexus:start`** (`skills/nexus/start/`). Three rounds of selection: the goal (a new system, an existing system to assess or improve, an existing system to migrate, infrastructure; a ScalarDB application can be typed); where it starts or what is migrated, how far it goes, and the focus areas (domain model, data and transactions, UI and UX, security, infrastructure and operations, estimates, exhaustive review); then the plan, for approval. Nothing runs before the plan is approved. Install it with `claude plugin install nexus@nexus-architect --scope user`.
- **The workflow plan, `work/workflow-plan.json`**: the ordered stages, every command with who starts it, the decision for each optional phase with its reason, the gates where a person decides, and the cost of a reference run where one is recorded. Typing `/nexus:start` again continues an approved plan without repeating a question; `--replan` rescopes it and keeps the status of the steps already done.
- **`skills/common/workflow-goals.json`**: goals, starting points, end points, focus areas and the stages each combination becomes, as data. Adding a stage or moving a skill between stages is an edit to this file.
- **`tools/lib/workflow_plan.py`** (`options`, `build`, `show`, `approve`, `next`, `mark`, `validate`) builds the plan from the answers and keeps its state, and `tools/lib/workflow_plan.test.py` holds the data to the skill registry and the architect manifest.
- **[Workflow Entry Guide](docs/workflow-entry.md)** ([日本語](docs/workflow-entry_ja.md)): each question and what it changes, the commands you type yourself, resuming, flags and the reference cost.

### Changed

- **`/architect:start` and `/product:start` read an approved plan.** With one on file they take the profile, depth, language and optional-phase decisions from it and do not ask them again. Without a plan they behave as before.
- The profile and depth of an architecture run started from `/nexus:start` are derived from the answers: assessment only is `analysis`, a proof of concept is `poc` at `minimal`, exhaustive review is `enterprise` at `comprehensive`, anything else `full` at `standard`. A selected focus area runs its optional phases whatever the depth says; an excluded one skips them.
- The toolkit is five plugins and 141 commands: `AGENTS.md`, `README.md`, `docs/pipeline-map.md`, both skill catalogues, the getting-started and Codex guides, `/architect:doctor`, the Omnigent loader and `tools/eval-plugin.sh` say so.
- `evals/evals.test.py` asks for a trigger case only from a plugin that has a skill the model can invoke; `skills/common/subagent-model.test.py` allows the plan runner to name a step's own model.

### Notes

- `/nexus:start` runs when its command is typed. A request in plain words still reaches `/architect:start`, `/product:start` or `/infra:start`.
- A skill that runs only when typed — `/architect:migrate-system`, the cutover designs, `generate-api-code`, `verify-implementation` and others — is handed to you as a command; type it, then type `/nexus:start` to continue.
- `/architect:pipeline` does not read the plan and stays the unattended run of the core pipeline.
- The suites pass; an interactive run of `/nexus:start` in Claude Code has not been measured yet.

## [0.93.0] - 2026-12-14

The interface probes now cover what issue #418 listed as not measured: a loss inside a commit, separated clusters of two nodes each, client certificates, a database server per service, Hibernate 6, and a drain, a database crash and a network split on two nodes (pull requests #421 and #422; closes #418 and #420).

### Added

- **H3–H6, a loss at a chosen step of one commit** (`samples/scalardb-interface-patterns/`, separated patterns): a participant's cluster lost after both prepared does not stop the commit, and its row is committed by the first read after it is back. The Transaction Coordinator lost before or after it wrote the commit state gives `UnknownTransactionStatusException`, and the clusters settle the transaction without it.
- **Group K and the pattern `separated-dbs`** (`./run.sh separated-dbs`, part of `./run.sh all`): a PostgreSQL server per service and a third for the Coordinator table. Nothing commits while the Coordinator table's server is down, a service's own transaction included (SQLSTATE `40003`, `DB-CORE-40003`).
- **J6–J9 on the shared cluster of two nodes**: a drained node drops its open transactions as a lost one does; when the database server crashes, commits resume by themselves and the ones that fail do so with a plain `CommitException` (`DB-CORE-30036`); while the nodes cannot reach each other for 45 seconds no commit fails and every caller waits.
- **Group L and `./run-k8s.sh separated-2node`**: separated clusters of two nodes each and two Transaction Coordinator nodes on Kubernetes (`cluster/k8s-separated/`). Losing one node of a participant cluster or of the Coordinator leaves nothing half applied, and commits go on.
- **I9 and I10**: no server asks for a client certificate, and a certificate replaced on disk is presented only after a restart.
- **`PROBE_STACK=hibernate6`**: runs the probes on Spring Boot 3.5 and Hibernate 6 in place of Spring Boot 4.2 and Hibernate 7.
- `PROBE_TESTS` for `run-k8s.sh` runs only the probe classes that match it.
- Result files for ScalarDB 3.20.2 on seven runs under `docs/scalardb-interface-verification/`: 64 probes each, 0 failed.
- `tools/docs_consistency.test.py` checks that a row of a verification table links to its own version's record files.

### Changed

- **`rules/scalardb/scalardb-cross-service-transactions.md`** states, with probe ids, what each of these failures does and how the caller handles it: a rolling update costs retries, not data; a database outage fails commits with an exception that is not a conflict, so a retry that catches only conflicts misses it; a transaction that must not hang needs a deadline on the caller's side; the Coordinator table's database needs the availability of the whole system; there is no mutual TLS, and a renewed certificate needs a restart.
- The Compose files keep a node's local ports below its listening ports (`net.ipv4.ip_local_port_range`), after a node once failed to bind its port on a restart.

### Fixed

- The 3.20.2 row of the results tables in `docs/scalardb-interface-verification.md`, its `_ja` page and the sample's README linked to the 3.20.1 record files.

### Not measured

- A drain, a database crash and a network split on the separated patterns; a split longer than 45 seconds; the loss of both nodes of a cluster or of the Coordinator; TLS between a cluster and its database. The new probes were run on 3.20.2 only: the 3.20.1 files hold the earlier 45.

## [0.92.0] - 2026-12-14

The interface probes run on one cluster of two nodes, through the loss of a node, and through the loss of the Transaction Coordinator (pull request #417; closes #398).

### Added

- **`samples/scalardb-interface-patterns/run-k8s.sh`**: a fourth pattern, `shared-2node`. It creates a minikube profile of its own, installs the `scalar-labs/scalardb-cluster` Helm chart with two replicas and Kubernetes membership, runs every probe with the order service connected to one node and the inventory service to the other, writes `<version>-shared-2node.md`, and deletes the profile. It uses no other kube context and puts the kubeconfig's current context back. `KEEP_CLUSTER=1` leaves the profile up and `REUSE_CLUSTER=1` probes what a kept profile already runs.
- **Group J, one cluster of two nodes (J1–J5)**: a Microservice Transaction begun through either node takes a branch through the other; a table created through one node's PostgreSQL frontend takes an `INSERT` through the other's at once; a conflict between sessions on different nodes fails the second to commit with SQLSTATE `40001`. When a node is lost abruptly, the open transactions it held fail at commit with `CommitConflictException` (`DB-CLUSTER-20001`, or `DB-CLUSTER-20000` right after the loss) and leave no row, the ones the other node held commit, and new transactions commit on the node that is left. With eight streams of commits running at the loss, every commit reported as successful is there in full and none is half applied.
- **H2, the Transaction Coordinator lost before the commit**: the commit fails, neither service holds a row, and once the coordinator is back the same clients commit cross-service transactions again with nothing restarted.
- Result files for ScalarDB 3.20.2 and 3.20.1 on the four patterns under `docs/scalardb-interface-verification/`: 45 probes each, 0 failed.

### Changed

- **`rules/scalardb/scalardb-cross-service-transactions.md`** states what the loss of a node and of the Transaction Coordinator does to a transaction, with probe ids: the caller rolls back and retries the whole transaction from `begin()`, not the commit alone.
- **`rules/scalardb/scalardb-postgres-frontend-patterns.md`** states that the frontends of several nodes behave as one.
- `tools/lib/probe_citations.py` and the sample's `report.py` accept probe ids of group J; a result file names the Helm chart when a run used one.

### Not measured

- A participant cluster or the Transaction Coordinator lost between the steps of a commit under way; more than one node on the separated patterns or for the coordinator; a graceful drain, the loss of the database, a network split; TLS with client certificates; separate database servers per service. Issue #418 holds them.

## [0.91.0] - 2026-12-13

Skills and rules are grouped into folders, a status defect is fixed, and rule passages with no probe behind them are listed (pull requests #411–#415; Issues #409 and #410, and part of #398). No command name changes.

### Changed

- **Rule files moved into one folder per area.** A path of the form `rules/<name>.md` is now `rules/<area>/<name>.md`; file names are unchanged. Anything outside this repository that links to a rule file needs the new path.

  | Folder | Rules |
  |--------|-------|
  | `rules/scalardb/` | the 14 `scalardb-*.md` and `spring-boot-integration.md` |
  | `rules/api/` | `api-contract-fidelity.md`, `api-error-standard.md`, `api-security-checks.md`, `api-style-selection.md`, `graphql-contract-fidelity.md`, `graphql-security-checks.md` |
  | `rules/migration/` | `sql-migration.md`, `system-migration.md`, `system-migration-stages.md`, `system-migration-verification.md`, `database-investigation.md` |
  | `rules/delivery/` | `ai-code-quality-gate.md`, `tdd-workflow.md`, `dependency-versions.md`, `claude-ship.md`, `effort-estimation.md`, `token-pricing.md` |
  | `rules/design/` | `aggregate-design.md`, `state-modeling.md`, `architecture-decision-records.md`, `evaluation-frameworks.md`, `ui-analysis.md`, `ux-evaluation.md` |
  | `rules/reports/` | `output-conventions.md`, `eli5-summary.md`, `open-questions.md`, `mermaid-best-practices.md`, `scalar-product-icons.md` |
  | `rules/knowledge/` | `okf-knowledge-bundle.md`, `okf-k8s-tf-bundle.md`, `learned-rules.md` |

  `rules/product/` and `rules/infra/` are as they were.

- **Skill directories moved under their plugin.** `skills/<name>/` is now `skills/architect/<stage>/<name>/` for the 96 architect skills and `skills/scalardb/<name>/` for the 11 scalardb skills. `/architect:<name>` and `/scalardb:<name>` are typed as before. Anything that reads a SKILL.md by path needs the new path, or asks the resolver below.

  | Folder | Skills |
  |--------|--------|
  | `skills/architect/entry/` | `start`, `pipeline`, `init-output`, `define-requirements` |
  | `skills/architect/analysis/` | `investigate`, `investigate-security`, `investigate-db-design`, `investigate-db-live`, `analyze`, `analyze-data-model`, `analyze-ui` |
  | `skills/architect/evaluation/` | `evaluate-mmi`, `evaluate-ddd`, `evaluate-ux`, `integrate-evaluations` |
  | `skills/architect/design/` | `redesign`, `map-domains`, `create-domain-story`, `select-scalardb-edition`, and the `design-*` skills that are not about a migration |
  | `skills/architect/review/` | the seven design-review perspectives, `review-synthesizer`, `revise-design` |
  | `skills/architect/codegen/` | `generate-*` (except `generate-migration-adapters`), `verify-implementation` |
  | `skills/architect/migration/` | `migrate-database`, `migrate-oracle`, `migrate-mysql`, `migrate-postgresql` with their nested sub-skills, the three `*-sql-migration` skills, and the system-migration skills from `discover-behaviors` to `plan-decommission` |
  | `skills/architect/backlog/` | `deliver-backlog`, `export-backlog`, `implement-backlog`, `review-issue`, `merge-issue`, `capture-followup`, `setup-ship`, `report-backlog-status` |
  | `skills/architect/estimate/` | `estimate-cost`, `estimate-effort`, `estimate-backlog`, `estimate-ai-effort`, `estimate-token-cost`, `report-token-cost`, `collect-delivery-metrics`, `analyze-estimate-variance` |
  | `skills/architect/report/` | `report`, `review-report`, `report-status`, `render-mermaid`, `explain` |
  | `skills/architect/util/` | `doctor`, `update-knowledge`, `revise-knowledge` |
  | `skills/scalardb/` | `model`, `config`, `scaffold`, `error-handler`, `crud-ops`, `jdbc-ops`, `local-env`, `docs`, `build-app`, `review-code`, `migrate` |

  `skills/product/`, `skills/infra/` and `skills/common/` are as they were.

- **`tools/omnigent/load-skill.sh` resolves a command through `.claude-plugin/marketplace.json`** instead of a path pattern. It now needs `python3`, and a copy vendored into another repository needs `tools/lib/skill_paths.py` and the manifest beside it.
- **`AGENTS.md` § Runtimes, `README.md`, `docs/codex-usage.md`, `docs/skill-authoring.md`, `docs/rules-index.md` and the add-skill checklist** describe the layout; `docs/pipeline-map.md` gains § Where a Skill Lives.
- **CI validates every folder of skills.** `claude plugin validate skills --strict` reads one level under `skills/` only and would have read nothing after the move; `tools/validate-skill-folders.sh` runs the same check per folder, which now also covers the product and infra skills.
- The two outcome-eval tasks on `samples/ec-monolith` pin a new input fingerprint, because the sample's README and expected reports cite the moved paths. No source file of the input changed; the reference scorecards were recorded on the previous fingerprint.

### Added

- **`tools/lib/skill_paths.py`**: where a command's skill lives, read from the manifest. `resolve <plugin> <name>` prints the SKILL.md path, `list` every SKILL.md with its plugin, `commands` every `plugin:name`. Tools, suites and other runtimes ask it rather than build a path.
- **`python3 tools/lib/probe_citations.py unbacked`** lists the passages of the three probe-backed ScalarDB rules that report an observation (measured, confirmed, observed) and cite no probe. It is a listing and exits 0; it shows seven passages today.
- **Checks**: a rule file outside a folder of `rules/`, a rule folder `docs/rules-index.md` does not name, an architect skill outside a known stage folder, and anything unexpected directly under `skills/` each fail a suite. `tools/lib/skill_paths.test.py` is new.

### Fixed

- **The status dashboard and `report-status` no longer show four phases that do not exist** in a project both pipelines have run on. The second pipeline's entries for the shared phase names (`map-domains`, `design-api`, `create-domain-story`, `report`), stored as `<plugin>:<phase>`, were read correctly and then listed again as unmanifested phases (`tools/lib/pipeline_status_data.py`).

### Not verified

- A plugin installed from the marketplace after the move, as opposed to loaded with `--plugin-dir`: the 140 commands were compared in `marketplace.json` and as Claude Code 2.1.346 registers them from each staged plugin, and one architect and one scalardb skill were run headless.
- Codex and Omnigent in a real session on the new layout.
- A cluster of more than one node; #398 stays open for it.

## [0.90.1] - 2026-12-13

The interface probes run with wire encryption on, and through a participant cluster lost before the commit (pull request #407; part of #398).

### Added

- **`samples/scalardb-interface-patterns/` gains a third pattern, `separated-tls`**: both clusters, the Transaction Coordinator and each PostgreSQL frontend with TLS on, on throwaway certificates made per run. `./run.sh separated-tls` runs it and `./run.sh all` runs the three patterns.
- **Group I, wire encryption (I1–I8)**: what a client must set, and that a client with no TLS setting, another authority or a host name the certificate lacks is refused, on the Transaction Coordinator connection too.
- **Group H, a participant cluster lost before the commit (H1)**: the commit fails, neither service holds a row afterwards, and the Transaction Coordinator reaches the restarted cluster without a restart.
- Result files for ScalarDB 3.20.1 and 3.20.2 on the three patterns under `docs/scalardb-interface-verification/`: 0 failed.

### Changed

- **`rules/scalardb-cross-service-transactions.md`** states wire encryption per hop and the lost-participant behaviour, with probe ids: a caller retries the whole transaction with backoff after a participant restarts.
- **`rules/scalardb-postgres-frontend-patterns.md`** states the frontend's TLS settings as measured.

### Not measured

- TLS with client certificates, certificate rotation, TLS between a cluster and its database; a node lost after the commit was accepted; the loss of the Transaction Coordinator; more than one node per cluster. #398 stays open.

## [0.90.0] - 2026-12-13

The rules review follow-ups and two defects of unattended runs (pull request #405; Issues #388, #389, #392–#397, #399, and part of #398).

### Added

- **`tools/lib/probe_citations.py`** ties each probe id a rule cites to the verification sample that runs it (`check`, `map`, `for`, `uncited`). Its suite fails when a rule cites a probe the committed result files do not list, and each sample's report ends a failed run with the rule lines to revisit.
- **`docs/token-usage-recording.md`**: how the token-usage hook attributes spend to phases, and the ledger schema, moved out of `rules/token-pricing.md`.
- **`docs/skill-authoring.md` § What a rule file holds**: a rule file holds the rule and at most one pointer to what backs it.
- **Checks in `tools/docs_consistency.test.py`**: no pinned version or restated support state in a rule; the bundle commit a rule names is the vendored one; ID prefixes, `plugin:skill` names and the ScalarDB rule index agree with the manifests and the skill tree; no rule file is over 500 lines; a cited `rules/<file>.md §N` exists; no rule line carries an issue number or a dated remark.

### Changed

- **`rules/system-migration.md` is three files on one section numbering**: the hub keeps §1–§9, `rules/system-migration-verification.md` holds §10–§15 and `rules/system-migration-stages.md` holds §16–§21. Section numbers are unchanged; a citation of §10–§21 now names the new file. Every citation in this repository was updated; a document outside it that cites `rules/system-migration.md §10` or later needs the new file name.
- **The scope rule follows `define-scope`**: MoSCoW bands first, RICE within a band; Kano is input from `research-landscape`, not a step.
- **Rules lose their narration**: dated confirmations, an incident passage, issue numbers and the per-version schema changelog are cut to the rule plus one pointer. Guidance written out twice (JDBC basics, the exception lifecycle, enforcement in the aggregate root, the environment table, ADR allocation) has one owner and pointers.
- **Build examples in rules use looked-up version placeholders**, and the supported-lines list of `rules/okf-knowledge-bundle.md` is replaced by where to read it.

### Fixed

- **Code-generation skills no longer end with their own sub-agents still running** (#388). `generate-scalardb-code`, `generate-api-code`, `generate-graphql-code` and `generate-contract-tests` generate per service in the foreground, build what they wrote before stamping the phase, and never leave it `in_progress`. Not yet exercised by a paid run.
- **The headless shell rule names what is refused** (#389): a backtick or `$(` inside double quotes, measured; a quoted `|` or `#` is allowed.
- Four corrections in rules: the product report path, the GCP node-autoprovisioning cell, the source of the UUID advice, the edition feature table re-based on 3.20.

### Not done

- #398 stays open: a commit interrupted between branches (a probe is written, unrun, and attached to the issue), TLS, and a two-node cluster, which needs Kubernetes because that is the only membership type.

## [0.89.0] - 2026-12-13

OIDC access tokens in the ScalarDB access-control design, measured on real clusters (pull request #403).

### Added

- **`samples/scalardb-oidc-access-control/`**: 69 probes against ScalarDB Cluster 3.20.2 and Keycloak 26.2, on a
  shared cluster and on separated clusters with a Transaction Coordinator. They assert which tokens authenticate,
  how the `scalardb_abac` claim narrows the rows a request reads and writes, what the PostgreSQL frontend does with
  a token as the password, and that the interface patterns of `samples/scalardb-interface-patterns/` hold with
  access control on. Results: `docs/scalardb-access-control-verification/<version>-oidc-<pattern>.md`.
- **`docs/scalardb-oidc-access-control.md`** (and `_ja`): how to narrow data per end user with OIDC: the claims
  the identity provider issues, the node settings, application code for the CRUD API, ScalarDB SQL and the
  PostgreSQL frontend, and what to design around.
- **`/architect:design-scalardb-access-control`** designs the tokens: a new step for `auth.oidc` and one
  `token_profiles` entry per kind of caller, with a verification case each profile is refused.
- **`tools/lib/scalardb_access_control.py`** checks a token claim against its user's tag, decides verification
  cases from the claim, and has two new commands: `claims` (what the identity provider issues per profile) and
  `properties` (the node's OIDC settings).
- **Rules**: OIDC behaviour and design rules 12 to 19 in `rules/scalardb-access-control.md`; measured behaviour
  with access control on in `rules/scalardb-postgres-frontend-patterns.md` and
  `rules/scalardb-cross-service-transactions.md`.

### Changed

- **The access-control checker requires a control for the `transaction_id` path in every design.** Any
  authenticated user who holds a transaction id can work in the transaction and commit it or roll it back, and
  the Transaction Coordinator authenticates nobody. A design file written for 0.88.0 fails `check` until its
  `bypass_paths` names that control.
- `OIDC` and `USERPASS` are treated as keywords by the checker: a namespace or user with either name is refused.

### Notes

- Not measured: wire encryption (off in the probes, required in production), more than one node per cluster,
  signing-key rotation, `scalar.db.cluster.auth.oidc.abac.enabled=false`, an identity provider other than
  Keycloak, ScalarDB 3.20.1, performance. The skill has not yet been run on a real project.
- The sample needs Docker, a licence with the ABAC option and a cluster image that is not public, so it is
  outside `tools/run-tests.sh` and CI.

## [0.88.0] - 2026-12-13

One new command, `/architect:design-scalardb-access-control`, two samples that measure ScalarDB Cluster itself,
and a review of the rule files (pull requests #390, #391, #400, #401).

### Added

- **`/architect:design-scalardb-access-control`** (`skills/design-scalardb-access-control/`): designs who may do
  what to data in ScalarDB Cluster — accounts, roles and privileges (RBAC), row-level attribute-based access
  control (ABAC) where it is needed, the paths around those controls, the statements that apply the design and
  the cases that verify it. Extension tier, `model: opus`, slash-invoked. Writes
  `reports/08_infrastructure/scalardb-access-control.md`, `.sql` and `work/scalardb-access-control.json`.
- **`rules/scalardb-access-control.md`**: what ScalarDB's users, privileges, roles and ABAC do, as measured, and
  the design rules drawn from least privilege, fail-safe defaults, separation of duties and complete mediation.
- **`tools/lib/scalardb_access_control.py`** (`check`, `sql`, `matrix`): checks the design file, decides every
  verification case from its model of ScalarDB, generates the statements in apply order with password
  placeholders, and lists effective privileges.
- **`samples/scalardb-access-control/`**: 45 probes against a real cluster with authentication, authorization
  and ABAC on, including the generated statements applied to it. Results:
  `docs/scalardb-access-control-verification.md` (`_ja`).
- **`samples/scalardb-interface-patterns/`**: 30 probes of which ScalarDB interface serves a service-local and a
  cross-service transaction, on a shared cluster and on separated clusters behind a Transaction Coordinator.
  Results: `docs/scalardb-interface-verification.md` (`_ja`).
- **`rules/scalardb-2pc-legacy.md`**: the application-driven two-phase commit interface that ScalarDB 3.20
  removed, kept for existing 3.19 code only.

### Changed

- **`rules/scalardb-2pc-patterns.md` is now `rules/scalardb-cross-service-transactions.md`**: choosing the
  cross-service approach and the Microservice Transaction API. Every citation follows.
- `rules/scalardb-postgres-frontend-patterns.md` and the cross-service rule carry what the probes measured: a
  PostgreSQL-frontend session never joins a global transaction and accepts `BEGIN BRANCH` silently; the SQL
  client's Transaction Coordinator keys differ from the CRUD client's; no two-phase commit API is in 3.20.
- `rules/scalardb-coding-patterns.md` indexes every ScalarDB rule file.
- `/architect:design-security` names the new skill as the one that designs what ScalarDB enforces under it.

### Fixed

- `rules/scalardb-edition-profiles.md` and `rules/okf-knowledge-bundle.md` no longer call an unmaintained
  ScalarDB line supported: version support is read from the bundle when the decision is made.
- `rules/sql-migration.md` and `rules/product/architecture-and-tech-fitness.md`: the PostgreSQL frontend is an
  Enterprise Premium feature.
- ID prefixes in three product rules (`CTX-`, `PG-`, `HOOK-`) match the skills that write them.
- Contradictions inside `rules/system-migration.md`, `rules/ai-code-quality-gate.md`,
  `rules/evaluation-frameworks.md` (overlapping MMI bands) and `rules/infra/environments.md`.

### Notes

- The new skill has not been run on a project; its rule, checker and generated statements are what was
  verified, on ScalarDB 3.20.2. The probes need a ScalarDB licence (the access-control ones, the Enterprise
  Premium Option) and are outside `tools/run-tests.sh`.

## [0.87.0] - 2026-12-13

One new command, `/architect:revise-design`, and three new flags, with the fixes found while running it on the
`samples/ec-monolith` demo (Issues #376, #377, #379, #381, #383–#385; PRs #378, #380, #382, #386). 139 commands
are registered.

### Added
- **`/architect:revise-design [target_path] [--rounds=<n>] [--delegate=<name>]`** acts on the findings of a
  failed design review without a person at the keyboard. It gives each finding one class in
  `work/revision-plan.json` — `edit`, `run`, `decision`, `external` — revises the documents in place instead of
  regenerating them, runs the skills a finding asks for after the edits, has read-only readers check each
  acted-on item against its finding (the closure pass), and re-runs the review. A question is answered only with
  `--delegate`, only with its documented default, and never when it is design-forking; `external` findings stay
  findings. The gate thresholds are unchanged (#376, #384).
- **`/architect:pipeline --revise[=<rounds>]` and `--delegate=<name>`** run that skill after a `FAIL` verdict,
  before the consolidated report (#376).
- **`/architect:setup-ship --review-only`** writes `REVIEW.md` alone. `/architect:deliver-backlog` and
  `/architect:implement-backlog` now check it before the first item: a missing file is written from the design,
  one whose sources changed is shown with its diff, and a hand-written one is left alone (#379).
- **`tools/lib/revision_plan.py`** checks the plan: every finding once, each class's field, a `closed` item
  carrying a `resolved` closure and none of the wording it retracted left in a design document.
- **`tools/lib/claude_ship.py review-md [record|facts]`** reports whether `REVIEW.md` is current and lists the
  invariant ids, per-operation contract declarations and problem types the design holds, which
  `/architect:setup-ship` writes into the file (#379).

### Changed
- **Where no hosted review runs, `REVIEW.md` is applied locally.** `/architect:implement-backlog` has a
  read-only reviewer read the diff against it on a GitLab project or a `--no-ship` run (#379).
- **A re-review says what it carried over.** Once `/architect:revise-design` has kept a round's synthesis,
  every finding of the next carries `carried_from` — the earlier id, or `null` — and
  `tools/lib/review_synthesis.py` checks it (#384).
- **A review that could not start a reader tries again before scoring a dimension itself.** The rule is
  `skills/common/sub-agent-patterns.md` § When a sub-agent cannot be started. A dimension still scored by the
  review is written under `self_scored_dimensions`, the synthesis lists it under `self_scored`, and the checker
  compares the two (#385).
- **`revision_plan.py` refuses a `closed` item without a closure.** A plan written by an unreleased build of
  this skill needs the field before its check passes.

### Fixed
- **The cost ledger prices the current models as they are billed.** `model-pricing.json` lacked Fable 5.2,
  Opus 5.5, Sonnet 5.5 and Haiku 5.5, so each was priced as its generic family and a measured project's ledger
  stood at 1.8 times the bill. The four are added, a family may carry its own cache-read price, and a suite
  prices one measured session to what each model was charged. A ledger already written keeps the family names it
  recorded and is not corrected by re-pricing (#383).
- **The consolidated report carries `reports/08_infrastructure/`.** The security, observability and
  disaster-recovery designs were left out of it (#377).
- **Audit events carry their plugin.** `tools/lib/audit_log.py` fills `plugin` from the registry or the skill
  tree when the caller gives none, and refuses, exit 2, a phase name both pipelines hold (#381).

## [0.86.1] - 2026-12-13

Four defects found while re-running the design phases of the `samples/ec-monolith` demo on 0.86.0
(Issues #369, #371–#373; PRs #370, #374). Three read-only tools are added or extended. No command or flag is
added or removed.

### Fixed
- **A run no longer ends on a half-written phase stamp.** The orchestrator left two phases `in_progress` with
  `completed_at`, `outputs` and `summary` written, and reported them done. The new
  `tools/lib/registry_check.py <project_dir> [end]` names such an entry — and a `completed` phase without
  `completed_at` or with a missing output, and any phase still `in_progress` at the end of a run —
  and `/architect:pipeline` runs it before deciding the end state (#369).
- **Headless runs can read the plugin root from the shell.** Under a permission allow list, a shell command
  naming a path outside the session's working directories is refused whatever the list holds: `ls` on the
  staged plugin's rules was refused under `Bash(ls *)` and allowed with `--add-dir` (measured in isolation).
  Phases that met the refusal reported the knowledge bundle as unreachable and designed without it.
  `tools/eval-outcomes.sh` and `evals/review-recall/run.sh` now pass `--add-dir` for the staged plugin;
  `evals/permissions/headless-shell-rule.txt` and `rules/okf-knowledge-bundle.md` say to read the plugin root
  with Read, Glob and Grep, and that a refused shell call is not evidence a file is absent.
  `/architect:design-security` and `/architect:design-disaster-recovery` cite the bundle rule for
  ScalarDB-specific statements (#373).
- **Each design phase fixes the cross-references in its own files.** `tools/validate-cross-references.py`
  takes paths after the project root and reports only their findings. `/architect:design-state-machine`,
  `/architect:redesign` and `/architect:design-microservices` run it over what they wrote — before, only
  `design-scalardb` and `design-api` ran it, and neither edits another skill's file, so section references
  that resolved to nothing and namespace-name variants were carried into the reviews. `design-scalardb`,
  where the namespace names become final, lists a variant in an earlier document as a difference (#372).

### Added
- **`tools/validate-openapi-contract.py`** checks the mechanical part of `/architect:design-api`'s Contract
  Verifiability checklist without writing anything: `$ref` resolution, unique `operationId`s, `security` and
  `x-authorization`, named schemas, `application/problem+json` on every error response, a success and an error
  example per operation, and problem types against `problem-types.md`. A registry row no example uses is
  printed as a note. The skill runs it instead of writing a checker of its own into `work/` (#371).

### Not verified
- No paid pipeline run was made on this release; the suites cover the tools, not the skill text in a run.

## [0.86.0] - 2026-12-12

Nine defects found on the first end-to-end run of analysis, redesign and migration over `samples/ec-monolith`
(Issues #358–#366, PR #367). One option is removed — ScalarDB's native GraphQL interface as a GraphQL
provider — and three tools are added. No command or flag is added or removed.

### Removed
- **ScalarDB's native GraphQL interface is no longer a choice.** `graphql_provider` in
  `reports/03_design/api-style-decisions.json` is `spring-for-graphql` or `not-applicable`; `scalardb-native`
  is a validation error that names `rules/api-style-selection.md` and says to re-run `/architect:design-api`.
  `native_exposure`, `approval`, `control_evidence` and the `api-style-approvals.json` registry existed only
  for that path and go with it; an older file carrying those keys is read, the keys ignored. The cross-file
  pin checks (release against `work/version-decisions.json`, edition against the edition report) applied only
  to the native path and are removed too: the ScalarDB pin fields are checked for presence (#363).

### Added
- **`tools/lib/version_decisions.py`** (`set`, `require`, `list`) writes `work/version-decisions.json`
  additively. `/architect:design-scalardb` records its ScalarDB pin with it and checks it before completing,
  and `/architect:pipeline` fails the phase when the pin is missing — under a permission allow list the phase
  used to complete without the file (#359).
- **`tools/lib/supersede_outputs.py`** moves a phase's declared outputs to
  `work/superseded/<UTC stamp>/<phase>/` before the phase runs again. `--rerun-from` uses it instead of `mv`,
  and stops before the phase when the move fails, so a rerun no longer overwrites the earlier design in place
  (#364).
- **`tools/lib/review_synthesis.py`** checks `reports/review/review-synthesis.json` without writing anything:
  the keys `/architect:report` reads, the counts, and that every finding of an individual review is in a
  `SYN-` finding or a `not_designed` entry. `/architect:review-synthesizer` runs it before completing (#364).
- **Design-forking questions** (`rules/open-questions.md` §5): the transaction model of a cross-service flow,
  what the caller observes, and state ownership during a migration. An unattended run does not pick: it keeps
  what the existing system does, records the alternative as not taken, and the final message lists these
  first. `/architect:design-microservices` applies it to the transaction mechanism (#365).

### Changed
- **A design the run did not include is not a failed design.** `/architect:review-operations` marks a
  dimension whose document under `reports/08_infrastructure/` does not exist as `not_designed`, leaves it out
  of the score and lists it in `missing_inputs`. `/architect:review-synthesizer` lists these under
  `not_designed`, apart from the findings, and holds the verdict at `CONDITIONAL_PASS` at most while the list
  is not empty; `/architect:pipeline` names them in its final message with the command that writes each. A
  `--profile=full` run used to fail its own gate on them (#366).
- **`/architect:evaluate-ddd` uses its three evaluators at every input size.** A layer is scored in-context
  only on a refused sub-agent call or the caller's instruction, and is then named in `self_scored_layers` in
  the report's frontmatter; the pipeline records a phase that reduced its method for another reason as
  `failed` (#360).
- **Differences between design documents are recorded, not left standing.** A service edge
  `context-map.md` does not hold gets an ADR and a row under `## Differences from the Context Map` in
  `target-architecture.md`; a transaction topology `/architect:design-scalardb` designs differently gets a
  superseding ADR and `## Differences from the Target Architecture` in `scalardb-transaction.md`. The pipeline
  passes each to the later phases that read the document now out of date (#361).

### Fixed
- **`samples/ec-monolith` accepts Basic auth.** No `PasswordEncoder` was registered, so every authenticated
  request failed and no order could be placed. `LegacyPasswordEncoderConfig` registers the MD5 encoder the
  stored hashes need — the planted weakness S3 stays a finding. Both outcome tasks pin the new `input_sha256`;
  their reference scorecards predate it (#358).
- **`samples/README.md` lists all six samples**, `legacy-order-desk` and `migration-shop` included;
  `tools/docs_consistency.test.py` checks one row per sample directory (#362).

### Not verified
- No paid pipeline or eval run was made on this release. The changes to skill text (#360, #361, #365, #366)
  are covered by the suites that read the files, not by a run that exercises them.

## [0.85.5] - 2026-12-12

A follow-up to the 0.85.2 whole-toolkit review: of the three items it left unconfirmed, one was a defect
(Issue #355, PR #356). No command or flag is added or removed.

### Fixed
- **The gate hook holds a push or a PR/MR creation to the verdict of its own backlog item.** Issues delivered
  in their own worktrees (`/architect:deliver-backlog --parallel=N`, `--worktree-root`) share `reports/` in the
  main checkout, so the one `reports/09_verification/quality-gate.json` held only the last gate run: an item
  that failed its gate was pushed once another item's gate had passed, and an item that passed was refused for
  another item's FAIL. The gate now also writes `quality-gate-<item>.json` when it is run with `--item`
  (`rules/ai-code-quality-gate.md` § Gate result artifact), and `hooks/block-on-gate-fail.sh` finds the item
  through `reports/backlog/claims.json` — the active claim whose worktree or branch is the checkout the command
  acts on. A FAIL in the shared file still blocks unless it names a different item and this item has a verdict
  of its own; with no claim or no per-item verdict the shared file decides, as before.

### Verified
- **`if: Write(**/reports/**)` in `hooks/hooks.json` matches a report outside the working directory.** A
  session wrote three reports — in the project, in a subdirectory and in a directory added with `--add-dir` —
  and the filtered hook fired for all three.
- **`/architect:report` and `/product:report` write the namespaced registry key of 0.85.4.** Each was run in a
  project whose `report` entry belonged to the other pipeline; each left that entry as it was and wrote
  `architect:report` / `product:report`.

### Not verified
- No Backlog Delivery run: no agent has yet written the per-item verdict file from these instructions.
- `gh pr merge <n>` / `glab mr merge <n>` from the main checkout name no checkout, so the item is not resolved
  there and the shared file decides.
- The namespaced registry key through the orchestrators (`/architect:pipeline`, `/architect:start`,
  `/product:start`), and the Backlog Delivery fixes of 0.85.3, have not been run.

## [0.85.4] - 2026-12-12

The last finding of the 0.85.2 whole-toolkit review: a phase name both pipelines define held only one
pipeline's registry entry (Issue #349, PR #353). No command or flag is added or removed, and an existing
`work/pipeline-progress.json` reads as before.

### Fixed
- **A second pipeline no longer overwrites the first one's entry for `map-domains`, `design-api`,
  `create-domain-story` or `report`.** Both manifests define these four names and the registry is keyed by
  phase name, so a product run followed by `/architect:pipeline` — or the reverse — replaced the other
  pipeline's outputs, summary and completion time. The pipeline that stamps a shared name first keeps the bare
  key; the other one leaves it and writes its entry under `<plugin>:<phase>` (`phases["architect:design-api"]`,
  `phases["product:report"]`), the spelling `work/token-usage.json` already uses. The rule is in
  `skills/common/progress-registry.md` § One Registry, Two Pipelines, and `/architect:pipeline`,
  `/architect:start`, `/product:start`, both `init-output` skills, both `report` skills and the product
  `map-domains`, `design-api` and `create-domain-story` skills point at their key.
- **The tools read a namespaced key as that pipeline's phase**: the status dashboard
  (`tools/lib/pipeline_status_data.py`), the token-usage hook (`hooks/record_token_usage.py`, which no longer
  doubles the prefix in the ledger bucket), the audit log (`tools/lib/audit_log.py`: the event carries the bare
  phase name and the pipeline in `plugin`), the report review and the outcome graders.
- **`/product:adapt-change` splits its impact set by where a node's file lives** (`reports/00_core/` …
  `05_adaptation/` are the product's), not by the node's `skill` field. The four shared skills write nodes
  with the same `skill` in both pipelines, so an `ADR-` node from the architect's `design-api` could be taken
  for a product node and re-run instead of being reported under `## Architect-Side Impact`.

### Changed
- `tools/docs_consistency.test.py` checks that the registry reference states the rule and that every skill
  stamping a shared name names its namespaced key.

### Not verified
- No pipeline run: the readers were exercised on a registry holding both pipelines' entries, but no agent has
  yet written a namespaced key from these instructions.

## [0.85.3] - 2026-12-12

Fixes from a whole-toolkit review of 0.85.2: eight areas read side by side, the leading findings of each
re-checked against the code, the skills and the vendored bundles (Issues #337–#347, tracking #348, PR #351).
No command, flag or `argument-hint` is added or removed. Every human gate is the same or stricter.

### Fixed
- **The gate hook no longer lets a push through for ordinary command forms** (`hooks/block-on-gate-fail.sh`, #337).
  With a FAIL verdict these used to pass: `cd <project> && git push` and `git -C <project> push` from outside
  the project, a real push after a `--dry-run` one, `/usr/bin/git`, `bash -c '…'` / `eval`, an option value with a
  space, and `gh api` / `glab api` calls that open or merge. Every hand-off of a command line is now judged, for
  the directory it acts on as well as the working directory. Without `python3` a hand-off passes with a warning
  rather than silently.
- **`merge-issue --dry-run` writes nothing on an already-merged PR/MR, and the merge is pinned to the reviewed
  commit** (`skills/merge-issue/SKILL.md`, #339): `gh pr merge --match-head-commit <reviewed_head>`,
  `glab mr merge --sha <reviewed_head> --auto-merge=false`. A branch rebased or updated during preflight goes
  back to `/architect:review-issue` instead of being merged.
- **The integration branch goes through the gates** (`skills/deliver-backlog/SKILL.md`, #339): its PR/MR into the
  default branch is opened behind the push-and-PR confirmation and merged through merge-issue's preflight (CI,
  conflicts, required approvals). Issue branches are cut from it.
- **`export-backlog --update` no longer rewinds the tracker** (#340): it syncs title and body and adds missing
  seed labels, and never touches `status::*` or `claim::*`. Labels are created after the approval gate, not
  before it and not on `--dry-run`.
- **`/architect:review-issue` works in the Issue's worktree** and releases a contested claim; the two
  instructions for a local claim with no tracker label now agree; `estimate-backlog` defines `--auto` (it never
  answers the `--write-tracker` approval) and writes the manifest through `shared-update`; the
  `capture-followup` feeders pass `--parent` (#340).
- **The two-phase commit interface removed in ScalarDB 3.20 is no longer offered for new work** (#341).
  `/scalardb:scaffold`, `/scalardb:config` and `skills/common/references/interface-matrix.md` keep combinations
  2, 4 and 6 for a project pinned to 3.19 or earlier and lead elsewhere to multi-storage one-phase transactions,
  the Microservice Transaction API and the SQL `GLOBAL_TRANSACTION` mode. Every "deprecated as of 3.19" also
  says removed in 3.20.
- **Migration statements follow the 3.20 bundle** (#342). `BIGINT` is -2^63 to 2^63 - 1, with the -2^53 to 2^53
  restriction and its checks only for Cosmos DB for NoSQL and object storage (`database-adapters.md`); the
  Oracle import map gives `NUMBER` as `BIGINT` / `DOUBLE`, `BOOLEAN` only by override, and `NCHAR` / `NVARCHAR2`
  rejected on 3.20 (`schema-loader-import.md`, release notes); `scalar.db.consensus_commit.serializable_strategy`
  is gone from the migration templates and `configuration-reference.md`; ABAC, vector search and remote
  replication are Public Preview; `s3`, `blob-storage` and `cloud-storage` are valid storage values.
- **`--profile=poc` no longer reaches `/architect:design-api` with a required input missing** (#343): the
  transaction input is required only when the data-layer phase is in the run's profile, and the manifest orders
  design-api after it. `/architect:redesign` names its greenfield inputs; phases the greenfield path drops are
  stamped `skipped` (`greenfield path`); a `--skip-{phase}` has a stated rule.
- **The review synthesis counts only this run's perspectives** (`skills/review-synthesizer/SKILL.md`, #343): a
  file left by an earlier run is ignored, and fewer than two perspectives is `FAIL`.
- **Product phases wait for the validation gate** (`skills/product/start/SKILL.md`, #347): every phase a profile
  lists after `validate-assumptions` waits for `go`; a stored `no-go` halts every profile, and the architect
  handoff reports a verdict that is not `go` before carrying product artifacts forward.
- **`/infra:design` and `/infra:start` read `infrastructure-architecture.md`**, the file
  `/architect:design-infrastructure` writes (#347). Also: Adopt / Conditional / Reject at the handoff, no
  invented persona quote, `--profile` alone stays interactive, the rule numbering of `docs/design.md` §1.5.
- **`/architect:review-report` cannot pass on a wrong or missing verdict** (`tools/lib/report_review.py`, #344):
  the verdict is compared as a whole token beside its label, and a completed synthesis with no readable
  `review-synthesis.json` is critical.
- **Collected workshop answers no longer corrupt `work/context.md`** (`tools/lib/workshop_sheet.py`, #344):
  every cell is escaped again, the newline style is kept, and the file is replaced atomically under a lock.
- **`worktree add` keeps the claim in the project directory it was given** (`tools/lib/backlog_claims.py`, #344),
  so a project in a subdirectory of its repository cannot have one Issue held twice.
- The agent effect compares recorded time with recorded time only; an unparseable JUnit file is an error, not a
  skip; `estimates.json` and `calibration.json` are written under a lock (#344).
- The token recorder finds its project after a `cd` into a subdirectory; the Mermaid validator accepts every C4
  type, `%%` comments, sequence-message text and the asymmetric node shape; the secret scan catches `glpat-`,
  Stripe live keys, Oracle thin URLs with credentials, full-width `：` / `＝` and Japanese key names; the
  repository's Stop hook judges a tree again after a run that was killed (#338).
- `tools/docs-site.sh` runs on macOS bash 3.2 and stops its watcher; `tools/run-tests.sh` skips
  `.claude/worktrees/`; `tools/omnigent/load-skill.sh` accepts a leading `/`, resolves from its own location and
  says that `--auto` never skips a gate on a push, PR/MR, merge or remote Issue;
  `tools/validate-cross-references.py` ignores fenced blocks and external standards;
  `tools/eval-outcomes.sh` grades after a failed session and then exits 1 (#345).
- Documentation: the skill counts in `README.md` and `docs/getting-started.md` (138 commands), the clone
  command with `--recurse-submodules`, the `/infra:<name>` mapping, two bullets missing from
  `docs/scalardb-development_ja.md` (#346).

### Changed
- **Creating the integration branch asks first, and no flag skips that confirmation** — an unattended
  `--yes-pr --yes-merge` run stops there once.
- `tools/build-report.py` loads Mermaid 11.17.2 with an integrity hash when no local copy is present (version
  read with `npm view` on 2026-12-12).
- `tools/docs_consistency.test.py` derives the prose counts from the marketplace and pins three ScalarDB
  statements; `tools/validate-cross-references.test.py` is new (77 suites).
- Where the 3.20 bundle contradicts itself, the rules record both statements instead of choosing: `VALIDATE`
  under 3.19, `NCHAR` / `NVARCHAR2` on import, the Core default of
  `active_transaction_management.expiration_time_millis`, and the Core successor of the two-phase commit API.

### Not verified
- No paid eval and no pipeline run: the skill wording was read and checked by the suites, not exercised in a
  session.
- Whether the `if: Write(**/reports/**)` hook filters reach a report outside the working directory, and the
  one verdict file shared by Issues under `deliver-backlog --parallel`.
- Open: a phase name both pipelines define holds only one pipeline's registry entry (#349).

## [0.85.2] - 2026-12-12

The ScalarDB Native JDBC rule re-read against the bundle's 3.20 pages (Issue #334, PR #335). No command is
added or removed.

### Fixed
- **`scalar.db.jdbc.isolation_level` on Oracle is never `REPEATABLE_READ`.** The rule gave that value for
  every engine; the Oracle JDBC driver refuses it (`ORA-17030`) and ScalarDB's connection pool fails to
  start. Inline tables take `READ_COMMITTED`, decoupled tables `SERIALIZABLE`.
- **There is no `scalardb-native-tools add`.** A table is added while applications run by running `setup`
  again and letting ScalarDB transactions write it only after the catalog TTL has passed.

### Changed
- The rule now also states: read-only transactions at READ COMMITTED beside SNAPSHOT; the short lock wait on
  ScalarDB's connections for SERIALIZABLE on MySQL / MariaDB / SQL Server; SQLStates `57014`, `25001` and
  `25P02`; RIGHT / FULL JOIN among the reads that are not checked; the upsert race at READ COMMITTED;
  `INTEGER` / `BIGINT` keys; per-engine statement rules; the setup after a driver upgrade on Oracle.
- The rule follows the bundle's pages, which describe driver 3.20.2 (the bundle's index names 3.20.1).

### Not verified
- The driver was not run; the statements come from the bundle's pages. No skill was run against a model.

## [0.85.1] - 2026-12-12

The seven points 0.85.0 left "unconfirmed" are settled (Issue #331, PR #332): five against the 3.20.2 release
and the current official documentation, two by Scalar's answers. No command is added or removed.

### Changed
- **SQL global transactions are available in 3.20, through ScalarDB Cluster only**: the `GLOBAL_TRANSACTION`
  mode with `BEGIN BRANCH` / `END BRANCH`, in ScalarDB SQL and its JDBC driver. Direct mode refuses it and
  Spring Data JDBC has no route. The pattern guide's "CRUD only" sentence lags the release.
- **A PostgreSQL wire session cannot take part in a transaction that spans services.** A cross-service
  transaction goes through a ScalarDB client, never through a PostgreSQL driver.
- **The PostgreSQL wire protocol on Cluster is Enterprise Premium** (Scalar's answer; the release notes say
  only Enterprise). The rules no longer offer it as a way around the Premium SQL surface.
- **A cluster with remote replication cannot be a transaction participant**, so separated-cluster global
  transactions and remote replication exclude each other. Use the shared-cluster pattern or ScalarDB Saga.
- **The .NET client SDK does not offer the Microservice Transaction API**, and no other non-Java client is
  documented.
- **ScalarDB Analytics has two editions since 3.20**: Community (Apache-2.0, no licence key, no usage
  metering) and Enterprise Option (licence key and metering). `design-scalardb-analytics` names the edition,
  and `estimate-cost` prices by it instead of leaving the line unpriced.
- **ScalarDB Saga is supported under a licence of its own** (Scalar's answer): the engine stays Apache-2.0 and
  needs no Enterprise edition to run, and `estimate-cost` shows the support licence as a separate line.
- `review-scalardb` asks about each of these on separated clusters.

### Not verified
- Nothing was run against a ScalarDB deployment; the statements come from reading the release and the
  documentation. No skill was run against a model.

## [0.85.0] - 2026-12-12

The ScalarDB guidance re-read against the 2026-12-02 knowledge bundle: the PostgreSQL interface, cross-service
transactions, ScalarDB Saga and ScalarDB Analytics (Issues #318–#323, PRs #324–#329). No command is added or
removed.

### Changed
- **Knowledge bundle at `975847d`** (v1.4.0, built 2026-12-02; #318): PostgreSQL frontend 3.20.2, and two new
  products, ScalarDB Native JDBC 3.20 and ScalarDB Analytics Labs. Native JDBC is no longer "outside the bundle".
- **The shared-cluster preference and the 2–3 service limit are toolkit policy** (#320), no longer presented as
  ScalarDB's recommendation: the pattern guide says "neither pattern is the right default for every system".
  The cross-service rule lists what is documented for separated clusters — the Transaction Coordinator does not
  authenticate clients, remote replication, the Java-only client documentation, the disagreement on SQL global
  transactions — and `review-scalardb` asks about each.
- **`MERGE` is accepted on the `postgres_sql` route** (#321): the frontend runs it since 3.20.2. The manifest
  validator no longer refuses it, and the generated checklist names the patch level on each `MERGE`.
- **`postgres_sql` is the interactive default only for a PostgreSQL source** (#321). On Oracle or MySQL the
  draft's route stands and the transpiled route is the alternative. `--auto` with `--postgres-sql` is unchanged.
- **`migrate-postgresql` ends by pointing to the SQL migration** and the PostgreSQL wire protocol (#321).
- **The saga checklist designs for ScalarDB Saga** (#322): recovery strategy and pivot, the forward-only retry
  policy, isolation, and the engine's own state store and recovery claim. A hand-written orchestrator is an
  ADR-recorded deviation.
- **`design-scalardb-analytics` is rewritten from the product pages** (#323): catalog server, metadata database
  and Apache Spark; a single-instance catalog server; reads through ScalarDB Core as `READ_COMMITTED` full
  scans; licence and metering to be confirmed. `define-requirements` records an analytics candidate, and
  `design-infrastructure` and `estimate-cost` read the analytics design when it exists.

### Fixed
- **The two-phase commit API is removed in 3.20, not deprecated** (#319): Core, the Cluster client, ScalarDB SQL
  (`TWO_PHASE_COMMIT_TRANSACTION`, `PREPARE`, `VALIDATE`), Spring Data and GraphQL. Every such snippet in a skill
  or a rule now says "ScalarDB ≤ 3.19 only", and a suite check fails on one without its bound.
- **PostgreSQL interface** (#321): a timestamp finer than a millisecond is a refused write, not a silent loss of
  precision; the `scalar.db.postgres.auth` defaults of the two deployment forms are stated.
- **Saga** (#322): every `SAGA`-mode step needs a compensation; the rule said one could go without. "No edition
  or licence is involved" is replaced by what the bundle states.
- **Analytics** (#323): the skill no longer asks for a "timeline-consistent read configuration", which the
  product does not have.
- **Dashboard model tiers** (#323) of `design-scalardb-analytics`, `generate-scalardb-code`,
  `design-infrastructure` and `report-token-cost` now equal what each SKILL.md declares. Which model runs is
  unchanged.

### Unconfirmed, and marked so in the rules
SQL global transactions; a PostgreSQL wire session joining a global transaction; the Enterprise tier that
includes the wire protocol; a Coordinator-driven transaction under remote replication; the Microservice
Transaction API from non-Java clients; the ScalarDB Analytics licence and metering; support coverage of
ScalarDB Saga.

## [0.84.0] - 2026-12-12

A hook that holds a failing item back, and the last carry-overs of the v0.69.0 review (Issues #309 and
#311–#313, PRs #310 and #314–#316). No command is added or removed.

### Added
- **A FAIL quality gate verdict stops a push, PR or merge** (#313). `hooks/block-on-gate-fail.sh` is a
  `PreToolUse` hook on Bash: it refuses `git push` (not `--dry-run`), `gh pr create|merge` and
  `glab mr create|merge` while the pipeline project at or above the working directory — or above the main
  checkout, from a git worktree — has a `reports/09_verification/quality-gate.json` whose verdict is FAIL. It is
  silent with no pipeline project, no verdict file, an unreadable one, PASS or CONDITIONAL. Runtimes without
  hooks run `hooks/block-on-gate-fail.sh <project>` before each of those; non-zero means stop.

### Changed
- **A `unit` proof of a migrated SQL statement names its test run** (#312). `verification.test_results` lists
  JUnit XML inside the project: at least one test, no failure or error for `verified`, at least one for
  `failed`. The evidence note alone no longer passes the manifest validator.
- **`plan_validate` is no longer a verification method** (#312): no tool or skill step produced it. A `plan`
  statement is proven by `difftest` or `unit`. A manifest that records it fails validation.
- **`/infra:design --auto` stops without an environment or a cloud** (#311). A Step 0 settles both before any
  design step; under `--auto` a missing `--env` or `--cloud` stops the skill and is recorded `unasked`.

### Fixed
- **Oracle catalogue queries the server rejected** (#309): object, column and directory privileges, view
  columns and materialized-view refresh schedules were always empty, because the queries named columns the data
  dictionary does not have. A view that does not exist (`ORA-00942`) is now printed as a note; any other
  rejection stays a warning.

### Not included
- The hook reads the command text, so a push made by a script the command runs is not seen; and the verdict
  file is per project, so a FAIL left by another item holds this one until the gate runs again. It was driven
  with hand-built events, not fired by a Claude Code session.
- The manifest validator cannot tell that the named test exercises the statement.
- The Oracle queries were checked against Oracle Free 23 only.
- No skill was run against a model for this release.

## [0.83.0] - 2026-12-12

The database schema extractors connect through the shared adapter layer, and the outcome evals
measure how a run was orchestrated (Issues #218 and #221, PRs #306 and #307). No command is added
or removed.

### Changed
- **The `migrate-*` schema extractors use Python drivers through the adapter layer** (#218), the
  one `/architect:investigate-db-live` uses (`skills/common/database-investigation/scripts/core/extraction.py`).
  Install `pymysql`, `cryptography`, `psycopg[binary]` and `oracledb`; `psql`, SQL*Plus and
  `mysql-connector-python` are no longer used, and `POSTGRES_PSQL_PATH`, `ORACLE_SQLPLUS_PATH`,
  `ORACLE_HOME` and `ORACLE_TNS_ADMIN` are no longer read. No client program is started, so no
  password is on a command line or in a script file.
- **An Oracle host other than loopback is reached over TCPS**, with the server's name verified.
  `ORACLE_WALLET_LOCATION` and `ORACLE_WALLET_PASSWORD_ENV` are new. A listener that offers only
  plain TCP, or only native network encryption, cannot be reached from another machine; no setting
  turns the encryption off.
- **The connection test of the three migration skills runs the extractor's own `--test`**
  (`skills/common/subagents/*/0-test-connection.md`), so it is refused and encrypted the same way
  as the extraction.
- A query the Oracle server rejects is reported as a warning and yields no rows; it used to be
  read as an empty result without a word.

### Added
- **Outcome metric `orchestration`** (#221, `tools/lib/outcome_graders.py`): the most phases in
  progress at once, completed phases with no tokens on their manifest model, and phases started
  before a required dependency completed, read from a run's ledger and audit log. The three
  outcome tasks threshold it.
- `tools/eval-outcomes.sh run` records a `run_manifest` in the scorecard: the toolkit's commit,
  whether its tree had uncommitted changes, its version, the `claude` CLI version, the commands.
- The three reference scorecards carry a `regrade`: the same run output graded with this version's
  graders. All three stayed within three phases at once, with no model mismatch and no phase ahead
  of its dependency.

### Fixed
- **MySQL 8**: the extractor's index and check-constraint queries named columns that do not exist,
  so both sections were always empty.
- **PostgreSQL**: a value with a line break or a `|` dropped its whole row — function source, a
  table with a multi-line comment, view definitions.
- The suggested migration order of the PostgreSQL and Oracle extractors changed between runs.

### Not included
- Five Oracle catalogue queries are rejected on Oracle 23 (wrong column names on `ALL_TAB_PRIVS`,
  `ALL_COL_PRIVS`, `ALL_CONTEXT` and two view queries). They returned nothing before; they now warn.
- The extractors were run end to end against MySQL 8.4, PostgreSQL 16.4 and Oracle Free 23 on
  loopback. TLS to a remote host was not exercised.
- The reference scorecards are still runs of toolkit 0.65.2–0.67.0; no new model run was made, so
  no committed card has a `run_manifest` yet. No skill was run against a model for this release.

## [0.82.1] - 2026-12-12

Fixes from the whole-toolkit review of v0.69.0 (Issues #216–#223, PRs #295–#302) and the follow-up
to #210 on the ScalarDB decision (Issue #303, PR #304). No command is added or removed.

### Changed
- **Live database access refuses more by default** (#218). A host whose name has a `prod`,
  `production` or `prd` segment, or matches `NEXUS_PRODUCTION_HOSTS`, is refused before connecting
  unless production access is allowed explicitly (`allow_production` in the connection, or
  `MYSQL_ALLOW_PRODUCTION` / `POSTGRES_ALLOW_PRODUCTION` / `ORACLE_ALLOW_PRODUCTION` for the
  extractors). The MySQL and PostgreSQL extractors refuse a remote host without a CA certificate
  (`MYSQL_SSL_CA`, `POSTGRES_SSL_ROOT_CERT`) and open a read-only session; the Oracle extractor
  opens a read-only transaction (`skills/common/database-investigation/scripts/core/target_guard.py`).
- **An unrecorded `options.scalardb_enabled` is undecided, not `true`** (#303). The dashboard takes
  the decision from the option, then the `scalardb_enabled` frontmatter of
  `scalardb-applicability.md`, then the outputs of whichever single branch has written any;
  otherwise `design-scalardb` and `design-data-layer` both wait, with a warning.
  `/architect:define-requirements` records the result, and the two design skills record it when
  run on their own without overwriting the opposite decision.
- **Infrastructure decision records are their own series** (#223): `/infra:design` writes
  `IADR-<NNN>` in `iadr-<NNN>-<slug>.md`, no longer numbers that collide with the architect ADRs.
  Existing `adr-…` files under `reports/08_infrastructure/adr/` are not renamed.
- `/architect:pipeline` takes `--resume-from=<phase-name>` and `--rerun-from=<phase-name>` (#216).
- `argument-hint` is required only on a skill that takes arguments; seven ScalarDB and codegen
  skills gained `[--confirm-versions|--no-confirm-versions]` (#222).
- `metadata.version` of the marketplace follows the plugin version (#220).

### Fixed
- **Pipeline and start** (#216): a parallel group is stamped three phases at a time; a phase
  skipped because its dependency failed is shown as waiting and picked up on resume;
  `/architect:start` asks at most four learned-rule questions per call.
- **Backlog Delivery** (#217): `/architect:review-issue` records the reviewed head commit and
  `/architect:merge-issue` refuses a pull request whose head has moved since; the quality gate
  confirms Red by running the tests at the `test:` commit; a sub-agent's return ends with a
  `STATUS:` / `COMMITS:` trailer checked against git.
- **Token hook** (#219): a transcript line still being written is counted on the next run instead
  of being skipped; a corrupt `work/token-usage.json` is moved to `.bad-<stamp>` rather than replaced.
- **Skill corpus** (#222): the OCC contention target comes from the NFRs instead of an unsourced
  5%; a wrong citation and a removed test name in `generate-scalardb-code`; `review-code` lists its
  17 checks; `design-api` declares `api-style-approvals.json`.
- **Product and requirements** (#223): `/product:map-domains`, `/product:design-api` and
  `/product:create-domain-story` stamp the registry with `plugin: "product"`;
  `/architect:define-requirements` stamps `plugin: "architect"` and counts
  `work/traceability.json` as present only when it has nodes.
- **Docs** (#220): three rows added to the runtime vocabulary table of `AGENTS.md`; `workflow/` and
  `research/` documented; the Python dependencies no longer called optional.
- **Tests** (#221): the three reference scorecards say they are historical and cannot be regraded;
  the doctor suite checks with a stand-in `claude` instead of passing without one.

### Not included
- #218 stays open: the extractors are not yet routed through the adapter layer, and SQL*Plus
  connections are not encrypted.
- #221 stays open: the reference scorecards were not regraded (a paid run per task).
- No skill was run against a model for this release, and the extractor changes were not run
  against a real MySQL, PostgreSQL or Oracle.

## [0.82.0] - 2026-12-12

The rest of the evidence-driven system migration pipeline (#248): differential verification, the
readiness gate, the orchestrator and its sample, then the wave stage — coexistence, data migration,
cutover, coexistence verification, replay and shadow — and the status dashboard with the
decommission gate (Issues #254–#263, PRs #283–#292), plus a guide to all twelve skills (PR #293).

### Added
- **Nine commands** (extension tier; 138 commands):
  - `/architect:verify-behavioral-equivalence` (sonnet) runs one scenario through both adapters and
    compares the observations: `equivalent`, `approved_change`, or a mismatch
    (`tools/lib/migration_diff.py`).
  - `/architect:assess-migration-readiness` (sonnet) measures coverage over eleven dimensions of a
    versioned denominator against approved thresholds and runs the readiness gate
    (`tools/lib/migration_readiness.py`).
  - `/architect:migrate-system` (opus) is the entry point: it runs the six offline phases in order,
    resumes an interrupted run, reruns what an upstream change made stale, and stops at four human
    gates — `catalog_review`, `contract_approval`, `adapter_review`, `readiness_decision`
    (`tools/lib/migration_run.py`, state in `work/migration-run.json`).
  - `/architect:design-migration-bridge` (opus) splits the migration into waves in which every
    piece of shared state has exactly one writer (`tools/lib/migration_waves.py`).
  - `/architect:design-data-migration` (opus) designs snapshot, change capture and reconciliation;
    `tools/lib/migration_reconcile.py` applies sample change streams idempotently and reconciles
    only at one watermark.
  - `/architect:design-cutover` (opus) writes each wave's runbook; `tools/lib/migration_cutover.py`
    judges rehearsal logs, and approval needs passed `happy_path` and `failure_during_transfer`
    rehearsals.
  - `/architect:verify-coexistence` (sonnet) checks named invariants in the states in between, over
    seven required scenario categories per wave (`tools/lib/migration_coexistence.py`).
  - `/architect:design-replay-shadow` (opus) designs capture, sanitization, replay and shadow
    isolation; `tools/lib/migration_replay.py` refuses unsanitized files and fails any run that
    reached production.
  - `/architect:plan-decommission` (opus; `--status-only` for the dashboard alone) computes the
    migration status from every artifact and runs the decommission gate with a fingerprinted
    sign-off (`tools/lib/migration_status.py`).
- **Schema v6 and v7** of the core migration artifacts: `migration-verification.json` (ninth
  artifact, with an optional `ordered` on a canonical effect) and `migration-readiness.json`
  (tenth, with `readiness_gate` evidence). Older projects upgrade with nothing invented.
- **Six stage artifacts**, each with its own `schema_version` under
  `skills/common/system-migration/stages/`: `migration-waves.json`, `data-migration.json`,
  `cutover-runbook.json`, `coexistence-verification.json`, `replay-shadow.json`,
  `decommission-plan.json`. They are optional and validated when present
  (`tools/lib/migration_stage.py`).
- **`samples/migration-shop/`**: a legacy program, its three-service replacement, ten seeded faults
  and nine concealments with a ground truth; `python3 samples/migration-shop/evaluate.py` needs no
  model and no network.
- `rules/system-migration.md` §13–§21, and one suite per tool (`tools/lib/migration_*.test.py`).
- **`docs/system-migration.md`** and `docs/system-migration_ja.md`, linked from the README, the
  skill reference and getting started.

### Changed
- Differential verification matches the rows of an effect an approved deviation declares unordered
  as a multiset.

### Not included
- No skill was run against a model. Rehearsal logs, coexistence traces and replay sequences in the
  suites are synthetic.
- The tools judge what a harness recorded: a write or a delivery that was not logged is not seen.
- Nothing here acts on production; capture, mirroring, cutover and decommission steps are the
  team's to carry out.

## [0.81.0] - 2026-12-11

Verification adapters, the fourth skill of the evidence-driven system migration pipeline (#248):
one business scenario runs against the legacy system and its replacement, whatever their APIs and
schemas (Issue #253, PR #281).

### Added
- **`/architect:generate-migration-adapters`** (extension tier, sonnet; 129 commands): derives a
  technology-neutral model — actions, state entities, effects, error classes — from the behavioral
  contracts, and writes one declarative `ADP-` adapter per system over `http`, `cli` and `db`
  transports. An adapter is for verification and is kept apart from the anti-corruption layer the
  target ships.
- **`migration-adapters.json`**, the eighth migration artifact, as **schema v5**. The other seven
  artifacts are unchanged; a version 1–4 project upgrades with no adapters invented.
- **`tools/lib/migration_adapter.py`** (`check`, `run`): the runtime that interprets an adapter with
  the protocol reset → prepare → execute → observe, and returns the canonical observation of a
  scenario.
  - An adapter renames, casts and translates codes through a table. An expression, a condition, a
    default, or a function in a query that observes state is a violation.
  - Every field a system returns is projected or ignored with a reason, or the run stops; what a
    system cannot show comes out as `$not_observed`.
  - A reset that does not reset, or an initial state that does not match the scenario, blocks the
    run before any step. A transport failure blocks it too and is never read as a business error.
  - The environment cannot be production, HTTP goes to loopback unless the host is listed, and an
    outbound effect is stubbed or blocked unless the manifest authorizes production mutation.
  - Credentials are `${env:NAME}` references: unset fails with no fallback, and resolved values are
    masked in results.
- `rules/system-migration.md` §12 and the suite `tools/lib/migration_adapter.test.py`, which starts
  two stand-in systems and runs the same scenarios against both.

### Not included
- Comparing the two observations and deciding pass or fail is the differential verification runtime
  (#254). The skill has not been run against a model; that is #257.

## [0.80.0] - 2026-12-11

Behavioral contracts and mappings, the third skill of the evidence-driven system migration pipeline
(#248): what the target system has to do, and where each legacy behavior lands (Issue #252,
PR #279).

### Added
- **`/architect:define-behavioral-contracts`** (extension tier, opus; 128 commands now) — writes
  technology-neutral `BCT-` contracts in given / when / then form and many-to-many `MAP-` mappings
  from legacy behaviors to target services. A contract restates the example map (`RULE-`, `EX-`)
  or an acceptance scenario where one covers the case, and contracts, mappings and target functions
  link to the `FR-` / `RULE-` / `EX-` / `AGG-` / `STM-` nodes they correspond to. The skill writes
  drafts and proposed deviations; approving is a named person's step, and under `--auto` nothing
  is approved.
- **Schema version 4** of the migration artifacts:
  - a `disposition` on every mapping that moves a legacy behavior — `preserve`, `improve`, `retire`
    or `unknown`. `improve` and `retire` cite a deviation; `unknown` cites an Open Question;
  - `target_inventory`, the target functions the design names. A mapping's target has to be one of
    them, and a new function has to cite what asks for it;
  - a `revision` and a content `fingerprint` on every contract, and on a verification the
    fingerprint it ran against;
  - the `owner` of an approved deviation, beside who decided it, when and why.
- **`tools/lib/behavior_contracts.py`** — `links` lists behaviors no mapping moves and target
  functions no mapping reaches, behaviors per disposition, behaviors split across services and
  mappings that merge several, changes approved and waiting, and each known defect with whether an
  approved deviation covers it; `mapping_is_complete` is false while either side has an orphan or
  anything is undecided. `revise` gives a contract whose content changed its next revision and moves
  the earlier verification into `verification.invalidated`, so the contract is unverified again.
- `tools/lib/behavior_contracts.test.py`: the 63rd contract suite (111 checks).

### Changed
- A behavior reviewed as a defect stays `observed` and is no longer accepted by default: mapping it
  `preserve`, or approving a contract over it on the basis `observed_legacy`, fails validation.
- A contract edited without `revise`, and a verification result carried onto content it was not run
  against, fail validation.
- Projects written with schema versions 1 to 3 keep validating and tracing as they are, and
  `system_migration_artifacts.py upgrade` rewrites them. Nothing is invented: a disposition is read
  off the version 3 relation and the deviations already cited, a contract arrives at revision 1, the
  target inventory arrives empty with a note, and an approved deviation's owner is whoever decided it.
- `rules/system-migration.md` gains §11 (contracts and mappings); `docs/skill-reference.md` and
  `_ja`, `docs/pipeline-map.md`, `README.md`, `docs/rules-index.md` and `docs/test-suites.md` list
  the skill, its count and the suite.

## [0.79.0] - 2026-12-11

The migration baseline, the second skill of the evidence-driven system migration pipeline (#248):
what the legacy system did when it was run, kept apart from what anyone read in its code
(Issue #251, PR #277).

### Added
- **`/architect:capture-baseline`** (extension tier; 127 commands now) — runs each scenario
  candidate of the behavior catalog twice against the legacy system in an isolated, reset
  environment with a controlled clock and ids, and records the initial state, the requests, the
  response, the errors, the database changes, the transaction outcome and the side effects. Seam
  selection, starting the system and recording mode are `/architect:generate-characterization-tests`,
  which it calls. The model chooses the inputs; only the legacy system produces what is expected.
- **`migration-baseline.json`** (`BSL-` cases, `MSK-` masks), a seventh migration artifact in
  **schema version 3**. It has no field for an expected value: a case cites the captures of its
  runs. The validator reads those captures and compares them field by field, so an observed case
  needs a runnable legacy system, a verified reset, two runs captured by the skill, and for every
  field that differed a mask approved by a named person other than its proposer. A business value
  that differs leaves the case unstable. A substitute database declares what it stands in for and
  its limitations, and every case says whether it is affected.
- **`tools/lib/migration_baseline.py`** — `status` counts observed, unstable and blocked cases
  apart, with the masks waiting for approval, the cases the substitute affects and the scenarios
  nobody attempted; `observed_baseline` is false when the legacy system did not run. `promote`
  carries observed cases into the catalog; a run that contradicts what discovery inferred leaves
  the inferred expectation in place and becomes a conflict with its Open Question.
- `tools/lib/migration_baseline.test.py`: the 62nd contract suite (131 checks).

### Changed
- Projects written with schema versions 1 and 2 keep validating and tracing as they are, and
  `system_migration_artifacts.py upgrade` rewrites their six files. No baseline is made up for
  them, and the six existing artifacts do not change in version 3.
- `rules/system-migration.md` gains §10 (the baseline) and lists seven artifacts;
  `docs/skill-reference.md` and `_ja`, `docs/pipeline-map.md`, `README.md`, `docs/rules-index.md`
  and `docs/test-suites.md` list the skill, its count and the suite.

## [0.78.0] - 2026-12-11

Behavior discovery, the first skill of the evidence-driven system migration pipeline (#248): what a
legacy system does, counted against everything discovery could and could not reach (Issue #250,
PR #275).

### Added
- **`/architect:discover-behaviors`** (extension tier; 126 commands now) — catalogs a legacy system
  before it is migrated, from its code, screens, routing, SQL, triggers, batch, configuration,
  roles, and the logs and interviews the user hands over. It writes an inventory of every way in,
  `BHV-` behaviors with source locations, dependencies, a risk level, conflicts between sources,
  decision tables and scenario candidates, and the scope that was and was not read. It reads files
  and runs nothing: a behavior found by reading is `inferred`, and so is every expected outcome not
  taken from a run.
- **`tools/lib/behavior_discovery.py`** — `inventory` records the denominator and gives it a new
  version whenever the set of ways in changes, keeping the replaced one; `gaps` lists by id what is
  uncovered, out of scope, inferred, unobserved, rare or high-risk and never run, unrated, or
  outside the inventory, with open conflicts and unreadable sources. `denominator_is_known` stays
  false while a source was inaccessible or not provided or any scope is unknown, and the report
  gives no coverage percentage then.
- **Schema version 2** of the migration artifacts (`skills/common/system-migration/schemas/v2/`):
  the inventory, the scope, a risk per behavior and evidence provenance.
- **`samples/legacy-order-desk/`** — a small system with no tests, with a rare branch, a
  trigger-only behavior, a batch nothing starts and a configuration that disagrees with the code.
- `tools/lib/behavior_discovery.test.py`: the 61st contract suite (79 checks).

### Changed
- A project written with schema version 1 (0.77.0) keeps validating and tracing as it is, and
  `system_migration_artifacts.py upgrade` rewrites it. The upgrade invents nothing: the inventory
  arrives empty, the scope unknown, risk `unrated` and provenance `unrecorded`, and the gap
  measurement reports no known denominator.
- **`system_migration_artifacts.py stamp` takes `summary=`, `output=`, `note=` and `at=`** in place
  of `--summary=` and the others. The 0.77.0 spelling is no longer read.
- `rules/system-migration.md` gains §9 (discovery, the denominator, the gaps) and the provenance and
  upgrade rules; `docs/skill-reference.md` and `_ja`, `docs/pipeline-map.md`, `README.md` and
  `docs/test-suites.md` list the skill, its count and the suite.

## [0.77.0] - 2026-12-11

The foundation of the evidence-driven system migration pipeline (#248): the artifacts every later
migration skill reads and writes, with a validator and a rule (Issue #249, PR #273). No command is
added yet. Also the record of a review run with the checklist validator in place (PR #272).

### Added
- **`rules/system-migration.md`** — the contract of the six JSON artifacts a migration keeps under
  `reports/10_migration/`: migration manifest, behavior catalog, behavioral contracts, behavior
  mappings, evidence index and approved deviations. How a behavior is known (`observed`,
  `inferred`, `unobserved`) and whether the business wants it kept (`unreviewed`, `approved`,
  `defect`, `retired`) are separate fields, and a contract is `passed` only on a passing
  differential run; `unobserved`, `unverified` and `inconclusive` are counted apart from `passed`.
- **`skills/common/system-migration/schemas/v1/`** — the JSON Schema of each artifact, one
  directory per `schema_version`.
- **`tools/lib/system_migration_artifacts.py`** — `validate` (shape from the schema files, every
  cited ID resolving, evidence files present with the recorded SHA-256, no unmasked secret in an
  artifact or a text evidence file), `upgrade` (older artifacts carried to the current version,
  the previous content kept beside them; a newer artifact is refused), `next-id`, `trace` and
  `stamp`. The last two write `work/traceability.json` and `work/pipeline-progress.json`
  additively: every node, phase, option and gate they do not own is written back as read.
- New ID prefixes `BHV-`, `BCT-`, `MAP-`, `EVD-` and `DEV-`, allocated after auditing the prefixes
  in use; the suite repeats the audit on every run.
- A mode beyond `offline` in the migration manifest requires a named, dated and scoped
  authorization — a plan is not one.
- `tools/lib/system_migration_artifacts.test.py`: the 60th contract suite (178 checks), over the
  fixture project in `skills/common/system-migration/tests/fixtures/baseline/`.

### Changed
- `docs/rules-index.md`, `docs/test-suites.md` and `docs/pipeline-map.md` list the new rule,
  schemas and suite, and the traceability nodes the migration artifacts add.
- `evals/README.md` records the review-recall run made with the checklist validator in place.

## [0.76.1] - 2026-12-11

The two k8s-tf documents whose sources are private, re-verified on the repository owner's
instruction (PR #270).

### Changed
- `architecture/platform-architecture.md` and `architecture/supporting-stack.md` were checked
  claim by claim against the two private repositories, read-only with the owner's access. Every
  statement holds at the recorded snapshot and at the repositories' current heads; the wording is
  unchanged, `verified.at` is 2026-12-11 and `stale_after` 2027-03-11. Nothing from the private
  repositories is copied into the bundle.
- `architecture/technology-stack.md` gains one open question: the repositories have moved on since
  the snapshot the observed tier describes, and whether to re-snapshot is undecided. Its dates are
  not moved.

### Fixed
- `tools/refresh-okf-k8s-tf.py --offline` refreshes `REPORT.md`'s "Private sources only" section
  when a private-only document's date moves; it was rewritten only when the pending list changed.

## [0.76.0] - 2026-12-11

A mechanical check for the one kind of defect the review measurements never found: a checklist
point that is simply absent (PR #268).

### Added
- **`tools/lib/transaction_checklists.py`** checks `reports/03_design/scalardb-transaction.md` for
  a missing or empty point of the saga design checklist (points 0–5) and the TCC / expiring-state
  checklist (1–4). Presence is by number, in table rows or numbered list items, so a Japanese
  report passes and a removal followed by renumbering still falls short. A document without the
  sections passes with a note: whether a design needs a checklist is not decided by the tool.
- `tools/lib/transaction_checklists.test.py`, the 59th contract suite.

### Changed
- `/architect:design-scalardb` names the headings and numbering each checklist keeps, has a point
  that does not apply answered with its reason rather than left out, and runs the validator before
  completing.
- `/architect:review-scalardb` runs the validator first and reports each violation as a `major`
  finding whatever its reviewers return — a reviewer reads what the document says, and an absent
  point says nothing (a removed row was found in none of eight review runs).

## [0.75.4] - 2026-12-11

Measurements of the review configurations and of headless permissions, with the runner and prompt
fixes they led to; private-source documents leave the weekly re-verification list (PR #266).

### Changed
- **`/architect:pipeline` tells each phase to run a named tool as its own shell call**, and that a
  refused call is not an unavailable shell. Measured under `dontAsk` with an allow list: one
  refused chain (`P=…; pwd; ls … | head`) ended all shell use in the session, and `design-api`
  failed on an output its renderer was never asked to write.
- **A k8s-tf document whose every source is private is not listed weekly for a passed
  `stale_after`** (`platform-architecture.md`, `supporting-stack.md`, `technology-stack.md`).
  `REPORT.md` names them under "Private sources only"; they are re-verified when the repository
  owner asks (`/architect:revise-knowledge --doc=<path>`). The stale date still applies when a
  document is quoted.
- `evals/permissions/headless-run.settings.json` allows the read-only commands the refused chains
  used and denies `find -delete` / `-exec`; `headless-shell-rule.txt` is the rule to append to a
  headless session's system prompt.

### Added
- `evals/review-recall/defects-hard.json`, a harder ten-defect key selected with
  `REVIEW_RECALL_DEFECTS`: rule violations stated consistently, cross-document contradictions,
  numeric relations and omissions.

### Fixed
- The review-recall runner removes `ScheduleWakeup` from its sessions — a pending wakeup held
  `claude -p` open for 22 minutes after the result was written — and passes an absolute write
  rule, because `Edit(./**)` follows the session's directory and a `cd` made later writes fail.

### Measured (recorded in `evals/README.md`)
- Review configurations on the harder set, four runs each: six perspectives found 9, 9, 8
  (partial run), 9 of 10; one reviewer over two rounds 8, 9, 9, 9, at about a third of the cost.
  No ranking. The removed checklist row was found in none of the eight runs.
- `greenfield-brief` under the allow list: FAIL 8/9, FAIL 7/9 with a wider list, PASS 9/9 once
  the sessions are told the list's shape. `bypassPermissions` stays the default; the tasks that
  generate code have not been tried under the list.

## [0.75.3] - 2026-12-11

The k8s-tf knowledge bundle re-verified against its public upstream (PRs #232, #264). No skill,
rule, hook or tool changes.

### Changed
- **`security/kyverno.md` no longer says Kyverno v1.20 removes the legacy policy types.** v1.20.0
  (GA 2026-11-12) stops executing `kyverno.io` ClusterPolicy, Policy, CleanupPolicy and the legacy
  PolicyException and blocks their creation and spec updates, but keeps the CRDs; removal is
  planned for v1.21, with no date published. The document now also covers the Helm upgrade gate
  and its acknowledge flag, the `v1beta1` → `v1` storage migration of `policies.kyverno.io`, and
  the pruning of legacy results from reports on upgrade, with the 1.20 announcement as a new
  source and two new open questions. Its `stale_after` is 2027-03-01, ahead of v1.21.
- `secrets/external-secrets.md`: `CreatedOnce` alone does not protect an existing target Secret
  from being overwritten; `immutable: true` does.
- `architecture/technology-stack.md`: the open-question line that repeated "removal in v1.20".
- Eight documents re-verified with no change to their guidance and their dates moved:
  `delivery/argocd.md`, `delivery/gitlab-cicd.md`, `architecture/design-build-checklist.md`,
  `foundation/helm.md`, `delivery/docker-cosign.md`, `secrets/vault.md`,
  `operations/observability.md`, `foundation/kustomize.md`.
- `knowledge/okf-k8s-tf-upstream/` carries the state of 2026-12-11. Two documents remain on the
  re-verification list — `architecture/platform-architecture.md` and
  `architecture/supporting-stack.md` — because their only sources are the two private
  repositories behind the observed tier.

## [0.75.2] - 2026-12-11

A secret-masking check that fails when it cannot run, a compiled report that is scanned, and hook
commands that pass the current Claude Code's strict validation (PR #246).

### Fixed
- **`validate-security-masking.sh` fails when it cannot scan.** With no `python3` on `PATH` the
  hook let a report through unscanned; a crash inside the scanner was reported as a secret found.
  Both now fail the check under "SECURITY MASKING CHECK DID NOT RUN", with the cause.
- **`tools/build-report.py` scans the report it compiles.** It runs from the shell, so the
  Write/Edit hook never saw `full-report.html` or its Markdown twin. It now runs the same scanner
  and writes nothing, exiting 1, when a source report carries a live secret.
- **`hooks/hooks.json` quotes `${CLAUDE_PLUGIN_ROOT}`** in all eight commands. Newer Claude Code
  versions warn about the unquoted form, and an install path containing a space would have split
  the command.

### Changed
- CI runs `claude plugin validate --strict` on Claude Code 2.1.345 instead of 2.1.293.
- `docs/skill-authoring.md` describes the three points above and drops the stale note that
  `AGENTS.md` is exactly 32,768 bytes.

## [0.75.1] - 2026-12-11

An eval that measures whether a design review finds planted defects, a narrower permission setup
for headless eval runs, and staged plugins that carry their agents (PRs #243, #244). No skill,
rule or hook changes.

### Added
- **Review-recall eval** (`evals/review-recall/`): one frozen set of design documents, twelve
  planted defects (two per design-review perspective), a runner for two review configurations —
  the six review skills plus the synthesizer, and one reviewer holding the same criteria over two
  rounds — a grader, and a contract suite that calls no model
  (`evals/review-recall/review_recall.test.py`). First measurement, one run each: both found
  12 of 12; the six skills cost USD 22.21 in 458 s, the single reviewer USD 8.19 in 731 s. Recall
  did not separate the two on this fixture, and the review skills are unchanged
  (`evals/README.md` § Review-recall eval).
- **`evals/permissions/headless-run.settings.json`**, an allow list for running an eval under
  `--permission-mode dontAsk` with `--setting-sources project,local` instead of
  `bypassPermissions`. Measured on the review stage only: nine sessions finished, and the twelve
  refusals were all chained shell commands. A full pipeline run under it has not been made, so
  `bypassPermissions` stays the outcome runner's documented default.

### Fixed
- **A plugin staged for an eval carries its `agents`.** `tools/eval-outcomes.sh` and
  `tools/eval-plugin.sh` wrote a `plugin.json` without them, so `architect:design-reviewer` was
  not registered under an eval and every review took the `general-purpose` fallback. Both now
  stage through `tools/lib/stage_plugin.py`.

### Changed
- `docs/skill-authoring.md` § Plugin agents records the measurement made after 0.75.0 through the
  marketplace entry: the agent registers on the architect plugin only and has Read, Grep and Glob.

## [0.75.0] - 2026-12-11

Review sub-agents that cannot write, instructions stated instead of shouted, and a review rule
against weakening a check together with what it judges (PR #241).

### Added
- **`architect:design-reviewer`, a read-only agent shipped with the architect plugin**
  (`skills/common/agents/design-reviewer.md`, `tools: Read, Grep, Glob`). The 24 dimension
  reviewers of the seven design-review skills — `review-consistency`, `review-scalardb`,
  `review-data-integrity`, `review-api-security`, `review-operations`, `review-risk`,
  `review-business` — are spawned as this agent instead of `general-purpose`. A reviewer returns
  its findings and the skill that spawned it writes the report, as before; what changes is that
  the harness, not the prompt, keeps a reviewer from writing. Measured on Claude Code v2.1.345 with
  a probe plugin: spawned from inside a sub-agent, the agent had Read, Grep and Glob and could not
  create a file. Where the agent type is not registered, each skill repeats the call with
  `general-purpose`. `skills/common/sub-agent-patterns.md` § Read-only reviewers and
  `docs/skill-authoring.md` § Plugin agents describe it.
- `skills/common/subagent-model.test.py` checks that every plugin agent type a skill spawns is
  registered in the marketplace, that a reviewer agent's tools are read-only, and that no agent
  file sits in a root `agents/` directory — the four plugins share one source root and each would
  load it.
- **`REVIEW.md`** — a check weakened in the same change as the thing it judges is Important,
  unless the description says the guarantee itself changes; and a change says how it was verified.

### Changed
- **Instructions in 47 skill, rule and sub-agent prompt files are stated plainly.**
  `Evaluate ONLY`, `Return ONLY this JSON`, `EXACTLY this format`, capitalised `MUST` / `ANY` /
  `ALL`, all-caps dimension names in the review and evaluation prompts, and `(CRITICAL)` headings
  in the migration skills are now ordinary sentences. A capitalised booster is a second,
  uncalibrated effort signal that makes a current model over-apply the line. What an instruction
  requires is unchanged. Severity labels (`CRITICAL`), table cells (`NOT SUPPORTED`), code
  comments and the output templates a skill fills in are data and are untouched.
- `tools/docs_consistency.test.py` extends its wording check to more words, to every top-level
  rule and to prompts written inside an `Agent(` code fence. `docs/skill-authoring.md` § Wording
  states the rule.
- `AGENTS.md` § Repository Mechanics: a commit or pull request says how it was verified.

### Not measured
- The agent loaded through this marketplace's own entry rather than a `plugin.json`, and the
  effect of the wording change on review output: no paid outcome eval was run for this release.

## [0.74.2] - 2026-12-11

The repository's own agent setup, brought in line with the Claude Code best-practices guide
(PR #239). Nothing the plugins ship changes: no skill, rule, hook or tool is touched.

### Changed
- **`AGENTS.md` is 161 lines and 15 KB, down from 304 lines and 32.7 KB.** It is read whole at the
  start of every session on every runtime, and for several releases it sat exactly at Codex's
  32 KiB limit. The command group table, the pipeline dependency prose and the model table moved
  verbatim to the new `docs/pipeline-map.md`; the full rules table and the house rules in brief
  moved to the new `docs/rules-index.md`. The entry doc keeps pointers, the runtime translation
  Codex needs and a rules index by area. Both pages are linked from `README.md`.
- `tools/docs_consistency.test.py` reads the group table and the tier prose from
  `docs/pipeline-map.md` and the rules list from `docs/rules-index.md`, and checks that `AGENTS.md`
  points at both and at the catalogue.

### Added
- **A 200-line ceiling on `AGENTS.md`**, checked by `tools/docs_consistency.test.py`.
- **`.claude/skills/release` and `.claude/skills/add-skill`** — the release steps and the list of
  every place a new skill is named. Under Claude Code they are `/release` (started only by the
  user) and `/add-skill`; other runtimes open the file. `AGENTS.md` § Repository Mechanics points
  at them instead of restating the steps.
- **`.claude/rules/`** — four path-scoped pointers that Claude Code loads when skills, hooks,
  suites or rules are being edited.
- **`.claude/settings.json`**, for people working on this repository:
  - deny rules — reading `.env` files, editing `CLAUDE.md`, editing the ScalarDB knowledge bundle
    submodule;
  - a Stop hook, `.claude/hooks/contracts-on-stop.sh`, that runs `tools/run-tests.sh` before a
    turn ends when a guarded path differs from HEAD, and sends the failing suites back when one
    fails. One tree state is judged once; `NEXUS_SKIP_STOP_CHECK=1` skips it. Its contract is
    `.claude/hooks/contracts-on-stop.test.sh`, listed in `docs/test-suites.md`.
- `AGENTS.md` says that the SQL migration suites print SKIP locally without `sqlglot`, where CI
  fails.

## [0.74.1] - 2026-12-10

A guide to how effort is computed, and one gap the guide exposed (PR #237).

### Added
- **`docs/effort-estimation.md`** (and `_ja`) — how an effort figure is arrived at: the formula,
  what each stage counts, the coefficient and driver tables, a worked example at the design stage
  and its with-agent split, what delivery records can and cannot say, how actuals correct the next
  estimate, forecasting a date, and the limits. Linked from `README.md` and
  `rules/effort-estimation.md`.
- `tools/lib/effort_model.test.py` checks that both guides quote the worked example's computed
  figures and name every component, driver and coefficient value of the model.

### Fixed
- **`/architect:estimate-backlog` named a history median that was never stored.** The skill
  estimated an Issue from the median of comparable completed work, but `calibration.json` did not
  carry it. `estimate_variance.py analyze` now writes `history_hours` — median, p25 and p75 per
  work type and size class — from recorded time only, for cells with at least `min-n` items. A
  team on GitHub alone has no recorded time, so its Issues are always estimated from components.

## [0.74.0] - 2026-12-10

Effort estimation: six commands that estimate people's hours at each stage, collect what delivery
really took from GitHub or GitLab, and correct the first with the second — per member, per kind of
work, and with or without a coding agent (PR #235).

### Added
- **`rules/effort-estimation.md`** — one shape for every estimate (counted size × coefficient, with
  a low–high band, recorded under an `EST-` ID), the method per stage (reference class / T-shirt /
  three-point at concept, COSMIC function points at requirements, transformation steps for legacy,
  design-element counts at design, per-Issue history at backlog, Effort Units for database
  migration), the drivers and the evidence each needs, the with-agent split, what delivery records
  can and cannot say, and forecasting a date from throughput rather than from hours.
- **`skills/common/references/effort-model.json`** — the coefficients. Every value is an
  uncalibrated placeholder and the file says so; a project's own `calibration.json` corrects them.
- **`tools/lib/effort_model.py`** — the arithmetic: a counts file in; hours, person-days, the band,
  and the split by group and by activity out. `ai` splits a recorded estimate into the hours left
  when a coding agent builds it — hands-on, specifying, reviewing, reworking — as optimistic,
  typical and pessimistic cases. `work/estimation/estimates.json` is append-only.
- **`tools/lib/delivery_metrics.py`** — merged pull / merge requests from GitHub (`gh`) and GitLab
  (`glab`) as one record per work item: author and assignees, cycle and lead time, recorded time,
  size, estimate (GitLab weight / time estimate, an `estimate:` / `points:` / `size/` label, the
  backlog manifest) and agent involvement, which is `ai` only on evidence (a coding agent's
  `Co-Authored-By` trailer, an agent author, an AI label, an agent's PR footer) and `unknown`
  otherwise.
- **`tools/lib/estimate_variance.py`** — speed relative to like work (work type × size class) per
  member with strengths and weaknesses, estimate accuracy (absolute only where recorded time meets
  an hours estimate), the agent effect as a ratio of medians inside each stratum, cells under
  `min-n` reported as not measured, single-burst commits set aside, and a seeded Monte Carlo
  forecast over weekly throughput. `write` stores `work/estimation/calibration.json`.
- **`/product:estimate-effort`** — concept-stage sizing of scope items, rolled up into
  person-months with a ×0.25–×4 band and fed back as the RICE Effort term.
- **`/architect:estimate-effort`** — the requirements-, legacy-, design- or migration-stage
  estimate, whichever the project has reached.
- **`/architect:estimate-backlog`** — hours per backlog Issue, Epic roll-ups and the delivery
  forecast; writes estimates to the tracker only after an approval gate.
- **`/architect:estimate-ai-effort`** — which parts of the build an agent shortens, by how much,
  and what people still spend their hours on; assumed until measured on the team.
- **`/architect:collect-delivery-metrics`** and **`/architect:analyze-estimate-variance`** — the
  collection and the analysis, the latter naming members by account or by a supplied display name.
- **Contract suites** `effort_model.test.py`, `delivery_metrics.test.py`,
  `estimate_variance.test.py` (56 suites).

### Changed
- **Extension tier** — the five architect commands join it (24 → 29; 125 commands in all):
  `EXTENSION_PHASES`, `AGENTS.md`, `README.md` and both skill catalogues.
- **`/architect:export-backlog`** — notes that a manifest node may carry an `estimate` object.
- **`AGENTS.md`** — the rule's row in the reference table; the product workflow line and the
  duplicated pointer to the input-requirements documents were shortened to stay under Codex's
  32 KiB limit (32,755 bytes).

### Known limits
- GitLab collection is covered by fixtures, not yet by a run against a live project.
- GitHub has no recorded time, so overrun there is relative to the team's median, never absolute.
- Jira is not a source.

## [0.73.0] - 2026-12-09

Scalar product icons: a system configuration diagram that shows a Scalar product now draws it with
the product's icon, in the style that sits beside the cloud's own icons. Diagrams stay Mermaid; the
icon is an image node, and the renderers this toolkit owns embed it so a report still opens as one
file on another machine (PR #233).

### Added
- **`templates/scalar-cloud-icons/`** — the Scalar cloud icon set, vendored unmodified: seven
  components (ScalarDB Cluster, ScalarDB Saga, ScalarDB Analytics, ScalarDL Ledger, ScalarDL
  Auditor, Scalar Envoy, Scalar Manager), each in four styles (AWS, Azure, Google Cloud, OCI) as
  SVG and PNG, with a draw.io library and a standard diagram per cloud and the set's own
  `ICON_GUIDELINES.md`.
- **`rules/scalar-product-icons.md`** — when the rule applies (a `flowchart` of how the system is
  deployed or runs; not sequence, ER, class or state diagrams, domain stories or context maps), the
  product → icon table and what has no icon (ScalarDB Core embedded in an application, the Schema
  Loader job, client SDKs, backend databases), one style per diagram chosen by the cloud it depicts
  (`gcp` when there is no single cloud), the image-node syntax with a path relative to the report,
  draw.io as an optional editable companion, and the grounding line: the icons and standard
  diagrams are drawing material, never a source of product facts.
- **`tools/lib/scalar_icons.py`** — `install <project> --style <aws|azure|gcp|oci> --for <report>`
  copies the style's SVG files to `reports/assets/scalar-icons/<style>/` and prints one Mermaid
  node per product with the path relative to that report (`--drawio` also copies the cloud's
  library and standard diagram); `inline <file>` embeds local diagram images as data URIs for a
  renderer that cannot resolve a relative path; `list` names the products and styles.
- **`tools/lib/scalar_icons.test.py`** — the vendored set, the rule and the tool agree; install,
  embedding, degradation and re-basing behave as documented.

### Changed
- **`tools/build-report.py`** — a Mermaid image node's local image is embedded as a data URI in
  `full-report.html`, which stays self-contained; `full-report.md` keeps a path, re-based onto its
  own directory. An image that cannot be read no longer fails the diagram: its node is drawn as a
  plain labelled box and the path is reported on stderr.
- **Docs site** (`tools/docs-site/sync_reports.py`) — embeds diagram images the same way, since a
  page is served at a route of its own.
- **`hooks/validate-mermaid.sh`** — rejects an image node whose path is absolute or does not
  resolve from the document, because a missing image fails the whole diagram at render time.
- **`/architect:design-infrastructure`, `/architect:design-microservices`,
  `/architect:select-scalardb-edition`, `/product:design-architecture`, `/infra:design`** — cite the
  rule where they draw a configuration diagram; `templates/infra/design-doc.md` says the same of
  its per-layer diagrams. `rules/mermaid-best-practices.md` and `rules/output-conventions.md` point
  to it for every other skill.
- **`/architect:render-mermaid`** — embeds image nodes with `scalar_icons.py inline` before handing
  a file to `mmdc`.
- **`templates/output-structure.md`** — declares `reports/assets/scalar-icons/`.
- **`AGENTS.md`** — the rule's row in the references table; a few neighbouring cells shortened to
  stay under Codex's 32 KiB limit (32,760 bytes).

## [0.72.0] - 2026-12-08

Motivated UI: the product pipeline's generated interfaces stop reading as machine-made. A generator
left to itself converges on a recognisable average — eyebrow labels, always-on status badges,
indigo gradients, cards inside cards, emoji as icons, marketing copy — and lets its own instructions
leak onto the screen. One new rule file states the counterweight, and the four product skills that
produce or check UI apply it (PR #230).

### Added
- **`rules/product/ui-restraint.md`** — the motivation test (every element orients, communicates
  state or leads to the next action, or it is removed; a recorded brand fact is a motive), eight
  smells with what to do instead (eyebrow labels, context leakage, fake telemetry, the default
  palette, card inception, emoji as icons, performative copy, the "tasteful" over-correction), where
  each skill applies them, and an eight-row per-screen audit. Adapted to the pipeline from birep's
  *LLM UI Smells & How to Avoid Them*, cited as the source.
- **`/product:generate-ui-mock` step 6b** — runs the audit on every screen and fixes a failing row
  by removing the element or rewriting the string, never by substituting another flourish; the
  exploration note records that it ran and what it removed.

### Changed
- **`/product:design-system`** (build mode) — every token and component variant has a motive:
  neutrals plus one accent that traces to `POS-` (asked when no positioning supplies one, `TBD`
  when unanswered), no gradient or ambient-motion token without a recorded reason, badge variants
  for non-default states only, one icon set and no emoji. `guidelines.md` gains a one-sentence
  rationale for why the look fits the domain and personas, and copy rules in its voice & tone
  section. Incorporate mode normalizes an imported brand as it is and records what it observes; it
  does not restyle it.
- **`/product:generate-ui-mock`** — UI copy is the persona's words from the domain story, not the
  positioning statement, the tech stack or a pipeline ID. The `STORY-`/`JNY-`/`JOB-`/`CMP-`
  annotations, the step indicator and the back link are prototype chrome: one plain strip outside
  the screen's own frame, so no ID appears inside the product UI. The no-design-system fallback is
  black on white, system font, no accent color.
- **`/product:generate-frontend`** — port, do not embellish: a component or page gets no animation,
  gradient, badge, icon or copy its `CMP-` entry or mock screen lacks; the prototype strip is not
  rendered; the verification step checks that no page fails an audit row its mock passed.
- **`/product:review`** — when UI mocks exist, the consistency lens runs the audit over the screens:
  a failing row is `minor`, or `major` when copy leaks internals or a badge states something untrue.
- `AGENTS.md` counts 21 product rule files and stays at 32,768 bytes.
- Weekly upstream refresh of the `okf-k8s-tf` collection state (`knowledge/okf-k8s-tf-upstream/`,
  PR #204); the bundle's documents are unchanged.

## [0.71.0] - 2026-12-02

Claude Ship on the pull requests Backlog Delivery opens — on by default on GitHub projects, off
with one option. Claude Ship (announced 2026-11-23) is three hosted services on GitHub pull
requests — Code Review, PR Steward and Claude Approvals — and two Claude Code commands, `/ship`
and `/steward`, that only a person typing them can start. The toolkit therefore never runs Ship:
it prepares the repository for it, reads what it wrote on a pull request, and says when typing
`/steward` is worth it. No gate is removed and nothing merges without the gates that were there.

Two more things ship with it: a `postgres_sql` route for SQL migration, now that ScalarDB 3.20
accepts PostgreSQL's SQL dialect over the PostgreSQL wire protocol, and the fixes of a whole-toolkit
review of this release (PR #228).

### Added
- **`/architect:setup-ship`** — writes `REVIEW.md` (what Code Review treats as Important, what CI
  already covers, what to check on every diff) and `.claude/skills/steward/SKILL.md` (house rules
  for PR Steward and the `/steward` watch) from the project's design, workflows and build files;
  with `--approvals`, after a cost question, an observe-mode `.claude/approvals.yml` in which
  Claude comments and people who are not the author fill every seat. `--status` reports the
  setting, what the session can use and the three files; `--off` / `--on` write
  `options.claude_ship`. It writes files only: no commit, push or GitHub setting. 119 commands.
- **`rules/claude-ship.md`** — what Ship is, the hosted and local halves and which runtime gets
  which, the setting, what each delivery skill does, the limits of the three files, and what the
  documentation does not say, kept apart.
- **`tools/lib/claude_ship.py`** — `status` (the setting, `hosted`, `local` and why), `pr <number>`
  (the `Claude Code Review` and `Claude Approvals` check runs and PR Steward's labels, as
  `blocking` and `advisory`), `files` (the three repository files against the documented limits).
  `tools/lib/claude_ship.test.py` is its contract.
- **`options.claude_ship`** (`true` when absent) and **`--no-ship`** on `deliver-backlog`,
  `review-issue` and `merge-issue`. `CLAUDE_CODE_DISABLE_SHIP=1` is read, never written.
- **This repository's own `REVIEW.md` and `.claude/skills/steward/SKILL.md`.** No policy file:
  committing one starts Claude Approvals and its billing.

- **SQL migration: the `postgres_sql` route.** ScalarDB 3.20 accepts PostgreSQL 16's SQL dialect over the
  PostgreSQL wire protocol (inside ScalarDB Cluster nodes, or as the standalone
  `scalardb-postgres-frontend`), so a statement can now be migrated by **not converting it**: it runs
  as PostgreSQL SQL, as ScalarDB transactions, with joins, aggregates, window functions, subqueries
  and CTEs planned by the frontend. `design-sql-migration` offers it first for a PostgreSQL source
  (`--postgres-sql=cluster|standalone` makes it the default) and walks what the route does not give —
  locks, constraints beyond the primary key, text collation, memory bounds; the validator requires
  `target.postgres`, refuses the Cluster form under a community edition, DDL, and twelve statement
  shapes the frontend rejects, and lets a non-PostgreSQL statement take it only as
  `postgres_sql.rewrite: transpiled`. `implement-sql-migration` ships each statement's PostgreSQL
  text (rewritten with sqlglot for Oracle and MySQL sources), the connection template and
  `POSTGRES-SQL.md`, a per-statement checklist; `verify-sql-migration --postgres-profile` compares
  the shipped text through the frontend with the source's answer. Schema Loader stays the one owner
  of the schema, so tables keep ScalarDB's types (no declared `numeric(p,s)`): stated in the rule and
  in every checklist. Not exercised against a live frontend — the comparison path is tested with a
  fake connection.
- **Knowledge bundle `5c3f64a`** (2026-11-22): adds the product `scalardb-postgres-frontend` 3.20 —
  the frontend's own SQL reference, limitations, configuration, transactions and security pages.
  `rules/scalardb-postgres-frontend-patterns.md` is re-grounded on it (the refused list, top-level
  data-modifying `WITH`, the 15-digit `NUMERIC` limit in Cluster, declared types only for tables the
  frontend created), and the statements that called the frontend "outside the bundle" are corrected.

### Changed
- **`/architect:review-issue`** — after the PR is opened and announced, prints the `/steward
  <number>` hand-off with the checkout to type it in, unless PR Steward is already watching. It
  never starts `/ship` or `/steward`.
- **`/architect:deliver-backlog`** — the human approval gate shows Code Review's open findings,
  the Approvals title and PR Steward's state. An approving review from Claude does not answer the
  gate.
- **`/architect:merge-issue`** — open Important findings, a review or Approvals check still
  running, a failing `Claude Approvals` check and PR Steward mid-push fail the preflight; Nits,
  observe-mode verdicts and a review with no severity line are listed at the confirmation.
- **`/architect:doctor`** — warns when `claude`, `gh` or `git` is below what `/ship` and
  `/steward` need (2.1.330, 2.63, 2.38) or `CLAUDE_CODE_DISABLE_SHIP` is set, and when
  `options.claude_ship` is not a boolean.
- **Other runtimes.** Under Codex, Gemini CLI, Omnigent and every agent that is not Claude Code
  the hand-off is not printed — those commands do not exist there — and the hosted half is used
  as it is: the services act on the pull request, whichever agent opened it, with the documented
  exception that PR Steward skips bot- and app-authored pull requests (`docs/codex-usage.md`,
  `docs/runtimes-assessment.md`). On GitLab projects nothing changes.
- `AGENTS.md` trimmed to stay inside Codex's 32 KiB with the new rows; it is now exactly at the
  limit, and `docs/skill-authoring.md` says how a later addition is paid for.
- **Documentation.** README, getting-started, the two input-requirements pages, the Codex guide,
  `docs/runtimes-assessment.md`, `docs/decision-roles.md` (who approves the Ship files and anything
  billed) and `docs/skill-authoring.md` (the `--strict` validation is judged on the pinned Claude
  Code 2.1.293; newer versions warn on an unchanged tree).
- `skills/common/backlog-gates.test.py` no longer reads `claude_ship.py` verbs as claim verbs.

### Fixed
A whole-toolkit review of this release (six areas, about fifty findings beyond Issues #216–#223)
and its fixes. The ones that guard an outward-facing action or a verdict come first.

- **Backlog Delivery.** `--integration-branch` now reaches the pull request: `deliver-backlog`
  passes it to `implement-backlog` (new `--integration-branch`, recorded on the claim) and as
  `--base` to `review-issue` — before, every Issue's PR/MR targeted the default branch and the
  Epic's final gate was never met. `--steal` reaches `implement-backlog` (new flag). Titles and
  bodies go to `gh` / `glab` from a file, never inline: tracker text containing `$(…)` or a
  backtick ran in the user's shell (`capture-followup`, `export-backlog`, `review-issue`,
  `backlog-checklists.md`); `capture-followup`'s approval gate shows the body it will publish.
  `review-issue` looks for an open PR/MR and re-verifies the claim before its gate, so a resumed
  run does not open a second one and a lost claim race stops before the push;
  `capture-followup` adopts an Issue an interrupted run already created. `merge-issue` resumes
  after a merge that already happened instead of stopping at "not open". A `--parallel`
  sub-agent without `--yes-pr` stops before the push-and-PR gate and the orchestrator asks it.
- **`backlog_claims.py`.** `worktree remove` refuses a checkout holding only git-ignored files
  (`ignored=discard` after a person has looked) — git deleted them silently. `release` by
  someone other than the holder exits 3 unless `reason=merged` / `reason=tracker` or `force=true`.
- **SQL migration.** A differential test returning 0 rows on both sides is `skipped` ("nothing
  was compared"), never `verified`; each pass records its row count. `implement-sql-migration`
  keeps hand-written sources and tests across a regeneration and puts them aside under
  `work/sql-migration/superseded/` when the new skeleton differs — it used to delete the module.
  `verify-sql-migration` asks before loading rows into the ScalarDB cluster a properties file names.
- **Hooks.** `validate-frontmatter.sh` (frontmatter and ELI5) works without PyYAML instead of
  rejecting every report a marketplace-only install writes. `validate-mermaid.sh` accepts an
  `%%{init}%%` directive, a `---` configuration block and a comment before the diagram type, and
  prints block text verbatim. `record_token_usage.py` keeps spend pending when the registry is
  caught mid-save at Stop, instead of filing it under `_unassigned` for good.
- **Product pipeline.** `--profile=ux-to-spec` runs: a producer the profile leaves out is not a
  blocking prerequisite — the consumer reads the file when it exists and asks for the facts
  otherwise (`/product:start` step 7, `generate-persona`, `define-features`). `/product:start
  --auto` records `GATE_SKIPPED` and an `unasked` question for the sponsor when it proceeds on a
  computed `go`. `adapt-change` re-runs the validation gate when a change reaches an assumption.
  `gates` is in the registry schema and under the additive rule; both `init-output --reset`
  leave the other pipeline's entries — the four shared phase names included — `options` and
  `gates` alone. Three real reads are manifest edges (`soft_depends_on`); the manifest's
  `start` tier is `inherit`.
- **Claude Ship (before its first release).** The severity line is found wherever it sits, and a
  finished review that cannot be read blocks the merge instead of passing for clean; only check
  runs written by the Claude app are read; every page of check runs; the platform by the
  remote's host (a GitLab project named `github-sync` is GitLab; a GitHub Enterprise Server is
  recognised by `gh`'s signed-in hosts); quoted values in a policy file; `--no-ship` on
  `deliver-backlog`'s stage (b) and (d) command lines and to the parallel sub-agents;
  `merge-issue` stops on an unreadable Ship state; `setup-ship` separates the project directory
  (the setting) from the repository root (the files).
- **Review verdict.** `review-synthesizer` states the per-perspective floor of 2.0 that
  `review-registry.json` already applied to CONDITIONAL PASS.
- **Workflows.** `refresh-okf-k8s-tf.yml` fetches and parses third-party pages in a read-only
  job and opens the pull request from a second one; both workflows pin actions to commit SHAs.
- **Evals.** The outcome runner no longer copies a task's thresholds, reference scorecard and
  brief into the project under test. `evals/README.md` says that a scorecard PASS is not a
  quality-gate PASS and that `eval-plugin.sh` fails on a score only with `--threshold`.
- **Portability and docs.** The migration skills read `${CLAUDE_PLUGIN_ROOT}` in the braced form
  every runtime resolves, with the checkout root as the fallback; `generate-frontend`'s
  generation engines are optional; install instructions include the infra plugin;
  `review-consistency` separates its `CON-` finding IDs from product constraint IDs;
  `generate-characterization-tests` no longer names a script as if it were a plugin tool;
  `.claude/settings.local.json` is git-ignored.

## [0.70.0] - 2026-11-30

The high-priority findings of a whole-toolkit review (tracking Issue #224, Issues #205–#215,
PR #225), and a third report validator that keeps credentials out of `reports/`. The review read
six areas — orchestration, hooks and tools, the skill corpus, product and infra, the pipelines
with side effects, portability and verification — and found the structure consistent and the
gates enforced by prose. This release makes the ones that guard an outward-facing action
explicit and checkable. The medium-priority findings are Issues #216–#223.

### Added
- **`hooks/validate-security-masking.sh`** and **`tools/lib/security_masking.py`** — every text
  file written under `reports/` in a pipeline project (`.md`, `.html`, `.json`, `.yaml`, `.txt`,
  `.csv`) is scanned for cloud and vendor keys, private key blocks, database URIs, JWTs, bearer
  tokens and password / secret assignments — quoted, unquoted, env-style (`MYSQL_PASSWORD=…`),
  JSON or in a connection string. Prose after a keyword and placeholders pass. A finding gives
  the rule, the line and the length, never a character of the value. By hand under Codex and
  Omnigent, like the other two validators.
- **`hooks/hook_input.sh`** — the validators read their event with python3 when `jq` is not
  installed; without it they saw an empty tool name and stood down silently.
- **`backlog_claims.py verify | stale | shared-hash | shared-update`** — the tracker is re-read
  before a claim is written and read back after it; claims older than `days` are listed, never
  expired; the manifest, decisions, review knowledge base and follow-up queue are written under a
  lock with a digest guard (#208).
- **`--yes-pr`** (`review-issue`, `deliver-backlog`) and **`--yes-issues`** (`capture-followup`)
  — the flags that authorise a push with its PR/MR, and remote Issue creation (#207).
- **`skills/common/backlog-gates.test.py`** — gate wording and order, the claim protocol, the
  shared-file writers and the verdict roll-up, with its row in `docs/test-suites.md`.
- **`doctor`** prints each tool's version, checks the Claude Code runtime against the pinned one,
  and ends with the commands to run next for a new or an active project.

### Changed
- **`--auto` no longer authorises outward-facing backlog actions.** Push, PR/MR creation and
  remote Issue creation each need their own flag; `export-backlog` asks before a create or an
  `--update`, always. The unattended path is `--auto --yes-pr --yes-merge`. The plan is confirmed
  before any tracker write, and `--dry-run` writes nothing, anywhere (#207).
- **Migration routers take the name of an environment variable** for the database password,
  never the password: not asked in chat, not written to the config, not pasted into a sub-agent
  prompt or a generated guide. A literal found in the config is removed without being shown, and
  the extractors refuse one (#205).
- **`/infra:implement`** confirms repository, paths, environment and cloud in Step 0 — under
  `--auto` a missing one stops the run `unasked` — and carries a never-run list (apply, destroy,
  push). `terraform plan` leaves the default verification. `/infra:start` pre-approves the
  bundle's `status` only (#206).
- **SQL migration: `verified` is proven, not asserted** — an evidence file that names the
  statement and carries the fingerprint of the current generated module, by a method the route
  allows; regeneration resets what is no longer proven. A manifest with bare-text evidence fails
  validation until re-verified (#209).
- **`/architect:pipeline` and `/architect:start`** record `options.scalardb_enabled` (#210); end
  a run Complete, Gate failed or Incomplete, reporting the synthesizer's verdict and how many
  perspectives it rests on (#211); move a re-run phase's old outputs to `work/superseded/` and
  complete a phase only on outputs written since it started (#212).
- **The manifest orders `design-api`, `design-scalardb` and `design-data-layer` after the tactical
  design phases.** A failed optional dependency is ordering-only — its dependents run without its
  output and say so — while a failed required one still cascades (#213).
- **`/product:validate-assumptions`** has statuses (`untested`, `testing`, `passed`, `killed`) and
  returns No-Go on a breached kill threshold; under `--auto` a No-Go halts, and `pending` is never
  read as go (#214).
- **Traceability writes are upserts** (`docs/design.md` §1.5 rule 5); `/product:review` checks
  duplicate IDs, `NFR-` renumbering and `FR-` reachability; `/product:adapt-change` seeds by text
  match without `--type` and walks with a visited set (#215).
- **`backlog_claims.py release`** exits 4, not 2, when there is no claim; `worktree add` claims an
  unheld item under the lock.

### Fixed
- **`/architect:review-issue`** — `glab mr create` takes the target branch with `-b`; `-t` is the
  title, so with `--integration-branch` every MR went to the default branch.

## [0.69.0] - 2026-11-16

`review-report` measures instead of delegating: its five dimension reviewers were each told to
read the 4 MB consolidated report, which no sub-agent can, so both pipeline runs that reached the
phase did the checks themselves and recorded a shortfall no budget could repair (Issue #201,
PR #202).

### Added
- **`tools/lib/report_review.py <project> [out=<file>]`** — the five dimensions measured from the
  HTML, `work/pipeline-progress.json`, `review-synthesis.json` and the evaluation reports:
  a document per completed phase with Markdown under `reports/`, MMI / DDD / aggregate / verdict
  next to their labels, each story, aggregate and state machine with its diagram and table;
  perspective scores, aggregate, verdict and P0/P1 ids; every Mermaid block; CJK share per heading
  and paragraph against `output_language`; sidebar anchors, headless tables, placeholders, bare
  `TBD`, title, h1. Findings `RPT-1xx…5xx` with severity, location and recommendation; scores by
  the skill's own scales; weighted score and verdict by its thresholds. On the legacy reference it
  reproduces the agent's review (4.9, one minor).
- **`tools/lib/report_review.test.py`** and its row in `docs/test-suites.md`.

### Changed
- **`/architect:review-report`** — Step 1 runs the tool (`allowed-tools`), Step 2 is the judgement
  a script cannot make (a report built before a later phase, a thin document, a miscounted `TBD`),
  Step 3 recomputes with the same formula; the review's `## Method` line says what was measured
  and what was dropped or added. The five `Agent()` prompts are gone (419 → 223 lines), and the
  pipeline's "ran its checks itself" warning with them.

## [0.68.1] - 2026-11-16

The sweep after 0.68.0's template gap: four more technical-skill templates opened without the ELI5
section, and the suite now checks every one (Issue #198, PR #199).

### Fixed
- **`evaluate-ddd`** (both evaluation files, and step 4 names the rule), **`design-state-machine`**
  (the state model), **`design-sql-migration`** (the design view) — the output templates open with
  `## ELI5`. A pipeline sub-agent copies the template, and the frontmatter hook's rejection has been
  seen to go unanswered there, so the section sits in the template itself.

### Added
- **`tools/docs_consistency.test.py`** — every ```markdown template whose frontmatter names a skill
  in `TECHNICAL_REPORT_SKILLS` has `## ELI5` as its first section heading, after the title if any;
  an ADR template (`decided_at`) and an `eli5: false` opt-out are exempt. On 0.68.0 it names
  exactly the four.

## [0.68.0] - 2026-11-16

The last by-hand reference is gone: `ec-monolith-legacy` now ships the scorecard of its first
runner run (Issue #195, PR #196), and the one report that run got wrong is a template gap closed
in the same release (Issue #194).

### Added
- **`evals/outcomes/ec-monolith-legacy/reference-scorecard.json`** — the 2026-11-15 run on toolkit
  0.67.0 (one `claude -p` session under `--max-budget-usd 120`, 75 min, USD 71.55 at list price)
  graded with the task's thresholds: 23 phases completed / 6 skipped / 0 failed, 20 ADRs, 46 open
  questions, 65 reports with 1 failure. It replaces the by-hand 2026-11-01 card, whose USD 39.24
  missed every sub-agent session and whose quality-gate line came from a hand-driven codegen
  chain. `reference_run.caveats` says why `report_validity.failures` reads 1; `task.md` and
  `evals/README.md` carry the numbers.

### Changed
- **`ec-monolith-legacy` cost threshold** 60 → 90 USD: the old cap was set from the incomplete
  ledger; the measured 71.55 with a quarter of headroom matches the other tasks.

### Fixed
- **`evaluate-mmi`** — both output templates (`mmi-by-module.md`, `mmi-overview.md`) open with
  the `## ELI5` section and step 4 names `rules/eli5-summary.md`. The per-module template opened
  straight with the score table, and the pipeline's sub-agent followed it literally: the run's one
  invalid report (#194).

## [0.67.0] - 2026-11-16

The last outcome task without a reference gets one: `greenfield-brief`'s first runner run
(Issue #191, PR #192). All three outcome tasks now ship a runner-derived `reference-scorecard.json`.

### Added
- **`evals/outcomes/greenfield-brief/reference-scorecard.json`** — the 2026-11-15 run on toolkit
  0.66.1 (two `claude -p` sessions, 40 min, USD 20.63 at list price) graded with the task's
  thresholds, PASS on all nine: requirement coverage 12 of 12, 8 phases completed / 21 skipped /
  0 failed, 31 reports with 0 failures, 9 ADRs, 35 open questions — OQ-004 hold priority between
  branches, OQ-011 what "notified" means, OQ-019 retention of expired holds among them. The design
  review's FAIL (3.34 / 5, nine majors at the ILS boundary) is the design's finding, not a failed
  phase. `reference_run.caveats` records the `minimal`-depth self-scored reviews and the English
  default under `--auto`; `task.md` carries the numbers.

### Changed
- **`greenfield-brief` cost threshold** 25 → 30 USD: the measured 20.63 left one fifth of headroom,
  less than the other tasks carry. Every other threshold is unchanged.

## [0.66.1] - 2026-11-16

Three more findings from the 2026-11-15 `ec-monolith-implementation` reference run, none of them
about the budget (Issues #186–#188, PR #189).

### Fixed
- **The consolidated report names the phases that did not run.** `tools/build-report.py` adds a
  "Phases not run" table to the executive summary from the registry's `skipped` / `failed`
  entries, each with the reason the orchestrator recorded, in the HTML and the Markdown output and
  in the output language; nothing when every phase ran. The report is built from the directories
  that exist, so the run's six skipped phases had been visible only in
  `work/pipeline-progress.json`. `tools/build_report.test.py` guards it. (#186)
- **`tools/eval-outcomes.sh run` makes the scratch project its own git repository**: `git init`,
  `reports/` / `generated/` / `work/` ignored through `.git/info/exclude` so the input's
  `.gitignore` (part of the fingerprint) stays untouched, one commit holding the input under a local
  runner identity. `verify-implementation` had reported the test-first record as not-applicable
  because the directory's git history was this toolkit's. (#187)
- **One test class, one Gradle task.** `rules/ai-code-quality-gate.md` makes stage 3
  `./gradlew contractTest` when the project declares that task and states that every test class
  runs under exactly one task; `generate-contract-tests` step 7 excludes the contract package from
  `test` and the acceptance package from `contractTest`; `generate-acceptance-tests` step 6 has
  `test`, `integrationTest` and `contractTest` exclude the acceptance package and runs each once to
  prove it. The run had counted 806 contract tests twice and failed gate stages 3 and 4 on the
  acceptance `@Suite`'s `NoTestsDiscoveredException`. (#188)

## [0.66.0] - 2026-11-16

The first valid runner run of the `ec-monolith-implementation` outcome task — eight `claude -p`
sessions, 4 h 43 min, USD 187.39 at list price — becomes its reference, and what the run exposed
is fixed (Issues #181–#183, PR #184).

### Added
- **`evals/outcomes/ec-monolith-implementation/reference-scorecard.json`** — the 2026-11-15 runner
  run graded with the task's thresholds: 34 phases (28 completed, 6 skipped), 48 open questions,
  17 ADRs, 78 reports with 0 failures, gate FAIL on 4 of 9 stages with 967 unit tests and
  mutation 98 %, 1956 tests at 99.69 %, USD 187.39, 16,998 s. `reference_run.caveats` names the
  pipeline session's budget degradation and the two unstamped phases; `task.md` is rewritten around
  it, the 2026-11-01 by-hand run kept as history. (#183)
- **`claude_options`** in every `run` scorecard: the options `tools/eval-outcomes.sh run` passed
  after the task name, so a reference says which budget cap, model and permission mode it ran
  under. (#182)

### Changed
- **Every extension-tier skill records its own phase** in `work/pipeline-progress.json` — a
  `## Progress Registry` section in all 24 `EXTENSION_PHASES` SKILL.md files (23 added;
  `design-sql-migration` already said so): `in_progress` with `plugin` and `started_at` before the
  first step, `completed` with `outputs` and `summary` at the end, per
  `skills/common/progress-registry.md` § The `in_progress` Contract.
  `tools/lib/pipeline_status_data.test.py` checks the section is there. In the reference run
  `generate-test-specs` and `verify-implementation` never stamped, so USD 17.01 landed in
  `_unassigned` and the dashboard never saw them run, while five sibling skills stamped on their own
  initiative. `docs/skill-authoring.md` states the rule. (#181)
- **`ec-monolith-implementation` thresholds** set from the measured run with headroom: cost ≤ USD
  240 (was 120, a guess with no ledger behind it), ADRs ≥ 12, open questions ≥ 30, unit tests
  under the gate ≥ 500, generated tests ≥ 1000 at a pass rate ≥ 0.95. (#183)
- **`tools/eval-outcomes.sh`** and `evals/README.md` § Outcome evals say that `--max-budget-usd`
  caps each session, not the run, that the pipeline session alone costs about USD 65 on
  `samples/ec-monolith`, and that under USD 60 it narrows its method to fit (fewer primary files
  per reviewer in `review-risk`, no per-axis sub-agents in `evaluate-mmi` / `evaluate-ddd`, one
  scripted pass in `review-report`) and records that under `warnings`; USD 100 or more is the
  recommendation. (#182)
- **`rules/token-pricing.md`** documents the ledger bucket names: the bare phase name, with the
  entry's `plugin` as a prefix only on the four names both manifests define, so
  `architect:design-api+design-scalardb` is one bucket for two parallel phases, one of them shared.

## [0.65.2] - 2026-11-15

Fixes from the first paid run of the `ec-monolith-implementation` outcome task (Issues #176–#178).
That run issued one `claude -p` carrying all eight commands, recorded a twentieth of its cost, and
failed one report on every run; its scorecard is not a reference.

### Fixed
- **`tools/eval-outcomes.sh run`** takes each `claude -p`'s stdin from `/dev/null`. `claude -p`
  reads a non-TTY stdin into its prompt, so the first session had swallowed the rest of the command
  list and run every command itself — refusing the four `disable-model-invocation` skills, leaving
  `quality_gate` and `test_results` unmeasured. `evals/evals.test.py` asserts the redirect. (#176)
- **`hooks/record_token_usage.py`** reads the sub-agent transcripts Claude Code writes beside the
  session transcript (`<transcript dir>/<session>/subagents/agent-*.jsonl`, plus SubagentStop's
  `agent_transcript_path`), each with its own offset and recent ids. `/architect:pipeline` runs every
  phase as a sub-agent, so a pipeline ledger had recorded only the orchestrator's turns: USD 2.68
  recorded against 57.79 billed on that run; re-ledgering its 35 transcripts with the fixed hook gives
  57.79. `rules/token-pricing.md` no longer says sub-agent turns land in the same transcript. (#177)
- **`reports/03_design/api-style-decisions.md`** carries `eli5: false` — the opt-out
  `rules/eli5-summary.md` §1 gives a technical skill's non-prose output — so the frontmatter hook no
  longer rejects the table view `design-api` renders from the JSON; it was the single
  `report_validity` failure of both ec-monolith scorecards. (#178)
- **`tools/run-tests.sh`** skips `evals/results/`: an outcome run stages a copy of its sample there,
  and the copy of `samples/ec-monolith/reference-set.test.py` ran — and failed — as a suite.

## [0.65.1] - 2026-11-15

A documentation pass over the 0.60.1–0.65.0 releases (`/document-release`, with an independent
review of the docs against the shipped code), released on its own. No skill or tool changed
behaviour; two frontmatter signatures were completed.

### Changed
- **README** describes what shipped: `/architect:doctor` compares against a checkout
  (`--checkout`) and checks `enabledPlugins`, hook registration and the bundle pin; the `analysis`
  profile excludes the design phases that depend on `redesign` and a widened profile picks skipped
  phases up again; the product pipeline's profile is `options.product_profile`; audit events are
  dated by the registry's stamps; the outcome evals validate thresholds, fail unmeasured required
  metrics, `compare` two runs and pin their inputs, with three tasks and a committed reference
  scorecard; the workshop keeps answered rows; claims are mirrored on the tracker, released when an
  Issue is given up, and worktrees are the holder's. Plugin counts corrected (architect 75, and the
  infra plugin's bullet added).
- **`docs/codex-usage.md` (+ ja) and `tools/omnigent/README.md`** say how a runtime without hooks
  appends the `PHASE_*` audit events itself (`PHASE_STARTED` / `PHASE_COMPLETED`, the event names,
  not the registry's status words); AGENTS.md's runtime table names them the same way.
- **`docs/getting-started.md` (+ ja)** verifies the install with `tools/doctor.sh` and describes the
  multi-team flags of backlog delivery; **`docs/skill-reference.md` (+ ja)** rows for
  `deliver-backlog`, `implement-backlog` and `merge-issue` name claims, worktrees and the tracker
  label; **`docs/test-suites.md`** rows for the audit log, claims, hooks, learned rules,
  pipeline status, workshop and Open Questions suites describe what those suites now guard.
- **`evals/README.md`**: the committed reference scorecard was graded from a by-hand run, not from
  `run`, and says so; seven trigger cases, not six. **`skills/common/backlog-claims.md`** lists the
  tool's verbs (`list active=`, the `worktree=` claim key, `by=` / `steal=true` on `worktree add`),
  the `claims.json.lock` lock file and the `#42` → `issue-42` branch name.
- The manifest's `profiles` comment no longer claims `define-requirements` is in every profile
  (`analysis` has no greenfield entry).

### Fixed
- `/product:start` declares `--import=<path>` (the design-system import its body already took) and
  `/architect:init-output` / `/product:init-output` declare `--reset` in their `argument-hint`, as
  the catalogue's signature block already did.

## [0.65.0] - 2026-11-15

Two items of #157 — what Issues #125 and #126 asked for and 0.55.0 / 0.56.0 did not deliver —
chosen because they fix correctness without a product decision (PR #173; tracking #158). The rest
of #157 is closed with its reasons.

### Changed
- **`PHASE_*` audit events are dated by the registry, not by the hook.** `diff_registry` takes
  each event's `ts` from the registry's stamp for its status — `started_at` for `in_progress`,
  `completed_at` for `completed` / `failed` / `skipped`, `updated_at` for `awaiting_approval` /
  `revising` — and falls back to the hook's clock only when the entry carries none; a phase that
  went from `pending` past `in_progress` between two firings gets the `PHASE_STARTED` the hook
  missed, reconstructed from `started_at`. `registry_statuses` carries the stamps (an unparseable
  one as `null`). The hook itself is unchanged.
- **`workshop_sheet.py collect` keeps the role on an eight-column store.** When a signed role
  arrives and the store has no Role column, the column is appended — `| Role |` on the header, a
  separator cell, an empty cell on every other row of the table — instead of the role being
  dropped silently; `rules/open-questions.md` §6 names the tool among the first writers.

## [0.64.0] - 2026-11-15

The outcome evals of 0.57.0 measure what they claim (#154, PR #171; from the review of
v0.53.1..v0.60.0, tracking #158). The paid run of the new task is left for later.

### Added
- **`tools/eval-outcomes.sh compare <a> <b> [<task>]`** — two scorecards (or project directories
  graded on the spot) side by side over the headline fields and the task's thresholds, with
  `not comparable` on every row one side did not measure; step 2 of the AI-DLC protocol in
  `evals/README.md`.
- **Pinned inputs.** `tools/lib/outcome_graders.py fingerprint <dir>` is the sha256 over a task's
  input (outputs, build directories and the task's own files left out); every `task.json` pins it
  as `input_sha256`, `run` warns on a mismatch and records both hashes in the scorecard, and
  `evals/evals.test.py` fails until a changed input comes with a new pin.
- **Task `ec-monolith-implementation`**: the pipeline, then `design-implementation --layering=ddd`,
  `generate-test-specs`, `generate-scalardb-code`, `generate-api-code`, `generate-contract-tests`,
  `generate-acceptance-tests` and `verify-implementation --gate`, all `--auto` — the task that
  measures `quality_gate` and `test_results`, every threshold required. Its `task.md` carries the
  2026-11-01 by-hand reference; the runner run is pending.
- **`evals/outcomes/ec-monolith-legacy/reference-scorecard.json`**: the 2026-11-01 run graded on
  2026-11-15 — the committed example of a scorecard (it reads FAIL on `report_validity.failures`:
  one of 77 reports).

### Changed
- **Thresholds are validated first.** `validate_expected` rejects an unknown key, a bare value, an
  unknown grader, a non-numeric bound, a non-list `in`, a non-boolean `required` and a rule with no
  comparison — exit 2 naming each, before anything is graded; a value its rule cannot compare is a
  failed check carrying the error, never a traceback (it exited 1, the FAIL code, with a traceback).
- **Unmeasured means failed unless optional.** A threshold over an unmeasured metric fails — the
  run was expected to produce that artifact — unless the rule says `"required": false`;
  `ec-monolith-legacy` marks `quality_gate.verdict` so, since no codegen runs there, instead of
  passing vacuously.
- **`requirement_coverage` counts design-tier citations only.** A `RULE-` / `EX-` / `CHAIN-` node,
  or one written by `define-requirements` and the other requirements-tier skills, citing its `FR-`
  is requirements work, listed apart as `cited_only_by_requirement_tier`; greenfield coverage no
  longer reads near 1.0 whatever the design did.
- `evals/README.md` says a headless `run` needs `--permission-mode bypassPermissions` (or
  `--dangerously-skip-permissions`) after the task name, and how a run becomes a task's reference.

## [0.63.0] - 2026-11-15

`/architect:doctor` compares against a checkout and checks what #130 asked for (#155, PR #169; from
the review of v0.53.1..v0.60.0, tracking #158).

### Added
- **`--checkout=<path>`** (`checkout=` on `tools/doctor.sh`): the checkout the installed plugins are
  compared against. Without it the doctor uses the current or project directory when that is a
  checkout of this marketplace, else the copy it runs from — which under the slash command is the
  installed copy itself, so the "a newer checkout exists" case could never show; the report now
  says what it compared against (`compared against …`, `checkout_source` in JSON) and the skill
  asks for the path when that is the user's question. A `checkout=` that is not a checkout exits 2.
- **New checks.** Each plugin enabled in `~/.claude/settings.json` `enabledPlugins` (disabled or
  unlisted warns); the installed copy's `hooks.json` registering the checkout's hooks with every
  script present (`hooks registered (<plugin> <version>)`); every hook script in the repository
  invoking `claim.sh`, the once-per-tool-call guard; the ScalarDB/ScalarDL bundle's pin — tag or
  commit, its date, each product's `latest_version` — with a pin older than 180 days a warning
  naming `tools/update-okf-bundle.sh`; the project's `reports/` / `work/` / `generated/` layout.

### Fixed
- The learned-rules check reads the store `options.learned_rules_path` names (a missing shared
  store warns) instead of always `work/learned-rules.json`; a non-UTF-8 byte in the audit log is a
  malformed line, not a crash.

## [0.62.0] - 2026-11-15

The claim lifecycle of 0.59.0, made safe for several people on several machines (#153, PR #167;
from the review of v0.53.1..v0.60.0, tracking #158).

### Added
- **The tracker is the fact other machines see.** A claim is mirrored on the tracker as the
  Issue's assignee plus a `claim::<login>` label (GitLab scoped; GitHub `claim:<login>`; `<login>`
  the account `glab` / `gh` is signed in as), and a run reads the Epic's `claim::*` labels before
  this checkout's `reports/backlog/claims.json` — which sits under the git-ignored `reports/` and
  therefore never left the machine. Another login's label is held whatever the file says; a local
  claim whose label is gone is released `reason=tracker`; a local claim with no label is
  re-mirrored. `deliver-backlog` (Step 1), `implement-backlog` (claim + mirror) and `merge-issue`
  (release + remove the label) say which step writes what; `--dry-run` writes nothing
  (`skills/common/backlog-claims.md` § Claims).
- **Release on giving up, keep on pause.** `deliver-backlog` releases the claim (`reason=aborted` /
  `blocked`) and removes the label when the user skips or aborts an Issue at a blocked review or a
  failed sub-skill; a halt keeps the claim, and the summary names it with the command that resumes
  it.
- **`worktree add … [by=] [steal=true]`** refuses an Issue another person holds (exit 3) unless
  `steal=true`, which takes the claim first — a worktree is the holder's.

### Changed
- `tools/lib/backlog_claims.py` holds `claims.json.lock` around every read-modify-write and writes
  through a per-process temp file: six concurrent claims on one item leave one holder and five
  exit 3; twelve on twelve items all land.
- A steal releases the holder's claim with an `ITEM_RELEASED` event (`detail` = `stolen from
  <holder>`) before the taker's `ITEM_CLAIMED`.
- No `git config user.name` and no `by=` is a usage error (exit 2) — never a holder called
  `unknown`, which would have made every unnamed person one holder.
- Under `--parallel`, `deliver-backlog` runs stage (b) `review-issue` in its own `model: opus`
  sub-agent after the sonnet implementer returns, instead of inside it, where the review's tier
  was silently dropped.

## [0.61.0] - 2026-11-15

The learning loop of 0.58.0 closes for automated runs (#152, PR #165; from the review of
v0.53.1..v0.60.0, tracking #158).

### Added
- **`/architect:start` decides the rules left `proposed`** at the start of a run (step 3b): what
  an earlier `/architect:pipeline` run, or another project on a shared store, proposed and nobody
  decided is put to the user — one question per rule, with its occurrences and rationale — and
  recorded with `learned_rules.py decide` before the first design phase, so what is accepted is
  in force for this run. `/architect:pipeline`'s final message lists what it left `proposed` and
  says so. `rules/learned-rules.md` §3 describes the two decision moments.
- **Three more readers.** `redesign`, `design-aggregate` and `design-data-layer` read the
  accepted rules for their phase before deciding anything, as `design-microservices`,
  `design-api`, `design-scalardb` and `design-implementation` already did; §4 and the README name
  all seven.
- **`learned_rules.py propose … phase=<skill>`** writes the proposing skill on the `RULE_PROPOSED`
  event (`review-synthesizer` by default; `review-issue` passes its own), instead of attributing
  every proposal to the synthesizer.

### Changed
- `review-synthesizer` Step 3b no longer says "under `--auto`" — the skill has no such flag, so the
  clause never fired; `options.learnings` (`--no-learnings` on the orchestrators) is the only
  switch, and an automated run proposes exactly as an interactive one does.
- Every write to the learned-rules store holds `<store>.lock` around read-modify-write and goes
  through a per-process temp file, so parallel proposers — sub-agents, or two projects on one
  shared store — never share an id or lose a rule (twelve concurrent proposals in the test).

## [0.60.3] - 2026-11-15

The documentation items of the v0.53.1..v0.60.0 review (#156, PR #163; tracking #158): places where
a rule, a skill or a catalogue promised something the 0.54.0–0.60.0 code does not do, or described
it wrongly.

### Changed
- **`PHASE_*` events on runtimes without hooks.** `skills/common/progress-registry.md` § Audit Log
  said Codex and Omnigent "run the hook by hand"; the hook reads a Claude Code payload from stdin
  and emits nothing when run that way. The orchestrator now appends the event itself right after
  each registry stamp — `/architect:pipeline` step 8 gives the command, and the AGENTS.md runtime
  table has a row for it.
- **The audit-event writer table** names `/product:validate-assumptions` (`GATE_*` and
  `VERDICT_RECORDED` with `go` / `no-go`), `tools/lib/workshop_sheet.py` (`QUESTION_ASKED` on
  `render`, `QUESTION_ANSWERED` on `collect`), `review-issue` as a `RULE_PROPOSED` proposer (the
  event's `phase` is `review-synthesizer` whichever ran it, until #152), and the five ADR writers.
- **The five ADR-writing skills** (`redesign`, `design-microservices`, `design-scalardb`,
  `design-data-layer`, `design-api`) state `schema_version: 2`, `deciders`, `approved_by` and the
  `ADR_RECORDED` event themselves instead of only pointing at the rule.
- **The five `--workshop` skills** say `--auto --workshop` is an error (was "Not with `--auto`").
- **The Usage-line rule** in AGENTS.md and `docs/skill-authoring.md` states what
  `tools/docs_consistency.test.py` enforces: the signature restated in the body, as a `**Usage:**`
  line or the invocation code block (26 skills use the block).
- **Counts.** AGENTS.md and README list eight utility commands for n = 8 — `report-token-cost`
  belongs to the extension tier. AGENTS.md is 32,737 bytes of the 32,768-byte Codex budget.
- `tools/lib/audit_log.py list tail=` must be a whole number (a usage error, exit 2, otherwise;
  `0` or absent keeps every event, now documented). `tools/lib/outcome_graders.py` lists the
  `equals` threshold it accepts. `/scalardb:build-app` is `sonnet` in both catalogues, as its
  `SKILL.md` says.

## [0.60.2] - 2026-11-15

Two more defects from the review of v0.53.1..v0.60.0 (tracking #158): #150 and #151, PR #161.

### Fixed
- **Workshop `collect` respects the store** (#150). `tools/lib/workshop_sheet.py collect` rewrote
  rows the store already held `answered` (the rule says the store supersedes a stale sheet),
  appended `QUESTION_ANSWERED` again on every run, and wrote `|` unescaped so an answer with a
  pipe shifted the row's later cells. Rows answered meanwhile are now reported `superseded` and
  left alone (`overwrite=true` makes the sheet win), only rows actually changed are logged, and a
  pipe is stored as `\|` (`open_questions.escape_cell`; `split_cells` reads it back as `|`).
- **Excluded phases shed stale stamps** (#151). A phase outside the run's profile, depth or
  `skip_phases` kept a recorded `in_progress` / `awaiting_approval` / `revising` and was shown as
  the current phase; a `skipped` whose summary named an exclusion ("outside profile poc", "depth
  minimal") stayed skipped after the profile widened; `resume_point` was passed through whatever it
  named. `tools/lib/pipeline_status_data.py` now shows a live status under an exclusion as
  `skipped` with a warning naming the stamp, reads such a skip as `pending` again once the
  exclusion no longer holds, and drops a resume point naming an excluded phase or no phase, with a
  warning. The registry contract, `/architect:pipeline` and `/architect:start` state the rules.

## [0.60.1] - 2026-11-15

A review of v0.53.1..v0.60.0 (tracking #158) found twelve defects and gaps; this release fixes the
four that lose data or change existing behaviour (#146–#149, PR #159).

### Fixed
- **`options.profile` no longer collides between the two pipelines** (#146). `/product:init-output`
  wrote `"profile": "full"` and the product manifest's profiles are bare phase lists, so every
  product project warned "not a profile of the product manifest" on the dashboard and in
  `/architect:doctor`, and a handoff registry holding `mvp` read as an unknown architect profile.
  The product run now records `options.product_profile`; `profile_option` in
  `tools/lib/pipeline_status_data.py` still reads the legacy spelling as the product's, and an
  architect read of a product name is unset, not a warning. Bare-list profiles resolve to
  `{"phases": [...]}` with no depth. Doctor resolves both pipelines.
- **`analysis` (`--analyze-only`) no longer admits design phases that depend on `redesign`**
  (#147). `profile_exclusions` excluded an evidence-gated phase only by depth, so
  `design-aggregate`, `design-state-machine` and `create-domain-story` stayed runnable at standard
  depth with no redesign to build on. A gated phase whose dependency the profile does not run
  (transitively through other gated phases) is now outside the profile at every depth; `poc`
  still drops them as `depth`. The manifest comment and both orchestrators say so.
- **`worktree remove` refuses a checkout with uncommitted work** (#148). It ran
  `git worktree remove --force` and `merge-issue` calls it after every merge, so unsaved work in
  the Issue's worktree was discarded silently. It now runs `git status --porcelain` first and exits
  3 listing the files; `force=true` discards them, and `merge-issue` never passes it on its own.
- **An unreadable registry no longer duplicates `PHASE_*` audit events** (#149).
  `hooks/record_token_usage.py` read a torn or unparsable `work/pipeline-progress.json` as empty,
  reset the checkpoint to `{}` and re-emitted every phase on the next firing. An unreadable
  registry now keeps the checkpoint and emits nothing, and the events are appended after the
  ledger is saved so none precedes its checkpoint.

## [0.60.0] - 2026-11-14

### Added
- **`/architect:doctor`** (#130, #144). One screen that says whether what you are about to run is
  what you think it is: the repository (marketplace, one version across the four plugins, every
  registered skill with a `SKILL.md`, the hooks' scripts, `claim.sh`), the tools (`bash`, `git`,
  `python3` required; `gh`, `glab`, `claude`, `rtk` optional), the installed Claude Code plugins
  against the repository's version — a session serves the installed copy, so a newer checkout is
  the most common surprise — the two knowledge bundles populated and inside their `stale_after`
  dates, and, for a project, the registry's options, profile and depth, every phase status, the
  phases awaiting approval, the Open Questions store, the audit log, the learned rules and the
  claims. One line per check, `ok` / `warn` / `FAIL`, exit 1 on a failure, nothing written
  (`tools/doctor.sh` outside a session). 118 commands.
- **`docs/runtimes-assessment.md`**: what Kiro, GitHub Copilot and Cursor state about skills,
  hooks and sub-agents, what follows for this toolkit's files, what could not be verified, and the
  five measurements that would precede any promise of support. Nothing was executed on those
  runtimes; `AGENTS.md` keeps naming three.

### Changed
- AGENTS.md's Tool Priority section is one sentence, to stay under Codex's 32 KiB budget.
- The 0.59.0 entry cites #142 (it said #141-#142).

## [0.59.0] - 2026-11-14

### Added
- **Multi-team backlog delivery** (#129, #142). `skills/common/backlog-claims.md` is the
  contract and `tools/lib/backlog_claims.py` the tool: a **claim** (`reports/backlog/claims.json`)
  records who holds an Issue, since when, on which branch, in which worktree and toward which
  integration branch — `claim` exits 3 naming the holder when someone else has it, `steal=true`
  takes it and records the previous holder, `release` ends it with a reason, every claim and
  release an `ITEM_CLAIMED` / `ITEM_RELEASED` audit event; a **worktree per Issue** (`worktree
  add <item>` under `../<project>-worktrees/<item>` on `feat/<item>`, an existing branch reused,
  `worktree remove` keeping the branch) so two Issues of one Epic never share a checkout.
  `/architect:deliver-backlog` reads the claims and drops Issues another person holds (`--steal`
  takes them), claims each Issue as its turn comes, dispatches independent Issues with
  `--parallel=N` as foreground sub-agents in their own worktrees (`--worktree-root`) three at a
  time with the approvals asked in one batch, and with `--integration-branch=<name>` targets every
  PR/MR at that branch and ends the Epic with the integration branch's own PR/MR into the default
  branch as a final human gate. `/architect:implement-backlog` takes `--worktree-root` and resolves
  the source root inside the Issue's worktree (reports and work stay in the main checkout);
  `/architect:merge-issue` takes `--integration-branch`, checks the PR/MR's base, releases the
  claim and removes the worktree after the merge; `/architect:review-issue` raises the PR/MR
  against the claim's integration branch when one is recorded.

## [0.58.0] - 2026-11-14

### Added
- **The learning loop** (#128, #140). What the reviews keep finding becomes rules the next design
  reads. `rules/learned-rules.md` defines the store — `work/learned-rules.json`, or one file
  shared across projects through `options.learned_rules_path` — with `LR-###` rules carrying a
  scope of phases, a category from the `review-knowledge.md` vocabulary, the guardrail sentence,
  anti-pattern and rationale, one origin per proposal and an occurrence count; every write is
  additive, a rule is only ever `rejected`, never deleted. `tools/lib/learned_rules.py` is the
  writer: `propose` deduplicates on the sentence (the same rule again is an occurrence with a
  widened scope, a rejected one proposed again a new id), `decide` records who accepted or
  rejected and why, `list scope=<phase>` returns the accepted rules a skill reads, `render`
  writes the Markdown view. `review-synthesizer` (Step 3b) proposes a rule from each recurring
  finding — two or more perspectives, a rule already on file, or P0/P1 — unless `--auto` or
  `options.learnings: false`; `review-issue` proposes its generalizable lessons too.
  `/architect:start` puts a synthesizer run's proposals to the user to accept or reject;
  `/architect:pipeline` leaves them proposed and lists them; both take `--no-learnings`.
  `design-microservices`, `design-api`, `design-scalardb` and `design-implementation` read the
  accepted rules for their phase before deciding and cite the `LR-` in the decision it shaped.
  `RULE_PROPOSED` / `RULE_ACCEPTED` / `RULE_REJECTED` join the audit taxonomy as its `learning`
  category.

## [0.57.0] - 2026-11-14

### Added
- **Outcome evals** (#127, #138). The evals measured whether the right skill fired; they now also
  measure what a run produced. `tools/lib/outcome_graders.py` reads a project directory — never
  the transcript — for ten metrics: requirement coverage over `work/traceability.json` (uncovered
  and dangling ids named), open questions by status (`unasked` is what the run never asked), ADR
  records, validator errors and approvers, every report through the two output validators, the
  quality-gate verdict and stages, JUnit pass rates per suite, phases by status with the profile,
  cost per phase, wall clock and phase time from the registry's stamps, and human effort from the
  audit log (questions, rejected gates, revisions). An input that does not exist is not measured,
  never a zero. Thresholds live in a task's `expected.json` (`min` / `max` / `in` / `equals`
  over `<metric>.<field>`); an unmeasured threshold is listed, and the verdict is PASS when no
  measured one fails. `tools/eval-outcomes.sh grade <project> [<task>]` scores a project that
  already ran — this toolkit's or another's on the same brief — and `run <task>` stages a frozen
  task, runs its commands with `claude -p` and grades the result into `evals/results/`. Two tasks
  ship under `evals/outcomes/`: `ec-monolith-legacy` (the sample monolith at `--profile=full`,
  thresholds from the 2026-11-01 reference run) and `greenfield-brief` (a one-page library
  reservation brief through `define-requirements` and `--profile=poc`, the task to hand to
  another toolkit). `evals/README.md` § Outcome evals states the comparison protocol: same brief,
  model and harness; one yardstick; metrics the other run cannot be measured on reported as not
  comparable; more than one run before a claim. `evals/evals.test.py` keeps the tasks loadable.

## [0.56.0] - 2026-11-14

### Added
- **Decision roles, and who approved what** (#126, #136). `docs/decision-roles.md` names eight
  roles (product owner, business sponsor, domain expert, architect, security, operations, legal,
  engineering lead), what each decides and which gate each approves. The Open Questions store
  gains a `Role` column beside `Owner` — the seat whose answer a question needs, not only the
  person (`rules/open-questions.md` §6; readers find columns by header, so older eight-column
  stores still read) — and `tools/lib/open_questions.py <project> by=role|owner|status|phase`
  lists what waits on whom, with a row in `/architect:report-status`. ADRs gain `deciders`,
  `approved_by` and `evidence` (`rules/architecture-decision-records.md` §2): required at
  `schema_version: 2` (`deciders` always, `approved_by` when `accepted`), validated at either
  version, version 1 records untouched; promoting a `proposed` record writes `approved_by`.
- **Workshop mode** (`rules/open-questions.md` §9, `tools/lib/workshop_sheet.py`). `--workshop`
  on `define-requirements`, `design-aggregate`, `design-state-machine`, `/product:define-scope`
  and `/product:validate-assumptions` hands the phase's questions to a room instead of the
  session: the questions are recorded in the store, rendered to `work/workshop/<phase>.md` with
  tick-box options, the role and `Answer:` / `Answered by:` / `Role:` lines (one `QUESTION_ASKED`
  each), the phase is stamped `awaiting_approval` and the run stops; people answer and sign in
  any editor; the next run collects each answer into its store row and the audit log
  (`QUESTION_ANSWERED` with the signer as actor) and continues, or stops again naming the role a
  pending question waits on. `--auto --workshop` is an error.
- `/product:validate-assumptions` records its `go` / `no-go` as `VERDICT_RECORDED`.

## [0.55.0] - 2026-11-14

### Added
- **The project audit log** (#125, #134). `work/audit/events.jsonl` is an append-only history of
  the run — one JSON line per event, both pipelines in one file, never rewritten — beside the
  registry that says where the run is. `tools/lib/audit_log.py` is the library and the command
  line (`python3 tools/lib/audit_log.py <project> <EVENT> phase=… ref=… detail=…`; `list tail=N`
  reads it); the actor is `git config user.name`, never the email. The taxonomy has sixteen events
  in five categories: `PHASE_STARTED / COMPLETED / FAILED / SKIPPED / AWAITING_APPROVAL /
  REVISING`, `GATE_APPROVED / REJECTED / SKIPPED`, `QUESTION_ASKED / ANSWERED / DEFERRED`,
  `ADR_RECORDED`, `VERDICT_RECORDED`, `PR_OPENED / PR_MERGED`; an unknown event exits 2 and
  appends nothing. `hooks/record_token_usage.py`, which already watches the registry, appends
  one `PHASE_*` event per status transition it observes between two firings (its baseline
  firing emits nothing); the skills that own a gate append the rest — `deliver-backlog`,
  `merge-issue` and `capture-followup` the `GATE_*` events, `review-issue` and `merge-issue` the
  PR events, `review-synthesizer` the verdict, every asking skill the question events per
  `rules/open-questions.md` §6, every ADR writer `ADR_RECORDED` per
  `rules/architecture-decision-records.md` §4. The contract is
  `skills/common/progress-registry.md` § Audit Log.
- **Two human-gate statuses and a resume point.** `awaiting_approval` — outputs written, a
  person's answer or approval pending; blocks dependents, is never runnable, and on resume is
  asked again, never skipped — and `revising`, a phase reworked after a rejection or an answer
  (attributed tokens like `in_progress`). `/architect:start` stamps them around the questions a
  sub-agent phase returns; `/architect:pipeline` never writes either and leaves an awaiting phase
  for `start`, naming it in its final message. The registry's top-level `resume_point` (`phase`,
  `step`, `note`) says where an interrupted dialogue phase continues; `start` writes it between
  steps and clears it on completion. `/architect:report-status` renders both statuses, an
  "awaiting approval" header line and the resume point (en/ja), and reports them in `--json`.

### Changed
- README documents the audit log; the AGENTS.md hooks bullet names it; `docs/test-suites.md`
  gains the `tools/lib/audit_log.test.py` row and the recorder's and dashboard's new checks.

## [0.54.0] - 2026-11-14

### Added
- **Workflow profiles and execution depth for the architect pipeline** (#124, #132). The core
  pipeline ran all 29 phases whatever the request; the product plugin already had `--profile`.
  `skills/common/skill-dependencies.yaml` now carries two data tables: `profiles` — `full` (every
  phase, the run made when none is named), `enterprise` (`full` at comprehensive depth), `poc`
  (the shortest path to a target architecture and an API contract, two reviews), `analysis`
  (investigation and evaluation only; what `--analyze-only` ran) — naming the backbone phases a
  run executes, and `depths` — `minimal`, `standard`, `comprehensive` — naming the review
  perspectives that feed `review-synthesizer`, the `optional_phases` mode (`none` / `evidence` /
  `all`) over the six phases now marked `evidence_gated: true`, and whether a perspective spawns
  independent reviewers. `/architect:pipeline` and `/architect:start` take `--profile` and
  `--depth`; the pipeline's § Profile and Depth states how the phase set is resolved and recorded
  (`options.profile`, `options.depth`), that phases outside the run are recorded `skipped` with
  summary `outside profile <name>` / `depth <name>`, and that minimal depth's self-scored reviews
  are the user's choice — recorded in options, not in `warnings`. `/architect:start` proposes a
  profile from the request in its initialization question batch, and the three Option sections
  follow the depth. Every profile runs the required dependencies of what it lists, which
  `tools/lib/pipeline_status_data.test.py` pins.
- **The dashboard reads the profile.** `/architect:report-status` resolves `options.profile` /
  `options.depth` against the manifest: phases outside the run are excluded as `profile` or
  `depth`, with the reason in the detail pane and `profile … · depth …` in the header (en/ja); an
  unknown name is a warning that excludes nothing; the manual extension tier is never touched;
  an excluded dependency never blocks its dependent.

### Changed
- `skills/common/subagent-model.test.py` reads the manifest's `phases:` block only — it took the
  new profile names for skill directories.
- Documentation: the progress-registry options table (`profile`, `depth`), both skill catalogues,
  README § Profiles and Depth, AGENTS.md (one sentence), `docs/test-suites.md`.

## [0.53.1] - 2026-11-12

### Changed
- **Kyverno guidance: the legacy-type deprecation schedule and the CEL migration.** The vendored
  Kubernetes/Terraform bundle's `security/kyverno.md` was re-verified after kyverno.io restructured
  its documentation: the Policy types overview now lists only the CEL-based types, so the
  deprecation schedule for `ClusterPolicy` / `Policy` (stable in 1.18, deprecated in 1.19, removed
  in 1.20) is now cited from the 1.19 edition of that page, added as a source. The migration guide
  (Migrating to CEL Policies) is a second new source, and the document gains what it says: the
  `kyverno_legacy_policies_total` gauge and an alert on it, the `LegacyPolicyPresent` event from
  `kyverno-pre`, that `kyverno migrate` converts the shape and not the policy logic, the rules
  with no CEL equivalent (`validate.podSecurity`, `allowExistingViolations`,
  `failureActionOverrides`, `mutate.patchStrategicMerge`, `validate.manifests`), the Chainsaw
  tests to rewrite, `validationActions` (`Audit` / `Deny` / `Warn`) as the CEL counterpart of
  Audit-to-Enforce, and `warn` among the report results. The open question records the release
  status on 2026-11-12 — 1.19.2 is the latest stable and v1.20.0 is at rc.5 — and `stale_after`
  stays 2026-12-01 for the v1.20 GA.
- **Argo CD and Helm guidance.** `delivery/argocd.md` gains the hook caveats from Sync Phases and
  Waves (hooks run on every sync; a PreSync hook's credentials belong outside the Application or
  in a lower-wave hook Secret; `hook-delete-policy` rather than `ttlSecondsAfterFinished`; a Job's
  exit 0 alone passes the phase and a long migration hits the operation timeout; prune runs in
  reverse wave order), `/swagger-ui` being unauthenticated by design with
  `server.disable.swagger.ui` to turn it off, `syncPolicy.retry` for a sync that failed on the same
  commit, and the corrected rollback statement: an Application with automated sync cannot be
  rolled back — disable it, roll back, and re-enabling reapplies Git. `foundation/helm.md` gains
  `helm.sh/resource-policy: keep` and `helm uninstall --cascade orphan`, and that an uninstalled
  release cannot be rolled back unless `--keep-history` kept its record. `delivery/gitlab-cicd.md`
  and `architecture/design-build-checklist.md` were re-verified and are unchanged apart from their
  dates. The upstream state (`knowledge/okf-k8s-tf-upstream/`) is the 2026-11-12 (JST) collection
  and no document awaits re-verification.

## [0.53.0] - 2026-11-01

### Added
- **`full-report.md` beside `full-report.html`.** `/architect:report` and `/product:report` now
  write the consolidated report twice from one build: the HTML as before, and the same report as
  Markdown for a Git host, an editor, a diff or another model's context. It carries the same
  sections, documents and anchors in the same order; each document is its own Markdown with links
  and headings transformed as in the HTML and every fence verbatim, so Mermaid renders wherever
  Markdown does. The executive summary becomes pipe tables. Frontmatter carries `title`,
  `schema_version` and `skill`, and the body has no H1, so both report hooks accept it. The HTML-to-Markdown step for the
  builder's own chrome is `tools/lib/report_markdown.py`; `tools/build_report.test.py` gains the
  checks. An `--output` ending in `.md` names the Markdown and puts the HTML beside it. Both
  manifests declare the new output, and `tools/docs-site.sh` skips it, since every document
  already has its own page there.

### Changed
- **Every skill description rewritten.** All 117 now say what the skill does in concrete words and
  when to use it, without the repeated filler ("used as one perspective within the parallel review
  system", "requires X output as a prerequisite"), capitalised warnings or Markdown. The listing
  Claude Code caps shrank from 24,000 to 17,053 characters, and the part the model actually sees
  (the 96 skills without `disable-model-invocation`) from 19,123 to 14,175. In a session with about
  300 skills from other plugins, 21 of those 96 had been listed with no description at all — 8 of
  the 11 `/scalardb:*` skills, the four migration skills, `/infra:design` and `/infra:implement`
  among them.
  `tools/docs_consistency.test.py` now also caps the model-visible part at 16,000, and
  `docs/skill-authoring.md` states the shape.

## [0.52.0] - 2026-11-01

### Added
- **Example Mapping on the architect side.** `/architect:define-requirements` gains Step 3b: per
  `FR-` that product did not already map (every High one, Mid and Low on request), the business
  rules (`RULE-`) and a positive and a negative concrete example per rule (`EX-`), written to
  `reports/00_requirements/examples/example-map-{fr}.md` in product's map shape, minted `max + 1`
  into the one graph. An architect-only project previously reached the Gherkin with no agreed
  example at all — the scenarios were inferred from the design manifests. `RULE-` / `EX-` are now
  claimed by both manifests, like `NFR-`. `design-aggregate`, `generate-test-specs`,
  `generate-acceptance-tests` and `export-backlog` read maps from both locations.
- **`tools/lib/example_chain.py`** follows every `RULE-` / `EX-` from the map through the
  traceability graph, the Gherkin tags and the acceptance record, every invariant to a property
  test, and checks that the gate's unit stage carries a `test_first` record whose outer loop names
  an existing scenario. Run by `define-requirements`, `/product:example-map`,
  `generate-test-specs`, `generate-acceptance-tests`, the pipeline's final message, and by
  `verify-implementation`, which turns its errors into `VER-4xx` findings (the gate-record checks
  after it writes the gate result). Contract suite `tools/lib/example_chain.test.py`; the
  ec-monolith reference set now passes it too. A link whose artifact is absent is skipped, not
  passed — only scenarios with no example map earn a warning of their own. Staging the reference
  set's example map beside the ec-monolith pipeline run's own scenarios, it reports all 8 rules and
  20 examples as never reaching a scenario.
- **`generate-test-specs` § Gherkin Tags** fixes one form per join key (`@RULE-`, `@EX-`,
  `@example=<AGG>.<INV>.<kind>`); `generate-acceptance-tests` no longer names an `@INV-` form
  nothing emitted.
- **`/architect:pipeline` § After the Run** — the final message reports the example-map state and
  the next commands of the chain in order (design-implementation → generate-test-specs →
  generate-acceptance-tests → export-backlog / deliver-backlog → verify-implementation --gate).

### Changed
- **Generated code and test-first.** `rules/tdd-workflow.md` §5 says code the generators emit into
  `generated/` is not test-first: its `test_first` record is `not-applicable` with that reason and
  never absent, the mutation score is the substitute evidence, and `implement-backlog` is the one
  TDD path into the real source tree.
- **Docs synced to the chain.** README, getting-started, the input-requirements guide, the command
  catalogue, the artifact map, AGENTS.md's handoff table and `docs/design.md` §1.3 / §7 describe
  Step 3b, the second example-map location, the chain check and the generated-code exemption.

## [0.51.2] - 2026-11-01

### Changed
- **`samples/` tidied.** A new `samples/README.md` names the four samples, which skills exercise
  each, how each is run and checked, and the ground rules: `ec-monolith` and `legacy-ui-shop` are
  fixtures with deliberate defects that are never "cleaned up" (`legacy-ui-shop` pins file and line
  numbers in `planted-defects.json`), `expected-reports/` is committed skill output, and only
  `scalardb-transaction-tests` is code to refactor — as long as `./gradlew integrationTest` stays
  green. The three Gradle samples carry the same two-line `.gitignore`.
- **`samples/scalardb-transaction-tests` deduplicated.** `OrderSchema` holds the namespace and table
  names once (the two services and the test backend each defined them, and the backend named two
  tables by literal); `Rows` holds one `Get` / `Put` builder per table and the one committed read
  that the five scenario suites each re-implemented. Scenario bodies are unchanged — 34 tests before
  and after. An assertion that restated the previous line and an `assertTrue(x == n)` were
  tightened, and the Saga suite's Javadoc says ScalarDB Saga is GA in 3.20.0 instead of naming the
  3.19 alpha.
- **`samples/ec-monolith/README.md` matches the code and the rules.** `OrderService` is about 200
  lines, not "over 500"; the target architecture names the Microservice Transaction API (the
  application-driven 2PC interface is deprecated since 3.19 and absent from the 3.20 Core jar,
  `rules/scalardb-2pc-patterns.md`); and the README points at the committed `expected-reports/`.

## [0.51.1] - 2026-11-01

### Fixed
- **The ADR index no longer trips the ELI5 check.** `reports/03_design/adr/index.md` carries the
  standard frontmatter with the regenerating skill's name (`redesign`, `design-aggregate`, …) and no
  `decided_at`, so a default-mode redesign run would have had the hook reject its own index. Anything
  under an `adr/` directory is now exempt, next to the records themselves and `eli5: false`.
- **Every technical skill now says it.** Fourteen skills in the technical list cite neither
  `rules/output-conventions.md` nor the ELI5 rule — the product pipeline's data-model, domain, SLA,
  NFR and architecture skills, the SQL-migration pair, the database investigations, `analyze-ui`,
  `design-graphql`, `design-state-machine`, `review-synthesizer` (whose fixed heading order now
  starts with ELI5) and the two infra skills — so under Codex and Omnigent, where no hook runs,
  nothing asked for the section. Each now opens its Output section with the pointer. The infra
  skills and templates also say what was true but unstated: a standalone run writing to
  `docs/infra/` has no `options.eli5` and no hook, so the skill writes the section on the default.


### Added
- **Every technical report opens with an ELI5 section.** A report written for engineers —
  investigation, analysis, evaluation, design, review synthesis, verification, cost estimation, the
  product pipeline's data-model / domain / SLA / NFR / architecture documents, the infra design and
  review documents — now starts with `## ELI5`: one everyday analogy for what the document decides or
  finds, "What it means for you" in three to five plain bullets, and "What you are asked to decide"
  naming the open `OQ-` / `ADR-` / finding IDs. The technical body below is unchanged, since the next
  skill reads it. `options.eli5` in `work/pipeline-progress.json` selects `technical` (the default,
  also when absent), `all` or `off`; `/architect:start` and `/product:start` ask it with the output
  language, and `init-output` seeds it. Which skills count as technical is one list,
  `tools/lib/report_audience.py`, that the rule (`rules/eli5-summary.md`), the frontmatter hook and
  the documentation-consistency suite read. The hook rejects a technical report without the section (exit 2, so
  the writer adds it), an ADR and a document declaring `eli5: false` are exempt, and
  `tools/build-report.py` gathers every section into the executive summary as the "ELI5 digest",
  each entry linked to its document. The infra templates carry the placeholder section
  (`design-doc.md`, `review-report.md`) or the opt-out (`env-matrix.md`, `adr.md`).

### Changed
- **Three more open questions in the Kubernetes/Terraform bundle, two of them grounded in a new
  official source.** `foundation/helm.md` records that Helm 4's `helm upgrade` has no `--atomic` — rollback on
  failure is `--rollback-on-failure`, forced replacement `--force-replace`, and `--wait` takes a
  strategy — and asks how the observed Terraform helm provider's `atomic` / `force_update` / `wait`
  attributes map onto that in provider 3.x (source: the Helm 4.3.1 `helm upgrade` reference).
  `secrets/vault.md`'s audit-device guidance now cites Vault's Audit logging page (at least two
  devices; a request Vault cannot log to any enabled device is refused) and asks how many devices the
  platform runs and what happens when logging is blocked. `security/kyverno.md` was re-verified on
  its `stale_after` date: the legacy ClusterPolicy removal is still scheduled for v1.20 (November
  2026, estimated; latest stable 1.19.2), and the document asks whether report consumers can follow
  the move from `wgpolicyk8s` to `openreports.io`; it is re-checked after v1.20 ships
  (`stale_after: 2026-12-01`).

## [0.50.1] - 2026-11-01

### Changed
- **GitLab CI/CD guidance: scoping a merge request pipeline to its source project.** The vendored
  Kubernetes/Terraform bundle's `delivery/gitlab-cicd.md` was re-verified against GitLab's ID token
  documentation and gains one point: where a trust policy must name the project that holds the source
  code, use `source_project_id` / `source_project_path` (GitLab 19.5 and later) beside the existing
  `project_id` / `namespace_id` pairing and the `job_project_id` / `job_project_path` claims. The other
  four documents the weekly refresh listed — `architecture/design-build-checklist.md`,
  `delivery/docker-cosign.md`, `foundation/helm.md` (now against the Helm 4.3.1 edition of its five
  pages) and `secrets/vault.md` — were re-verified and are unchanged apart from their dates;
  `docker-cosign.md`'s open questions now state Docker Engine 29.9.2 and Cosign 3.1.4 as the latest
  stable releases. The upstream state (`knowledge/okf-k8s-tf-upstream/`) is the 2026-11-01 (JST) collection
  and no document awaits re-verification.

## [0.50.0] - 2026-10-31

### Added
- **Saga participant readiness assessment.** ScalarDB Saga's requirements — idempotent steps, a
  compensation per step, compensations that eventually succeed — were imposed on every step as if the
  project wrote every participant; for an external API they are facts to establish first.
  `rules/scalardb-saga-patterns.md` § External Participants defines the assessment: one row per step and
  participant with the provider's idempotency mechanism, duplicate response, compensating operation and
  its deadline against the saga horizon, outcome query, TCC decomposition, rate limits and the evidence
  URL, and exactly one disposition per gap — `idempotency_layer` (a request ledger keyed by
  `X-Saga-Id` + `X-Saga-Step`, written in the business transaction), `query_before_retry`,
  `pivot_or_exclude`, `accept_risk` (an ADR). `/architect:define-requirements` collects the facts per
  Saga candidate (step 5a, criterion 2a of the decision tree; `unknown` becomes an `OQ-` for the
  integration owner), `/architect:design-scalardb` writes the table as item 0 of a now six-point saga
  checklist (template: `reference/saga-participant-readiness.md`), `review-risk` and `review-scalardb`
  treat an unassessed external participant as a Critical / blocker finding, `verify-implementation`
  checks the ledger and the query the disposition promised, and `/product:design-architecture` returns
  Conditional instead of Adopt while an external participant is unassessed. The greenfield workflow's
  transaction design gains step 5.3.0 and two checklist items; `docs/ddd-coverage` names the assessment.

## [0.49.0] - 2026-10-31

### Added
- **Microservice Transaction API integration tests.** `samples/scalardb-transaction-tests` moves to
  ScalarDB 3.20.0 and gains `MicroserviceTransactionIT`: order and inventory as two services on
  `GlobalTransactionManager` / `BranchTransaction`, every scenario run with identical code on both
  backings the API has — a single-phase manager (shared cluster) and one coordinator with two
  participants (separated clusters, `TwoPhaseCommitFactory` with a participant ID each) — proving that
  one `commit()` persists both branches, ending a branch commits nothing, a participant's `FAILURE`
  plus rollback leaves nothing, a stale write fails at `commit()` as `CommitConflictException`, and a
  second `end(SUCCESS)` is an unchecked `IllegalStateException`. `MicroserviceTransactionCoreProbeIT`
  records the edition and version facts: Core's `TransactionFactory.getGlobalTransactionManager()`
  throws `UnsupportedOperationException` (the production wiring is Cluster), and `join()` / `resume()`
  and the whole `TwoPhaseCommitTransactionManager` interface are absent from the Core jar. 34 tests.

### Changed
- **The application-driven 2PC interface is absent from Core 3.20.0, not merely deprecated.** Compiling
  the sample against `scalardb:3.20.0` fails on `TwoPhaseCommitTransactionManager`; `TwoPhaseCommitIT`
  is removed with it. The option table of `rules/scalardb-2pc-patterns.md`, the "New in 3.20" and
  feature tables of `scalardb-edition-profiles.md`, `interface-matrix.md`, `api-reference.md`, the 2PC
  code-pattern headers and `generate-scalardb-code` now say "≤ 3.19 only" instead of "still shipped in
  3.20", and the Microservice Transaction API section cites what the suite verified on 3.20.0 and what
  it cannot (the Transaction Coordinator node and its gRPC transport need a Cluster).

## [0.48.0] - 2026-10-31

### Added
- **`native_jdbc` route in the SQL migration manifest.** A statement an application keeps as the source
  database's own SQL through ScalarDB Native JDBC now has a route of its own instead of a prose note.
  `rules/sql-migration.md` §2–§3 define it: any converter status, not DDL, JPQL allowed (the driver wraps
  the vendor driver the ORM talks to), `target.native_jdbc` with the engine, the isolation level every
  ScalarDB application on the shared tables must match, and the single database; `target.storage` must
  be `jdbc`; no edition gate. `tools/lib/sql_migration_manifest.py` enforces all of it and refuses the
  statement shapes the driver rejects with `0AN01` (`INSERT ... SELECT`, upserts, an `UPDATE` / `DELETE`
  reading another table, `RETURNING` on writes, `SELECT ... INTO`, `CREATE TABLE AS SELECT`, `CALL`,
  `TRUNCATE`), matched on the masked inventory text; a dynamic statement needs the user's confirmation
  like the other automatic routes. `/architect:design-sql-migration --native-jdbc=<engine>` records the
  target block and makes the route the default for every statement the check accepts; Stage 5 and auto
  mode say how refused shapes fall back. `implement-sql-migration` emits `native-jdbc.properties` (the
  `jdbc:scalardb-native:<engine>:` template with the isolation mapping) and `NATIVE-JDBC.md` (statements
  kept native, `scalardb-native-tools setup --grant`, engine settings), pins `scalardb-native-jdbc` and
  the vendor driver through `work/version-decisions.json`, and reports `kept_native`;
  `verify-sql-migration` reports such statements as unproven unless the user supplies evidence from the
  driver. Both suites cover it (manifest 64 checks, generator 19 tests).

## [0.47.1] - 2026-10-31

### Changed
- **The OKF bundle carries ScalarDB 3.20 and ScalarDB Saga 3.20 GA.** The submodule moves to
  bundle v1.3.0 (`e374f05`: ScalarDB 3.20 with 206 concepts, Saga 3.20 with 15 — the new `guides/`
  and the CHANGELOG as release notes — ScalarDL 3.14 as latest; 2,370 concepts, 24 version lines).
  Every "not yet in the bundle" note written for 0.47.0 now cites the bundle concept instead:
  `rules/okf-knowledge-bundle.md` §2–§4 (supported lines, the Saga 3.20 entry points, the 2PC
  deprecation carried by the 3.20 `two-phase-commit-transactions.md`), `scalardb-edition-profiles`,
  `scalardb-saga-patterns`, `scalardb-2pc-patterns`, `scalardb-postgres-frontend-patterns`,
  `configuration-reference.md`, the 2PC code-pattern headers, `generate-scalardb-code` and the
  README. Still outside the bundle: ScalarDB Native JDBC and the standalone PostgreSQL frontend; the
  Cluster PostgreSQL wire protocol and its `scalar.db.postgres.*` keys exist in the bundle only in
  the 3.20 release notes, and the rules say so.

## [0.47.0] - 2026-10-31

### Added
- **Two rules for the ScalarDB 3.20 access paths.** `rules/scalardb-native-jdbc-patterns.md` digests
  ScalarDB Native JDBC 3.20.0 (Apache-2.0): a legacy SQL application keeps its native SQL on tables
  ScalarDB also manages, one database per connection, no ScalarDB call — URL per engine, the
  `scalar.db.native_jdbc.*` properties, the isolation-level agreement every ScalarDB application on
  the shared tables must keep, `40001` conflict handling, the statements refused with `0AN01`,
  `scalardb-native-tools` setup and grants. `rules/scalardb-postgres-frontend-patterns.md` digests
  the PostgreSQL wire protocol on ScalarDB Cluster 3.20 and the Apache-2.0 standalone
  `scalardb-postgres-frontend`: the two deployment forms, what is accepted-but-unenforced (`UNIQUE`,
  `CHECK`, `REFERENCES`, `FOR UPDATE`), what is refused, transaction and DDL caveats. Both are
  grounded on the upstream repositories because the OKF bundle has no 3.20 content yet.
- **Microservice Transaction API pattern.** `rules/scalardb-2pc-patterns.md` gains the
  `GlobalTransactionManager` / `GlobalTransaction` / `BranchTransaction` sequence (begin → pass the
  ID → `beginBranch` → CRUD → `end(SUCCESS|FAILURE)` → commit), its failure rules, and the three
  property files of the shared- and separated-cluster patterns; a new code pattern
  `skills/common/references/code-patterns/cluster-crud-microservice-tx.md` and an API section in
  `api-reference.md` carry it into code generation. `interface-matrix.md` adds the SQL Access Paths
  table (ScalarDB SQL / PostgreSQL wire protocol / Native JDBC); `configuration-reference.md` adds
  the Transaction Coordinator, participant, client and `scalar.db.postgres.*` keys.

### Changed
- **The application-driven 2PC interface is deprecated, and the toolkit says so.** The docs site
  states it is deprecated as of ScalarDB 3.19 and will be removed; 3.20 removed `join()` /
  `resume()`, the SQL `JOIN` / `SUSPEND` / `RESUME` statements and GraphQL's `@twoPhaseCommit`. The
  four-option ranking in `rules/scalardb-2pc-patterns.md`, the decision criteria of
  `design-scalardb`, `review-scalardb`, `design-microservices`, `select-scalardb-edition`,
  `define-requirements`, `generate-scalardb-code`, `scalardb:config` and `scalardb:migrate`, the
  three 2PC code-pattern headers, `api-error-standard.md`, the greenfield workflow and the
  development guides now name the Microservice Transaction API as the one-phase interface for
  transactions across services (the Transaction Coordinator drives 2PC underneath on separated
  clusters, with identical application code) and treat the 2PC interface as an ADR-recorded
  deviation. The earlier "not deprecated on 3.19" wording — true of the bundle's snapshot — is
  replaced by the lag note of `rules/okf-knowledge-bundle.md`.
- **ScalarDB Saga is GA.** `rules/scalardb-saga-patterns.md` is rewritten for 3.20.0 (2026-10-29):
  Consensus Commit required (the Cluster client-side manager is rejected), the
  `one_phase_commit.enabled` performance option kept distinct from the one-phase application
  interface, Java 25 for the embedded engine and server image, the 3.20 key names
  (`recovery.staleness_threshold_millis`, `recovery.escalation_grace_period_seconds`, admission
  control, `sync.max_wait_millis`, `scalar.db.saga.store.*`), the REST surface, saga-ID idempotency,
  `DB-SAGA-` codes and `--validate-config`. The alpha warnings in `rules/okf-knowledge-bundle.md`
  and the product fitness rule are gone; `/product:design-architecture`'s catalogue row now lists
  ScalarDB Saga among the five products it assesses.
- **Edition profiles know 3.20.** `rules/scalardb-edition-profiles.md` adds a "New in 3.20" table,
  the Apache-2.0 products beside the editions, the PostgreSQL wire protocol row (Enterprise, tier
  not stated upstream), the 3.20 version line and the 2026-11-26 end of 3.16's maintenance; the
  selection criteria route SQL tooling to the wire protocol and legacy SQL applications to Native
  JDBC. `scalardb-config-validation.md` adds the matched Coordinator key sets, the PostgreSQL keys,
  the Saga store requirement and the Native JDBC isolation agreement.

## [0.46.3] - 2026-10-31

### Changed
- **The ScalarDB SQL grammar has one owner.** `skills/common/references/sql-reference.md` holds the
  language facts and the vendored `skills/common/sql-migration/references/scalardb-grammar.md` holds
  only the conversion rules — rewrites, source-type mapping, key split, what cannot be converted,
  finding codes. The grammar restatements in the vendored file (the narrow-grammar bullets, the
  eleven-type list, the access-path table) are now pointers; the facts only it stated — columns and
  the five aggregates in the select list, a literal on every `WHERE` right-hand side, the
  `FROM`-table-only `WHERE` / `ORDER BY` under a JOIN, `GROUP BY` / `HAVING` rules, literal-only
  `UPDATE ... SET`, no `OFFSET` — move into `sql-reference.md`, checked against the bundle's 3.19
  grammar (SQL Limitations grows from 15 to 19). The divergence from upstream is recorded in
  `PROVENANCE.md` with the re-import rule; `architecture.md` and `/architect:design-sql-migration`
  name each file's role.

## [0.46.2] - 2026-10-31

### Changed
- **Each ScalarDB topic has one owner: the rule decides, the reference states the facts.** Three
  rule/reference pairs said the same things twice. `rules/scalardb-exception-handling.md` keeps
  what transaction code must do (catch order, rollback except for the unknown-status case, retry
  classes, the JDBC error-code rules, the 3.19 recovery and pause rules) and hands the complete
  catch-block patterns to `skills/common/references/exception-hierarchy.md`, which gains the
  `SqlSession` pattern. `rules/scalardb-config-validation.md` becomes the checks a properties file
  must pass — the backend's required set, closed value sets, the cluster-mode prefix and
  per-API keys, cross-partition scan, group commit versus 2PC — while every property and default
  lives in `configuration-reference.md`, which gains the 3.19 properties, `group_commit` and
  `write_set_logging`. `rules/scalardb-schema-design.md` keeps the key, index and event-store
  decisions and hands the data types, required fields, reserved words and coordinator commands to
  `schema-format.md`, whose duplicated design-guidelines section is gone. Each file opens by
  naming its counterpart's role; `/scalardb:config` and `docs/scalardb-development` (en/ja) say
  what each is now for.

## [0.46.1] - 2026-10-31

### Changed
- **`/architect:design-aggregate` is under the 500-line ceiling (579 → 318 lines), and the
  ceiling has no exemption left.** The three shapes that only Stage 6 and auto-mode step 5 use —
  the aggregate manifest with the field contracts `tools/lib/aggregate_manifest.py` enforces, the
  Domain Event Catalog with its contracts and the `.md` projection's frontmatter, and the
  per-aggregate document template — are `skills/design-aggregate/reference/` files those steps
  name. The body keeps what a reference file must not hide: the six stages, the seven
  well-formedness checks, and the judgment rules the validators cannot decide (a consumer is an
  asynchronous subscriber, orphan events are listed rather than dropped, the idempotency key is
  unique per event type and its value is the catalog's while the dedup rule is `design-api`'s).
  `tools/docs_consistency.test.py` drops the by-name exemption; `docs/skill-authoring.md` records
  the split as the pattern to follow.

## [0.46.0] - 2026-10-31

### Changed
- **One entry document, `AGENTS.md`, for every runtime.** Claude Code reads `AGENTS.md` by itself
  since v2.1.277, so the three hand-synchronised entry docs — `CLAUDE.md` (42 KB), `AGENTS.md`
  (18 KB) and `OMNIGENT.md` (21 KB), about 60 % of the last two restating each other — are now one
  runtime-neutral `AGENTS.md` (31 KB). Everything runtime-specific sits in its § Runtimes: how
  Claude Code, Codex and Omnigent each load the file, the command → file resolution, and one table
  translating the vocabulary skill bodies use (`Read` / `Write` / `AskUserQuestion` / `Agent(...)`
  / `Skill` / `model:` / the report hooks) into each runtime's means. `CLAUDE.md` is a stub whose
  only content is `@AGENTS.md`, so the file is read once on every Claude Code version and every
  **Project instructions** setting; `OMNIGENT.md` is removed and its pointers
  (`tools/omnigent/README.md`, `rules/open-questions.md` §8) go to `AGENTS.md`.
- **Codex's instruction budget is now a contract.** Codex reads `AGENTS.md` whole only up to
  `project_doc_max_bytes` (32 KiB by default) and truncates silently past it. The merged file
  stays under that, `tools/docs_consistency.test.py` fails when it grows past, and
  `docs/codex-usage` (en/ja) says how to raise the budget.
- The hand-kept table of every skill's model tier left `AGENTS.md`: the tier is data — the two
  dependency manifests and each SKILL.md's `model` — and the test now checks that the entry doc
  names those sources instead of that it repeats them (that table had drifted before, in 0.28.0).
- Boilerplate that restated a rule became a pointer to it: the output-language sentence in 27
  architect skills (`@rules/output-conventions.md`) and the knowledge-grounding paragraph in nine
  `/scalardb:*` skills (`@rules/okf-knowledge-bundle.md`). Twelve skills that cited `@`-paths
  without the `Shared files:` anchor gained it. `investigate-db-design` no longer names Codex.

### Added
- `docs/skill-authoring.md` (EN only): the measurements and history behind the skill rules that
  `AGENTS.md` now states in brief — where `allowed-tools`, `model` and `effort` take effect, the
  `name`-field alias, the `user_invocable` key that did nothing on 116 skills, the four-fold hook
  firing that `claim.sh` guards against.
- `tools/docs_consistency.test.py`: `CLAUDE.md` holds exactly the `@AGENTS.md` import and
  nothing else; `AGENTS.md` imports nothing, fits 32 KiB, and names both manifests; no tracked
  file points at the retired Omnigent entry doc.

## [0.45.1] - 2026-10-30

### Fixed
- **`/architect:explain` cited sources that do not cover the pattern.** Explaining `OrderService`
  showed that nine governing-file citations in `skills/explain/reference/pattern-catalog.md`
  named files that never mention the pattern. Every file existed, so nothing caught it, and the
  skill would have presented general knowledge as this toolkit's rule. Layered and DTO mapping now
  cite `design-implementation` (DTOs also `api-contract-fidelity`), API Gateway cites `design-api`,
  and TAM / SAM / SOM cites `research-landscape`. Repository and God service drop the files that
  never mention them. Transaction Script and the anemic domain model have no defining rule in this
  toolkit, so their rows say `—` and name where the project records them instead. Strangler Fig
  says which source pins behaviour and which only plans the stages.

### Added
- `skills/explain/pattern-catalog.test.py` checks that every governing file a catalogue row names
  contains that pattern's vocabulary, and that every row has such an expectation. Reverting the
  old rows makes it fail.

## [0.45.0] - 2026-10-30

### Added
- **`/architect:explain` — explain what the pipelines generated, and teach what underlies it.**
  A read-only skill for architect and product reports, generated code, UI mocks, the frontend or
  the project's own source. It gives an overview first: what the artifact is, where it sits in the
  product → architect → codegen chain, how its parts connect, one representative flow, the
  decisions behind it cited from ADRs and reports, and design-versus-code gaps stated as facts with
  no review verdict. On request it goes deeper:
  - terms, with the project's meaning beside the general one;
  - function walkthroughs, covering inputs, side effects, errors, transaction boundaries and the
    design element realised;
  - architecture and implementation patterns and product frameworks.

  Every statement is labelled Fact, Concept or Inference and cited as `path:line`. A pattern is
  named only when the signals in `skills/explain/reference/pattern-catalog.md` are present, and is
  explained per the repository rule that governs it. `--level` is taken from the request when the
  request states one ("I'm new to DDD" → `beginner`). `--save` keeps the explanation under
  `reports/explanations/`. When the user cannot be asked, the skill falls back to stated defaults.
  Commands: 116 → 117.
- Eval case `evals/triggers/explain` (3/3; `architect-start` stays 3/3).

### Documentation
- `docs/getting-started` (en/ja) describes what a `/architect:start` session looks like: most
  phases run in the background and the session resumes by itself, a phase's questions are asked
  before its dependents start, and a `build-report` warning has a stated meaning.
  `docs/analysis-mechanism_ja.md` names `review-synthesis.json` as the contract the executive
  summary reads.

### Note
- The skill descriptions now total 23,996 of the 24,000-character listing budget. The next skill
  added will need room made elsewhere.

## [0.44.4] - 2026-10-09

Both fixes come from one full interactive `/architect:start` run on `samples/ec-monolith`
(Claude Code v2.1.295): 23 phases completed, every sub-agent on its manifest model, no question
left `unasked`.

### Fixed
- **The report's executive summary could be built broken, with exit 0.** The run's first report
  showed Python dicts in the perspective-score table, `?` for several counts and "0 open questions"
  beside 52 recorded ones. `tools/build-report.py` reads `review-synthesis.json` and the Open
  Questions store by name, and neither writer was told the names. `review-synthesizer` now states
  the keys as a contract (`generated_at`, numeric `perspective_scores`, `gate_evaluation`, the
  count breakdown); `init-output` and `rules/open-questions.md` give the store's header row
  verbatim. The builder reads a store headed `OQ-###` as well as `ID`, shows an object-shaped score
  as its number, counts a severity nobody found as 0, and names missing keys in a warning that
  `/architect:report` passes on. The 0.44.0 full run had the same defect in part and it went
  unnoticed.
- **`/architect:start` and `/product:start --auto` said to keep phases in the foreground where an
  interactive session cannot.** On v2.1.295 the Agent tool of an interactive main session has no
  `run_in_background` parameter, and all 21 phase calls of the run were launched in the background.
  Both skills now say what to do then: end the turn, know nothing about a phase until its
  completion notice, resume without being asked.
- **`/architect:start` could start a phase before the questions it depends on were answered.**
  Three times in the run a dependent phase was launched first and the answers were patched into its
  output afterwards. The order is now stated: ask, write the answers in, then start what depends on
  the phase — the reviews' questions before `review-synthesizer`. Answers are substituted with the
  Edit tool, so the output hooks check the file.

## [0.44.3] - 2026-10-09

### Added
- **Getting started: running the pipeline from a script or CI.** What differs in a non-interactive
  run was written down nowhere: no phase can ask, and what it would have asked is recorded
  `unasked` for `/architect:start` to put to you later; you grant the permissions yourself; a
  spending cap can thin the last phases, and the run says which; a failed quality gate is a result,
  not an error. English and Japanese.

### Fixed
- **The mechanism guide described an earlier pipeline.** `docs/analysis-mechanism_ja.md` said five
  review perspectives where there are six (the API security review was missing from its table),
  said the hooks validate every write where the frontmatter check covers `reports/` inside a
  pipeline project only, and listed model tiers without the design phases. It now also says how the
  parallel reviews actually execute: phases as sub-agents on the manifest's model, three at a time,
  in the foreground.

## [0.44.2] - 2026-10-09

### Changed
- **GitLab CI/CD guidance: trust policies should not rest on paths alone.** The vendored
  Kubernetes/Terraform bundle's `delivery/gitlab-cicd.md` was re-verified against GitLab's ID token
  documentation and gains two points. Pair path-based claims (`sub`, `project_path`) with
  `project_id` and `namespace_id` where the cloud provider supports them, because IDs survive a
  group or project rename. And in a merge request pipeline `project_id`, `project_path` and `ref`
  are the source project's; the project running the job is `job_project_id` / `job_project_path`
  (GitLab 18.4 and later). `foundation/helm.md` was re-verified against the Helm 4.3.0 edition of
  Using Helm and is unchanged. No document awaits re-verification.
- **A pipeline short of budget says what it left out.** Under a spending cap the orchestrator may
  finish with a cheaper method — a review phase scoring its dimensions itself instead of spawning
  independent reviewers — rather than stop with the report unwritten. `/architect:pipeline` now
  states what goes with that: the affected phases are named under `warnings` in
  `work/pipeline-progress.json` and in the final message, with the command that redoes them at
  full method. No phase, declared output or validator is dropped for cost.

### Verified
- **0.44.0 on a full run, start to finish.** `/architect:pipeline` on `samples/ec-monolith` in one
  non-interactive run: 23 of 23 phases on their assigned model, no call sent to the background, no
  parallel group over three phases, no call refused for the concurrency limit, and
  `reports/review/quality-review.md` written by its own phase.

## [0.44.1] - 2026-10-09

### Fixed
- **The Oracle AQ guide showed a trigger being split, which the skill says not to do.** The AQ
  migration skill and the prompt that loads it say one original trigger becomes one replacement
  trigger on the same event. The reference guide the same sub-agent reads converted
  `UPDATE OF job_id, department_id` into two column-specific triggers and said to consider
  splitting. Its example is now one trigger on the original event, calling the enqueue procedure
  once with the old and new value of each column.
- **Three reasons added in 0.43.3 said more than their sources do.** The instructions are
  unchanged; the text explaining them is corrected. ScalarDB SQL was said to be unable to run
  complex JOINs: it runs them, partition by partition, and lacks subqueries and window functions.
  A poison message rolled back was said to be redelivered again and again: it is redelivered until
  `max_retries` is spent, then moved to the exception queue. The reason given for not splitting an
  AQ trigger was an inference and is removed.

## [0.44.0] - 2026-10-09

### Added
- **Nine commands run their own script without a permission prompt.** The status dashboards
  (`report-status`, `product:report-status`, `report-backlog-status`, `report-token-cost`), the two
  report builders (`report`, `product:report`), `update-knowledge`, `infra:start` and
  `investigate-db-design` declare `allowed-tools` for the one bundled script each exists to run —
  that script and nothing wider; `investigate-db-design` is allowed the `design` subcommand of the
  investigator and not `live`. Measured on Claude Code v2.1.294, this holds when you type the
  command. It does not hold reliably when a model invokes the skill, so a pipeline run from a
  script still takes its permissions from whoever starts it. Skills that connect to a database,
  generate code or fetch from the network keep asking.

### Changed
- **The Oracle AQ migration skill is under 500 lines.** Its three Java class templates and the
  usage text the report carries are reference files that the sub-agent's prompt lists to read; the
  `ExceptionClassifier` code, which the body repeated verbatim from the exception-handling
  reference, is kept there only. Every exception rule stays in the body. With the three routers
  split in 0.43.3, `design-aggregate` is the one skill over the ceiling, kept whole on purpose.

## [0.43.3] - 2026-10-09

### Fixed
- **Six parallel reviews asked for more sub-agents than Claude Code runs at once.** Claude Code
  runs at most 20 sub-agents at a time and counts the ones a phase spawns; the six review phases
  spawn three or four reviewers each, 27 in all. Seven calls were refused, and four reviews scored
  some dimensions themselves instead of independently. `/architect:pipeline`, `/architect:start`
  and `/product:start` now start at most three phases of a parallel group at a time, and a phase
  that is refused a call anyway does that part itself and says so. The review group takes longer.
- **The report's quality review could not be written by the phase that produces it.** Claude Code
  refuses a sub-agent's write of a Markdown file whose name starts with `report`, `summary` or
  `findings`, and every pipeline phase is a sub-agent. `review-report` wrote
  `reports/review/report-quality-review.md`, so the orchestrator saved it from the returned text on
  every run.

### Changed
- **`review-report` writes `reports/review/quality-review.md`.** The consolidated report still
  renders a project that has the file under its old name, `report-quality-review.md`.
- **Instructions in the migration skills give their reason instead of capitals.** About 70 lines,
  such as "You MUST follow these steps exactly in order. Do NOT skip any step.", are plain
  statements with the reason — each step produces what a later one reads. No instruction is removed.
- **The three migration routers are under 500 lines.** `migrate-oracle`, `migrate-mysql` and
  `migrate-postgresql` hand the `databases.env` template and the final summary format to reference
  files that the step using them reads. Every step, question and stop condition stays in the body.

### Verified
- **The 0.43.2 fix, on the real review group.** No phase and none of its reviewers went to the
  background, none returned before its output was written, and the orchestrator resumed nothing.

## [0.43.2] - 2026-10-09

### Fixed
- **A pipeline run from a script or CI could lose phases.** Found by running the real
  `/architect:pipeline` to the end on `samples/ec-monolith` under `claude -p`. Since 0.43.0 every
  phase is a sub-agent, and in a non-interactive run two things went wrong. Phase calls issued
  together were launched in the background, and a background sub-agent still running ten minutes
  after the turn ends is stopped — a `design-api` phase was cut off mid-run. One level down, four
  of six review phases launched their own sub-agents in the background, ended without waiting, and
  returned with nothing written; the orchestrator had to resume them. `/architect:pipeline`,
  `/architect:start` and `/product:start` now pass `run_in_background: false` on every phase call
  and tell the phase to do the same for its own sub-agents and not to finish until they have
  returned. Interactive sessions were not affected.

### Changed
- **Skills call the sub-agent tool `Agent`.** Claude Code renamed `Task` to `Agent` in v2.1.63 and
  keeps the old name only as an alias. 26 skills, the shared pattern library and the Codex and
  omnigent entry documents use the current name; a test rejects the old one. No behaviour change.
- **Developing this repository loads a third of the context it did.** `CLAUDE.md` said rules are
  read on demand and then `@`-imported eight files in passing: about 120 KB per session, now about
  39 KB. The imports are plain paths, and the per-suite table is `docs/test-suites.md`. A new test
  suite gets its row there; a test fails one the table does not name. This affects contributors,
  not plugin users.

### Verified
- **The model assignment of 0.43.0, on a full run.** All 24 phases ran on the model the manifest
  assigns — `report` on haiku, the judgement phases on opus, the rest on sonnet — with the session
  itself on sonnet; the review phases' own sub-agents ran at their parent's tier; hooks reported
  once per tool call.

## [0.43.1] - 2026-10-08

### Fixed
- **A request to move a database to ScalarDB reached `/architect:start` about half the time.** The
  behavioural evals showed it: for "we run two legacy systems on Oracle and MySQL — move them to
  ScalarDB", Claude chose the general orchestrator in roughly half the runs, because both
  descriptions answered to "legacy". `start` now says what it is for and points database migration
  at `migrate-database`, whose description leads with moving an existing database. 18 of 18 runs
  reach the right skill after the change.

### Added
- **An eval case for every plugin, run against the plugin as installed.** `claude plugin eval`
  cannot load a plugin defined only as a marketplace entry — pointed at this repository it loads
  one plugin with the wrong prefix and no product or infra skill, pointed at an installed plugin it
  loads none. `tools/eval-plugin.sh <architect|scalardb|product|infra>` stages the plugin as
  Claude Code builds it at install time and runs its cases, with skills invoked as
  `<plugin>:<skill>`. `product-start` and `infra-start` join the four existing cases.
- **README: what to do when many skills are installed.** Measured with `/skill-doctor` on a machine
  with about 300 skills: 54 of this toolkit's 95 listed skills were listed by name only, their
  description dropped by the listing budget — shortening the descriptions in 0.43.0 keeps the
  toolkit within the budget on its own, not alongside everything else. The README says how to see
  it and how to raise the budget.

## [0.43.0] - 2026-10-08

An audit against the current Claude Code documentation (v2.1.293–294), and what it found. Several
of these change behaviour — read **Changed** before upgrading.

### Fixed
- **Each hook ran once per enabled plugin.** The four plugins share one source directory, so
  Claude Code registered `hooks/hooks.json` four times: one file written was validated four times
  and returned four identical errors to the model. A marker keyed on the tool call's id now lets
  one copy do the work (`hooks/claim.sh`); with no id, or nowhere to write the marker, every copy
  runs as before.
- **The model a skill is assigned is now the model it runs on.** Measured, the per-skill `model`
  took effect only when the user typed that skill's command. A phase run by an orchestrator ran on
  the orchestrator's sonnet, and a sub-agent ran on the user's default — the ledger of real runs
  showed no phase on its assigned lower tier, and the opus phases under an orchestrator on sonnet.
  - Every sub-agent call a skill spells out (54 in 15 skills) names its `model`.
  - `/architect:pipeline` runs every phase as a sub-agent on the manifest's model.
  - `/architect:start` and `/product:start` declare `model: inherit`; see **Changed**.
- **Skill descriptions were being dropped from the listing.** The 116 descriptions totalled 45,384
  characters against a listing budget of 1% of the context window. They now total 23,573 (longest
  298); the invocation signature moved to `argument-hint` and a `**Usage:**` line in the body.
- **`user_invocable: true` was not a key Claude Code reads** (the key is `user-invocable`, and it
  only opts out). Removed from all skills.
- **`@rules/…` paths in a skill body are not imports.** Each skill that cites one now opens by
  saying the path is relative to `${CLAUDE_PLUGIN_ROOT}`, not to the project being worked on.
- **Hook matchers named tools that no longer exist** (`MultiEdit`, `Task`). They now name `Write`,
  `Edit` and `Agent`.

### Changed
- **`/architect:pipeline` no longer asks the user anything.** A phase in a sub-agent cannot; what
  it would have asked is recorded `unasked` in `work/context.md` § Open Questions with the options
  it would have offered. `/architect:start` is the orchestrator for a run that should stop and ask.
- **`/architect:start` and `/product:start` run on the session's model**, not on sonnet.
  Dialogue-driven phases run inline on it — the orchestrators suggest `/model opus` when the
  session is smaller. `/architect:start` sends every other phase to a sub-agent on its manifest
  model and then asks the user what that phase could not; `/product:start --auto` does the same
  for all of its phases. A sonnet or haiku session therefore runs the opus-assigned phases on
  opus, which costs more than before.
- **The frontmatter validator acts only in a pipeline project** — one with
  `work/pipeline-progress.json` at or above the written file. The plugins are enabled per user,
  and an unrelated repository with a `reports/` directory was getting a blocking error for every
  Markdown file written there. The Mermaid validator still checks any Markdown file, and both
  scripts still validate whatever file they are given on the command line.
- **`investigate-db-design`, `investigate-db-live` and `revise-knowledge` are reached only as
  `/architect:<name>`.** They carried a `name` in their frontmatter, which on a plugin skill also
  registers the bare command; with eight names shared between plugins that alias cannot be given
  to every skill, so no skill has it.
- **The token-usage recorder runs in the background** after a tool call, and the frontmatter
  validator is started only for files under `reports/`.

### Added
- **CI validates against Claude Code itself**: `claude plugin validate --strict` over the manifest
  and `skills/`, with a pinned version.
- **Behavioural evals** (`evals/`, `claude plugin eval`): does a request in a user's own words
  reach the right entry point. On demand, not in CI — a run needs a credential and costs money.
- **Four contract suites**: `hooks/hooks.test.py`, `skills/common/subagent-model.test.py`,
  `evals/evals.test.py`, and a frontmatter section in `tools/docs_consistency.test.py` (only keys
  Claude Code reads, description length and listing total, no `name`).

## [0.42.1] - 2026-09-28

### Fixed
- **A cited page that stops answering is no longer silent.** The k8s-tf upstream collector kept an
  unreachable page's previous entry indefinitely, so a removed page (HTTP 404) never put the
  documents citing it up for re-verification. The state now records `failing_since` and
  `last_error`. A page failing for a week or more (two weekly runs in a row) lists its documents
  until it answers again or the source is replaced. A newly cited page that never answered is
  recorded rather than dropped, and the report shows since when each page has been failing.

### Changed
- **The weekly k8s-tf refresh no longer opens a pull request for context-only releases.** 16 of
  the 29 release feeds state no version the bundle makes; they only fill the report's release
  table. A new release there alone (three did in the week to 2026-09-28) made the state "change"
  and opened a pull request nearly every Monday, with nothing for a reviewer to do. Such weeks now
  count as quiet; those rows are refreshed with the next change that matters. A feed added or
  removed, a stated feed moving, and a page starting to fail still count.
- **`/infra:*` now carries the bundle's freshness list.** The weekly refresh listed documents
  awaiting re-verification, but `/infra:start` checked only `stale_after`, so a design or review
  could cite a document the refresh had flagged without saying so.
  - `tools/update-okf-bundle.sh status --bundle=k8s-tf` prints the freshness list: documents past
    `stale_after` and documents awaiting re-verification with their reasons, dated.
  - The router passes the list to `/infra:design`, `/infra:implement` and `/infra:review`.
  - Each mode skill says when a claim rests on a listed document, and why. Design also lists the
    decision as an open question. Implement resolves versions from the registry, not the
    document. Review checks the official source before assigning a severity.
  - `skills/infra/infra-contract.test.py` guards this (45 checks).

## [0.42.0] - 2026-09-28

### Added
- **The k8s-tf bundle (`knowledge/okf-k8s-tf/`) is kept current from its public upstream.** Its
  origin repository is gone, so its upstream is now the official documentation each document cites.
  - `tools/refresh-okf-k8s-tf.py` collects every cited public page (49) and 29 release feeds.
    - The page text is held locally in the git-ignored `knowledge/okf-k8s-tf-upstream/pages/`.
    - `state.json` and `REPORT.md` record per page a content hash, per technology the latest
      stable release beside the version the bundle states, and the documents awaiting
      re-verification (`pending`).
    - The two private repositories behind the observed tier are never fetched.
  - `.github/workflows/refresh-okf-k8s-tf.yml` runs it every Monday 23:00 JST with no model and no
    API key. It rewrites only a redirected source that moved to a new address, and opens one pull
    request when anything moved.
  - `/architect:revise-knowledge` (opus, run on demand) re-verifies the pending documents against
    the fresh pages. It revises design guidance, version and lifecycle notes and open questions,
    and never the observed tier. 116 commands.
  - `tools/lib/okf_upstream.test.py` guards the collector offline (81 checks).
- A document is listed for re-verification when:
  - a cited page changed after `verified.at`;
  - a cited page redirects to a different page;
  - a stated version fell a level further behind (patch / minor / major);
  - a stated cycle reached end of life;
  - `stale_after` passed.
  Re-verifying moves `verified.at`, which clears it.

### Changed
- **The first re-verification of the k8s-tf bundle.** No observed-implementation statement changed.
  - `security/kyverno.md`: legacy policies are officially deprecated in v1.19 (Aug 2026) and
    removed in v1.20 (**Nov 2026, estimated**), including Policy, CleanupPolicy and the legacy
    PolicyException. `stale_after` is now 2026-11-01.
  - `foundation/kubernetes.md`: the removed security overview page is replaced by
    *Cloud Native Security and Kubernetes*.
  - `delivery/docker-cosign.md`, `foundation/terraform.md` and `architecture/technology-stack.md`
    list, as open questions, how far the stated versions are behind the latest stable releases.
    These include Docker 27 (EOL), Cosign 2.6.1 (v3 changes its defaults) and 6 Terraform
    providers a major or more behind.
- `/architect:update-knowledge --latest --bundle=k8s-tf` runs the collector instead of cloning.
- `rules/okf-k8s-tf-bundle.md` names the two paths by which the bundle changes: the weekly
  workflow and the skill.
- `stale_after` dates are no longer pinned in the rule.

## [0.41.2] - 2026-09-15

### Fixed
- **Golden check diffs no longer assume Oracle.** `GoldenCheck` labelled every difference `oracle=` /
  `java=`, whichever database produced the golden data. Diffs now read `expected=` / `actual=`, and the
  summary line names the source recorded in `golden.json` (for example
  `PASS 3 rows (expected from postgres)`). `golden.py capture` records the manifest's source dialect.
  The upstream fix (wfukatsu/sql-migration#5) was merged by hand around the local parameter
  extension. The NUL separator in `GoldenCheck.rowKey` is now an escape sequence, so the source file
  is text again.

### Changed
- Documentation for golden verification of parameterised reads:
  - `references/app-side-notes.md`: `run(tables, params)`, NULL ordering per source, the diff labels.
  - Architect input requirements: rendering confirmation and the built module.
  - `samples/sql-migration-shop/README.md`: the verified renderings.

## [0.41.1] - 2026-09-15

### Fixed
- **Golden verification of JPQL, dynamic and parameterised reads.** `/architect:verify-sql-migration`
  captured golden results by running the inventory text as written, so a JPQL statement, dynamic SQL
  (`${column}`) or a statement with bind parameters failed on the source database. None of the
  sample's application-side reads could be proven. `golden.py capture` now refuses such a statement
  and accepts a rendering the user confirmed: `--query`, one concrete SELECT in the source dialect
  checked with sqlglot, and `--param NAME=VALUE` values for its `:name` markers. Only the markers the
  query uses are bound, through the driver's placeholder style. `golden.json` records the rendering
  and the parameters. A verified rendering proves that variant only.
- **Parameters reach the application-side query.** `AppSideQuery` gains `run(tables, params)`, a
  default method delegating to `run(tables)`, and `GoldenCheck` passes golden.json's `params`. This
  extends the vendored runtime locally, as recorded in `PROVENANCE.md`.
  `/architect:implement-sql-migration` generates the two-argument skeleton for a read that has binds
  or `${...}` substitutions.
- `skills/common/sql-migration/references/operations.md` documented `golden.py` flags that never
  existed (`--setup`, `--tables`, `--golden`, `--impl`); it now shows the real capture and check
  commands.

### Verified
- On a disposable PostgreSQL 18.6 container, golden checks verified the sample's SQM-010 (JPQL
  rendered as SQL), SQM-012 (`${column}` = a nullable column, ordered) and SQM-015 (both dynamic
  branches with bound values). A mutation that sorts NULLs first failed the check.

## [0.41.0] - 2026-09-15

### Added
- **`/architect:design-sql-migration` — one route per SQL statement, decided from the analysis.**
  Moving existing SQL to ScalarDB used to stop at a prose impact assessment. The new skill builds an
  inventory of every statement: DDL and view/routine bodies re-read through the evidence lines of an
  explicitly selected investigation run, application SQL (MyBatis XML, JDBC strings, Spring and JPA
  `@Query`, SQL resources) and user SQL files. It runs the vendored converter over the inventory and
  records one route per statement in the migration manifest (`SQM-###`): `schema`, `scalardb_sql`,
  `core_api`, `plan`, `app_side`, `redesign` or `retire`. Routes are bound to the converter's verdict
  and gated by the edition (ScalarDB SQL requires Enterprise Premium). Dynamic SQL is flagged and
  never routed automatically without the user's confirmation, and calls static reading cannot
  resolve are counted. Literals are masked in reports and full text is re-extracted from the source,
  which raises `StaleEvidence` when the source changed.
- **`/architect:implement-sql-migration` — the migration module, generated from the manifest alone.**
  A Gradle module under `generated/sql-migration/<namespace>/` with ScalarDB SQL, `schema.json`,
  execution plans (ScalarDB fetches plus an H2 residual query), Core API statements, and
  application-side queries with disabled golden tests. Write skeletons take an injected
  `LongSupplier` and `Clock` and roll back except on `UnknownTransactionStatusException`. An offline
  gate refuses on converter drift, a stale source, an invalid manifest, missing versions, a plan
  without a namespace or a foreign output directory; every plan must pass
  `residual-runner validate`.
- **`/architect:verify-sql-migration` — the routes proven on data.** It runs only when explicitly
  invoked. A golden check compares application-side code with results captured once from the source
  database, and an optional differential test compares the source database with ScalarDB on
  disposable containers. Production and unstated environments are refused, credentials come only
  from environment references, and evidence carries no row values. `verified` is written back only
  for what was actually compared; everything else records `skipped` with its reason.
- **Vendored converter and runtime** (`skills/common/sql-migration/`): a copy of
  [wfukatsu/sql-migration](https://github.com/wfukatsu/sql-migration), translated to English, with
  `PROVENANCE.md` recording the upstream commit, what was removed and changed, and the re-import
  procedure. The converter runs on sqlglot 30.18.0, now pinned in `requirements.txt`; the Java
  runtime on ScalarDB 3.19.1, H2 2.5.250, Gson 2.14.0 and slf4j-simple 2.0.18.
- **`rules/sql-migration.md` and its validator.** `tools/lib/sql_migration_manifest.py` enforces the
  contract: every statement decided once, routes consistent with converter status, DDL, JPQL and
  edition, per-route payloads, keys against `schema.json`, evidence lines that still exist,
  verification states with method and evidence.
- **`samples/sql-migration-shop/`** — 16 statements across PostgreSQL DDL, MyBatis, JDBC, JPA and a
  batch SQL file, with an answer key.

### Changed
- `/architect:migrate-database` points at the new chain for application SQL.
- Catalogues, counts (115 commands, extension tier 24), AGENTS.md, OMNIGENT.md, input requirements
  and CLAUDE.md include the three skills.

### Verified
- 35/35 contract suites; the vendored runtime's 37 Java tests.
- The sample end to end in Auto Mode: validator, `gradle build` of the generated module and
  `residual-runner validate` on every plan, with every route matching the answer key.
- A differential test on a disposable PostgreSQL 18.6 container through the Core API: one plan
  verified, ten statements skipped with their reasons. Golden capture against a real source
  database and the ScalarDB SQL (JDBC) path, which needs ScalarDB Cluster and a license, are not yet
  verified.
- Four problems in the vendored code were reported upstream (wfukatsu/sql-migration#1–#4), fixed
  there and re-imported where they apply.

## [0.40.0] - 2026-09-15

### Added
- **`/architect:investigate-db-design` — an existing database's declared design, from DDL alone.**
  Reading a schema used to happen only as the first step of a ScalarDB migration. The new
  standalone skill reads DDL and text schema exports without connecting, through a bounded offline
  reader that never executes its input. The reader handles the Oracle, PostgreSQL and MySQL dialect
  differences (quoted identifiers, dollar quoting, `DELIMITER`, PL/SQL blocks, executable comments)
  and the shapes dump tools emit: pg_dump's `ALTER TABLE ONLY ... ADD CONSTRAINT`,
  `CREATE INDEX ... USING` and session statements; mysqldump's inline `KEY` / `UNIQUE KEY`;
  DBMS_METADATA's `EDITIONABLE` blocks. Every object cites its file hash and line range. Literals,
  comments, default and check expressions and definition bodies are withheld. The skill adds an
  evidence-backed `design-review.md` on top of the generated inventory, report and ER diagram.
- **`/architect:investigate-db-live` — catalogs and existing statistics over an authorized
  connection.** It runs only when explicitly invoked (`disable-model-invocation`). Queries are
  fixed, bound, schema-scoped single SELECTs from the repository registry, run on read-only
  sessions with a row limit, a per-query deadline and a collection budget. Credentials come only
  from environment references or Wallets, and TLS is verified by default. A product, version and
  catalog probe must match before collection. A compatible product (Aurora, YugabyteDB, MariaDB,
  TiDB) is fatal, never a fallback to another adapter. Statistics keep their unit, their semantics
  (estimate / measured / cumulative), their granularity (PostgreSQL partitions are
  `partition`, never tables) and their update/reset times. A null is never turned into a zero.
- **One contract for both modes** (`skills/common/database-investigation/`): `contract.md`,
  `inventory.schema.json`, an explicit adapter registry and a shared core.
  - Eight collection statuses keep empty, permission denied, disabled, unsupported, timeout and
    error apart, and each statement or query records its most severe outcome.
  - Policy withholding is listed in `withheld` and is never counted as a coverage gap.
  - Exit codes: 0 complete automated subset, 2 partial, 1 fatal.
  - Oracle, PostgreSQL and MySQL adapters ship as `adapter.json` plus one module each. A fourth
    adapter loads without core edits.
  - `rules/database-investigation.md` states the evidence, scope and credential rules.
- **Four offline suites and a real-engine harness.** `skills/common/database-investigation/tests/`
  covers DDL reading, live collection through a fake port, the registry and probe contract, and
  the CLI. `tests/integration.py` is an explicit run against disposable containers, not part of
  the runner. It passed on PostgreSQL 18.6, MySQL 8.4.11 and Oracle Free 23.26.3.

### Changed
- `/architect:analyze-data-model` accepts an explicitly selected database investigation run as
  optional input. It keeps design declarations and live observations apart and never picks the
  latest run silently.
- Catalogues, counts (112 commands), AGENTS.md, OMNIGENT.md, input requirements and CLAUDE.md
  include the two skills. They are standalone utilities, not pipeline phases.

## [0.39.0] - 2026-09-11

### Added
- **`/architect:analyze-ui` — the existing UI as evidence.** The legacy path read the backend only:
  no skill inventoried screens, so a system with hundreds of JSPs reached the redesign with its
  screens, their inputs and outputs, its UI-only role checks and the business rules buried in
  scriptlets and jQuery all invisible. The new optional phase runs after `investigate` and before
  `analyze`, reads the route map before the templates, extracts screens in parallel batches, and
  writes one canonical inventory (`ui-inventory.json`): every screen with its INPUT — fields,
  controls, validation and whether it runs on the client, the server or both — its OUTPUT, its
  actions with where the user lands and what they send, whole-screen and item-level role guards,
  view-layer logic, language, images and color pairs; every component with variants, states, usage
  and hand-built duplicates; every feature as the actions sharing a command; and the **tasks** users
  walk, the unit efficiency is measured in. An as-is W3C DTCG token file keeps near-identical values
  apart so the fragmentation shows and `/product:design-system --import` takes it as is. The four
  views (screen catalog with the transition diagram and screen-to-code map, features and tasks,
  components, design-system extract) are rendered by `tools/lib/ui_views.py`, never re-authored.
  `UIS-`/`UIC-`/`UIF-` are registered prefixes; `rules/ui-analysis.md` states what counts, detection
  per UI technology, the shape and ten well-formedness rules, and `tools/lib/ui_inventory.py`
  enforces them — including that every cited source line exists in the analysed code.
- **`/architect:evaluate-ux` — a UX index whose judgement is fenced.** Five axes (Nielsen heuristics
  30%, WCAG 2.2 accessibility 25%, task efficiency 20%, consistency 15%, navigation 10%) combine into
  a UXI with half-open bands. Every count, ratio and contrast value comes from `tools/lib/ui_metrics.py`.
  Every finding names a defect from a fixed vocabulary that decides its axis, criterion and default
  severity, so one defect is filed once; each axis score is bounded by a metric cap (never below 3)
  and by its own findings' severity (a critical finding caps it at 2). Five sub-agents write their
  results, the parent merges and computes the index, and `tools/lib/ux_evaluation.py` fails an
  evaluation whose metrics differ from a recomputation, whose scores leave either fence, whose
  locations disagree, or whose runtime evidence is not a capture of the finding's own screen. Every defect the
  metrics measure must be filed, and only where they measure it; the parent verifies each finding
  against its source before scoring; security facts and view-layer logic are compiled into a routed
  list (`ux_evaluation.py --routed`) rather than scored. Static
  expert review is the default and says so; `--base-url` adds screenshots, accessibility checks,
  target sizes and submitted-form states per screen, with per-role sessions that are deleted after
  the run.
- **Wiring.** `investigate` reports a Presentation Layer section that decides whether the UI phases
  run; `analyze` takes role guards, labels and screens as evidence for the actor matrix, the
  ubiquitous language and a screen column in the domain-code mapping; `integrate-evaluations` adds a
  UX track; `define-requirements` records `UIF-` as the upstream of legacy `FR-`s; `start` offers
  the two phases after `investigate`, and `pipeline` runs them statically under `--auto` or records
  them skipped when there is no UI. `samples/legacy-ui-shop/` is a runnable JSP + jQuery shop with
  21 planted UI defects, their answer key, and a committed reference set (`expected-reports/`)
  whose test requires every planted defect to be found and every view to be exactly what
  `ui_views.py` renders.

## [0.38.2] - 2026-09-10

### Fixed
- **`/product:report` no longer ships a report whose every Mermaid diagram is a syntax error.**
  The skill described the HTML but named no tool, so a run converted the Markdown with pandoc,
  which wraps a Mermaid fence as `<pre class="mermaid"><code>…</code></pre>`; Mermaid's
  `startOnLoad` reads `innerHTML`, so the `<code>` tag became diagram text and all ten diagrams
  of a real project failed with "No diagram type detected". `tools/build-report.py` — the
  generator behind `/architect:report`, which already emits `<pre class="mermaid">` with the
  escaped source and nothing else — now renders the product tree too: both skills pass
  `--layout` explicitly, and without it the tool detects the layout from the tree — architect
  as soon as any architect directory exists, since a project handed off from product to
  architect holds both trees and its consolidated report is the architect one; product when
  only `reports/00_core` / `01_ux` / `02_spec` / `03_domain` do (`--lang` overrides the project
  language). The product output is `reports/report/full-report.html`, sections
  are `core` / `ux` / `spec` / `domain` / `quality` / `adaptation` / `other` / `review` with
  documents in the pipeline order of `skills/product/common/skill-dependencies.yaml`, HTML
  mocks and figures are listed by name rather than embedded, and the report opens with "Key
  Assumptions & Validation Status" built from the gate in `pipeline-progress.json`, the open
  `ASM-` rows of `assumptions.md` and `validation-plan.md` verbatim, the `TBD` /
  `TBD-assumption` placeholders per document with the `OQ-` they cite (prose only — a `TBD`
  quoted in a code fence or inline code is not a placeholder), and the Open Questions store
  grouped by status with owners (the store is now parsed by its header, so the 8-column shape
  yields owners and the 4-column shape still counts, and a decorated status cell such as
  `**deferred**` still reads as its status word). An assumptions document that splits its
  `ASM-` rows into one table per category is read in full. Section anchors are reserved so a
  document named `summary.md` or `review.md` no longer collides with its section. The skill is
  rewritten as "built by a tool, not authored", `tools/build_report.test.py` gains the product
  contract plus an explicit "no `<code>` inside a Mermaid block" assertion for both layouts,
  and `/architect:review-report` now scans `<pre class="mermaid">` — the element the tool
  actually emits — instead of a `<div class="mermaid">` that never existed, treating a
  `<code>` wrapper as a major error.
- **Outbound adapters are now part of `generate-api-code`'s contract.** The first run that emitted
  the order-service API layer produced zero adapters for the three outbound ports and satisfied every
  acceptance criterion, which is how the service came up with no `PlaceOrderUseCase` bean (VER-117).
  The skill now requires every port method to land in the contract map's new `outbound` ledger
  (`rules/api-contract-fidelity.md` §4 — `calls` / `unbound` / `unmapped`), states the reverse of
  the missing-specification rule (a `required` callee property the port cannot supply makes the
  method `unbound`, throwing and citing its Open Question, never fed an invented value), honours
  the callee's `security` scheme from `security-design.md` or raises the question, applies the
  per-operation retry budget as `operation-contracts.md` states it, and tests each adapter with
  `MockRestServiceServer`.

## [0.38.1] - 2026-08-30

### Fixed
- **`--layering=clean` after its first real run on `ec-monolith` (order-service).** The
  specification, the API layer, the interactors, the contract tests and the conformance check all
  came out (unit 140 / integration 28 / acceptance 30 / contract 42 green apart from the design
  contradictions the run surfaced), and 27 places where the skills left the clean style to the
  generator's judgment are now stated: `execute(<Op>InputData)` as the boundary method,
  `void present(<Op>OutputData)` with a request-scoped presenter, domain-free data records with
  the domain → `OutputData` copy moved to the interactor (two mapper halves, two owners), use cases
  without an `operationId` (saga / recovery / workers) having no output boundary, shared
  collaborators allowed in `usecase/` and the transaction-opening rule stated by package rather than
  class suffix, participant operations joining rather than opening, exception types the handler
  branches on living in `usecase/`, the component scan covering `api/`, the behaviour-visible
  consequence of a presenter with no business judgment, and — the biggest gap — a style switch on an
  already-generated service described as the migration it is, with `generate-scalardb-code`
  repairing JaCoCo, ArchUnit and the scan. `generate-api-code` now starts the context after
  compiling (a Boot 4 / Jackson 3 property key had left a compiling application unable to start),
  boxes `required` scalars so `@NotNull` can fire, and keeps schema key names on collision;
  `generate-contract-tests` adds the one-boundary-one-interactor and single-presenter ArchUnit
  rules, pins `api-contract-map.json` into the test tree, allows a separate `contractTest` source
  set when JUnit platforms collide, fixes its duplicated step number, and reports a red suite as a
  completed run with causes; `verify-implementation` checks the clean dependency rule and the
  component scan itself, records where the inherited contract map disagreed with the code, and names
  a delegate's missing inputs.

## [0.38.0] - 2026-08-29

### Added
- **`/architect:design-implementation --layering=ddd|clean`.** `clean` records Clean Architecture
  vocabulary for the application layer — one Use Case (input boundary) + Interactor per
  `operationId`, `InputData` / `OutputData` records, an output boundary and a Presenter under
  `api/presenter/`, the `usecase/` package in place of `application/`. The choice is written once as
  `layering_style` in the frontmatter of `api-layer-spec.md` (seeded by `options.layering_style`) and
  read from there by `generate-api-code`, `generate-graphql-code`, `generate-scalardb-code`,
  `generate-contract-tests` (ArchUnit: controllers bound to boundaries, interactors never importing
  `api/` or `infrastructure/`, presenters importing no domain type), `generate-acceptance-tests`
  and `verify-implementation` — no generator takes a flag of its own. Repository ports keep their
  DDD name and domain ownership under both styles, since the aggregate manifest, the Fakes and the
  coverage / mutation thresholds are keyed on them. Documented in `docs/ddd-coverage.md`.

### Changed
- **AI code quality gate: what the second `order-service` gate run taught.** A `major` finding without
  a recorded owner and decision keeps the verdict at FAIL rather than CONDITIONAL; SAST evidence is
  files *and* rules scanned, with 0 files reported as `not-configured` (the usual cause: a
  git-ignored tree scanned without `--no-git-ignore`); the mutation report's timestamp is the proof
  it re-ran, equivalent mutants are re-read from the current run and their acceptance is a recorded
  decision; coverage aggregated over several test tasks is reported per layer against the §6 budget;
  and two dependency-scanner traps are named — classifier-suffixed jar versions Trivy compares
  without the suffix, and transitive findings cleared by a looked-up `constraints` pin, never by
  suppressing the advisory.

## [0.37.2] - 2026-08-29

### Changed
- **Documentation brought in line with the TDD workflow and the test skills.** `docs/getting-started`
  (en/ja) gains the characterization step on the legacy path, what gate stages 2 and 4 hold the
  scaffold to, and the delivery path described as test-driven (walking-skeleton Issue, the
  `test:` → `feat:` → `refactor:` series, Fakes and injected `Clock`, reproduce-first fixes);
  README's delivery paragraph says the same; `docs/architect-input-requirements` (en/ja) lists a
  runnable legacy system — or a test-only datasource substitution — as an input for
  characterization tests; `docs/scalardb-development` (en/ja) documents the scaffold's test tree;
  OMNIGENT's quality-gate section names the stage 2/4 tasks and the clean-build rule; the
  skill-reference rows for `export-backlog`, `implement-backlog` and `review-issue` describe the
  current behaviour.

## [0.37.1] - 2026-08-29

What the first real run of the v0.37.0 test skills on the `ec-monolith` sample taught. The run
itself worked — `order-service` generated with unit 99/99, `integrationTest` 21/21 over an
in-process ScalarDB, PIT 96 %, 32 characterization fixtures pinning 6/6 entry points of the legacy
order module, 30/30 Gherkin scenarios bound — and the gate returned FAIL for the right reasons:
two acceptance scenarios red because three design artefacts disagree on one rejection slug, and
a transitive CRITICAL CVE. The fixes below are to the skills, not to the sample.

### Fixed
- **`generate-characterization-tests`.** A test-only environment substitution (an H2 profile when
  the `docker-compose` database is absent) is not a modification of the system — allowed, with its
  boundary reported; the recording mechanism is now specified (`-Precord` mode, two runs, a
  mask-derivation script); non-determinism inside a string is normalized at observation time
  under a named rule; a defective outer seam is pinned together with the next one in; defects
  with no `DEBT-` id get `@ObservedDefect("CHAR-…")` and a follow-up; the standalone output root
  is defined.
- **`generate-scalardb-code`.** The blind-write scenario is `Put` / `Insert` — `Update` on an
  unread record performs an implicit read and commits on 3.19; a multi-service `TX-` is tested
  for this service's part with Fake participants asserting the binding; Cluster transaction
  propagation is named as unproven by the SQLite backend; the run summary has a path; outbound
  ports and Fakes are this skill's, the HTTP client adapters are `generate-api-code`'s (new
  Outbound Clients section there).
- **`generate-acceptance-tests`.** `@SelectPackages` rather than the classpath-resource selector
  the engine warns against; `@wip` goes on the pinned copy only; the three red cases are kept
  apart — not implemented (`@wip`), unobservable at the chosen driver (`@wip` + `PendingException`),
  contradicted by the code (a finding, never `@wip`); the `RULE-` / `EX-` criterion is conditional
  on an example map; the driver default follows the contract map; fixtures are fixed builders
  with arbitrary-supplied defaults; the coverage report is per service; features another service
  owns are reported out of scope.
- **Quality gate / `verify-implementation`.** Every gate command runs from a clean build state —
  an UP-TO-DATE Gradle task exited 0 having run 0 tests; `trivy fs` on the fat jar scanned 0
  packages, so dependency scanning without OSV-Scanner uses Trivy `rootfs` over the extracted
  libs; an equivalent mutant is recorded as such only with evidence; a stage-4 red caused by the
  design contradicting itself stays FAIL and goes to the design for a decision; stages 5–6 put
  tool identifiers (CVE ids) in `blocking`; an absent API layer makes the contract map's unmapped
  operations `info`, not criticals; the project's package coverage rule decides while per-file
  figures are reported; the test-first record is `not-applicable` without a work item.
- `.gitignore` covers `graphify-out/`.

## [0.37.0] - 2026-08-29

A second pass over the toolkit with test-driven development as the premise, closing what the
v0.36.0 rules declared but did not connect, and the areas they did not reach.

### Added
- **Transaction-scenario integration suite.** `generate-scalardb-code` now emits one `*IT` per
  `TX-` entry — happy path, OCC conflict, blind write, 2PC failure and saga compensation where the
  design uses them, indeterminate commit — over an in-process SQLite-backed ScalarDB, with an
  `integrationTest` task (`failOnNoMatchingTests`), so stage 4 of the quality gate has a suite
  behind it instead of a permanent `not-configured`. `samples/scalardb-transaction-tests/` is
  the reference shape.
- **`/architect:generate-acceptance-tests`.** Cucumber-JVM step definitions for the Gherkin
  scenarios in `reports/07_test-specs/bdd-scenarios/` (`RULE-` / `EX-` tag bound), an `api` or
  `application` driver over the Fakes with a fixed `Clock`, `@wip` on scenarios whose item has not
  landed (excluded from pass/fail, counted), an `acceptanceTest` task and
  `reports/07_test-specs/acceptance-test-coverage.md` — the ATDD outer loop of
  `rules/tdd-workflow.md` §3 made executable. Twenty-first extension-tier skill (108 commands).
- **Suite policies.** `rules/tdd-workflow.md` §6: a runtime budget per layer (unit ≤ 60 s,
  contract ≤ 3 min, integration / acceptance / characterization ≤ 10 min — over budget is a
  `major` with the slowest ten named), tests per layer reported, a flaky-test quarantine
  (`@Tag("flaky")`, counted and aged, `major` after 14 days, automatic retry never enabled on a
  gate task) and ubiquitous-language test naming; the gate records all of it, and
  `review-consistency`'s terminology dimension checks test and scenario names against the glossary.
- **Tests in `/scalardb:*` and `/product:generate-frontend`.** `scaffold` lays out `src/test/`
  (repository port + `InMemory*Repository` Fake, unit test, `ScalarDbTestBackend`, `*IT`) and the
  `integrationTest` task; `build-app` writes each operation's tests before its service code;
  `review-code` gains a Tests item (real engine, OCC / blind write, testable without a database,
  weakened tests). `generate-frontend` emits Vitest + Testing Library tests over composed stories,
  page routing tests, a Playwright story-flow smoke and `vitest.config.ts` thresholds.

### Changed
- **`review-issue` reproduces before fixing.** Every behavioural blocker gets a
  `test: reproduce <blocker>` commit shown failing before its `fix:` commit; non-behavioural
  blockers say why they skipped it.
- **`export-backlog` emits the walking skeleton.** One `walking-skeleton` Issue per new service,
  first in its Sub-Epic, cited by every sibling as its prerequisite.
- **Characterization gate connected.** `implement-backlog` records the `characterizationTest`
  baseline before a transformation-step item starts (red baseline → stop and generate the net);
  stage 4 of the gate and `verify-implementation` run it after, and a fixture edited in between is
  a decision on the Issue.
- **`docs/ddd-coverage(.ja).md`.** The three remaining △/× TDD rows are ◎; rows added for the
  integration suite, reproduce-first fixes and frontend tests.

## [0.36.0] - 2026-08-29

Closes the gap a DDD × TDD review of the toolkit found: the tests it generated were exhaustive
but nothing made them *drive* the code, nothing measured whether they would fail if the code were
wrong, and nothing pinned a legacy module before a transformation step touched it.

### Added
- **`rules/tdd-workflow.md`.** Merge-bound code is written test-first as a Red → Green → Refactor
  commit series per unit (`test:` naming the tests that failed, `feat:`, `refactor:` editing no
  test), verifiable from the branch log; the ATDD outer loop (Gherkin scenario, else contract test,
  else invariant example) and the walking skeleton; the structure that makes test-first possible —
  one in-memory Fake per repository port, injected `Clock` / id generator, transactions opened by
  the application service; the exemptions; and what the gate records. `implement-backlog` Steps
  4/5/7 and its acceptance criteria follow it, `design-implementation` specifies the testability
  constraints, `generate-scalardb-code` emits the Fakes under `**/fakes/`, and
  `generate-contract-tests` adds the ArchUnit rules (no `now()` / `randomUUID()` in the domain).
- **Test quality in the quality gate.** Stage 2 of `rules/ai-code-quality-gate.md` now measures
  line/branch coverage of the changed files (JaCoCo, 90/80 on `domain/` + `application/`, 70
  elsewhere), the mutation score of the touched domain packages (PIT, 80 % — and one surviving
  mutant on an invariant-enforcing or guard line fails the stage by name), and the test-first
  record per unit (reported, never thresholded). The gate JSON carries `coverage`, `mutation` and
  `test_first`; `options.quality_gate` overrides the thresholds per project;
  `verify-implementation`, the CI workflow `generate-infra-code` emits and the build files
  `generate-scalardb-code` writes are wired to the new tasks.
- **`/architect:generate-characterization-tests`.** Golden-master tests recorded from the
  *running* legacy system — a seam inventory per module, fixtures whose every value the code
  produced (a second run finds and masks non-determinism), `@KnownDefect(DEBT-xx)` markers that
  pin a bug without blessing it, and `reports/07_test-specs/characterization-test-coverage.md` by
  entry point. `design-microservices` now requires every transformation-plan step to name its
  characterization gate. Registered as the twentieth extension-tier skill (107 commands).
- **`docs/ddd-coverage.md` § Test-driven development.** The TDD practices with their status, and
  the gaps that remain visible as rows: suite runtime budget, flaky-test policy, test naming from
  the ubiquitous language.

## [0.35.1] - 2026-08-29

### Fixed
- **CI.** The contracts workflow installs `requirements.txt` before running the suites;
  `tools/build_report.test.py` needs `markdown` and `pyyaml` and failed on the runner while
  passing locally, so v0.35.0 was tagged against a red run.

## [0.35.0] - 2026-08-29

What the first full pass over the sample project after v0.34 surfaced — `design-implementation`,
`generate-test-specs`, a `review-consistency` re-run, `review-synthesizer`, `report` and
`review-report` — and what it changed in the toolkit.

### Added
- **`tools/build-report.py`.** `/architect:report` no longer re-authors `full-report.html` by hand
  on every run: the consolidated HTML report is built by a tool — one article per source document
  with stable ids, phase sections for `before/`, `01`–`04`, `06_implementation`, `07_test-specs`
  (Gherkin `.feature` files as code) and `review/`, an executive summary from
  `review-synthesis.json` and the Open Questions store (or a clean "review not yet run" state),
  Mermaid inlined from the docs-site `node_modules` (cache, then CDN fallback), bilingual chrome
  from `options.output_language`, a single page `h1` with documents at `h3` and their bodies
  from `h4`. `tools/build_report.test.py` guards the rendering contract (35 checks); the report
  skill's Input Sources table gained the two new directories.

### Fixed
- **Body H1 in generated documents.** The `design-aggregate` and `design-state-machine` templates
  and the `api-style-decisions.md` projection repeated the frontmatter title as a body `#`,
  against `rules/output-conventions.md` (nine documents per project — review-consistency
  CON-110). The templates and `tools/lib/api_style_decisions.py` drop it, the committed reference
  set is regenerated, and `reference-set.test.py` asserts that bodies start at `##`.
- **Docs site.** Gherkin `.feature` files under `reports/07_test-specs/bdd-scenarios/` render as
  code pages instead of being copied to `public/` as static files.

## [0.34.1] - 2026-08-29

Two `blume validate` findings from the first run of `tools/docs-site.sh` over a full report set.

### Fixed
- **Docs site.** A section-number anchor in a report link (`scalardb-schema.md#9.5` — the shape
  `rules/architecture-decision-records.md` allows in `upstream`) is not a Blume heading slug and
  produced a broken link on every ADR provenance line; a purely numeric anchor now resolves to the
  page. Nested report directories (`adr/`, `aggregates/`, `state-machines/`, …) get distinct
  sidebar orders instead of all falling back to alphabetical, and a directory that has its own
  index page is labelled by that page's title so the sidebar and the page agree.

## [0.34.0] - 2026-08-29

### Added
- **Report documentation site.** `tools/docs-site.sh` serves a project's `reports/` tree as a
  local, searchable documentation site on [Blume](https://useblume.dev) (Astro; Node ≥ 22.12):
  one page per report with Mermaid rendered, the OpenAPI / AsyncAPI specs mounted as Blume's API
  reference (`/api/<service>`, `/events/<name>`), the consolidated `full-report.html` served
  as-is, and a landing page built from `work/pipeline-progress.json` (options, every phase with
  its status and links to its outputs). `sync`, `dev` (re-syncs as `reports/` changes), `build`,
  `preview`, `validate` (internal links), `clean`. Nothing in `reports/` is modified: the site is
  a stage rebuilt on every run, and every generated directory under `tools/docs-site/` is
  git-ignored.
- `tools/docs-site/sync_reports.py` — the conversion: reports become MDX (Blume renders Mermaid
  only in `.mdx`); `{…}` and a bare `<` outside code are escaped; numeric phase prefixes are
  dropped from routes (`01_analysis/x.md` → `/analysis/x`) so cross-report links can be
  rewritten; links to project files the site cannot serve (`samples/…`, `work/context.md`)
  become plain text; each report's own frontmatter is kept under a declared `nexus` key (Blume
  rejects unknown keys and its built-in `id` / `status` collide with the ADR shape); top-level
  directories are sidebar groups in pipeline order, pages inside follow the manifest's
  declared-output order.
- `docs/docs-site.md` (+ `_ja`), with pointers from README, `docs/getting-started` and CLAUDE.md.

## [0.33.4] - 2026-08-29

Gaps the first end-to-end runs of `/architect:design-state-machine --auto` (STM-002 / STM-003 and
the `STM-` write-back) and `/architect:design-scalardb` (ADRs, CQRS / ES section) surfaced.

### Fixed
- **State modeling.** Business-keyed aggregates decide their creation column explicitly (`ignore`
  or `reject`); a create-then-confirm factory is two events; a guard that reads another aggregate
  names it; protocol-misuse cells are 500 + alert, not a 409 problem type; the transaction design
  wins over the aggregate manifest's `consistency` and the disagreement is a review finding; the
  auto-mode `OQ-` is minted only for aggregates with defaulted cells; machines carry their own
  `mode`; `STM-` nodes cite their `AGG-` node; the write-back scope in the aggregate document is
  stated.
- **ScalarDB design.** The backend *product* is this skill's ADR, version / HA are
  `design-infrastructure`'s; under `--auto` on the legacy path the CQRS row is decided from access
  paths, marked assumed, and carries an `unasked` `OQ-`; the cross-reference lint is fixed in this
  run's files only; the CQRS section is appended without renumbering; an outbox declared as a
  history store is retained, not deleted.
- **Open Questions under parallel skills.** IDs are allocated at the moment of writing after a
  re-read, and re-checked after the run's last write — the later writer renumbers. A band answer
  leaves the number open as a new entry that cites the answered one.
- **`proposed` ADRs** are defined: a decision that must be recorded while its `OQ-` is open,
  naming what promotes it.

## [0.33.3] - 2026-08-29

### Fixed
- **`review-consistency` after its first run with the new validators.** The file list now includes
  the machine-readable artifacts (`.json`, `asyncapi/*.yaml`) and `work/traceability.json`; the
  three Task prompts carry a `<VALIDATOR_OUTPUT>` block and the result a `validators` object; the
  ADR checks are split — record shape to Task A, graph-side (`upstream` ids resolve, nodes carry
  `sources`, prose decisions have records) to Task B; "already tracked in Open Items" downgrades
  uniformly to minor; an `orphan_events` entry counts as catalogued for the AsyncAPI check; the
  nine Canvas parts are named; finding text follows `output_language`; the registry stamp is
  stated, including clearing the previous run's `completed_at` on re-run.

## [0.33.2] - 2026-08-29

Gaps the first end-to-end runs of `/architect:design-api` (AsyncAPI from the catalog) and
`/architect:redesign` (opening the ADR log from scratch) surfaced.

### Fixed
- **`design-api` and the catalog.** An orphan event that already has a channel is kept and
  reported, never dropped (a §8 breaking change); constraints are the contract's own, the catalog
  gives names; a field the catalog lacks stays `deprecated` and is removed per contract-fidelity
  §8; idempotency-key ownership is one-directional — the value is the catalog's, the dedup rule is
  the contract's; cross-reference findings in another skill's files are reported, not blocking;
  `grpc/` is emitted only when adopted; the canonical validator is named.
- **The ADR rule, again.** `decided_at` is when the decision was taken; an answered `OQ-` is a
  valid driver; anchors are free text and unresolved; the index carries standard frontmatter with
  the last regenerator as `skill`; a record's frontmatter is the rule's shape, stated as the one
  exception in `rules/output-conventions.md`; numbers are never re-minted; the four appending
  skills defer the `upstream` instruction to the rule instead of restating it wrongly.
- **`redesign`.** The Canvas `Name` falls back to `BC-n` on the legacy path; aggregate boundaries
  are `design-aggregate`'s decision and get no ADR from `redesign`.

## [0.33.1] - 2026-08-29

Gaps the first end-to-end run of `/architect:design-aggregate --auto` with the Domain Event
Catalog (the `ec-monolith` sample) surfaced in the skill itself.

### Fixed
- **The catalog can now name its own relationship.** `published-language` joins the consumer
  `relationship` vocabulary — the catalog is defined as the context map's Published Language, yet
  the map's "OHS/PL" edges could only be recorded as `open-host-service`.
- **A synchronous reply is not a consumer.** The scope rule now says a consumer is an asynchronous
  subscriber; a context reading an event as the reply to its own command keeps the event
  `internal`, and `api-style-decisions.json` / `asyncapi/` win over design prose when they
  disagree. Candidate contexts (an open `OQ-` on the `CTX-`) may consume, flagged
  `candidate: true`.
- **Orphan events are listed, not dropped.** An event the design names that no modeled aggregate
  declares goes into `orphan_events` (name + the document that names it); the validator rejects
  an orphan an aggregate does declare.
- **Auto mode takes the consistency class from `scalardb-transaction.md` when it exists** instead
  of defaulting every command to `local` and opening an `OQ-` per aggregate — the two passages
  contradicted each other.
- **ADR gaps from the first `design-microservices` run.** A legacy-path record whose drivers are
  all reports carries them as `sources` on the graph node (empty `upstream`, like physical-only
  nodes); `upstream` paths may be a review `.json` and carry a `#anchor` in any script; the
  "typical records" table is illustrative and the skill that decides first writes the record; a
  contradiction with another skill's design document is a Consequence and a `review-consistency`
  finding, not an edit; a colliding idempotency key already fixed by `asyncapi/` is kept and
  recorded as an Open Item; the catalog `.md` names its completer in `completed_by`;
  `design-microservices` gains ADR outputs and Completion Criteria.
- `also_writes` is stated to be the `local` case only; re-runs update existing `AGG-` nodes in
  place; the idempotency key must be unique per event type (a `review-risk` finding the skill
  used to copy over); the catalog `.md` has a frontmatter template; completion criteria renumbered.

## [0.33.0] - 2026-08-29

The DDD document-set check of 2026-08-29 (issues #32–#35): the four gaps between "the toolkit
covers every DDD technique" and "a reader can see the complete document set".

### Added
- **Architecture Decision Records** (#32). `reports/03_design/adr/adr-NNN-<slug>.md` + `index.md`,
  MADR-shaped with a machine-readable frontmatter. `redesign` opens the log and registers the
  `ADR-` prefix; `design-microservices`, `design-scalardb` / `design-data-layer` and `design-api`
  append under the same additive contract as `NFR-` — allocate `max + 1` over the graph, never
  rewrite another skill's record, supersede instead. Every record cites a non-empty `upstream`
  (a decision that cites nothing is a preference). `rules/architecture-decision-records.md` is the
  contract, `tools/lib/adr_records.py` the validator (24-check suite), `review-consistency` runs
  it. `ADR-` nodes are `type: decision` in `work/traceability.json`. On the legacy path, where
  no node exists yet, `upstream` cites the report that states the finding as a `reports/` path.
- **`shared_outputs` in the architect manifest.** An artefact one phase writes and later phases
  append to (the ADR log, the domain event catalog) is declared as `shared_outputs` on every
  writer: known to the docs and the dashboard, but neither counted toward a phase's bar nor read
  as its `last_write` — so a later append never marks the first writer's dependents stale, and a
  project completed before the artefact existed does not drop below full.
- **Domain Event Catalog — the context map's Published Language** (#33).
  `reports/03_design/domain-event-catalog.json` + `.md`: every event the aggregates declare, its
  publisher, the contexts that consume it across which context-map relationship, and the delivery
  contract (guarantee, idempotency key, version, evolution) a consumer may rely on. Derived from
  the aggregate manifest and `context-map.md` — no new dialogue. `design-aggregate` writes it,
  `design-microservices` completes the consumer side once the service split is known (whichever
  runs second finishes it, as with the `STM-` link), and `design-api`'s `asyncapi/` is now emitted
  from it rather than re-derived. `tools/lib/domain_event_catalog.py` validates it (35-check
  suite): one publisher per event that really declares it, every declared event catalogued,
  consumers that are declared contexts other than the publisher's, a delivery contract on every
  published event. `review-consistency` runs it.
- **User Story Map in `define-features`** (#34). `feature-list.md` now carries the map — journey
  stages as backbone, `FEAT-` as stories, MoSCoW bands as release slices, Must as the walking
  skeleton — as a second view of the consolidated features, deciding nothing new.

- **A committed reference DDD document set** (#35). `samples/ec-monolith/expected-reports/` holds
  what the DDD-relevant skills produce on the sample — ubiquitous language, Bounded Context
  Canvases, context map, four ADRs, four aggregates with their manifest, the domain event
  catalog, the Order state machine with its full matrix, the ScalarDB transaction design, a
  domain story and an example map — outside the git-ignored `reports/` tree, so the document set
  can be seen rather than inferred. `samples/ec-monolith/reference-set.test.py` stages it as a
  project, runs the four manifest validators and both output hooks, and keeps it in step with
  `docs/ddd-coverage.md` in both directions.

### Changed
- **`docs/ddd-coverage.md` takes a position on its three △ rows** (#34). User Story Mapping is ○
  (above). Event Modeling and Impact Mapping move to *Deliberately not implemented* with the
  reason: their content is already the manifests, the catalog and the traceability graph, and a
  timeline or impact rendering would be another view with no validator of its own. The △ status
  no longer appears in the table.

## [0.32.2] - 2026-08-28

Three gaps the first end-to-end run of `/architect:design-aggregate --auto` (the `ec-monolith`
sample — `Order`, `StockItem`, `Reservation`, `Payment`, fifteen invariants) surfaced in the
skill itself.

### Fixed
- **A two-aggregate write inside one service is `local`, and says so.** `rules/aggregate-design.md`
  §4 classified every two-aggregate write `distributed` or `saga`; a counter and the detail rows it
  summarises (`StockItem` + `Reservation`) are one ACID transaction on one datastore. §4 now names
  three cases; the command declares the second aggregate in `also_writes`, the validator checks it
  names another aggregate of the manifest (never itself), and the document template carries the
  owner and the reconciliation.
- **One event, one publishing aggregate.** Two aggregates declaring the same event name is now a
  violation — the non-owner's command emits `none`. The sample had `InventoryReserved` on both
  Inventory aggregates.
- **The `STM-` link is recorded by whichever skill runs second.** When a machine for the root
  already exists, `design-aggregate --auto` fills `state_machine` itself instead of leaving it for
  a write-back that only runs when `design-state-machine` follows.

## [0.32.1] - 2026-08-28

Six findings from reviewing 0.32.0 — all of them a promise written on one side of a contract and
not on the other.

### Fixed
- `review-data-integrity` now reads the Read Model / CQRS / Event Sourcing table and reports an
  absent aggregate as undecided, as `design-data-layer` already claimed it did.
- `map-domains` writes the Domain Vision Statement's `VIS-` into the `upstream` of every `Core`
  `CTX-`, so the edge `adapt-change` and `/product:review` rely on actually exists in the graph;
  `/product:review` flags a `Core` with no `VIS-` upstream.
- `/product:review` checks the Bounded Context Canvas (all nine parts; a `CTX-` redrawn on a rerun
  is a recorded decision), as the Canvas section said it did.
- `design-scalardb` / `design-data-layer` list `reports/04_quality/nfr.md` as an optional
  prerequisite with the pure-architect fallback stated, instead of naming it only in the body.
- The DDD-coverage artifact check counts only SKILL.md, manifests and the output tree as
  declarations — a rule discussing a path no longer makes it "declared".
- `generate-test-specs` no longer lists `generate-scalardb-code` twice in Related Skills.

## [0.32.0] - 2026-08-28

### Added
- **Read Model, CQRS and Event Sourcing decision per aggregate** (#27). `design-scalardb` and
  `design-data-layer` record one row per aggregate — read model, CQRS, event sourcing, the named
  reason, the stated cost — with *neither* as the default; `review-scalardb` reads an absent row as
  undecided. `rules/scalardb-schema-design.md` gains the Event Store pattern (event table keyed by
  aggregate id and sequence as the OCC scope, snapshots every N, idempotent projections).
- **Bounded Context Canvas** (#28). Every context in product's `bounded-contexts.md` and architect's
  `bounded-contexts-redesign.md` is written in the same nine-part Canvas, so a `CTX-` can be compared
  part by part across the handoff; `review-consistency` checks completeness and id continuity.
- **Domain Vision Statement** (#30). `define-vision` writes one paragraph naming the core domain
  with its own `VIS-`; `map-domains` cites it as the upstream of every `Core` classification and
  raises a Core the statement did not name as a finding.
- **`docs/ddd-coverage.md`** (+ `_ja`) (#31). The DDD technique coverage table, kept in the repo;
  `tools/docs_consistency.test.py` asserts it names only registered commands and declared
  artifact paths, and that both languages list the same commands and rows.
- **Property-based tests from aggregate invariants** (#29). `generate-test-specs` specifies, per
  invariant in `aggregate-manifest.json`, the positive and negative example tests and one
  property-based test — an arbitrary per value object honouring its validation rule, the aggregate
  generator composed from them, every `violated_by` command applied, and *invariant holds or
  command rejected* as the only two outcomes — in `reports/07_test-specs/property-test-specs.md`.
  `generate-scalardb-code` emits them as jqwik properties under `src/test/java/**/domain/`, driving
  the root, with jqwik pinned through the version lookup like every other dependency. Quality-gate
  stage 2 now requires every declared invariant to have a property test and records
  covered / declared plus the case count per property; `verify-implementation --gate` joins the
  two and fails the stage on an uncovered invariant.

## [0.31.0] - 2026-08-28

Three additions closing the gap a DDD-technique coverage review found on the *front* of the
pipeline: the tactical model between bounded contexts and the schema, the concrete examples
between a feature and its tests, and the collaborative walk that finds boundaries when the
artifacts cannot.

### Added
- **`/architect:design-aggregate`** (#24). A new optional design phase between `redesign` and
  `design-state-machine`: per aggregate, the root, interior entities, value objects, invariants each
  with a concrete example on both branches, commands with actor / consistency class / emitted
  event, factory, specifications and one repository per root — emitted as
  `reports/03_design/aggregates/aggregate-manifest.json` (`AGG-` IDs). `rules/aggregate-design.md`
  states what earns an aggregate, the seven well-formedness rules and the one-command /
  one-aggregate / one-transaction contract; `tools/lib/aggregate_manifest.py` asserts the rules and
  `aggregate_manifest.test.py` guards the validator (32 checks). `design-state-machine` takes the
  aggregate list as its Stage 1 candidates; `design-scalardb` / `design-data-layer`, `design-api`,
  `design-implementation`, `generate-test-specs`, `review-consistency` and `report` consume the
  manifest.
- **`/product:example-map`** (#25). Example Mapping per feature, between `define-features` and the
  Gherkin: the business rules (`RULE-`), one concrete example per rule on each side of its boundary
  (`EX-`), and the questions the session could not settle as `OQ-` entries in the shared store.
  `rules/product/example-mapping.md` carries the four cards, the harvesting sources and the session
  discipline. `generate-test-specs` turns `RULE-`/`EX-` into `Rule:`/`Scenario:` blocks,
  `export-backlog` into acceptance criteria, `design-aggregate` into invariant candidates,
  `define-requirements` into the FR's acceptance criteria. In the `ux-to-spec` and `full` profiles.
- **`--mode=event-storming`** (#26) on `/product:map-domains` (Big Picture: the event timeline,
  pivotal events as boundary candidates, hotspots as `OQ-`, the session recorded in
  `event-timeline.md`) and on both `create-domain-story` skills (Process Modeling: event / command /
  actor / read model / policy per step, written as a Process Model section). The mode changes how
  the model is found, not what is written — same artifacts, same `CTX-`/`STORY-` IDs, no second
  registry. `rules/product/event-storming.md`; refused under `--auto`.

### Changed
- 106 registered commands (was 104); architect core pipeline 27 phases, product 28 skills.
- **An optional dependency that never ran does not block.** `design-state-machine` now depends on
  `design-aggregate` (ordering and invalidation), and `tools/lib/pipeline_status_data.py` no longer
  reports a phase as waiting on an optional upstream that is still `pending` — it blocks while
  running or after failing, and a rerun still marks the consumer stale. `/architect:pipeline`
  states the same rule.
- The two design-manifest validators share `tools/lib/manifest_common.py` (document check, size
  cap, consistency vocabulary, load/report envelope) instead of carrying copies.

## [0.30.2] - 2026-08-28

Two gaps the first real run of `/architect:design-state-machine` (the `ec-monolith` sample, `Order`
aggregate, seven stages end to end) surfaced in the skill itself.

### Added
- **Creation events are modeled.** The command that brings the aggregate into being (`place`,
  `open`, `register`) is an event with a guard and an actor but no `from` state: a failed guard
  means *no aggregate*, not a cancelled one, and the only way it reaches an existing aggregate is a
  redelivery of the same request — so its whole matrix column is decided by the API's idempotency
  contract (`ignore` where the operation replays, never `allow`). `rules/state-modeling.md` §2
  states it, Stage 3 looks the contract up before asking, and the document template carries the
  `[*]` row.
- **The contention table.** Stage 5 now builds one row per pair of transitions different actors can
  fire against one aggregate — orchestrator vs. recovery worker, request path vs. sweeper, two
  clients on one key — naming who wins and what the loser does, resolved from the transaction design
  first and asked only where it is silent. The template prints it; the rule (§5) says a pair with no
  row is a race nobody designed.

## [0.30.1] - 2026-08-27

Four findings from reviewing 0.30.0 the day it shipped. One would have failed at runtime; the
other three were contradictions between what the prose said and what the validator enforced.

### Fixed
- **The state-machine validator is resolved from the plugin root.** `design-state-machine` and
  `review-consistency` invoked it as `python3 tools/lib/state_machine_manifest.py` — a path that
  exists in this repository and nowhere a user actually runs the skill. Both now use
  `${CLAUDE_PLUGIN_ROOT}/tools/lib/…`, like every other tool-wrapping skill. The contract tests run
  repository-relative and so could not have caught it.
- **Rule 5 no longer claims a guard's else branch "is a matrix cell".** It cannot be: the matrix
  has one cell per `(state, event)` and that cell is `allow`, because the event *is* legal there —
  the guard chooses between outcomes, not between legal and illegal. The else branch lives on the
  transition (`else`), which is what the validator already enforced.
- **A transition's `idempotency` is now `ignore` | `reject`, and means one thing.** `allow` was
  accepted and meant nothing: a committed transition firing again is the `(to, event)` matrix cell's
  decision, never the transition's. The field is the verdict for a **redelivery of the same request**
  (same key, retried message) — return the original outcome, or report the key reuse.
  `rules/state-modeling.md` §4 states the distinction; the validator refuses `allow`.
- **`/architect:pipeline` no longer calls `analyze-data-model` dialogue-driven.** It has no dialogue
  mode and no `--auto`. Optional means skippable without failing the run; only `create-domain-story`
  and `design-state-machine` take `--auto`.

### Changed
- The manifest field contract documents `states[].kind` and `matrix[].response`, which the validator
  and the Markdown template already used.

## [0.30.0] - 2026-08-27

One skill, and the wiring that makes it worth having: state transition modeling, added where the
design pipeline was already deciding lifecycles implicitly. **103 slash commands → 104.**

### Added
- **`/architect:design-state-machine` (opus) — state transition modeling.** An optional design
  phase that builds, through facilitated dialogue, the model a prose design never states precisely:
  for each aggregate with a lifecycle, its states and their invariants, the events and guarded
  transitions between them, and the **full state × event matrix** — every remaining combination
  decided as `reject`, `ignore` or `defer` rather than left blank for the runtime to decide. Every
  transition carries an actor, a consistency class (`local` / `distributed` / `saga`) and an
  idempotency verdict, because a transition is a transaction and a guard evaluated outside it is a
  race with a comment. `--auto` derives the models from existing reports for automated runs,
  marking each cell it had to assume. Registered in the manifest as an optional phase after
  `redesign`, minting `STM-` traceability nodes.
- **`rules/state-modeling.md`** — the method the skill facilitates: what earns a state machine (and
  what does not), the five element types, the seven well-formedness rules, the four matrix
  verdicts, the concurrency contract under optimistic concurrency control, compensations as real
  states rather than a rewind, timeouts as sweeper-fired transitions, the state column and the
  transition history, and what each downstream skill takes from the model.
- **`tools/lib/state_machine_manifest.py` + its test suite (29 checks).**
  `reports/03_design/state-machines/state-machine-manifest.json` is the canonical model and the
  Markdown its projection, so the seven rules are machine-checked rather than trusted to prose: one
  initial state, every state reachable, no undeclared dead end, no two transitions sharing
  `(state, event)` without stated and distinct guards, every guard declaring its else branch, an
  actor and a consistency class on every transition, and a matrix with no undecided cell and none
  contradicting a transition. Each test case is a model that reads perfectly well and is wrong.

### Changed
- **The model feeds the phases that were already deciding these things implicitly.**
  `design-scalardb` and `design-data-layer` take the state column, its OCC scope, the history store
  and the per-transition consistency class; `design-api` turns transitions into operations,
  `reject` cells into registered problem types and `ignore` cells into the idempotency contract;
  `generate-test-specs` gains a State Transition Coverage section that makes coverage measurable
  (every `allow` fires, every guard is exercised on both branches, every `reject` returns the
  contracted error, every `ignore` replays cleanly); `review-consistency` runs the validator and
  reviews whether the design documents still agree with the model, and checks state and event names
  against the ubiquitous language.
- **`/architect:start` offers state transition modeling** after `redesign`, alongside the Domain
  Story question, and skips it explicitly — saying so — when no aggregate shows evidence of a
  lifecycle. `/architect:pipeline` now states how it treats `optional: true` phases at all: run
  them non-interactively, or record them `skipped` with the reason rather than emitting a document
  derived from nothing.

## [0.29.0] - 2026-08-19

A new plugin: **infra**, the fourth. It brings the multi-cloud infrastructure agent — and its
knowledge bundle — into this repository from the standalone `infra-design` plugin, translated to
the repository's conventions and wired into the contract tests. The corpus goes from 99 slash
commands to 103.

### Added
- **`infra` plugin — four commands.** `/infra:start` (sonnet) is triage: it resolves the knowledge
  bundle, checks document freshness, fixes the target environment and cloud, then routes to
  `/infra:design` (opus), `/infra:implement` (sonnet) or `/infra:review` (opus) with those four
  facts already settled, so the mode skill never re-asks them. Skills are nested under
  `skills/infra/`, the way product skills are.
- **The `okf-k8s-tf` knowledge bundle, vendored at `knowledge/okf-k8s-tf/`** — 23 OKF v0.2
  documents covering Terraform, Kubernetes, Helm, Kustomize, Argo CD, GitLab CI/CD, Docker+Cosign,
  Vault, External Secrets, Prometheus/Grafana and Kyverno. It is vendored rather than a submodule
  because its origin repository was **deleted**: there is no remote, and the copy here is the
  source of record. `knowledge/OKF-K8S-TF-PROVENANCE.md` records the chain of custody and the two
  commits the bundle's "observed implementation" tier is scoped to.
- **`rules/okf-k8s-tf-bundle.md`** — the protocol for using it: resolution order, the topic map,
  the three tiers that must stay separate in any output (observed implementation = fact, design
  guidance = recommendation with a source, open question = unresolved), citation form,
  `stale_after` freshness, and source precedence. `security/kyverno.md` expires earlier than the
  rest because Kyverno v1.20 plans to remove `kyverno.io/v1 ClusterPolicy`.
- **`rules/infra/environments.md` and `rules/infra/multi-cloud.md`** — the two premises the skills
  enforce rather than suggest. The environment rule carries the coverage asymmetry that makes the
  plugin honest: `local` is absent from the bundle entirely and `production` has **no observed
  implementation**, so both are stated as such instead of being presented with the same confidence
  as `test` and `staging`. The multi-cloud rule carries the L1–L4 portability boundary, the cloud
  service mapping and the asymmetries (Karpenter is AWS-only; auto-unseal KMS differs in all three
  clouds).
- **`templates/infra/{design-doc,env-matrix,adr,review-report}.md`** — the deliverable shapes, each
  handing the writer the `schema_version` frontmatter block that the repository's hook requires of
  anything written under `reports/`.
- **`skills/infra/infra-contract.test.py`** — 35 checks over the contracts the new prose states and
  nothing else enforced: the rule's resolution order equalling what `update-okf-bundle.sh`
  implements, every document the topic map names existing *and* every bundle document being
  reachable from it, `stale_after` parseable on all 23 with Kyverno still the earliest, the four
  skills' models matching the router's Model Policy table, and each named template carrying its
  frontmatter block.
- **`docs/infrastructure.md`** (+ `_ja`) — the usage guide: setup, the four enforced premises, a
  worked flow, and the boundary with the architect infrastructure skills.

### Changed
- **`tools/update-okf-bundle.sh` takes `--bundle=scalardb|k8s-tf`.** The default is `scalardb` and
  its behaviour is unchanged. `k8s-tf` resolves the vendored bundle, and its `update` reports that
  there is no remote rather than failing or silently doing nothing — a bundle that cannot be
  refreshed should say so at the moment someone asks it to refresh.
- **`/architect:update-knowledge` gains `--bundle=<name>`** to reach either bundle, and now states
  that neither `knowledge/` directory may be edited: the vendored one especially, since editing a
  source with no upstream turns a citable document into unverifiable local prose.
- **`reports/08_infrastructure/` is where `/infra:*` writes** when `work/pipeline-progress.json`
  exists, falling back to the target repository's `docs/infra/` otherwise. Landing under `reports/`
  puts the deliverables inside the frontmatter and Mermaid validation hooks.
  `templates/output-structure.md` now documents the directory, including the architect skills that
  were already writing there.
- **`tools/docs_consistency.test.py` partitions nine groups, not eight.** A whole plugin is one
  group; without the row the partition would have silently lost four commands. Its `OTHER_TOOLS`
  list also learned the infrastructure CLIs whose own flags appear in skill bodies.
- **`tools/omnigent/load-skill.sh` resolves `infra:<name>`** and lists the namespace separately.
  Note that `infra` uses names that also read as bare words (`design`, `implement`, `review`,
  `start`), so a bare `<name>` never resolves into `skills/infra/` — the prefix is required.
- CLAUDE.md, README.md, AGENTS.md, OMNIGENT.md and both skill catalogues describe four plugins and
  103 commands, and carry the boundary against the three architect skills the new plugin overlaps:
  `design-infrastructure` (logical vs. concrete), `generate-infra-code` (`generated/` vs. the real
  infrastructure repository), and `review-operations` (design documents vs. code).

### Notes
- The infra skills are **not** a pipeline: no manifest, not run by `/architect:pipeline`, and not
  shown in the status dashboard. They write no `work/pipeline-progress.json` phase entries.
- Source material was Japanese throughout. SKILL.md files, rules and templates were translated to
  English per the repository convention; the bundle itself is **not** translated — it is a vendored
  external source, and rewriting it would make it something other than the source it cites.

## [0.28.1] - 2026-08-18

A correctness release with one subject: the toolkit told every project that ScalarDB's
application-driven 2PC API is deprecated on 3.19, and it is not. The claim was caught by the
toolkit's own review skill running against the `samples/ec-monolith` design, where it had already
changed a design decision.

### Fixed
- **The ScalarDB 3.19 2PC deprecation claim is withdrawn, in all five places it had spread to.**
  `rules/scalardb-2pc-patterns.md` stated that `TwoPhaseCommitTransactionManager`,
  `TwoPhaseCommitTransaction` and `getTwoPhaseCommitTransactionManager()` are `@Deprecated` on
  3.19+. The pinned OKF bundle says otherwise: `products/scalardb/3.19/two-phase-commit-transactions.md`
  is `status: stable` across Community / Enterprise Standard / Enterprise Premium, the v3.19.0
  release notes carry no deprecation entry, and `scalardb-samples/microservice-transaction-sample`
  still uses the API. Per `rules/okf-knowledge-bundle.md` §5 the version-pinned bundle outranks the
  local digests, so the digests were wrong. The accurate statement — that application-driven 2PC is
  no longer the *recommended default*, behind the shared-cluster and Global Transaction API options
  — is retained.
- **`@SuppressWarnings("deprecation")` is no longer demanded for 2PC code.**
  `skills/generate-scalardb-code/SKILL.md` and both 2PC templates
  (`skills/common/references/code-patterns/{core,cluster}-crud-2pc.md`) required a recorded
  deviation and a suppression annotation whenever the 2PC API was used. That obligation rested
  entirely on the false premise, so generated projects were carrying suppressions for a deprecation
  that does not exist. The *mandatory deprecation check* stays — verify against the resolved jar
  (`javap`) or the pinned docs for the release actually targeted — but the presumed answer is gone.
- **`rules/api-error-standard.md` no longer justifies its accessor guidance with the false claim.**
  `TransactionException#getTransactionId()` remains the recommendation, because the 3.19 bundle
  documents it (`scalardb-sql/sql-api-guide.md`). What is withdrawn is the rationale that
  `getUnknownTransactionId()` is `@Deprecated` as part of a 2PC-surface deprecation. The bundle
  cannot settle that accessor's status either way — javadoc is not bundled and the identifier
  appears nowhere in the 3.19 docs — so the file now claims nothing about it and requires a
  per-release javadoc check instead. Asserting the negative would have repeated the original error
  with the sign flipped.

### Notes
- The v0.27.0 entry below records the original claim as shipped history and is left untouched;
  history is not rewritten.
- Found by `/architect:review-scalardb` (finding SDB-101). The `okf-knowledge-bundle` precedence
  rule worked as designed: a skill grounded in the pinned bundle contradicted a local digest, and
  the bundle won.

## [0.28.0] - 2026-08-17

A documentation-integrity release. A review of `CLAUDE.md` found that the v0.26.0 GraphQL work had
never fully landed there, and fixing the drift by hand exposed the real problem: the command list
existed in three places with nothing asserting they agreed, and none of the repository's ten
contract suites ran anywhere except when somebody remembered. Both are now closed.

### Added
- **CI, at last — `.github/workflows/contracts.yml`.** Every contract suite runs on push and pull
  request. `rules/ai-code-quality-gate.md` has always said the CI half is the enforced one and that
  a gate existing only as a checklist is the weakness it was written to remove; the repository was
  failing its own rule. The first run earned its keep immediately by failing on a real defect (see
  Fixed).
- **`tools/run-tests.sh` — one command for every suite.** It *discovers* suites (any `*.test.py` /
  `*.test.sh` in the tree), so a new suite is never silently left out of CI or of a local run.
  `-v` streams each suite's output, a substring argument runs one. Written for bash 3.2 as well as
  5.x, since the macOS system shell has no `mapfile`.
- **`tools/docs_consistency.test.py` — 30 checks guarding the documentation split.** Both catalogues
  describe all 99 registered commands; the signature block matches each `SKILL.md` (no flag invented
  by prose, dropped, or re-spelled — `--skip-{phase}` is not `--skip-<phase>`); every flag a skill
  documents about itself is offered; for skills that wrap a shell tool, no flag that tool's parser
  would reject; no flag is mentioned anywhere without belonging to a documented surface; the grouped
  tables in `CLAUDE.md` and `README.md` sum to the registry group by group; the extension-tier and
  codegen prose equal `EXTENSION_PHASES` / `CODEGEN_PHASES`; `AGENTS.md` knows every skill; the
  catalogue pointer stays un-`@`-imported; and the Japanese catalogue keeps row order plus each
  row's model tier, flags and tool references. Every check was seeded with the drift it targets to
  confirm it fails, and two that did not fail were fixed rather than kept as green stamps.
- **`docs/skill-reference.md` / `_ja` — an Invocation signatures section** covering all 99 commands,
  harvested from each `SKILL.md` and checked against the wrapped tools' argument parsers.

### Changed
- **`CLAUDE.md` is a map, not a catalogue.** The 2,634-word Command Reference — a third copy of a
  list `README.md` and `docs/skill-reference.md` already carried — becomes an eight-row grouped
  table whose counts partition all 99 commands, pointing at the catalogue. The 651-word single
  sentence describing the test suites becomes a table. The file drops from 5,324 to 3,559 words,
  and the always-loaded context (including `@`-imports) from 15,561 to 12,276. The pointer is
  deliberately not `@`-prefixed: an `@` path is imported into every session, which would have made
  the change a net loss.
- **`README.md` Commands** is the same grouped table plus a link, so the catalogue is one file with
  one translation instead of three overlapping lists.

### Fixed
- **A missing knowledge bundle no longer reads as an invalid design decision.**
  `tools/validate-api-style-decisions.py` guarded its OKF resolution with `if okf_root:` — true for
  a path that exists as a string, whether or not the submodule is checked out. A clone without
  `--recurse-submodules` reported `native.pinned_release: ScalarDB GraphQL is not resolved in pinned
  OKF line` for a perfectly valid decision. The check now runs only when the bundle is present, and
  the validator prints a note naming the absent path and how to fetch it — a skipped check is
  reported, never silent.
- **Skill frontmatter that under-declared its own flags.** `/architect:pipeline` documented
  `--analyze-only` in its body and in no summary anywhere, and omitted `--no-scalardb`;
  `/product:generate-frontend` omitted `--confirm-versions` / `--no-confirm-versions` /
  `--refresh-versions` despite documenting what they do; `/architect:report-status` omitted `--view`
  and `--exec`, and `/product:report-status` omitted `--exec`, though `tools/nexus-status.sh` accepts
  them.
- **`AGENTS.md` never listed `generate-api-code`, `generate-contract-tests`, `verify-implementation`,
  `review-api-security` or `estimate-token-cost`**, so on the Codex path those five were documented
  nowhere once `CLAUDE.md` stopped enumerating commands.
- **`CLAUDE.md` drift from v0.26.0 and earlier**: the Code Generation view listed three of the seven
  phases `CODEGEN_PHASES` declares; "the remaining architect skills" enumerated 19 of the 36 outside
  the manifest, reading as though the backlog, migration and status skills were run by the pipeline;
  the dependency graph omitted `map-domains`, a non-optional manifest phase; the rules index was
  missing the three GraphQL rule files and the product rule set; the skill count (~90) and the
  product model tally (`report-status` unaccounted) were stale; and the "flat `skills/` tree" claim
  ignored the ten deliberately unregistered migration sub-skills.
- **`README.md` headline counts** (95 skills / architect 57 → 99 / 61) and a dashboard described as
  having two views rather than four; the same two-view description in the Japanese catalogue's
  `report-status` row.

## [0.27.1] - 2026-08-12

### Fixed
- **GraphQL design completion now covers every selected surface.** A validated design manifest is
  the completion signal and must exactly match all canonical GraphQL/hybrid surfaces, reference a
  unique non-empty SDL and required design artifacts for each surface, and contain no orphan schema.
  Designing one service can no longer mark a multi-service GraphQL phase complete.
- **ScalarDB native GraphQL exceptions now require resolvable evidence.** Human approval must resolve
  to a timestamped approval record; product, release, and edition must match the verified project
  decision and pinned OKF release line; and authentication, authorization, audit, query-limit, and
  network-isolation evidence must resolve to project-contained files and optional anchors. Pipeline
  status recomputation applies the same checks, so fabricated identifiers cannot bypass design.
- **API-style report rendering is bounded and atomic.** Input bytes, nesting, surface count,
  collection size, and output bytes have explicit limits. Rendering completes in a sibling temporary
  file before atomic replacement, preserving the previous valid report on validation, rendering, or
  write failure.

## [0.27.0] - 2026-08-12

Guardrails distilled from the first full-pipeline reference run (an EC-order system exercising
CRUD / application-driven 2PC / Saga / TCC / GraphQL end to end on ScalarDB 3.19): every entry
below encodes a defect class that run actually produced — four critical review findings, a set of
per-service codegen improvisations, and three contract gaps — so the next project is stopped at
design time instead of at review.

### Added
- **`tools/validate-cross-references.py` — mechanical cross-artifact lint**, wired into the
  completion criteria of `design-api` and `design-scalardb`. Five checks: schema-doc table counts
  vs the tables actually defined; hand-written operation totals vs the OpenAPI files; problem-type
  slugs used in OpenAPI that miss the registry (and example status codes that contradict the
  registry row); phantom bare section references ("§3.1" resolving to no heading in the same
  file); and singular/plural namespace-name variants ("order" vs "orders"). Validated against the
  reference project: 19 genuine leftovers caught, then clean, with a re-injection regression test.
- **Saga and TCC design checklists in `design-scalardb`** (mandatory when a process uses them).
  Sagas must specify durable start co-committed with the triggering transaction, an enumeration
  index for non-terminal sagas, a leased recovery worker, the pivot, and EXECUTED-only idempotency
  guards; TCC/expiring state must specify sweeper lease exclusivity, checkpoint catch-up, a clock
  -skew grace window, and in-transaction expiry races. Each item was a blocker-or-major finding
  the one time it was left implicit.
- **Replay-authorization items in `design-api`'s Contract Verifiability checklist.** Every
  operation with a client-supplied idempotency/replay key declares the replay-branch ownership
  predicate (foreign key → 404) and the principal-scoped record table, cross-referenced to the
  schema; every ScalarDB-writing service's OpenAPI declares `transaction-status-unknown`.
- **Repository Exception Strategy section in `design-implementation`** — one project-wide
  propagation strategy (unchecked wrapper + single-point retry classification) specified in the
  design, ending per-generator improvisation.
- **Mandatory deprecation check in `generate-scalardb-code`** — verify every committed ScalarDB
  API against the resolved artifact (javap) or the pinned release notes; deliberate deprecated
  use carries a recorded deviation, a scoped `@SuppressWarnings`, and a migration note.
- **Step 5 "Revision Propagation Check" in `review-synthesizer`** — a finding resolved by
  revising one document is verified by grepping all artifacts (OpenAPI YAML and `.graphqls`
  included) for the retracted claim; residue downgrades the resolution.

### Fixed
- **`rules/scalardb-2pc-patterns.md` was stale for 3.19 and produced a wrong design once
  (SDB-101).** "Validate Is Conditional" is now "Validate Is Version-Dependent": on 3.19+ the
  `serializable_strategy` key no longer exists and `validate()` is required whenever isolation is
  SERIALIZABLE; omission now demands a version-pinned OKF citation. The option-3 row also records
  that the whole application-driven 2PC surface is `@Deprecated` on 3.19+ and what a deliberate
  adoption must carry.
- **`rules/api-error-standard.md` §3.1** no longer prescribes `getUnknownTransactionId()`
  unconditionally — it is `@Deprecated` on 3.19, where the inherited `getTransactionId()` is the
  correct accessor; the rule now keys the choice to the pinned release.
- **`code-patterns/{core,cluster}-crud-2pc.md`** carry a mandatory deprecation-check warning, and
  the core template's "validate() only for SERIALIZABLE + EXTRA_READ" rule is corrected to the
  version-dependent form.

## [0.26.0] - 2026-08-11

### Added
- **Spring for GraphQL as a first-class API style — `/architect:design-graphql` and
  `/architect:generate-graphql-code`.** The pipeline could name GraphQL in a specification but had
  nothing that turned it into a verifiable contract, so a GraphQL surface fell back to prose while
  REST had an `operationId` binding, a contract map, executable tests and a conformance check.
  GraphQL now uses the same machinery with its own join key: the field coordinate
  `<parentType>.<fieldName>` binds 1:1 to a resolver, `api-contract-map.json` carries
  `protocol: graphql` entries alongside the REST ones, and `verify-implementation` derives the
  resolver inventory from source rather than trusting the map.
- **The API style is a decision with evidence, not a label.** `design-api` writes
  `reports/03_design/api-style-decisions.json` — one entry per consumer-facing surface, with the
  selected style, rejected alternatives, traced requirement IDs, and the security/transaction/
  execution model recorded as separate fields. `api-style-decisions.md` is a generated projection
  carrying the `source_sha256` of the JSON it came from; it is never authored or read as a source.
  `tools/validate-api-style-decisions.py` validates and renders it, and a validation error blocks
  the phase.
- **The database no longer selects the API style.** `rules/api-style-selection.md` makes the choice
  turn on consumer variability, operation shape, caching, governance and operational readiness, and
  requires `access_surface`, `application_framework`, `data_access` and `transaction` to be recorded
  separately — because "we use ScalarDB" is not a reason to expose GraphQL, and the two decisions had
  been collapsing into one.
- **ScalarDB native GraphQL and a Spring for GraphQL application API are treated as different
  products with different threat surfaces.** Exposing the native interface now requires
  `approved:<decision-id>`, a pinned product/release/edition verified against the OKF bundle, and
  reference evidence for all five controls (authentication, authorization, audit, query limits,
  network isolation). Prose approval is not approval: `review-api-security` raises a **critical**
  finding for external native exposure without the structured fields.
- `rules/graphql-contract-fidelity.md` and `rules/graphql-security-checks.md` — SDL nullability and
  evolution rules, the `errors[].extensions.type` error carrier, and GraphQL-specific security checks
  (nested-field authorization, DataLoader cache partitioning per tenant, depth/complexity/alias/batch
  budgets, subscription origin and lifecycle controls) with default severities.
- `rules/api-error-standard.md` §3.2 — the GraphQL execution contract for
  `UnknownTransactionStatusException`. It is a field execution error, not a transport error: HTTP 200
  with the registered problem type URI, and two mutually exclusive extension sets — retry with the
  same idempotency key when the mutation is protected, reconcile-and-do-not-retry when it is not.
  Raw ScalarDB transaction IDs stay out of extensions.

### Fixed
- **The Code Generation view proposed generators for API styles the project had not chosen.**
  `design-graphql` was correctly skipped on a REST-only project, but a *skipped* dependency counts as
  satisfied, so `generate-graphql-code` became runnable and was offered as a next command. The
  mirror held for `generate-api-code` on a GraphQL-only project. Both are now conditioned on the
  canonical decision, and an unreadable decision fails both closed rather than defaulting to REST.
- **The extension tier could not express a condition at all.** Folding `EXTENSION_PHASES` into the
  manifest hardcoded `conditions=[]`, silently discarding whatever a phase declared — so the fix
  above had no effect until the loader carried them through. Every extension phase can now be
  conditional.
- Conditions derived from the canonical decision no longer leak into the `options` map the dashboard
  reports as the project's own settings, and a malformed non-dict `options` is normalized instead of
  being passed to `dict()`, which raised.
- The generated `api-style-decisions.md` frontmatter follows `rules/output-conventions.md`
  (`schema_version: 1`, `phase`, `input_files`). `generated_at` is deliberately absent: the
  projection is asserted byte-stable, and `source_sha256` identifies the exact input a timestamp
  would only approximate.
- The backlog dashboard reads delivery status from the tracker rather than from the manifest's seed
  `labels`, so an item whose state moved on GitLab/GitHub is no longer reported at its exported
  status.

### Changed
- `design-implementation`, `generate-test-specs`, `generate-contract-tests`, `generate-docs`,
  `review-api-security`, `verify-implementation` and `implement-backlog` all describe REST
  `operationId`s and GraphQL field coordinates as parallel cases, and the quality gate's contract and
  API-security stages cover both. Contract tests select a `GraphQlTester` transport from the approved
  transport design instead of an OpenAPI validator.
- `tools/graphql_skills.test.py` asserts the new contract as 68 checks — the decision schema and its
  fail-closed validation, the Markdown projection's determinism and metacharacter escaping, the
  validator's exit codes from an external consumer workspace, and which generator each canonical
  decision offers or withdraws.
- Session working artifacts (`todos/`, `*.local.md`) are no longer tracked.

## [0.25.0] - 2026-08-09

### Added
- **`samples/scalardb-transaction-tests/` — the ScalarDB transaction rules, as tests that run.**
  Four rules in this repository were written or corrected across 0.24.1–0.24.3 because a test failed,
  and those tests lived in a scratch directory that does not survive the session. They are the only
  executable evidence that the rules describe how ScalarDB actually behaves, so they now ship:
  `./gradlew integrationTest` runs 25 tests against a real ScalarDB 3.19.0 engine in about ten
  seconds. SQLite storage runs in-process — no container to start, no external service, nothing to
  clean up. Verified from a fresh clone.
- The README maps each test class to the rule it backs — `BlindWriteProbeIT` to the blind-`Put`
  behaviour in `scalardb-crud-patterns.md`, `TwoPhaseCommitIT` to the one-manager-per-participant and
  unchecked-protocol-misuse sections of `scalardb-2pc-patterns.md`, `SagaCompensationIT` to the
  composite-clustering-key rule, `OrderTransactionIT` to the idempotency-replay authorization rule in
  `api-error-standard.md`. A future ScalarDB upgrade that invalidates a premise now **fails a test**
  instead of leaving a rule quietly stale.
- Two implementations ship on purpose. `ConformingOrderService` follows TX-001..TX-004 as designed;
  `NonConformingOrderService` carries the violations a review is meant to catch, so the tests can
  assert that the defects are detectable. The README labels the second as **not a template** and
  records why it exists: an independent reviewer read it, correctly reported its authorization and
  transaction defects, and never noticed that its writes cannot commit at all.

### Changed
- The sample is deliberately narrower than the scratch original it came from: Spring, the HTTP layer
  and the OpenAPI contract are gone. None of them are needed to exercise a transaction, and their
  absence is the point — the contract tier asserts the shape of a response and by construction cannot
  reach any of this behaviour. Stage 3 of the quality gate does not substitute for stage 4.
- `CLAUDE.md` notes the suite sits outside the CLI test set, because it needs network for dependency
  resolution, and says when to run it: after a ScalarDB version bump.

## [0.24.3] - 2026-08-09

### Fixed
- **Four ScalarDB API traps, found by running the transactions instead of reading them.** The quality
  gate names stage 4 — integration tests, "including the transaction scenarios the design requires:
  OCC conflict, 2PC failure, saga compensation" — and until now this repo had never run it. It does
  now: 25 tests against a real ScalarDB 3.19.0 engine (SQLite storage, in-process, no container),
  exercising TX-001..TX-004 from the reference transaction design. Every defect below was invisible
  to the contract suite and to an independent static reviewer, and appeared the moment the code
  executed.
- **A `Put` with no preceding `Get` is an INSERT.** Consensus Commit infers insert-vs-update from
  whether the transaction read the record, attaching an implicit `PutIfNotExists` when it did not. A
  blind `Put` on an existing record therefore fails at `commit()` — not at `put()` — with
  `DB-CORE-20013: The record being prepared already exists`, a **conflict** error that reads like
  contention and that no retry can clear. The existing "Put is deprecated" section said what to use
  instead but never what goes wrong; `scalardb-crud-patterns.md` now carries the behaviour table and
  the read-before-write rule, and `verify-implementation` axis 2 checks for it.
- **`join(txId)` resolves within the manager it is called on.** Calling it on the manager that began
  the transaction returns *that same transaction*, so the second `prepare()` throws
  `The transaction is not active. Status: PREPARED`. Production hides this because each service owns
  its own manager; it bites tests and single-process prototypes, where one manager and two variables
  is the natural thing to write — and a 2PC test built that way does not exercise 2PC at all.
- **2PC protocol misuse is unchecked.** `commit()` before `prepare()` throws `IllegalStateException`,
  not a `TransactionException`. A handler written as `catch (TransactionException e)` never sees it,
  so it escapes as an unhandled 500 with a framework error page — a §4 detail-disclosure problem as
  well as a mapping gap. It is a server defect rather than a transaction outcome, so it maps to a
  generic internal error and never to `transaction-failed`.
- **`clusteringKey(...)` is a setter, not an appender.** Chaining it once per column silently keeps
  only the last call, and the operation fails at execution with `DB-CORE-10021: The clustering key is
  not properly specified`. A composite clustering key is one `Key` carrying every column in declared
  order.

### Changed
- `rules/ai-code-quality-gate.md` now states why **stage 4 is not substitutable by stages 3 and 8**.
  Contract tests prove the shape of the response; conformance review proves the code says what the
  design said. Neither runs a transaction against a real engine, and the blind-`Put` defect is the
  case in point: legal Java, reviews cleanly, cannot commit.
- `generate-test-specs` now places the transaction scenarios in the **integration** specs rather than
  the contract specs, and names the one-manager-per-participant requirement, so a generated 2PC
  scenario is not vacuous.

### Verified
The scenarios that passed are now demonstrated rather than asserted: a stale writer loses and the
winner's write survives; two concurrent confirms serialize so exactly one succeeds and the loser
fails cleanly instead of silently double-applying; the service's retry absorbs a conflict that
clears; a participant whose `prepare()` conflicts forces every participant to roll back, with no
order committed against unreserved stock; a partial prepare leaves nothing behind; a saga compensates
in reverse when a later step fails; a compensation replayed under redelivery does not inflate stock;
and a step with no compensation leaks its effect — the defect a design review is meant to catch.

The saga tests exercise the saga **pattern** over ScalarDB local transactions. They are not ScalarDB
Saga the product (3.19.0-alpha.1), which is not a dependency here.

## [0.24.2] - 2026-08-09

### Fixed
- **Four defects an independent reviewer found in the verification layer.** 0.24.1's end-to-end run
  had one structural weakness: the same agent generated the code and verified it, so the
  judgment-based checks — BOLA detection, transaction conformance — were never actually tested. Two
  Codex passes over a real Java 17 / Spring Boot service closed that gap: an API security review
  against `rules/api-security-checks.md`, and a **blind** transaction-conformance review of two
  candidate application-service implementations, one written to the design and one seeded with
  violations. The blind pass found every seeded violation, picked the right candidate as closer to
  the design, and reported none of the seven checks as undecidable — which is the evidence those
  checks were missing. It also found four defects in the candidate written *to* the design, and two
  of those are rule gaps rather than coding slips.
- **The idempotency replay path is an authorization path, and nothing said so.**
  @rules/api-error-standard.md §5 specified where the record is written and never specified who may
  read it back. The obvious implementation checks for a stored record first and returns early, which
  puts the replay *ahead* of the ownership read — the early return becomes the one path with no
  authorization on it. A record keyed on `(tenant_id, key)` compounds it: readable by every caller in
  the tenant, so a caller holding another customer's key and order ID reads back that order's
  outcome. This repo's own reference implementation had exactly that, with a correct non-replay path
  sitting next to it. Now specified in §5 and checked as a **critical** API1 finding in
  `api-security-checks.md`, with the warning that the non-replay branch being correct proves nothing
  about the replay branch.
- **`verify-implementation` checked for transactions that split, not for transactions that omit.**
  The design said TX-003 spans order + inventory + payment; the implementation wrote order only. That
  code looks clean — one transaction, correct retry, correct catch order — and an omission leaves no
  trace in the code that made it. Axis 2 now reads the design's participant list per transaction and
  checks each one is actually written. Critical, because it commits a state the rest of the system
  contradicts: an order confirmed against unreserved stock.
- **The generated inventory assertion under-counted.** The independent pass found ten undeclared
  operations where the assertion reported six. Two causes, both now specified in
  `generate-contract-tests`: path variables are normalized **positionally** (`{id}` and `{orderId}`
  are the same shape, not the same path), and the comparison key is `(method, path)` — deduping on
  path alone folds `GET` and `POST` on one route into a single entry.
- **`UnknownTransactionStatusException` has its own accessor.** `getUnknownTransactionId()` is what
  the exception defines; the inherited `getTransactionId()` returns the same value on ScalarDB 3.19,
  so the wrong one compiles and passes a test. Resolved against the pinned release rather than reused
  out of habit.

### Verified
The independent pass re-found two defects 0.24.1 had already fixed — the contract map claiming an
empty unmapped list while real routes were reachable, and `@PreAuthorize` being inert without method
security — confirming those were not artifacts of an agent grading its own work. It also confirmed
what the seeded-wrong candidate was seeded with, item for item. The load-bearing result is the
uncomfortable one: three critical defects survived in an implementation its author believed matched
the design, which is the case `verify-implementation` exists for.

## [0.24.1] - 2026-08-09

### Fixed
- **Six defects the first end-to-end run of the 0.24.0 pipeline exposed.** 0.24.0 shipped the
  contract-fidelity chain without ever having been executed. Running it for real — `design-api` →
  `design-implementation` → `generate-api-code` → `generate-contract-tests` →
  `verify-implementation --gate` against a Java 17 / Spring Boot 3.2.5 service, compiling and testing
  against ScalarDB 3.19.0 and the actual validator library — broke it in four places on contact.
- **The contract map had no notion of scope, so it could pass its own check while hiding endpoints.**
  In a brownfield tree — the legacy-refactoring case this toolkit exists for — controllers predate the
  contract, and a generator scanning only its own package emits `handlers_without_spec_operation: []`
  while real routes stay undeclared. The run produced exactly that: six reachable routes, including
  `/api/admin/users`, absent from the contract and from the map. The map now declares a `scope` with
  an explicit `out_of_scope_handlers` list derived from the tree, every reachable route must be
  accounted for by one list or the other, and out-of-scope entries are still reported as findings —
  the field records that the omission was named, not that it is acceptable.
- **The generated inventory assertion read the contract map instead of the code**, so it passed
  precisely when the map was wrong — which is when it needed to fail. It is now derived from the
  source tree and compared against the specification. Consumers are told, in the rule, never to
  conclude coverage from the map alone.
- **The default contract-test coordinate does not exist.** Atlassian publishes the library under both
  `com.atlassian.oai:swagger-request-validator-*` and `com.atlassian.oai:openapi-request-validator-*`;
  the MockMvc integration is the `-mockmvc` module, and there is no `-spring-mvc` artifact under
  either name. Pinning the documented name yielded an unresolvable dependency.
- **The current major of that library is Java 21 and will not compile into a Java 17 service**
  (`bad class file … version 65.0 … should be 61.0`). The `2.x` line is a Java 8 baseline and is the
  correct pin. Resolving the coordinate now means listing the group directory and checking the
  artifact's JDK baseline against the project's target release — @rules/dependency-versions.md §2 in
  its most literal form.
- **The contract tests loaded the specification from `reports/`, which is git-ignored** — green for
  the author, red in CI on a fresh checkout, so the contract stage would fail for everyone else. The
  spec is now pinned into `src/test/resources/contract/openapi/` and loaded from the classpath;
  `verify-implementation` compares the copy against the design original so a stale copy is not
  invisible drift.
- **`gitleaks detect` in a non-git tree reported "0 commits scanned … no leaks found" and exited 0** —
  a clean secrets scan that examined nothing, which the gate would have recorded as evidence.
  Directory mode over the same tree scanned 239 KB and found a leak. The gate now requires per-stage
  **coverage** evidence and treats zero coverage as `not-configured`, never `passed`; the same rule
  covers a test filter that matches no class, which is a green task and an ungated build.
- **`generate-api-code` reported success on code the project could not compile.** It emitted a
  controller using `@AuthenticationPrincipal Jwt` without adding
  `spring-boot-starter-oauth2-resource-server`. It now adds the dependencies its own output requires
  and compiles before reporting, with the command and exit code in the run summary.
- **`verify-implementation` now checks that a declared authorization control is enforced, not merely
  present.** `@PreAuthorize` compiles, reads as a control, and does nothing until method security is
  enabled — an operation whose authorization exists only as an annotation now raises a finding.

### Verified
The same run confirms the parts that were right: the RFC 9457 handler compiles against real ScalarDB
3.19.0, and the `UnknownTransactionStatusException` branch returns 503 with `Retry-After`,
`transaction_id` and `retry_after_ms` on an idempotency-protected operation — asserted by a passing
contract test. 404-not-403 for a non-owned order, the confidential field absent from the response,
and schema-derived validation returning Problem Details with `errors[]` pass the same way. The gate's
stage 1 caught the compile failure and stage 3 caught the inventory gap, which is the gate working as
designed.

## [0.24.0] - 2026-08-09

### Added
- **The OpenAPI document is now an enforceable contract, not a report.** The toolkit designed APIs
  well and had no way to tell whether the code implemented them: `design-api` emitted OpenAPI,
  `generate-scalardb-code` emitted entities, repositories and domain services, and nothing generated
  or checked the layer between them — no controller, no DTO, no validation, no error handler, and no
  step anywhere comparing code to the design it came from. For AI-written code that is the gap that
  matters, because a model produces plausible code far more reliably than correct code, and plausible
  code survives reading. Four new rules and four new skills close it.
- `rules/api-contract-fidelity.md` — the specification is the contract: code may not exceed it, may
  not contradict it, and a behaviour change edits the specification first. `operationId` is the join
  key, bound 1:1 to a handler and recorded in `reports/06_implementation/api-contract-map.json` whose
  `unmapped` arrays are never omitted. Where code and contract disagree the drift is **reported, not
  reconciled** — the same discipline `generate-docs` already follows.
- `rules/api-error-standard.md` — RFC 9457 Problem Details as the single error envelope, with a
  per-project problem type registry allocated the way the traceability graph and the Open Questions
  store are. Carries the ScalarDB exception mapping, including the row with real consequences:
  `UnknownTransactionStatusException` is neither a plain 500 nor a blanket 503. The commit may have
  succeeded, so it is 503 with `Retry-After` **only** when the operation is idempotency-key
  protected, and 500 with no retry hint and an explicit reconcile-don't-retry `detail` otherwise.
- `rules/api-security-checks.md` — OWASP API Security Top 10 (2023) as concrete checks, each split
  into a design question and a code question because they fail independently, plus the multi-tenant
  and transaction-boundary cases a generic scanner cannot see.
- `rules/ai-code-quality-gate.md` — eight stages before a human is asked to review. What makes it a
  gate rather than a checklist: **every stage produces evidence** — a command with its exit code, or
  a skill with its findings — and a stage that did not run is recorded with its reason. An omitted
  stage reads as a passed one, which is worse than no gate. FAIL blocks the review handoff instead of
  becoming a note on the PR.
- `/architect:verify-implementation` — the design↕code differential engine, on four axes: contract
  (handler binding, DTO shapes, status codes, error envelope, the indeterminate-commit branch),
  transaction (an operation the design placed in one transaction implemented as one; retry, catch
  order, saga compensations, 2PC completeness), security (delegated to `review-api-security --mode=code`),
  and requirement (`FR-` to code, acceptance criteria to tests). It edits nothing — when the two
  disagree it names both sides, because which one is wrong is the user's call. `--gate` runs the
  eight-stage gate.
- `/architect:review-api-security` — OWASP API Top 10 in three dimensions, as the **sixth** parallel
  design review and, with `--mode=code`, as the gate's security stage. The two modes are not
  redundant: a project can hold a correct Zero-Trust design and ship a controller that trusts a path
  parameter.
- `/architect:generate-api-code` — the API layer from the contract. One controller method per
  `operationId`; DTOs named from `components/schemas` with Bean Validation **derived** from the schema
  constraints rather than chosen; explicit DTO↔domain mappers, because binding a request body onto an
  entity is the mass-assignment defect; the RFC 9457 handler with the indeterminate-commit branch. It
  generates only what the specification declares, and stops rather than filling a gap with a plausible
  guess. Independent of ScalarDB.
- `/architect:generate-contract-tests` — the contract as executable assertions: in-process OpenAPI
  validation (`swagger-request-validator` + `@WebMvcTest` by default; Schemathesis, Pact and ArchUnit
  as recorded opt-ins), Problem Details conformance, authorization, idempotency, the
  indeterminate-commit contract, and an inventory assertion that fails when anything is unmapped.
  Expected values come from the specification, never from the implementation — a test written against
  the code passes whatever the code does.

### Changed
- `design-api` rewritten around a Contract Verifiability checklist — named schemas, every status code
  declared, constraints in the schema, per-operation authorization / idempotency / timeout. Each item
  exists because a specific downstream check is impossible without it. New outputs: `problem-types.md`
  and `operation-contracts.md`.
- `design-implementation` gains `api-layer-spec.md`: the per-`operationId` handler, DTOs, validation,
  mapper, transaction boundary and authorization enforcement point.
- `generate-test-specs` makes contract testing its own category with `contract-test-specs.md`, and
  records the selected test stack so `generate-contract-tests` emits what was decided.
- `design-security` gains object-level authorization, the tenant isolation model, and an OWASP API
  Security Top 10 mapping, so the code-time review has a baseline instead of a blank page.
- `generate-scalardb-code` declares the package seam it now shares — `domain/` + `infrastructure/`
  here, `api/` in `generate-api-code`. Emitting a controller from the domain generator would produce
  a second, unbound API surface.
- `generate-infra-code` emits the quality-gate CI workflow. The in-session gate is fast feedback; CI
  is the half that is actually enforced, so its jobs may not carry `continue-on-error` or `|| true`.
- `implement-backlog` gains Step 5c and `review-issue` gains Step 2b: the gate runs before a human is
  asked to look, and blocking `VER-`/`ASEC-` findings enter the existing auto-fix loop as `[B]`.
- The codegen follow-on order is now **generate → test → document → verify**, and the parallel design
  review is six perspectives rather than five — corrected across README, `CLAUDE.md`, `AGENTS.md`,
  `OMNIGENT.md`, both skill references and both getting-started guides.

## [0.23.3] - 2026-08-09

### Changed
- **The user-facing docs now describe the handoff the code enforces.** 0.23.0–0.23.2 turned the
  product→architect boundary into a contract with real invariants, but `README.md` and the getting
  started guides still showed it as a single arrow — a reader had no way to know that `NFR-` IDs
  are reused verbatim, that `FEAT-`→`FR-` links are recorded, that three things are left
  unanswered *by design*, or that both pipelines then share three files under `work/`. README
  gained a crosses/stays-behind table, both getting-started guides gained a "what the handoff
  actually does" section, and both architect input-requirements guides gained the three points
  that are easy to miss: a partial product run still hands off, Open Questions are one store, and
  new IDs are allocated from the graph. `docs/design.md` remains the contract; these are the
  doorways into it.

## [0.23.2] - 2026-08-09

### Fixed
- **`NFR-` IDs could be minted twice, by two skills, for different requirements.** `docs/design.md`
  §1.5 told architect to create `NFR-` nodes for architect-originated NFRs without saying where the
  number comes from, which silently assumed product had already run `define-nfr`. It has not always:
  a product run that stops at `--profile=mvp` hands off to `define-requirements`, which finds no
  `NFR-` and mints `NFR-001`; resume the product pipeline afterwards and `define-nfr` mints
  `NFR-001` too. An end-to-end run through the full profile produced exactly this — six IDs, each
  with two meanings, in the single graph both plugins share. §1.5 gained rule 4: allocate every new
  ID as `max` over the graph for that prefix `+ 1`, the same rule `OQ-` follows. The §1.5
  verification list now includes "no ID appearing twice", so `review-consistency` and
  `/product:review` catch a recurrence instead of leaving it to a later reader.

## [0.23.1] - 2026-08-09

### Changed
- **The Open Questions store is one file, and the architect deliverable is a view of it.** The
  protocol named two stores — `work/context.md` § Open Questions and
  `reports/00_requirements/open-questions.md` — without saying which was authoritative or how IDs
  were allocated. Two consequences, both reachable in a normal handoff run: product and architect
  could mint the same `OQ-004` for different questions, since neither had a rule saying where the
  next ID comes from; and an answer recorded on one side never reached the other, so a question
  architect resolved stayed `unasked` for a later product rerun. `work/context.md` is now **the**
  store for the whole project, `reports/00_requirements/open-questions.md` is rendered from it as
  a deliverable rather than kept as a second source, and a new ID is `max(OQ-###) + 1` over the
  store. This is the same rule `work/traceability.json` already followed — never start a second
  file — applied to the question that crosses the boundary in both directions.

## [0.23.0] - 2026-08-09

### Added
- **The ID prefix namespace is declared, not just described.** Each phase in both
  `skill-dependencies.yaml` files now carries `id_prefix`, making the manifests the registry
  of which skill mints which ID prefix. The prefixes previously existed only in each SKILL.md's
  prose, where nothing could detect a collision or an omission — and three skills turned out to
  declare none at all. `tools/lib/pipeline_status_data.test.py` now asserts that every skill
  which appends to `work/traceability.json` declares a prefix, that its SKILL.md actually uses
  it, and that no two skills in one manifest claim the same one (`NFR-` is the single
  deliberate cross-manifest claim — the §1.5 carry-over, asserted as such).
- **Registry phase entries name their pipeline.** Every entry in
  `work/pipeline-progress.json` now carries `"plugin": "product" | "architect"`, written by
  `init-output` and by each orchestrator on its `in_progress` stamp. One registry serves both
  pipelines and keys phases by bare name, so for the four names both manifests define this
  field is the only thing that says whose entry it is. `tools/nexus-status.sh` reads it to
  settle the question outright — an entry labelled for the other pipeline is not this phase's
  status, whatever it says — and falls back to output corroboration where the field is absent.

### Fixed
- **A ScalarDB-free project no longer sits at 3/4 outputs forever.** The architect manifest listed
  `scalardb-applicability.md` among `define-requirements`' unconditional outputs, but the skill
  writes it only when ScalarDB is in play — so on a ScalarDB-free project the output bar could
  never fill and the phase read as unfinished rather than as one with nothing left to write. The
  manifest gained `conditional_outputs` (`"<condition>:<path>"`), and the dashboard counts such an
  output only when the project's options satisfy its condition.
- **The validation gate now says whose it is.** The gate is the *product* pipeline's, and it is
  deliberately surfaced on the architect tab as well — requirements resting on an unvalidated
  premise is exactly what an architect wants to know — but an unlabelled `gate: no-go` printed over
  the architect tree read as architect's own verdict. It now renders as `Product gate: no-go`
  everywhere except the product view.
- **Handoff detection matches files, not directories.** `/product:init-output` creates
  `reports/01_ux/domain-stories/` and `reports/02_spec/ui-mocks/` empty, so a directory-existence
  test reported a product handoff on any initialized product project, whether or not a phase had
  ever run. Corrected in `/architect:start`, `/architect:pipeline`, `define-requirements`,
  `AGENTS.md` and `OMNIGENT.md`; `define-requirements` additionally states which product artifacts
  it found and which were absent, since a partial product run changes what can be carried over.
- **`AGENTS.md` and `OMNIGENT.md` now document the handoff they were driving.** The repo runs the
  same skills under three orchestrators and requires their entry docs to stay in sync, but only
  `CLAUDE.md` mentioned the product→architect handoff at all — Codex and the omnigent loader were
  given no detection rule, no artifact mapping, and crucially no statement that
  `pipeline-progress.json`, `traceability.json` and `context.md` are shared by both pipelines and
  must be written additively. Both now carry the detection glob, a pointer to the `docs/design.md`
  §1 contract, the per-file additive rules including the `plugin` stamp and the four ambiguous
  phase names, and `adapt-change`'s report-and-stop boundary. `CLAUDE.md` gained the same
  shared-state paragraph.
- **Three skills wrote nodes nothing downstream could cite.** `research-landscape`,
  `generate-ui-mock` and `generate-frontend` all appended to the trace graph without saying
  under which ID prefix, which broke two chains for real: `/product:adapt-change --type=market`
  seeds its blast radius from market-landscape nodes that had no ID to seed from, and the
  journey → story → **screen** → feature chain had no screen ID to run through. They now mint
  `MKT-`, `SCR-` and `PG-` respectively, and `define-features` cites the `SCR-` each `FEAT-`
  comes from — so a `FR-` derived downstream traces all the way back. A generated React
  component creates no node of its own: it is the implementation of a design-system `CMP-` and
  is recorded on that node instead of being duplicated under a second ID.
- **Token cost is no longer merged across the pipeline boundary.** `work/token-usage.json` was
  keyed by bare phase name like the registry, so the product and architect spend on
  `map-domains` (or `design-api` / `create-domain-story` / `report`) accumulated in one bucket
  that neither view could claim. `hooks/record_token_usage.py` now records those four under
  `<plugin>:<phase>`, taken from the registry entry's `plugin` field; the dashboard charges a
  bucket only to its own pipeline, leaves the neighbour's to its own tab, and reports a legacy
  un-namespaced bucket as unassigned rather than to whichever tab happens to be open. Every
  other phase name is recorded bare, as before.
- **`/product:adapt-change` stops at the architect boundary instead of leaving it undefined.**
  After a handoff the trace graph holds architect's nodes, so the blast-radius closure reaches
  them by design — but the skill said nothing about what to do with them. It now splits the
  confirmed impact set by node ownership, re-runs only the product side, and writes an
  `## Architect-Side Impact` section naming each affected `FR-` / `NFR-`, the skill that owns
  it and the command to act on it. It never rewrites an architect artifact: a product-side
  change is grounds to revise the product spec, not authority to rewrite requirements that
  backlog items and shipped code depend on. `docs/design.md` §7.5 is the new contract, and
  §7.2 no longer implies the re-run crosses over.
- **`/architect:pipeline` detects a product handoff over the same reports `define-requirements`
  reads** — the same glob mismatch already fixed in `/architect:start`.
- **`init-output` no longer discards the other pipeline's state.** Both `/architect:init-output`
  and `/product:init-output` are now explicitly additive: they merge into an existing
  `work/pipeline-progress.json` instead of re-registering every phase as `pending`, keep the
  `options` already set (notably the `output_language` the user chose), and create
  `work/context.md` / `work/traceability.json` only when absent. On the product→architect
  handoff `/architect:start` runs `init-output` immediately before
  `/architect:define-requirements` — and `init-output` used to create `work/context.md` "as an
  empty file", erasing the product-side Open Questions table that `define-requirements` reads
  in its very next step. `/product:init-output` likewise no longer truncates
  `work/traceability.json`, which is the single cross-plugin trace graph architect appends its
  `FR-` / `NFR-` nodes to (`docs/design.md` §1.5).
- **A phase name both pipelines define is no longer read as done on one pipeline's word.**
  `map-domains`, `design-api`, `create-domain-story` and `report` are defined by both
  manifests, and the progress registry keys phases by bare name — so a *product* phase
  recorded `completed` rendered as the *architect* phase being complete, and
  `/architect:pipeline --resume-from` would have skipped it. `tools/nexus-status.sh` now
  trusts such an entry only when the phase's own declared outputs exist to corroborate it,
  and otherwise derives the status from the filesystem and reports `shared-name` drift; a
  running phase (`in_progress`) and a skip the project actually asked for are exempt.
  `skills/common/progress-registry.md` states the same rule for the orchestrators — confirm
  an ambiguous entry against the outputs on disk before treating it as satisfied — plus the
  additive-write rule the shared registry requires. `init-output` additionally records each
  such entry in `warnings[]`.
- **`/architect:start` detects a product handoff over the same reports `define-requirements`
  reads.** Detection globbed only `reports/02_spec|03_domain|04_quality`, so a product run
  that stopped early (`--profile=mvp` writes only `reports/00_core/`) could be announced as
  having no product artifacts by the skill about to consume them. The two sets are now
  identical.

### Changed
- **Open Questions are asked, not filed.** Every skill that could write `TBD` now runs the
  protocol in the new `rules/open-questions.md`: an unknown it cannot resolve from its own
  inputs is put to the user with `AskUserQuestion` — 2–4 candidate answers the skill derived
  from context, each described by what it changes downstream — and only what the user defers,
  cannot answer in-session, or was never asked (`--auto`) becomes a `TBD`. Previously an
  unknown went straight to "record it as `TBD` in Open Questions", so a question the user
  could have answered in one click was instead deferred into a report nobody re-opened.
- **Anything the options cannot express is answered in free text.** Skills never author an
  "Other" option (the harness appends one, and that is the free-text path) and never round a
  free-text answer to the nearest option — it is recorded verbatim and marked as free text,
  with only units/IDs normalized and the normalization echoed back. Inherently free-form
  answers are asked as representative bands (`p95 < 100 ms` / `< 500 ms` / `< 1 s`) so the
  exact figure arrives through "Other", or in prose when no meaningful bands exist — never
  skipped to `TBD` because the answer would not fit a menu.
- **What stays open now says why.** Open Questions entries carry an `OQ-` ID, a status
  (`answered` / `deferred` / `unasked` / `external`), the answer, the options offered, an
  owner and the downstream impact; a `TBD` in an artifact carries its question ID
  (`TBD (OQ-012)`). `/product:report` groups the header by status so a question nobody was
  asked is visibly different from one the user consciously deferred, and `/product:review`
  reports an unasked `TBD` as a finding. `--auto` runs record the question *and the options
  that would have been offered*, so a later pass can answer instead of re-deriving.
- **Questions carry across phases.** Each skill picks up the `deferred` / `unasked` entries in
  its own domain at its read-context step, re-asks them in its first question batch, and
  updates them in place under the same `OQ-` ID — no duplicates, and nothing already answered
  is re-asked. `/product:init-output` seeds `work/context.md` with the `## Open Questions`
  table; the product→architect handoff carries the IDs into
  `reports/00_requirements/open-questions.md`.
- Wired through `CLAUDE.md`, `AGENTS.md` and `OMNIGENT.md`: Codex and the omnigent loader have
  no harness-appended "Other", so they print an explicit "or type your own answer" line under
  the numbered choices and record a non-matching reply as a free-text answer.
- **The token-cost dashboard now prices its component columns.** In the live
  `/architect:report-token-cost` dashboard the per-model `in` / `out` / `cache-read` /
  `cache-write` columns hold money (`$`) instead of token counts — the dashboard is read to
  answer "what did this cost", and the token total is already its own column. `b` switches
  them back to counts and the bottom bar names the current unit, so the toggle is
  discoverable rather than documented-only. The static and `--md` report keeps token counts
  (there the columns break down the token total the same table carries); `--breakdown=` still
  overrides either default.
- **A nonzero cost never renders as `$0.0000`.** Amounts below a hundredth of a cent now show
  as `<$0.0001` (`<¥1` under `--currency=jpy`), instead of rounding a real charge down to
  something that reads as free — visible now that the dashboard prices per-component columns,
  where cheap models land in that range.

## [0.22.1] - 2026-08-08

### Fixed
- **The status dashboard's `c` key opened a browser instead of copying.** `c` is documented
  as "copy the default command for the selected row", but the default action for a finished
  row is an open (`open URL` on a merged Issue, `open output` on a completed phase) and the
  shell dispatched on the label alone — so `c` launched a browser tab or an editor and
  reported it as `command <url>`, having copied nothing. `c` now always copies, including
  the path or URL of an open-type default; `o` remains the key that opens, and choosing
  `open output` from the action menu still opens it.
- **A filtered-empty tree claimed the pipeline had never run.** With `f` cycled to a status
  nothing matched, or `--group`/`--epic` narrowing to nothing, the dashboard printed "the
  product pipeline has not run in this project" / "no backlog manifest" directly beneath a
  header summarizing the phases and Issues it had just counted. The empty state now names
  the filter responsible, and offers `f` only when `f` is what would clear it.
- **`Esc` quit the dashboard on a stray escape sequence.** A terminal that emits a sequence
  ncurses cannot map — application-cursor-mode off, a mouse report, a bracketed-paste or
  focus-change marker, an unknown `$TERM` — delivers the leading `27` as a bare keypress,
  which the shell bound to quit. `Esc` now only closes a menu or the help panel; `q` is the
  only key that quits, and `? help | q quit` is pinned to the bottom bar so it survives a
  key legend too long for the terminal (the Japanese legend overflows before 120 columns).
- **The action menu never said how to close itself without `--exec`.** Building the hint by
  slicing the legend at its first separator dropped `Esc close` along with the run key.
  Relatedly, pressing `e` on an `open output` entry *with* `--exec` enabled answered "run
  with `--exec` to launch claude from here" — it now opens the entry — and pressing `e`
  without `--exec` no longer closes the menu, so the selection is not lost to a hint.
- **The help panel printed its glyph legend once per tab and ran off the bottom of the
  screen.** The three pipeline tabs are one class returning one legend, so it appeared two
  or three times; the panel had no height bound either, and below ~30 rows its closing
  border and its "how to close this" hint were clipped away with no way to scroll. The
  legend is now de-duplicated and the panel scrolls (`^v`/PgUp/PgDn/`g`/`G`) when it does
  not fit — verified at 80x24.
- **A `failed` phase could be invisible.** The progress fraction is measured over the
  required path, so a phase that failed in the manual extension tier — or one recorded
  outside the manifest — was absent from the header's status counts and its row sat below
  the fold, while the one-shot renderer printed an explicit `failed:` footer. The dashboard
  header now names every failed phase, as the static render always did.
- **A misspelled `--phase` / `--epic` was accepted by the live dashboard.** The one-shot
  renderers exit 2 on an unknown name; live mode ignored `--phase` entirely and drew an
  empty backlog for an unknown `--epic`, so a typo looked like an answer. Both are now
  checked before curses takes the screen, in every mode.
- **The 10-second poll walked the output tree once per pipeline tab.** Product, Architect
  and Code Generation scan the same project directory, and each did so independently. The
  shell now computes one walk per poll for views that declare the same `stamp_key`.

## [0.22.0] - 2026-08-07

### Changed
- **The status dashboard now has four views instead of two: Product, Architect, Code
  Generation and Backlog Delivery.** The single "pipeline" tab had to *detect* whether a
  project was running the product or the architect pipeline and then showed only that
  one — so on a project that ran both, one pipeline was simply unreachable, and every
  phase the other manifest knew was dumped into the tab's "recorded outside the manifest"
  group as if it were an anomaly. Product and architect are separate pipelines with
  separate manifests, so they are now separate tabs, each stating which pipeline it shows
  rather than guessing; `Tab` / `Shift-Tab` cycle all four, dimming and skipping any the
  project has nothing behind. A registry entry the other plugin's manifest defines is no
  longer reported as unmanifested — it is the tab next door.
- **Code generation is its own view.** `generate-scalardb-code`, `generate-infra-code`,
  `generate-docs` and `/product:generate-frontend` are run by hand after whichever
  pipeline designed the system and emit code into the target project rather than reports
  under `reports/`, so they no longer sit inside a pipeline tree they are not a step of.
  The Code Generation view collects them from **both** plugins, grouped by plugin, and
  each row offers its own plugin's slash command (`/product:generate-frontend`,
  `/architect:generate-infra-code`) rather than the view's. `generate-test-specs` stays in
  the architect pipeline: it writes specifications, not code. Cross-boundary dependencies
  and staleness are unaffected — `generate-scalardb-code` is still blocked by
  `design-implementation` and still goes stale when it is rerun; only the grouping and the
  progress fraction are per-view.
- **`--view=` takes the new names**: `product`, `architect`, `codegen`, `backlog`, plus
  `pipeline` (whichever pipeline this project runs, from `--plugin=` or detection) and
  `auto` (unchanged: the detected pipeline, else the backlog). `--group=core|extension`
  keeps applying to the architect pipeline view only; it has no meaning in the codegen
  view, whose groups are plugins. `--md` for the codegen view defaults to
  `reports/codegen-status.md`. `--json` gained `view`, `section`, and a per-phase
  `plugin` / `section`, and each phase's `group` is now the group header it actually
  renders under.

## [0.21.2] - 2026-08-07

### Fixed
- **The pipeline dashboard reported a finished project as entirely `pending`.** The
  progress registry held unconditional authority over a phase's status, but it is written
  by a soft "update `pipeline-progress.json`" step at the end of each SKILL.md — a step
  that is routinely skipped, and never runs at all when a phase is invoked outside an
  orchestrator. Every unstamped phase therefore stayed at the `pending` it was born with,
  so a project with all 23 phases' reports on disk rendered `2/23 完了`, with each row
  contradicting itself (`[====] 4/4 ○ pending`). `pending` is now treated as what it is —
  the initial value, asserting nothing — and loses to declared outputs that actually
  exist; `in_progress` / `completed` / `failed` / `skipped` are claims a skill really made
  and keep their authority. The disagreement is still surfaced as drift, so an unstamped
  registry stays visible rather than being silently papered over. This also restores
  staleness on those phases: a `pending` phase can never go stale, so the invalidation
  chain that un-completes everything downstream of an edited report was suppressed
  wherever the registry had gone unstamped.
- **The status dashboard's two tabs no longer contradict each other.** The backlog view's
  pipeline strip counted the progress registry directly — so its total was "however many
  phases the registry happens to mention" and it ignored staleness, leaving the same
  screen reading `pipeline 2/5` in one tab and `Phases 2/24 done` in the other one Tab
  away. The strip is now derived by the pipeline view's own state layer: the manifest
  supplies the total, the filesystem fills in phases no skill recorded, invalidated
  phases leave the completed count, and the strip carries their number (`↺ 2`).
- **The backlog view's key legend and Japanese labels caught up with the unified
  dashboard.** `Tab` (switch view), `a` (ask Claude) and `?` (help) all worked but were
  missing from the bottom bar, and four header labels stayed English under `--lang=ja`
  (`Issues 1/2 done` beside the pipeline tab's fully localized `フェーズ 1/24 完了`).
- **`/architect:investigate-security` declared an output filename it should never have
  written**: `reports/before/{project}/architect:investigate-security.md` — a colon in a
  filename, off the kebab-case convention, and unmatchable in practice. It is now
  `security-assessment.md`, in the skill and in the dashboard's output table alike.
- **A misspelled `--phase` / `--epic` is a usage error (exit 2), not an empty tree.** Both
  rendered a header with nothing under it and exited 0, which reads like "this phase is
  empty" rather than "no such phase"; they now name the real phases / Epic IDs on stderr.
  A filter that legally matches nothing — `--group=extension` on a product project —
  says so on the render ("nothing to show", plus the reason) and still exits 0.

### Changed
- **`--group` / `--phase` / `--epic` now narrow `--json` exactly as they narrow the
  tree**, instead of being silently dropped, and every JSON render carries a `filters`
  object recording what was applied (`summary` still covers the whole project). The
  per-phase footers of a filtered text render — stale, drift, failed — likewise report on
  the rows on screen rather than on phases the reader deliberately narrowed away.
- **The live dashboard notices an overwritten report.** The refresh poll compared
  directory mtimes two levels into `reports/`, and overwriting an existing file changes no
  directory mtime at all — precisely the case staleness is about, and precisely where
  architect writes (`reports/before/{project}/*.md`, `reports/review/individual/*.json`).
  It now stats the files themselves, three levels deep, under a bounded entry budget.
- **The manual extension tier is declared as completely as the core pipeline.** Its
  phases listed one output where the skill writes three or four (`estimate-cost`,
  `design-implementation`, `generate-test-specs`, `generate-scalardb-code`,
  `generate-infra-code`), so their output bars could only read 0/1 or 1/1; each now lists
  what its SKILL.md promises. `report-token-cost` joins the tier as its fifteenth member.

### Added
- **`tools/nexus-status.test.sh`** — an executable check of the dashboard's CLI contract,
  the layer above the two data modules: project resolution and the 0/1/2 exit codes, view
  selection, every output mode (including `--md` frontmatter and `--ascii` purity), the
  filters applying to `--json`, unknown filters failing as usage, the two views agreeing,
  and the refresh poll noticing an overwritten depth-3 report. The derivation test now
  also pins the extension tier against the docs and each skill's own Output table, so a
  skill added to the tier cannot quietly go unrepresented in the dashboard.
- Dashboard options that existed but were undocumented are now in the skill docs:
  `--watch[=SEC]` / `--live`, `--glyphs`, `--color` / `--no-color`, and `--plugin`.

## [0.21.1] - 2026-08-07

### Fixed
- **`completed` now expires: `/architect:report-status` and `/product:report-status` invalidate a
  finished phase when its upstream changes.** The dashboard read the progress registry as the last
  word on status, so fixing an earlier phase — rerunning it, or hand-editing the report it wrote —
  left every phase downstream sitting at `completed`, and the tree kept claiming a finished
  pipeline built from inputs that no longer existed. A completed phase whose dependency wrote an
  output *after* it finished is now shown as **`stale`** (`↺`, `@` in ASCII) in place of
  `completed`, naming the dependency that changed and when it changed. Invalidation propagates down
  the dependency graph in one topological sweep, so one edit at the top of the pipeline
  un-completes the whole chain below it: those phases leave the `n/m done` fraction and the group
  counts, become runnable again, take a rerun as their default action, answer the `f` status
  filter, and the suggested `next:` becomes the earliest of them — rerunning from the top is what
  clears the rest. Nothing is written back: the registry is untouched and `--json` carries both
  `status` (as recorded) and `display_status`. Deliberate limits, so the flag stays trustworthy: a
  5-second grace absorbs same-run write ordering, a dependency that never ran invalidates nothing,
  and a phase that declares outputs but wrote none stays plain drift — a claim already contradicted
  by the filesystem is no basis for deciding what it is older than. Asserted by
  `tools/lib/pipeline_status_data.test.py`.

## [0.21.0] - 2026-08-06

### Added
- **`/architect:report-status` and `/product:report-status` (new skills, haiku): live pipeline
  progress, in the same dashboard as the backlog.** The backlog delivery loop already had a live
  terminal view; the product and architect pipelines that precede it had none — `work/pipeline-progress.json`
  was readable only as raw JSON, and most skills only wrote to it when a phase finished, so
  "where are we right now" was unanswerable. The dashboard is now one tool, `tools/nexus-status.sh`,
  with two views switched by `Tab`: **pipeline** (new) and **backlog** (the existing one;
  `tools/backlog-status.sh` remains as a thin alias and `/architect:report-backlog-status` is
  unchanged). The pipeline view renders the phase tree grouped by category — the architect manual
  extension tier is its own foldable group — with each phase's status, how many of its declared
  `outputs:` actually exist (`[==..] 2/4`), whether it wrote a file or burned tokens in the last
  five minutes, its unmet dependencies, its model tier and its recorded cost; the product view adds
  the `validate-assumptions` gate verdict and open-assumption count in the header. Status is
  registry-first and filesystem-second: a phase with no registry entry is derived from its outputs,
  and a disagreement (`completed` with nothing written, `pending` with everything written) is
  flagged as drift rather than smoothed over. Both views share the action menu that generates the
  next slash command (clipboard, or `claude` under `--exec`), a new `a` key that asks Claude about
  the selected row with its context attached, and `?` for a help panel. `--once`, `--json` and
  `--md` render non-interactively for in-session use. New contract test:
  `tools/lib/pipeline_status_data.test.py`.
- **Progress registry `in_progress` contract (@skills/common/progress-registry.md).** Orchestrators
  (`/architect:pipeline`, `/architect:start`, `/product:start`) now write each phase twice —
  `in_progress` + `started_at` *before* invoking the skill, then `completed`/`failed` with
  `completed_at`, `outputs` and `summary` after — plus optional `note`/`updated_at` for a long
  phase's current step. This is what makes a running phase visible while it runs, and it is also
  what the token-usage hook uses to attribute cost; without it, tokens land in the pending bucket.
- **`/architect:capture-followup` (new skill, sonnet): follow-up capture for backlog delivery.**
  Work discovered mid-delivery — deferred tasks, out-of-scope findings, doc drift, split-off scope,
  waived acceptance criteria — previously dead-ended in comments and review prose. The skill
  captures it into a reviewable queue (`reports/backlog/followup-queue.md`) without interrupting
  the semi-autonomous implement run, then, after an explicit approval gate, registers the entries
  as tracker Issues labeled `status::todo`, linked to the in-flight Sub-Epic/Epic (native Epic
  link, or an unticked child box appended in place), and appended to `backlog-manifest.json` under
  a dedicated `F`-suffixed local-ID namespace (`I1.2.F1`) with an `origin` trail — disjoint by
  construction from `export-backlog`'s positional IDs, which now explicitly preserve follow-up
  nodes on `--update`. `implement-backlog`, `review-issue`, and `merge-issue` route their deferral
  points to the queue via `--queue-only`; `deliver-backlog` picks the created Issues up as
  ordinary `status::todo` work. The ID/manifest contract is asserted by
  `skills/capture-followup/followup-contract.test.py`, and the checklist contract gains the
  "append an unticked child box" operation owned by this skill.

- **`/architect:report-backlog-status` (new skill, haiku) + `tools/backlog-status.sh`: a live
  terminal dashboard for backlog delivery.** The Epic → Sub-Epic → Issue tree, foldable, with each
  item's delivery status (`todo/doing/review/done/blocked` — derived tracker-first, then
  `impl.status`, never the seed `labels` array) and its Implemented/Reviewed/Merged stage boxes;
  header shows overall Issue counts, the follow-up queue, and a pipeline phase strip. `Enter`
  opens a per-item action menu that generates the next slash command
  (`/architect:implement-backlog I1.2.3`, …) — copied to the clipboard by default, or run in the
  foreground via `claude` under `--exec`. `s`/`--sync` overlays live `glab`/`gh` labels and flags
  drift. The manifest is re-polled every 10s; `--once`/`--json`/`--md` render non-interactively.
  Built on the `token-cost-report` display layer (same `--ascii`/`--ambiguous-width` handling);
  the derivation contract is asserted by `tools/lib/backlog_status_data.test.py`.

### Changed
- **Checkboxes now render implementation state, not merge state.** The Epic/Sub-Epic child
  task-list boxes previously flipped only when `merge-issue` merged the child, so a fully
  implemented, tested, review-pending Epic still rendered 0% progress. The checklist contract now
  splits the two kinds of state: **checkboxes = implemented + tests passing** (ticked by
  `implement-backlog` once every acceptance criterion is ticked with test evidence, reconciled —
  including unticking with a reason — by `review-issue`), while **delivery state (merged/done)
  stays in the `status::*` labels and `impl.status`**. `merge-issue` no longer ticks in the normal
  flow; it verifies at merge and ticks only a missed box (the merged, CI-green result being the
  evidence). Updated across `backlog-checklists.md`, `implement-backlog`, `review-issue`,
  `merge-issue`, `deliver-backlog`, and `capture-followup`.
- **Every Epic/Sub-Epic/Issue body now carries a `## Delivery Status` section** — a `Status:` line
  mirroring the tracker label plus a stage checklist (`Implemented` / `Reviewed` / `Merged`; parents
  carry `Implemented`/`Merged`) — so the body answers "did it merge?", which the implementation
  checkboxes deliberately do not. `export-backlog` and `capture-followup` author it on new items;
  `implement-backlog`, `review-issue`, and `merge-issue` tick the stage they establish and rewrite
  the status line on every label transition; labels/`impl.status` remain the machine-readable
  source of truth. **Existing items are retrofitted**: any skill about to edit a body that lacks
  the section first appends it, initialized from the live tracker state. `export-backlog --update`
  preserves the section (and all ticked boxes) when syncing bodies.

### Documentation
- **`docs/analysis-mechanism_ja.md` (new): how the architect plugin actually analyzes existing code
  and design documents.** Walks the pipeline from `skills/common/skill-dependencies.yaml`, the two
  intake paths (`investigate` over code, `define-requirements` over RFPs/minutes/design docs), and
  the AST-first tool hierarchy (Serena MCP → Glob/Grep → Read → sub-agents), then opens the internal
  logic: symbol/reference traversal and how it detects naming drift, the two-stage rubric scoring
  that keeps evaluators on documented evidence, template-matching + gap-driven elicitation, LLM
  reading constrained by deterministic schemas, and the ubiquitous-language derivation. Closes with
  the progress-registry state machine, the exit-2 hook self-correction loop, the 5-perspective ×
  3-dimension review with its externalized quality gate, and a worked example on a fictional legacy
  EC monolith. Japanese only.

## [0.20.0] - 2026-08-05

### Added
- **`rules/scalardb-saga-patterns.md` (new rule): ScalarDB Saga.** The OKF knowledge bundle now
  carries ScalarDB Saga as a fourth product, so the toolkit treats saga orchestration as a
  first-class design option rather than a hand-rolled pattern: SAGA vs TCC selection, the
  idempotency and compensation constraints that are non-negotiable, saga definitions (declarative
  service steps vs embedded-only code steps), the saga lifecycle and `ESCALATED` operator queue,
  server vs embedded deployment with the artifact/Java matrix, and the `scalar.db.saga.server.*`
  configuration rules (security provider, `owner_id`, recovery timeout, retention).
- **ScalarDB 3.19 in the design and adoption path.** The cross-service transaction decision now
  ranks four mechanisms — shared-cluster one-phase commit, the 3.19 **Global Transaction API** with
  a Transaction Coordinator node, application-driven 2PC, and ScalarDB Saga — instead of defaulting
  to 2PC. Applied across `rules/scalardb-2pc-patterns.md` (renamed in scope to cross-service
  transactions), `design-scalardb`, `design-microservices`, `select-scalardb-edition`,
  `define-requirements`, `review-scalardb`, and `skills/common/references/interface-matrix.md`.
- **ScalarDB Saga added to the product plugin's standing technology-fitness checklist**
  (`/product:design-architecture`, `rules/product/architecture-and-tech-fitness.md`) — assessed
  every run alongside Kong, ScalarDB, ScalarDB Analytics and ScalarDL, triggered by eventual
  consistency across contexts rather than implied by a ScalarDB adoption.

### Changed
- **The greenfield applicability decision tree now routes eventual consistency to ScalarDB Saga.**
  `workflow/greenfield/01_requirements_analysis.md` Step 1.4 — the tree `/architect:define-requirements`
  actually walks — terminated the eventual-consistency branch at "ScalarDB not needed"; it now reaches
  ScalarDB Saga, gated on whether a compensation is definable for every step. The step is renamed to a
  Scalar **product** applicability assessment (ScalarDB / ScalarDB Saga / neither), assessed per
  business process, and it no longer presumes that a ScalarDB verdict implies 2PC. Step 1.5's XA
  comparison gains an application-complexity row reflecting the shared-cluster and Global Transaction
  API paths.
- **`/architect:design-scalardb-analytics` no longer claims "Enterprise Premium only"** — ScalarDB
  Analytics is a separately contracted Enterprise **Option**, so the skill now confirms licensing
  rather than assuming a Premium project has it. The same correction is applied to the edition tables
  in the Oracle / MySQL / PostgreSQL migration references (which also mislabelled ABAC as plain
  Premium rather than an Enterprise Premium Option) and to the skill-reference tables' condition
  column.
- **`/scalardb:migrate` checks whether a 1PC → 2PC migration is needed at all** before advising one —
  the shared-cluster pattern and the 3.19 Global Transaction API both keep application code one-phase
  across services — and notes that 2PC → 1PC simplification is correspondingly more often available.
- **OKF knowledge bundle updated to `7a723b8`** — adds ScalarDB 3.19 and ScalarDB Saga 3.19;
  2,015 concepts across 4 products and 21 version lines (was 1,800 / 3 / 19).
- **`rules/scalardb-edition-profiles.md` rewritten against the bundle's own feature matrix.** It
  had material errors: the SQL/JDBC/Spring Data/GraphQL interface is Enterprise **Premium**, not
  Standard, and ScalarDB Analytics is a separately contracted Enterprise **Option** rather than
  part of Premium. Now carries the five edition values the bundle uses (including
  `Enterprise Premium Option` for ABAC), the 3.19 capability table, cluster topologies for
  microservices, per-line maintenance-support windows, and the note that SLA figures come from the
  commercial contract rather than the edition name.
- **`rules/scalardb-exception-handling.md`**: the 3.19 Consensus Commit recovery APIs
  (`finishTransaction()`, `recoverRecord()`, write-set logging) are documented as low-level
  operational APIs that must not be called from application error handling, plus the new `ABORTED`
  / `ErrorInfo` semantics on the Cluster pause RPC (never unpause on `TIMED_OUT_STILL_PAUSED`).
- **`rules/scalardb-config-validation.md`**: the two properties added in 3.19, the group-commit /
  2PC incompatibility, and the `single-crud-operation` caveat.
- **ScalarDB artifact pins bumped `3.16.0`/`3.17.x` → `3.19.0`** across `spring-boot-integration`,
  all six code-pattern references, and the Oracle/MySQL/PostgreSQL migration templates; each
  coordinate verified against Maven Central and the v3.19.0 release assets.
- `/architect:design-observability` prefers ScalarDB Cluster's native OpenTelemetry support (3.19+)
  and adds saga-level signals when ScalarDB Saga is in the architecture.

## [0.19.0] - 2026-08-04

### Added
- **`/architect:report-token-cost` (new skill, haiku): report the cost the agent actually
  recorded, on the terminal.** The reporting counterpart to `/architect:estimate-token-cost` —
  where that one estimates a run a priori from lines of code, this renders what the
  `record_token_usage.py` hook logged into `work/token-usage.json` + `work/token-usage.jsonl`.
  Per-model cost is **recomputed** from `skills/common/references/model-pricing.json` rather
  than trusted from the ledger, so the report tracks price updates.
  - `tools/token-cost-report.sh` dispatches five modes over `tools/lib/token_cost_*.py`:
    an interactive **two-pane dashboard** (default on a TTY — select a phase / model / session
    / day / event above, read its detail below, where a session shows its transcript log
    including extended thinking; re-checks the ledger every 10s), `--once` for a single static
    render (summary, per-phase, per-model with input / output / cache-read / cache-write
    columns, daily timeline, top sessions, recent events), `--session=ID` for one session and
    its log non-interactively, `--follow` to stream each ledger event as it is appended, and
    `--json` / `--md` export.
  - Sessions are **named** — and their logs read — from the Claude transcripts the ledger
    points at, so the per-session table reads as prompts rather than as bare UUIDs.
  - Display options: `--since` window, `--breakdown=tokens|cost`, `--top=N`, `--lang`,
    `--currency=jpy --fx=RATE`, `--width`, `--color` / `--no-color`.

### Fixed
- **The report is measured in terminal columns, not characters.** Rules emitted one character
  per column, so on a terminal that renders East Asian *ambiguous* characters double-width a
  100-column rule drew at 200 and every separator ran past the edge; bars had the same defect.
  Both now budget columns. Tables shrink to the terminal in three passes and drop the
  per-model component columns rather than wrap, and `--follow` sizes its text columns to the
  real width instead of emitting constant 140-column lines.
- **The live dashboard no longer keeps fragments of the previous frame.** curses miscounts
  double-width cells, so its update optimizer skipped cells it believed already matched and a
  session's cost table could show the previous tab's numbers. The dashboard now forces a full
  repaint; `touchwin()` was not enough, since it re-copies the window but diffs against the
  same stale model.
- Scroll counters are drawn on the header and separator rows instead of over table content;
  the list pane never grows past its own content; and the key-bar row no longer fails its
  write on every frame by touching the bottom-right cell.

### Changed
- **New drawing options for terminals where the Unicode glyphs do not render.** `--ascii`
  (`--glyphs=ascii|unicode`) draws bars, rules and separators with `# . - | ->`; this is now
  the **default when the output language is `ja`**, since Japanese terminals commonly render
  ambiguous-width characters double-width and their fonts are chosen for kana and kanji rather
  than for shade blocks. English output keeps the Unicode set. `--ambiguous-width=1|2` tells
  the layout how many columns ambiguous characters occupy — never guessed, because no terminal
  reports the setting. `--debug[=PATH]` records the rendering environment and any dropped
  curses write. Only the *drawing glyphs* change; Japanese labels stay Unicode throughout.

## [0.18.0] - 2026-07-28

### Added
- **ScalarDB / ScalarDL implementation decisions are now grounded in version-pinned official
  documentation.** The [OKF-ScalarDB-ScalarDL](https://github.com/wfukatsu/OKF-ScalarDB-ScalarDL)
  bundle — the complete developers.scalar-labs.com docs split per product and per version
  (ScalarDB 3.14–3.18, ScalarDL 3.10–3.13, ScalarDB Community 3.4–3.13; 1,800 concepts) — is
  vendored as a git submodule at `knowledge/okf-scalardb-scalardl/`, so skills answer from the
  release a project actually runs instead of model memory or unpinned "latest" docs.
  - `rules/okf-knowledge-bundle.md` (new shared contract): resolve the bundle (submodule →
    `~/.cache/nexus-architect/` shallow clone → online docs explicitly labeled as **not**
    version-pinned), pin **product, version, and edition** before reading anything, filter
    concepts by `lifecycle_phase` (design / implement / operate) mapped to the skill families,
    never mix versions, cite each concept's canonical `resource` URL, and pin dependencies with
    the frontmatter `patch_version` — feeding the `rules/dependency-versions.md` /
    `work/version-decisions.json` flow.
  - `tools/update-okf-bundle.sh` + `/architect:update-knowledge` (new skill, haiku): fetch,
    update, and inspect the bundle from remote — no-arg *ensure* fetches only when absent,
    `update` pulls the newest state (moving the submodule pointer, to be committed to pin it),
    `status` reports the resolved path, local vs remote commits, and bundled versions.

### Changed
- **19 skills across all three plugins now consult the bundle.** `architect`: `design-scalardb`
  (Context7 demoted to fallback), `design-scalardb-analytics`, `select-scalardb-edition`
  (edition claims verified against frontmatter `editions` / `feature_status`),
  `generate-scalardb-code` (API signatures, config keys, and exception retryability come from
  the pinned release's `implement`-phase concepts), `review-scalardb` (findings cite `resource`
  URLs as evidence), `define-requirements`, `migrate-database`. `scalardb`: `docs` now searches
  the bundle first with WebFetch demoted to an explicitly-labeled fallback; `build-app`,
  `model`, `config`, `crud-ops`, `jdbc-ops`, `error-handler`, `scaffold`, `review-code`,
  `migrate`, `local-env` gain a knowledge-grounding note. `product`: `design-architecture`
  grounds ScalarDB / ScalarDL fitness claims in the bundle.
- Entry docs kept in sync: `CLAUDE.md` (Rules & References row, Conventions, command reference),
  `AGENTS.md` and `OMNIGENT.md` (grounding rule + update commands), `README.md` (clone with
  `--recurse-submodules`, new **ScalarDB / ScalarDL Knowledge Bundle** section),
  `rules/scalardb-coding-patterns.md` (bundle listed first in the rule index).

## [0.17.7] - 2026-07-27

### Documentation
- **How to invoke the codegen and delivery paths is now written down.** The codegen skills were
  catalogued but never explained: nothing stated that they sit outside `/architect:pipeline`, in what
  order they chain, or what each one needs before it can run — and the whole backlog-delivery family
  (`export-backlog`, `deliver-backlog`, `implement-backlog`, `review-issue`, `merge-issue`) was absent
  from `README.md` and `docs/skill-reference*` altogether, though `CLAUDE.md` documents it.
  - `README.md`: Quick Start gains the codegen and delivery entry points; a new **Code Generation &
    Delivery** workflow section lays out the four paths and the distinction that matters — path A
    emits a disposable scaffold under `generated/`, path B writes merge-bound code into the project's
    real source tree; new **Backlog Delivery** command table; the Implementation & Codegen table gains
    a *Requires* column; the dependency graph now explains the manual extension tier; new **Dependency
    Versions** section covering the v0.17.6 flags and the project-level option.
  - `docs/getting-started.md` / `_ja.md`: new §5 *Generating Code*, §6 *Delivering Code Through a
    Backlog*, §7 *Choosing Dependency Versions* (the ScalarDB and migration sections renumber to 8/9).
  - `docs/skill-reference.md` / `_ja.md`: the Implementation table gains a *Requires* column and the
    manual-tier note; new **Backlog Delivery** section with per-skill models and roles.

### Fixed
- `CLAUDE.md` claimed the manual extension tier could be invoked "via `/architect:start`". It cannot:
  `start` executes only the phases in `skill-dependencies.yaml`, and references no codegen skill.
  Corrected, with pointers to the new invocation chains.

## [0.17.6] - 2026-07-27

### Added
- **Dependency versions are looked up before they are pinned, and the confirmation is the user's
  choice** (`rules/dependency-versions.md`, new shared contract). The codegen skills wrote version
  numbers that came from model memory or from the examples inside this repo's own skill files — and
  those drift: `config`, `local-env`, `migrate` and the code-pattern references all pinned ScalarDB
  `3.16.0` while `spring-boot-integration.md` said `3.17.0`, with the current stable line at `3.18.0`
  (verified against `gh release list -R scalar-labs/scalardb` and
  `repo1.maven.org/.../scalardb/maven-metadata.xml`). A recalled version is an unverified claim, and a
  stale one ships into a real build.

  The contract applies to every generated file that pins a version — Gradle/Maven, `package.json`,
  image tags, Helm/Terraform/Kubernetes, CI runner images:
  - **Never write a version from memory.** Resolve it from the registry of record, with the lookup
    named per ecosystem: `repo1.maven.org/.../maven-metadata.xml` (**not** `search.maven.org`'s solr
    endpoint, whose default ordering returns an older release as if it were newest),
    `npm view <pkg> dist-tags --json` (the `latest` tag, not `next`/`canary`), `gh release list` (its
    `Pre-release` marker is explicit), the Docker Hub and Terraform registry APIs (Terraform's version
    array is **unsorted** — sort semver yourself), `helm search repo --versions`,
    `endoflife.date/api/<product>.json` for LTS and EOL dates, and context7 for compatibility
    statements.
  - **Choose stable, not merely newest.** No prereleases, no moving `:latest`/`stable` tags, prefer
    the ecosystem's LTS (usually *not* the highest number), never pin an EOL line, treat a
    brand-new major as a flag rather than a default, let the target project's existing
    lockfile/BOM/parent-POM win over "latest" (no ambient upgrades as a side effect), and gate the
    whole set on mutual compatibility — the newest of each is frequently not a working combination.
  - **Record the decision.** A version decision table (chosen / latest stable / released / source /
    why / rejected) goes into the artifact, mirrored to `work/version-decisions.json` and reused for
    7 days (`--refresh-versions` to re-resolve) so parallel sub-agents and later skills cannot pin two
    different versions of the same library.
  - **A failed lookup is never filled in with a guess.** Fall back to the project's existing pin, mark
    the entry `verified: false` with the reason, and surface it.

- **`--confirm-versions` / `--no-confirm-versions` + `options.confirm_versions`.** Whether the resolved
  set is confirmed with the user or adopted silently is configurable: the flag per run, the
  `work/pipeline-progress.json` option as the project default, and unset means interactive runs ask
  while `--auto` runs adopt. `/architect:start` and `/product:start` now ask for this preference
  alongside the output language, and `init-output` seeds it. Some situations ask regardless of the
  setting: a failed lookup, a brand-new major as the only current option, an EOL current pin, no
  compatible set without a downgrade, or a licensed/private registry requirement.

### Changed
- Wired the contract into every skill that emits a pinned file: `/architect:generate-scalardb-code`,
  `/architect:generate-infra-code`, `/architect:implement-backlog` (Step 5 — versions resolved once and
  handed to the sub-agents, with the project's lockfile binding), `/architect:design-infrastructure`
  (state the version *and* its support horizon), `/product:generate-frontend` (React/Vite/Storybook
  compatibility is explicit), `/scalardb:scaffold` (new Step 4), `/scalardb:config`,
  `/scalardb:local-env`, `/scalardb:build-app`, `/scalardb:migrate`.
- Stale in-text pins are no longer readable as current truth: `config`, `migrate`, `local-env`'s
  schema-loader commands and the migrate routers' `SCALARDB_TARGET_VERSION` now use version-agnostic
  placeholders, while the code-pattern references, `spring-boot-integration.md` and the migration
  templates carry an explicit dated-example banner pointing at the lookup rule.
- `/scalardb:local-env` no longer ships a moving `:latest` image tag — a compose file must pin a
  concrete tag to be reproducible.
- Entry docs kept in sync: `CLAUDE.md` (rules table, conventions, flags), `AGENTS.md` (the shell
  lookups Codex should use), `OMNIGENT.md`, and `skills/common/progress-registry.md` (which now
  documents the whole `options` block, including `confirm_versions`).

## [0.17.5] - 2026-07-27

### Added
- **Backlog checklists are now maintained as work progresses** (`skills/common/backlog-checklists.md`,
  new shared contract). The backlog family advanced status labels, progress comments and the
  manifest, but nothing ever flipped a markdown checkbox on the tracked items — and GitLab/GitHub
  render a task list as a progress counter, so a delivered Issue left its acceptance criteria and its
  box in the parent's task list unticked, under-reporting real progress to everyone reading the Epic.
  Two checklists, each with one exclusive owner:
  - **Child task list** (Epic `## Sub-Epics`, Sub-Epic `## Issues`) → `/architect:merge-issue`, and
    only when that child actually reaches `done`, since merging is what establishes it.
  - **Acceptance criteria** (Issue `## Acceptance Criteria`) → `/architect:implement-backlog`
    (implemented) then `/architect:review-issue` (verified).

  Rules the whole family follows: tick on evidence, never on intent; edit the body **in place**,
  flipping only the `[ ]` → `[x]` marker (never regenerate a body from `backlog-manifest.json`, which
  would discard human edits); idempotent re-runs; unticking allowed when a review or revert disproves
  a criterion, with a stated reason; skip entirely on the GitLab native-Epic / GitHub sub-issue path,
  where the parent carries links instead of a task list; `--dry-run` edits no body.

### Changed
- **`/architect:export-backlog`** authors both checklists as unticked `- [ ]` boxes — one per
  criterion, one per child — and ticks nothing itself. A Given/When/Then scenario now goes *inside* a
  single box: a criterion written as prose can never be ticked by the downstream skills.
- **`/architect:implement-backlog`** (Step 7) ticks the acceptance criteria its committed code
  satisfies (commit/test/doc as evidence) and names every box it left unticked in the same progress
  comment. It leaves the parent's task list alone — an Issue is not done until its PR/MR merges.
- **`/architect:review-issue`** (Step 5) reconciles the checklist against the review verdict before
  raising the PR/MR: confirmed criteria ticked, refuted ones unticked with the reason on the Issue,
  and anything still open surfaced in the PR/MR body.
- **`/architect:merge-issue`** reports unticked acceptance criteria at the **Step 2 confirmation
  gate** — deliberately not as a preflight check, so the "every preflight must pass" invariant stays
  absolute — and Step 4 ticks the Issue's box in its Sub-Epic, plus the Sub-Epic's box in the Epic
  when that Sub-Epic completes. Criteria the user waived are recorded in the merge comment, never
  ticked to look complete.
- **`/architect:deliver-backlog`** states that checkboxes are *output*, not resume input: stage
  selection still reads `impl.status` and the tracker labels, and a mismatched box is a defect for
  the owning skill to fix.

## [0.17.4] - 2026-07-26

### Fixed
- **`/architect:generate-docs` — three ambiguities closed after a session-wide review of the
  v0.16.2–v0.17.3 work.** None change behaviour that was already exercised; they pin down what was
  previously derivable but implicit.
  - **Standalone mode determination is now stated.** Invoked with no `--issue` and not as a step of
    another skill, the resolved root decides the mode: a root under `generated/` is scaffold,
    anything else is delivery — with `--issue` required before any tracker write, and, when the run
    has no Issue to reference, commits still landing on the working branch and drift findings going
    to the user only.
  - **The `findings` section has a stated writer and timing.** It is produced by Step 5
    verification but was listed only in Step 4's section table, leaving a first run with no stated
    writer. Step 5 now writes it after verification in scaffold mode; the Step 4 listing covers
    re-runs, where prior findings already exist to carry.
  - **The stable key list has one source of truth.** It lived in both SKILL.md prose and the
    contract test's `STABLE` set, with only a comment as sync guard. The test now parses the list
    from SKILL.md's "Section keys are stable (…)" sentence — failing hard if the sentence
    disappears, with a fallback list so the mechanics checks still run if the file is copied
    elsewhere. Verified: all 8 keys parse, both fixtures pass, the fallback path passes.

## [0.17.3] - 2026-07-26

Everything here came out of exercising the backlog-delivery path for real — the marker contract
against a live `/product:generate-frontend` scaffold, the Output Location interlock on a scratch
repository, the Step 1 sub-agent delegation, and the full tracker write path (status transitions,
progress comments, PR linkage, merge, close, roll-up) against a throwaway repository rather than
live work items.

### Fixed
- **`/architect:merge-issue` — parent completion now reaches the manifest.** Step 4 said "update the
  node", singular, alongside `pr.merged` and a merge SHA — fields that only exist on an Issue. A
  Sub-Epic or Epic transitioned to `status::done` on the tracker therefore had nothing written back.
  Observed exactly that in a real 35-node backlog: all 27 Issue nodes carried `impl`, while the Epic
  and four completed Sub-Epics had no `impl` key at all — so a later `deliver-backlog` resume, which
  reads `impl.status`, would see a finished Sub-Epic as unstarted. Step 4 now updates every node the
  roll-up moved, with `pr` fields scoped to the Issue.
- **`/architect:export-backlog`, `/architect:deliver-backlog` — the manifest's `labels` array is a
  creation seed, not live state.** It records what was attached at creation (`status::todo` plus
  type/domain labels) and is never advanced; status lives on the tracker and in `impl.status`. In the
  real backlog every node still read `status::todo` while the tracker held 7 done and 9 doing.
  Harmless today because nothing reads it, but a trap for resume logic — so `export-backlog` states
  what the field is (and that `--update` is the one case it is rewritten), and `deliver-backlog` is
  explicit that state comes from `impl.status` and the tracker, never from `labels`, with the tracker
  winning on disagreement.
- **`/architect:generate-docs` — the inventory digest separates observed from inferred.** Exercising
  the Step 1 delegation validated the design (a haiku Explore agent returned a digest covering all
  six fields, matching independently verified ground truth on every count and command, with no source
  pasted and nothing fabricated) but exposed a gap: it asserted "Node.js 18+" as inventory when
  `package.json` declares no `engines` — an inference from Vite 5's requirement. The conclusion was
  right, but the orchestrator holds only the digest and cannot tell inference from observation, so it
  reaches the README as fact, defeating the skill's central discipline. Derived values must now be
  marked `inferred: <value> (<basis>)` and are documented with their basis or hedged, never asserted
  as read from the code.
- **`/product:generate-frontend` — regeneration says so before it overwrites.** The output location
  is correct (the tree is meant to be replaced, which is why `adapt-change` re-runs the skill), but
  nothing warned that a re-run destroys hand-edits under the output root; `adapt-change` carries a
  reversibility guarantee while the skill doing the writing said nothing. It now states plainly that
  it will overwrite and confirms (unless `--auto`), offers `--out=<path>` to regenerate alongside
  instead of over, and notes that a scaffold which has graduated into a hand-maintained frontend
  belongs outside `generated/`.

### Added
- **`skills/implement-backlog/output-location.test.sh`** — the Output Location interlock asserted as
  behaviour. Builds a scratch repository whose `.gitignore` carries the usual
  `reports/`/`generated/`/`work/` block and checks that `check-ignore` rejects a source root under
  `generated/` and names the matching rule, accepts a real `services/` root inside the worktree, that
  a docs commit lands on `feature/<issue-id>-<slug>` with the Issue reference and stages the intended
  file, and that an output path git ignores stages nothing so the commit is refused rather than
  silently empty. 11 checks, exit 1 on failure.

### Changed
- Both changelogs' link-reference blocks were stale — `CHANGELOG.md` stopped at `0.8.2`, leaving 13
  tagged versions unlinked plus a broken `[0.7.0]` link to a tag that was never cut, and
  `CHANGELOG_ja.md` had no references at all. Both now carry one reference per existing tag.
- `docs/codex-gap-analysis_ja.md` said the repo currently has 80 skills; it has 87 (architect 50 /
  product 26 / scalardb 11).

## [0.17.2] - 2026-07-26

### Fixed
- **`/architect:generate-docs` — region insert and remove are now exact inverses.** Re-run testing
  showed the whitespace around a marked region was unspecified, so remove → re-insert did not
  reproduce the file and repeated cycles left whitespace-only diff noise — in a file whose whole
  point is being reviewable. The rule is now explicit: exactly one blank line separates a region
  from its neighbours (or it sits flush against start/end of file); removal takes the region plus
  the single blank line that follows it, or at end of file the one that precedes it; the file ends
  with exactly one newline and no run of two or more blank lines is introduced. Verified before the
  rule was written: under it, remove → re-insert reproduces the file byte-for-byte for both a
  mid-file and an EOF-adjacent region, and five remove/append cycles produce zero drift.

### Added
- **`skills/generate-docs/marker-mechanics.test.py` — the ownership-marker contract asserted as
  behaviour.** SKILL.md states the marker rules in prose, so a later edit could quietly break
  re-run safety. 17 checks over five properties: in-place update leaves human prose byte-identical
  and duplicates nothing; re-application is a no-op; removal takes the region without touching
  other content; keys outside the stable list are refused for both update and removal; and
  insert/remove round-trip byte-for-byte with no drift over repeated cycles. Self-contained via an
  embedded fixture, or pass a path to check a real README; exit 1 on failure, matching the
  `hooks/*.sh` CLI convention.

### Changed
- CLAUDE.md's verification note lists the new test and no longer pins a plugin version number that
  had gone stale (it said `0.15.0`); it now states that the three plugins share one version and are
  bumped together, and records the tag + GitHub release steps in the release flow.

## [0.17.1] - 2026-07-26

### Fixed
- **`/architect:generate-docs` — drift findings now have a home, and generated sections can be
  removed.** Exercising the skill against a real `/product:generate-frontend` scaffold surfaced
  three gaps:
  - **Drift findings had nowhere to go in scaffold mode.** Step 5 said to report them to the user
    and append them to the Issue, but scaffold mode has no tracker — so a run had to invent a
    section key at write time. `findings` joins the stable key list, and a table now states where
    drift goes per mode: appended to the **Issue** in delivery mode (the tracker is the record,
    nothing written into the docs), written to the **`findings` section** in scaffold mode. Drift is
    never resolved in prose either way — the docs must not assert a reconciliation the code has not
    made.
  - **No removal rule.** A marked section a later run no longer justifies — resolved drift, a
    deleted service, a surface that no longer exists — is now removed together with its markers and
    listed in the run report; a stale generated section is worse than a missing one. Only keys in
    the stable list may be removed, so hand-written content is never touched. Inventing a key
    outside the list is now forbidden, since an unrecognized key makes the region unfindable on the
    next run.
  - **Non-git targets produced a raw git error.** Delivery mode now says plainly that it cannot
    commit outside a git worktree and offers scaffold mode, which needs no repository.

  Validated on the test run against a hand-written, unmarked README: the original prose was
  preserved 24/24 lines, every generated region sat inside markers with a stable key, and the
  verification step confirmed 6/6 documented commands and 18/18 paths against the real project
  while catching three genuine documentation defects in it.

## [0.17.0] - 2026-07-25

### Added
- **`/architect:generate-docs` — documentation for the code that was generated or implemented
  (`architect` plugin, new skill). The architect plugin is now 50 skills.** Code was being emitted
  by the codegen skills and by `implement-backlog` with nothing producing the README/`docs/` that
  describe it; this skill fills that step and has a fixed place in both paths.
  - **Two modes.** *Scaffold* documents `generated/` after `generate-scalardb-code` /
    `generate-infra-code` / `/product:generate-frontend` and does not commit (that tree is
    regenerable). *Delivery* documents the resolved `source_root` on the working branch and commits
    with the Issue reference, so the docs reach the same PR/MR as the code — reusing the
    `git check-ignore` / in-worktree checks, since documentation git ignores cannot reach a PR.
  - **Updates in place.** Ownership markers (`<!-- nexus:begin:<section> -->` …
    `<!-- nexus:end:<section> -->`) scope regeneration to this skill's own regions; human-authored
    prose is preserved and an unmarked, hand-written README is never rewritten in place without
    confirmation. Section keys (`overview`, `build-and-run`, `configuration`, `layout`, `api`,
    `operations`, `traceability`) are stable, so a later run updates the same region.
  - **Documents what exists.** Content is derived from the actual code, build files and
    configuration; the design reports supply only the *why*. A verification step checks every
    documented build/run/test command against a real build target, resolves every link and path,
    rejects config keys and routes absent from the code inventory, and reports design-vs-code drift
    as a finding (appended to the Issue in delivery mode) instead of smoothing it over in prose.
  - **Cost-tiered execution.** A thin sonnet orchestrator holding digests rather than sources:
    haiku agents for the code inventory, design-intent extraction and verification; one sonnet
    agent per page in parallel; opus only for judgment-heavy design prose (2PC boundaries,
    consistency model, failure/recovery semantics).

### Changed
- **`/architect:implement-backlog` — new Step 5b documents the implemented code.** Between
  implement (Step 5) and review (Step 6), the skill now runs `/architect:generate-docs
  --scope=changed --source-root=<resolved> --issue=<iid>` and commits the doc changes to the same
  working branch, so code and documentation are reviewed and merged together in one PR/MR. Skipping
  is allowed only when the item changes no documented surface, and the skip must be justified in
  the progress comment. The sub-agent assignment table, desired outcome and acceptance criteria are
  updated accordingly.
- **`/architect:deliver-backlog`** — stage (a) now notes that the implement step carries the
  README/`docs/` updates into the same PR/MR.
- `generate-scalardb-code`, `generate-infra-code` and `/product:generate-frontend` point downstream
  to `generate-docs`; the CLAUDE.md manual extension tier records the fixed **generate code →
  `generate-docs`** ordering. AGENTS.md model tiers, README.md and
  `docs/skill-reference{,_ja}.md` are synced.

## [0.16.2] - 2026-07-25

### Fixed
- **`/architect:implement-backlog` — merge-bound code now lands in the source tree, not
  `generated/`.** The skill produces deliverables: code is committed to
  `feature/<issue-id>-<slug>`, reviewed in a PR/MR by `/architect:review-issue`, and merged by
  `/architect:merge-issue`. Defaulting its output to `generated/` contradicted that, because
  `generated/` is regenerable pipeline output that target projects commonly git-ignore alongside
  `reports/` and `work/` — so `git add` could silently stage nothing and break the
  implement → review → merge chain on an empty commit. A new **Output Location** section resolves
  the source root by precedence (`--out` → the `source_root` recorded in
  `shared-context/decisions.md` → the existing repo layout → `services/{service}/` confirmed with
  the user on a greenfield repo) and records it in `decisions.md` so every item under the Epic
  writes to the same place. Two preflight checks now gate Step 4 before any code is written:
  `git check-ignore -q <source_root>` must exit 1 (any other status is surfaced as a git error, not
  assumed safe), and the root must resolve inside the target worktree. Step 5 confines implementer
  sub-agents to the resolved root — a unit needing to write elsewhere stops and reports instead of
  widening scope — and verifies each commit actually staged the intended files (`git show --stat`),
  routing an empty commit back to Output Location instead of on to review. `generated/` keeps its
  meaning for the one-shot codegen skills (`generate-scalardb-code`, `generate-infra-code`,
  `generate-frontend`), and `--out=generated/<service>/` still selects it for throwaway
  scaffolding. `templates/output-structure.md` and the CLAUDE.md command reference are synced with
  the new contract.

## [0.16.1] - 2026-07-25

### Changed
- **`/architect:implement-backlog` — token-optimized sub-agent execution.** The skill now runs as a
  thin **sonnet** orchestrator (was opus) that delegates heavy steps to model-tiered sub-agents,
  documented in a new "Sub-Agent Execution & Model Assignment" section: parallel sonnet agents
  derive the shared-context pack (Step 1), a haiku Explore agent digests the Epic/siblings/design
  reports (Step 3), an opus agent drafts the mini-plan against Epic-wide contracts (Step 4),
  sonnet agents implement per coherent unit with opus escalation only for judgment-heavy design
  (Step 5), opus agents issue the Epic-consistency verdict and roll-up review (Step 6), and a
  haiku agent drafts progress comments and the impl-log mirror (Step 7). Two cost rules are now
  explicit: the orchestrator holds compact digests instead of full report/source bodies, and each
  step uses the cheapest capable model tier — opus is reserved for planning and consistency
  judgment. AGENTS.md model tiers and the CLAUDE.md command reference are synced (with guidance
  for runtimes without model switching to preserve the delegation structure at the session model).

## [0.16.0] - 2026-07-24

### Added
- **Backlog Delivery skill family (`architect` plugin, 5 new skills)** — takes the generated
  reports all the way to merged code on GitLab/GitHub. **architect plugin now at 49 skills.**
  - `/architect:export-backlog` — turns the product/architect reports into a three-level work-item
    hierarchy: Epic (What/Why) → Sub-Epic (What/Key Results) → Issue (How). Review-first
    (`reports/backlog/backlog-plan.md` + `backlog-manifest.json` approved before any remote write),
    idempotent re-runs, native GitLab Epics with a scoped-label fallback, GitHub label + task-list
    scheme, traceability IDs carried through every level, and `status::todo` seeded on every node.
  - `/architect:implement-backlog` — implements a selected item while keeping the whole Epic
    consistent: reads the parent Epic and same-Epic siblings, builds and consults a shared
    engineering-context pack (`reports/backlog/shared-context/`: architecture guardrails, coding
    standards, ubiquitous language, data contracts, NFR budgets, ADR-lite decisions), writes code
    to `generated/{service}/` on the shared `feature/<issue-id>-<slug>` branch contract, appends
    progress to the Epic/Sub-Epic/Issue, and runs a lightweight + on-demand (`--review-epic`)
    consistency review. Defaults to the `status::doing` item, confirming with the user.
  - `/architect:review-issue` — reviews an implemented Issue for whole-Epic consistency (parent
    Sub-Epic/Epic + related Issues), auto-fixes `[B]` blockers via fix subagents in a bounded loop
    (`--max-fix-rounds` + no-progress detection; on non-convergence writes a "decision needed"
    comment, sets `status::blocked`, and asks the user), then opens a PR/MR linked to the Issue and
    hands off for approval. Distills every round's findings into a deduplicated project knowledge
    base (`shared-context/review-knowledge.md`, `KN-` entries) consumed by later planning and
    implementation.
  - `/architect:merge-issue` — merges the approved PR/MR behind a strict preflight (open, Mergeable
    verdict, approvals, CI green, no conflicts) and an explicit confirmation gate (skippable only
    via `--yes-merge`; preflight never skippable), then closes the Issue (`status::done` — single
    authority for done), rolls up Sub-Epic/Epic progress, and triggers the whole-Epic review when a
    Sub-Epic completes.
  - `/architect:deliver-backlog` — semi-autonomous orchestrator that drives implement → review →
    (human approval) → merge per Issue under an Epic, resuming from `backlog-manifest.json`; hard
    stops at the human gates and never auto-merges unless `--yes-merge`.
- **Shared status taxonomy** across the family: `status::todo/doing/review/done/blocked` (GitHub
  `status:` form), seeded by export-backlog and advanced by the downstream skills.

## [0.15.0] - 2026-07-15

### Added
- **`architect` plugin: `/architect:estimate-token-cost` skill** — estimates the token usage and
  USD cost of running the architect pipeline on a codebase. Combines an a-priori model (lines of
  code → ingested tokens → cache-adjusted billed input, with typical/low/high bands) with measured
  actuals from `work/token-usage.json` when present (extrapolates remaining phases on partial
  runs). Distinct from `/architect:estimate-cost`, which covers infrastructure/license/operational
  costs. **architect plugin now at 44 skills.**
- **Automatic per-phase token-usage recording (`hooks/record_token_usage.py`)** — a fail-safe hook
  (`PostToolUse` on `Write|Edit|MultiEdit|Task|Agent`, plus `Stop`/`SubagentStop`) that
  incrementally parses the session transcript and attributes billed tokens (input/output,
  cache read, 5m/1h cache writes, web-search requests) to pipeline phases: `in_progress` phases
  first, then phases newly transitioned to `completed` (sweeping the pending bucket), else
  `_unassigned` at turn end. Writes `work/token-usage.json` (per-phase/per-model ledger + USD) and
  `work/token-usage.jsonl` (append-only audit log). Inert outside initialized pipeline projects;
  flock-serialized against parallel subagent firings; message-id deduped across chunk boundaries.
- **`skills/common/references/model-pricing.json`** — single source of truth for model prices
  (including time-limited introductory pricing), cache multipliers, server-tool pricing, and the
  a-priori estimation heuristics shared by the recorder hook and the estimation skill.
- **`rules/token-pricing.md`** — ledger schema (`token-usage-v2`), attribution semantics and
  caveats, estimation methodology, and the subscription-vs-API billing distinction. Referenced
  from the `CLAUDE.md` Rules & References table.

## [0.14.0] - 2026-07-13

### Added
- **Input-requirements guides (`docs/product-input-requirements.md`,
  `docs/architect-input-requirements.md`, EN/JA)** — document the information the user must supply
  to run each plugin's pipeline (entry points, required vs. recommended inputs, interactive vs.
  `--auto` mode, per-phase elicitation, and the product→architect handoff). Linked from README,
  `getting-started`, `skill-reference`, `AGENTS.md`, and `CLAUDE.md`.

## [0.13.0] - 2026-07-07

### Added
- **`product` plugin: `/product:name-product` skill** — names the product as an **alphabetic
  acronym**: a short, pronounceable Latin-letter name whose every letter is the initial of an
  English word, so the name expands into a value phrase. Grounded in vision/positioning, it
  shortlists candidates and recommends one. Optional; included in the `full` profile. New rule
  `rules/product/naming-frameworks.md`. **product plugin now at 26 skills.**
- **Omnigent compatibility layer** — `OMNIGENT.md` plus a loader (`tools/omnigent/load-skill.sh`)
  let a generic multi-agent orchestrator run the ~90 `SKILL.md` files unchanged: the loader
  resolves `plugin:skill` names to file paths, prints a translation preamble, and expands
  `${CLAUDE_PLUGIN_ROOT}`. Non-invasive (no skill files modified); ships with tests.

### Changed
- **`AGENTS.md` model-tier recommendations synced** to the current 26 product skills
  (16 opus / 10 sonnet), matching each skill's `model:` frontmatter and both dependency manifests.

### Fixed
- **Stale flat paths in the nested migrate sub-skills (30 fixes across 12 files)** — runnable
  `cd` blocks, Related Skills sections, output trees, and extractor script comments still
  referenced pre-nesting paths (e.g. `skills/analyze-mysql-schema/...` instead of
  `skills/migrate-mysql/analyze-mysql-schema/...`).
- **Documentation drift**: README skill count corrected (77 → 80); CLAUDE.md model-tier table
  corrected (`analyze` = opus, `report` = haiku) and its product tier list completed to all
  26 skills; `/product:design-architecture` added to CLAUDE.md; `/product:create-domain-story`
  and `/product:design-system` added to the skill reference (EN/JA); `generate-ui-mock`
  description updated to its actual drivers (domain stories + design system).
- **Pipeline scope clarified**: the 12 architect skills outside `skill-dependencies.yaml`
  (infrastructure, security, observability, DR, implementation, codegen, cost estimation,
  security investigation) are now documented as a **manual extension tier** not executed by
  `/architect:pipeline`; the pipeline skill's "all skills" claim was softened to match.
- **Product→architect bridge artifacts declared at the receiving end**:
  `design-microservices` lists `architecture.md` / `tech-stack-fitness.md` and `design-api`
  lists `api-design.md` as optional inputs with refine-not-rederive semantics.
- Review-phase `parallel_with` declarations made symmetric; headings normalized to
  `Desired Outcome` / `Decision Criteria` (5 skills); "Use when" triggers added to 5 scalardb
  utility skill descriptions; `workflow/` and `research/` marked with README status notes;
  documentation language policy added to README; snapshot notes added to the Codex audit docs;
  getting-started (EN/JA) now points at `samples/ec-monolith`; stale `research/` filenames
  fixed in the define-requirements brainstorm doc.

### Documentation
- `/product:generate-frontend` surfaced in the getting-started guides (EN/JA).

## [0.12.0] - 2026-06-29

### Added
- **`product` plugin: `/product:generate-frontend` skill** — turns the navigable UI mocks and the
  active design system into a **runnable React + TypeScript frontend** under `generated/frontend/`.
  Decomposes the screens with **Atomic Design** (design tokens → atoms → molecules → organisms →
  templates → pages): each `CMP-` from the design system becomes a component at its atomic level and
  each UI-mock screen becomes a page. Components are styled with **CSS Modules + CSS variables** that
  reference design tokens only (no raw values), the story flow (`next`/`prev`) is wired with
  **react-router**, and every component is registered in **Storybook** with one story per
  variant/state. Emits a self-contained, installable scaffold (React 18 + Vite + Storybook 8 + TS).
  New rule `rules/product/atomic-react-storybook.md`; traceability records `COMP-`/`PAGE-` nodes with
  Upstream `CMP-`/`TOK-`/`STORY-` references. Runs in the spec phase, after `generate-ui-mock`.
  **product plugin now at 25 skills.**

### Changed
- **`product` plugin: `/product:start` now offers `generate-frontend` as a selectable step.** After
  the UI mocks, the orchestrator asks whether to generate the runnable React + Storybook frontend
  (interactive) or follows the profile under `--auto` (included in `ux-to-spec` / `full`). New flags
  `--frontend` / `--no-frontend` force the choice; the decision is recorded in
  `work/pipeline-progress.json` → `options.frontend`. The step is non-blocking — downstream phases
  read the mocks, not the generated code.

## [0.11.0] - 2026-06-26

### Changed
- **`product` plugin: `/product:generate-ui-mock` now produces a navigable, clickable prototype**
  instead of a set of disconnected single-screen HTML files. Screens are ordered by the domain
  story's numbered activities, and each screen's flow-advancing action is a real `<a href>` to the
  next activity's screen, so a reader can click through the whole story end to end. Adds back/next
  navigation and a `step N of M` indicator per screen, branch links to alternate-path targets, and a
  per-story flow index (`{STORY}-index.html`) as the entry point. Screens use deterministic file
  names (`{STORY}-NN-{slug}.html`); a story step missing from the source renders as a disabled `TBD`
  link (never a dead end). Traceability now records `next`/`prev` screen edges.

## [0.10.0] - 2026-06-24

### Added
- **`product` plugin: `/product:create-domain-story` skill** — persona-anchored Domain Storytelling.
  Actors come from personas (`PER-`), activities from job stories (`JOB-`) ordered by the journey
  (`JNY-`), work items from the things handled. Each story is the chosen happy-path scenario for a
  persona pursuing a key job, scoped per persona×job (bounded contexts are optional enrichment via
  `--domain`). Runs in the UX phase, after journey/positioning and **before** UI mocks; outputs
  `reports/01_ux/domain-stories/` with `STORY-` traceability. The product-pipeline counterpart of
  `/architect:create-domain-story`.
- **`product` plugin: `/product:design-system` skill** — build or `--import` a **separately-managed**
  design system. Build derives **W3C DTCG** tokens (color/type/spacing/radius/elevation/motion) from
  positioning/personas/vision with a WCAG contrast gate; `--import` normalizes an existing system
  (Tailwind config / DTCG JSON / Figma Tokens / CSS theme) into the same schema. Output lives in a
  dedicated `design-system/<name>/` tree (not under `reports/`), carries a semver `manifest.json`,
  supports multiple coexisting named systems, and is **standalone** (runnable any time). The active
  system is recorded in `work/pipeline-progress.json` → `options.design_system`. New rule
  `rules/product/design-system.md`. **The product plugin now has 24 skills.**

### Changed
- **`/product:generate-ui-mock` is story-driven and design-system–styled** — screens are derived from
  the domain story for each persona×job (one activity ≈ one screen interaction), and styled by the
  active design system: its `tokens.css` is injected into every self-contained screen, rendered at
  `--fidelity=lo` (tokens only) or `mid` (tokens + `CMP-` component styles). Falls back to ad-hoc
  lo-fi styling when no system is configured. Screens now also trace `STORY-`/`CMP-`.
- **UX-phase ordering** — `create-domain-story` and `design-system` run after positioning and before
  `generate-ui-mock` in the `full` profile, so mocks render a chosen flow in a shared visual language.

## [0.9.0] - 2026-06-24

### Added
- **`product` plugin: `/product:design-architecture` skill** — synthesizes bounded contexts, API
  layers, the data model and NFRs into a runtime architecture (Mermaid container / critical-path /
  deployment-scaling views), and runs an evidence-driven **technology-fitness** assessment over a
  standing checklist — **Kong (API Gateway), ScalarDB, ScalarDB Analytics, ScalarDL** — emitting an
  Adopt / Conditional / Reject decision with rationale and architecture placement for each. A
  ScalarDB/ScalarDL *Adopt* bridges to the `architect` plugin's ScalarDB pipeline. Outputs
  `reports/03_domain/architecture.md` and `reports/03_domain/tech-stack-fitness.md`. Added to the
  `full` profile (capstone after `define-nfr`) and the dependency graph; new rule
  `rules/product/architecture-and-tech-fitness.md`. Product plugin now has 22 skills.
- **Product → architect handoff contract (`docs/design.md`)** — a single source of truth for how
  `product` output feeds the `architect` plugin, resolving previously dangling `design.md`
  references in four SKILL/rule files. Defines the artifact mapping (per-output ID prefixes →
  `define-requirements` deliverables, §1.3), the by-design gaps `product` does not supply (§1.4),
  the cross-plugin **traceability write-back** contract (`FEAT-→FR-` links, verbatim `NFR-` reuse,
  §1.5), and the canonical **adaptation-engine** spec (§7).

### Changed
- **`/architect:define-requirements` consumes product output** — auto-detects product reports under
  `reports/0*_*/`, carries product IDs forward, uses `tech-stack-fitness.md` as the ScalarDB
  applicability prior, and writes `FR-`/`NFR-` nodes back to `work/traceability.json`.
- **`/architect:start` and `/architect:pipeline` are product-aware** — run handoff detection up
  front and route to the greenfield path with product reports fed in.
- **`/product:map-domains`** now emits a coarse per-`CTX-` consistency hint (`Strong`/`Eventual`/
  `TBD`) that seeds architect's transaction-consistency classification.
- **`/architect:review-consistency`** checks cross-plugin traceability continuity.

## [0.8.2] - 2026-06-20

### Changed
- Bumped all three plugin versions to 0.8.2.

### Documentation
- Documented the `create-domain-story` (Design) and `review-report` (Reporting) skills
  in `README.md` and the skill reference (en/ja), which previously listed 41 of the 43
  architect skills.
- Corrected the `/architect:pipeline` flag reference
  (`--resume-from`, `--rerun-from`, `--skip-{phase}`, `--no-scalardb`, `--lang`).
- Surfaced the `product` plugin in the Getting Started and Codex usage guides (en/ja):
  added a "Product Direction (greenfield)" entry point, the `/product:*` skill mapping
  (`skills/product/<name>/SKILL.md`), and the product install command.

## [0.8.1] - 2026-06-20

### Fixed
- Fixed a plugin namespace collision that prevented `product:` and `scalardb:` namespaced
  skills from loading. Skills are now scoped per plugin via explicit `skills[]` arrays in
  the marketplace manifest, so each plugin registers only its own commands.

## [0.8.0] - 2026-06-20

### Added
- **`product` plugin** (21 skills, 14 rules) — a validation-driven, dialogue-based product
  direction pipeline from product vision to SLA/NFR. Extracts and validates the riskiest
  assumptions before deep design, propagates changes through a traceability graph, and hands
  off to `/architect:define-requirements` for system implementation design.

Nexus Architect is now a three-plugin toolkit (`product`, `architect`, `scalardb`)
with 75 skills total.

## [0.7.0] - 2026-06-11

### Added
- `/architect:define-requirements` skill as the greenfield entry point: functional/
  non-functional requirement classification, data and transaction requirement analysis,
  and ScalarDB applicability assessment. Supports `--input`, `--auto`, and `--no-scalardb`.

## [0.6.2] - 2026-06-11

### Added
- `/architect:create-domain-story` skill for Domain Storytelling (visualize business
  processes per domain).
- `/architect:review-report` skill to review the quality of the generated HTML report.
- `ec-monolith` sample project for toolkit validation.

### Fixed
- Resolved agent component audit findings across hooks, skills, and manifests.
- Repaired Mermaid validator block parsing and added a ubiquitous-language term alignment rule.
- Added calculation procedures and self-verification to the `investigate` skill.

## [0.6.1] - 2026-05-12

### Added
- Parallel sub-agent execution in the review and evaluation skills.
- Parallelized `migrate-oracle` SA3/SA4/SA5 stages after the schema report.

### Fixed
- Multi-perspective review fixes across 28 files.
- Corrected skill invocations and nested sub-skill paths across the migration pipeline.

## [0.6.0] - 2026-05-07

### Added
- Codex compatibility layer (`AGENTS.md`): the same skill files are usable from Codex
  without installing Claude Code plugins.

### Fixed
- Removed the `name` field from all SKILL.md files to enable `/architect:` prefix registration.
- Resolved skill audit findings (manifest naming, frontmatter, JDBC patterns).

## [0.5.0] - 2026-03-24

### Changed
- Split the ScalarDB development skills into a separate `scalardb` plugin.

## [0.4.0] - 2026-03-23

### Added
- Database migration support (Oracle / MySQL / PostgreSQL → ScalarDB): schema extraction,
  migration analysis, and stored-procedure/trigger conversion to Java.

## [0.3.0] - 2026-03-23

### Added
- ScalarDB application development skills (schema modeling, configuration, CRUD/JDBC patterns,
  scaffolding, code review, migration advisory).

## [0.2.0]

### Changed
- Restructured the repository into a Claude Code plugin-compatible layout.

[0.22.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.22.0
[0.21.2]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.21.2
[0.21.1]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.21.1
[0.21.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.21.0
[0.20.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.20.0
[0.19.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.19.0
[0.18.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.18.0
[0.17.4]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.17.4
[0.17.3]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.17.3
[0.17.2]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.17.2
[0.17.1]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.17.1
[0.17.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.17.0
[0.16.2]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.16.2
[0.16.1]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.16.1
[0.16.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.16.0
[0.15.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.15.0
[0.14.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.14.0
[0.13.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.13.0
[0.12.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.12.0
[0.11.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.11.0
[0.10.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.10.0
[0.9.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.9.0
[0.8.2]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.8.2
[0.8.1]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.8.1
[0.8.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.8.0
[0.6.2]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.6.2
[0.6.1]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.6.1
[0.6.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.6.0
[0.5.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.5.0
[0.4.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.4.0
[0.3.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.3.0
