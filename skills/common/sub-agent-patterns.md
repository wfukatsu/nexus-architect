# Sub-Agent Pattern Library

Eight reusable patterns for sub-agents invoked via the Agent tool during skill execution.

## Always pass `model`

A sub-agent does not run on the model of the skill that spawned it, and it does not pick up the
`model` of a skill it invokes: with no `model` on the call it runs on the sub-agent default, which
depends on the user's settings. Measured on Claude Code v2.1.293, sub-agents spawned without a
`model` ran on opus under a haiku session and under a sonnet session alike, while a call that
passed `model: "haiku"` ran on haiku.

So every call names its tier. `{phase_model}` in the patterns below is the calling skill's own
`model` (`opus` | `sonnet` | `haiku`) — a phase's sub-agents run at the phase's tier unless the
skill states a different one and why. `skills/common/subagent-model.test.py` fails a call that
omits it.

## A phase run by an orchestrator is a sub-agent

The same measurement has a second consequence. A skill's own `model` takes effect only when the
user types its command; invoked by another skill in the same turn it runs on the invoking skill's
model. An orchestrator that ran its phases inline would therefore run all of them on its own tier.
`/architect:pipeline` instead starts each phase in a sub-agent with the manifest's `model` on the
call, and that sub-agent invokes the phase's skill (`skills/architect/entry/pipeline/SKILL.md` § Phase Execution).
Measured on v2.1.294: a `sonnet` orchestrator, a phase sub-agent called with `model: "opus"`
invoking a skill whose frontmatter said `haiku`, and that skill's own sub-agent called with
`model: "haiku"` ran on sonnet, opus and haiku respectively.

Sub-agents nest up to three layers below the main conversation, so a phase run this way can still
use the patterns below. It cannot ask the user — `AskUserQuestion` is withheld from every
sub-agent — which is why only the automated orchestrator does this for every phase.

## When the result is needed, stay in the foreground

A skill that spawns sub-agents and then merges what they return needs them back before it can
finish. In an interactive session a background sub-agent's completion re-invokes the caller, so
this takes care of itself. In a non-interactive run, and inside a sub-agent, it does not: calls
issued together are launched in the background unless told otherwise, the caller's turn can end
without them, and the caller returns with its output unwritten (measured on v2.1.294 — four of six
review phases under `/architect:pipeline`). Pass `run_in_background: false` on each call there. The
orchestrators say so in the prompt they give a phase, which is why the patterns below do not
repeat it.

### A skill that splits its own work

A generation skill run for several services may give each service to a sub-agent, though no step
tells it to. That is the same case, and no orchestrator is there to say so: a headless
`/architect:generate-scalardb-code` for three services ended with exit code 0 while two of its
sub-agents were still writing, and they ended with it (#388). So a skill that emits code or tests
per service follows three rules, which it restates under **Finishing the Run**:

1. Work through the services one after another in its own turn, or start one sub-agent per
   service with `run_in_background: false` and the skill's own `model`, and wait for all of them.
   The turn does not end while a sub-agent it started is running, and its last message never
   promises work that is still to come. The skill shows the whole call, with both arguments: stated
   in a clause only, they were left out (2026-12-17, v2.1.351). Five services were then written on
   the user's sub-agent default, haiku for an opus skill, and the caller's turn ended before they
   returned, so it went on under the session's model: USD 13 of 28 (#481).
2. What was generated is built before the phase is stamped: the compile and test commands the
   skill names, per service, with their result in the run summary. A build that could not be run
   (a command the session is refused, no JDK) is said in the final message in those words and
   recorded as a `warnings` entry on the phase; the phase is then `completed` with that warning,
   never left `in_progress`. A build that ran and failed is fixed, or the phase is `failed`.
3. Before the final message, `python3 ${CLAUDE_PLUGIN_ROOT}/tools/lib/registry_check.py <project>`
   reports nothing for the skill's own entry, and that entry is not `in_progress`.

Split only where a measurement shows it is faster: two splits were built, measured and dropped.
`/architect:design-api` was split this way once, one sub-agent per service: on a five-service
system (2026-12-15, one run) the four parallel files took 4.6 of 24.6 minutes, against 19.8 for the
phase unsplit in the reference run, and its output tokens about doubled. Reading, deciding what the services share and joining the results were
the other 20 minutes, so the split was removed (#431).

`/architect:generate-scalardb-code` looked like the better case, since most of its time is file
writing. One service with six contexts was written by four parallel sub-agents, each in its own copy
(2026-12-16, one run each way from the same design): 66.6 minutes and USD 53.01, against 52.9
minutes and USD 22.37 unsplit. The sub-agents together wrote almost twice as much code, so an
estimate that assumes the same output in parallel is too optimistic. It was not merged (#428; the
code and the numbers are in #444).

Where a split is worth it, a sub-agent writes only its own files. The shared ones — the registry
entry, the graph, the ADRs, the Open Questions — are written by the skill itself after the join:
they have no lock and their IDs are allocated as max + 1, so a second writer loses an update or
duplicates an ID.

## Read-only reviewers

A sub-agent whose job is to judge and report back gets no tool that writes. The architect plugin
ships one agent for this, `skills/common/agents/design-reviewer.md` (`tools: Read, Grep, Glob`),
registered in the plugin's `agents` list in `.claude-plugin/marketplace.json` and spawned by
naming `architect:design-reviewer` as the agent type. The dimension reviewers of the seven design-review
skills use it: each returns JSON, and the skill that spawned it merges the dimensions and writes
the report. The restriction is the harness's, not the prompt's — measured on Claude Code v2.1.345,
the agent spawned from inside a `general-purpose` sub-agent listed Read, Grep and Glob as its
tools and could not create a file.

The `model` on the call still decides the tier; the agent file names none. The file lives outside
a root `agents/` directory on purpose: the five plugins share one source root, and a default
`agents/` directory would be scanned by every plugin that does not list its own. Where the type is
not registered — a runtime without plugin agents, or the plugin enabled under another name — the
call fails naming the type, and the skill repeats it with `general-purpose` and the same prompt,
which is self-contained.

## When a sub-agent cannot be started

Claude Code runs a limited number of sub-agents at once and counts the ones a sub-agent spawns
itself, so a skill that fans out inside a larger run can be refused a call ("Concurrent subagent
limit reached"). The reader it asked for is what makes its judgement independent, so being refused
is not a reason to do that part itself:

1. Keep the calls that did start. When they have returned, issue the refused calls again, one
   after another instead of together — each is still a sub-agent on the same `model` and prompt.
2. Only a call refused again in that sequence is done by the skill itself. It then names what it
   scored under `self_scored_dimensions` (the design reviews) or `self_scored_layers`
   (`/architect:evaluate-ddd`, `/architect:evaluate-mmi`) in the file it writes and says so in its reply; with every part
   delegated the list is empty.

An orchestrator keeps the load under the limit in the first place: phases that fan out go out a
few at a time (`/architect:pipeline` § Phase Execution), and a skill that re-runs the review
perspectives issues two of them, waits, then the next two.

## The advisor

A user can have Claude Code's advisor on (`advisorModel`, off by default): the working model asks a
second model for advice and stops until it answers. Sub-agents inherit it, no setting limits it for
one of them, and only an instruction makes it rarer. In a measured run each design phase asked
twice, before writing and before finishing, and some reviewers asked as well: 19 calls, about 22 of
the run's 96 minutes on the critical path (#465). So the orchestrators' phase prompts say:

- **At most one consultation per phase, after the outputs are written and before the reply.** That
  is the one to keep: phases corrected real defects right after it, such as a missing ADR.
- **None by a sub-agent a phase spawns.** A reviewer or an axis evaluator is already the second look.

Nothing changes for a user without an advisor.

## Writing a Review From Its Reviewers' Results

A design-review skill spawns one reviewer per dimension, and each returns its findings as JSON.
Writing them out again took the skill up to two minutes and reworded every finding: in one run 168
of 168 had changed and 44 had lost a third of their text or more, while no score had (#457). So a
script copies them:

1. `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/review_assemble.py" <project_dir> <perspective> begin`
   before the reviewers start. Under Claude Code the `SubagentStop` hook then saves each reply to
   `work/review-dimensions/`.
2. `… <perspective> write summary='…'` after they returned. Read the replies first: what is yours to
   decide is given by finding id, with a reason, and each field may be repeated —
   `drop='<id>:<reason>'` for a finding that another of this perspective already states or that does
   not hold, `severity='<id>:<level>:<reason>'` where the skill's own rules set the severity,
   `self_scored='<dimension>'` for one you scored. Single quotes keep `$` and backticks literal.
3. It exits 1 and writes nothing when it has no usable result for a dimension, naming it. Write that
   dimension's JSON, in the shape its prompt gives, to `work/review-dimensions/<dimension>.json` and
   run `write` again. This is the case for a reviewer that ran as `general-purpose` and for a
   dimension you scored yourself.
4. When it names every dimension — a runtime without hooks, or a run whose prompt told you to score
   them all yourself — write the report file yourself instead, in the shape the skill shows.
5. A file it wrote but reports a problem in is corrected with Edit, as is anything the skill adds to it.

## Pattern 1: Codebase Exploration

Used for surveying the structure of large codebases.

```
Agent(subagent_type="Explore",
  model="{phase_model}",
  prompt="Explore the package structure of {target_path},
    and compile a list of major modules and their dependencies in JSON format.",
  description="Codebase structure survey")
```

## Pattern 2: Previous Phase Output Ingestion

Summarize previous phase outputs via a sub-agent to protect the context window.

```
Agent(subagent_type="Explore",
  model="{phase_model}",
  prompt="Read the following files and extract the information needed for {current_skill}:
    Required: reports/02_evaluation/mmi-overview.md
    Items to extract: 1. MMI scores by module 2. BC candidates 3. Key improvement areas
    Return the results in Markdown format.",
  description="Previous phase output ingestion")
```

## Pattern 3: Architecture Analysis

Detection and evaluation of microservice patterns.

```
Agent(subagent_type="general-purpose",
  model="{phase_model}",
  prompt="Analyze the architecture patterns of the target system:
    - Communication patterns (synchronous/asynchronous)
    - Data ownership patterns
    - Failure propagation paths",
  description="Architecture pattern analysis")
```

## Pattern 4: Code Generation

Code synthesis from design specifications.

```
Agent(subagent_type="general-purpose",
  model="{phase_model}",
  prompt="Generate Spring Boot + ScalarDB code based on the following design specification:
    - Entities: {entities}
    - Repositories: {repositories}
    Refer to @rules/scalardb/scalardb-coding-patterns.md",
  description="ScalarDB code generation")
```

## Pattern 5: Entity Extraction

Automatic identification of domain models.

```
Agent(subagent_type="Explore",
  model="{phase_model}",
  prompt="Extract domain entities from {target_path}:
    - Class names, attributes, and relationships
    - Business rules (validations)
    Return the results in table format.",
  description="Entity extraction")
```

## Pattern 6: Comparative Analysis

Cross-cutting comparison of multiple documents.

```
Agent(subagent_type="general-purpose",
  model="{phase_model}",
  prompt="Perform a comparative analysis of the following two design proposals:
    - Proposal A: {file_a}
    - Proposal B: {file_b}
    Comparison axes: performance, maintainability, migration cost, risk",
  description="Design proposal comparison")
```

## Pattern 7: Multi-Document Integration

Consolidate multiple analysis results into a single report.

```
Agent(subagent_type="general-purpose",
  model="{phase_model}",
  prompt="Consolidate the following analysis results into an integrated report:
    {file_list}
    Eliminate duplicates and organize by priority.",
  description="Analysis result integration")
```

## Pattern 8: Constraint Satisfaction Verification

Feasibility verification of a design.

```
Agent(subagent_type="general-purpose",
  model="{phase_model}",
  prompt="Verify whether the following design satisfies the constraint conditions:
    Design: {design_file}
    Constraints: 2PC max 3 services, OCC conflict rate below 5%, latency under 100ms
    Report any violations and suggest alternatives.",
  description="Constraint satisfaction verification")
```
