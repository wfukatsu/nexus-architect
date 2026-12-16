# Writing One Service in Groups of Contexts

Used by `/architect:generate-scalardb-code` when one service holds three or more bounded contexts
and none of their packages has code yet. `{base}` is the base package as a path (`com/example/ec`),
`{ctx}` a context's package under it. `${CLAUDE_PLUGIN_ROOT}` is expanded in SKILL.md and not here:
write out the absolute path SKILL.md shows, in the commands and in the prompt of step 4.

**Why copies.** Gradle locks a project directory, and it compiles whatever is in the tree. Two
sub-agents building in one directory wait for each other and fail on each other's unfinished files.
In a copy each one keeps its own test-first loop (@rules/delivery/tdd-workflow.md §6), and a build
file has one writer.

## 1. Write what the contexts share, and build it

In `generated/{service}/`, in this turn:

- the versions, decided and confirmed (SKILL.md § Dependency Versions), then `build.gradle`,
  `settings.gradle`, the wrapper, `Dockerfile`, `scalardb.properties`, the table definitions and the
  application class. Every dependency the contexts need goes in now;
- the shared packages: transaction runner, idempotency, messaging, ids, and the shared test support
  (the fake store, the base class of the `*IT` classes, the architecture rules). What a context
  extends or calls is `public`, since it is used from another package;
- **the published surface**: for each place where one context calls another, the called application
  service's signature, the types in it and its exceptions, in the called context's package. The body
  is `throw new UnsupportedOperationException("split stub")`. Read these places off the context map,
  the outbound ports and the `TX-` entries that span contexts. The owner fills the body in and keeps
  the signature.

Then compile it with `compileJava compileTestJava` through `tools/gradle-summary.py`. An error here
would be found once per group later.

## 2. Form the groups

At most four, each with whole contexts. The largest context sets how long the parallel part takes, so
put it in a group of its own and combine the small ones until no group is larger than it. Judge size
by the design: aggregates, operations, tables and `TX-` entries. More groups than that take no less
time, and each one reads the design documents again.

A `TX-` that spans contexts belongs to the context that starts it.

## 3. Make the copies

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/context-split.py" prepare generated/{service} base={base} <group>=<ctx>[,<ctx>] <group>=<ctx> …
```

It prints each copy's path with the packages that copy owns. "exists" means an earlier run stopped
before its join: run `join`, deal with what it lists, then `clean`, and only then prepare again.

## 4. Start one sub-agent per group, together

```
Agent(
  subagent_type: "general-purpose",
  model: "opus",
  run_in_background: false,
  description: "Generate {group} contexts",
  prompt: "Write the domain, application and persistence code, with its tests, of these contexts of
    {service}: {contexts}.

    Work only in {copy}, an absolute path. It is a copy of the service with the build file and the
    shared packages already in place. You own the packages {owned packages}, in src/main/java and
    src/test/java. Create and edit files there and nowhere else: what you change outside them is
    not taken over. Tests, Fakes, value-object arbitraries and the *IT classes of your TX- entries go
    inside your own packages ({ctx}/domain, {ctx}/domain/arbitraries, {ctx}/fakes, {ctx}/integration).

    Follow ${CLAUDE_PLUGIN_ROOT}/skills/architect/codegen/generate-scalardb-code/SKILL.md, sections
    Package Ownership, Knowledge Grounding, Deprecation Check, Acceptance Criteria, Domain Tests and
    Integration Tests, for your contexts. You are one part of that skill's run: do not invoke the
    skill, do not split the work further, and skip its registry, version and run-summary steps.
    From the design read the parts about your contexts: {design files and sections}.

    Bodies that throw 'split stub' in your packages are called by other contexts. Fill them in and
    keep their signatures. Such bodies in other packages stay as they are; your code compiles against
    them, and a test that would run one uses the Fake of your own outbound port.

    Build only in {copy}, through
    python3 ${CLAUDE_PLUGIN_ROOT}/tools/gradle-summary.py {copy} limit=300 -- test --tests '<Class>' -PpropertyTries=100
    and run the classes you wrote before you finish. An *IT whose transaction runs another context's
    real code compiles here and runs after the join: do not run it, name it.

    You cannot ask the user. Write nothing under reports/ or work/ other than {copy}. Return instead,
    as text: the test classes you ran with their result; the *IT classes not run and why; each change
    a shared file or a published signature needs, with the reason; contradictions in the design and
    how you resolved them; open questions; deprecated APIs used; simplifications made. Do not return
    the code."
)
```

A call refused for the sub-agent limit is handled as @skills/common/sub-agent-patterns.md
§ When a sub-agent cannot be started says. Write nothing in `generated/{service}/` while they run.

## 5. Join

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/context-split.py" join generated/{service}
```

Exit 1 comes with a list of what it did not do. Settle every line before the build:

| Line | What to do |
|------|------------|
| edited a file it does not own | Read the difference. Make the change in the service yourself if it is needed; two groups may ask for changes that conflict |
| wrote nothing in its own packages | The sub-agent ended without its work. Start that group again on the same copy, then join again |
| stub not filled | A published operation nobody implemented. Implement it |
| the service has another version / written in the service | Something wrote outside its copy. Compare both and keep the right one |
| removed a file | Delete it in the service only if nothing uses it |

Apply the shared changes the sub-agents asked for, then `clean`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/context-split.py" clean generated/{service}
```

## 6. Finish in the service

- Write the tests that belong to no single context (wiring, schema, blind-write probe).
- Run the full build of SKILL.md § Finishing the Run. It is the only evidence for the phase: a
  sub-agent's run used a reduced count and saw stubs. Fix what fails here, in the service.
- Record the open questions yourself, once for all groups: their IDs are allocated as max + 1.
- In the run summary name the groups, and write the contradictions, deprecations and simplifications
  each one returned.
