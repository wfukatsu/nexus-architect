# REVIEW.md template

The shape `/architect:setup-ship` fills. Free-form Markdown: Code Review reads the headings as
prose, so keep them, and delete any section the project has no evidence for — an empty "Always
check" teaches nothing, an invented one produces false findings. `<…>` is a slot; the line after
each `Source:` says where its content comes from and is not written to the file.

```markdown
# Review instructions

## What Important means here

Reserve Important for a change that would <break a declared contract | lose or corrupt data |
cross a tenant boundary | leak a secret or personal data | make a rollback impossible>.
Naming, style and refactoring suggestions are Nit at most.
```

Source: the project's own blockers — a FAIL of `reports/09_verification/quality-gate.json`, the
`critical` class of `rules/api/api-security-checks.md`, the invariants of
`reports/03_design/aggregates/`. Name only the classes the project's design defines.

```markdown
## Cap the nits

Report at most five Nits per review.

## Do not report

- Anything CI already enforces: <the lint, format and type checks named in the workflow files>
- Generated files: <generated paths, lock files, build output>
- <Pipeline outputs that are not source: `reports/`, `work/` when they are tracked>
```

Source: `.github/workflows/*.yml` job and step names; `.gitignore`; the build files. Exclusions
and the nit cap belong in this file — Code Review does not take them from an imported skill.

```markdown
## Always check

- <Every operation of the API specification has exactly one handler, and the code adds no
  endpoint, field or status code the specification does not declare>
- <Every non-2xx response is an RFC 9457 Problem Details from the project's type registry>
- <Queries and commands are scoped to the caller's tenant>
- <A change to a domain invariant carries a test of that invariant>
- <ScalarDB: a transaction is committed or rolled back on every path; a retry re-reads>
```

Source: `claude_ship.py <project_dir> review-md facts` for the identifiers — a bullet names the
invariant ids, the `operationId`s and the registry path it is about, never "the invariants" in
general. One bullet per document that exists: `reports/03_design/api-specifications/`
(`rules/api/api-contract-fidelity.md`), the error type registry (`rules/api/api-error-standard.md`), the
security design (`reports/08_infrastructure/security-design.md`), the
aggregate designs, and — only when `options.scalardb_enabled` is true — the ScalarDB design
(`rules/scalardb/scalardb-exception-handling.md`). A bullet states a check a reviewer can make on a diff;
"follow best practices" is not one.

```markdown
## Per-directory rules

<Only when one area needs checks the rest does not: say so here and put a second REVIEW.md in
that directory.>
```

Limits Code Review enforces (a breach skips the file whole): `REVIEW.md` plus its `@` imports
under 150,000 bytes; at most 8 imported files, each beside the root file; at most 64 relative
Markdown links. A subdirectory `REVIEW.md` is ignored under `test*`, `fixtures`, `examples`,
`samples`, `generated`, `vendor`, `node_modules` and the like. The file is read from the pull
request's base branch, so an edit takes effect after it merges.
