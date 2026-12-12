# tools/omnigent

Compatibility helpers that let a generic multi-agent orchestrator (**Omnigent**) run the
nexus-architect skills, which are otherwise packaged as Claude Code plugins. See the
repository-root [`AGENTS.md`](../../AGENTS.md) § Runtimes for the runtime mapping
(tools, `Agent` dispatch, `AskUserQuestion` gating, hooks, pipeline sequencing).

These helpers are **additive and non-invasive** — they read the existing `skills/*/SKILL.md`
files and never modify them, the plugin manifest, or `AGENTS.md`.

## `load-skill.sh`

Resolves a Claude-style slash command to the matching `SKILL.md`, prints a short
**translation preamble** (how to interpret Claude-specific constructs under Omnigent),
then prints the full skill body with `${CLAUDE_PLUGIN_ROOT}` expanded to the absolute
repository root.

### Usage

```bash
bash tools/omnigent/load-skill.sh <plugin>:<name>   # architect:investigate, scalardb:model, product:define-vision
bash tools/omnigent/load-skill.sh /<plugin>:<name>  # the slash-command form; one leading `/` is dropped
bash tools/omnigent/load-skill.sh <name>            # bare name → architect (flat) namespace
bash tools/omnigent/load-skill.sh --list            # enumerate every skill across all four plugins
bash tools/omnigent/load-skill.sh --help            # usage
```

### Resolution rules (filesystem-only)

| Input                | Resolves to                       |
|----------------------|-----------------------------------|
| `architect:<name>`   | `skills/<name>/SKILL.md`          |
| `scalardb:<name>`    | `skills/<name>/SKILL.md`          |
| `product:<name>`     | `skills/product/<name>/SKILL.md`  |
| `infra:<name>`       | `skills/infra/<name>/SKILL.md`    |
| `<name>` (no prefix) | `skills/<name>/SKILL.md`          |

`architect` and `scalardb` share the flat `skills/` directory, so both prefixes resolve
flat skills identically. Nested migration sub-skills are reachable via a `parent/child`
name, e.g. `architect:migrate-oracle/migrate-oracle-to-scalardb`.

The repository root is the script's own location (`<root>/tools/omnigent/`) when that root
holds `skills/` — so a copy vendored inside another repository resolves its own skills — and
`git rev-parse --show-toplevel` only when it does not, so the loader works from **any** current
directory. It
resolves purely by filesystem and never reads `.claude-plugin/marketplace.json`.

### Exit status

- `0` — skill resolved and printed (or `--list` / `--help` succeeded).
- `1` — skill not found (stderr names exactly what was looked up).
- `2` — usage error (no/extra args, unknown option, or unknown plugin).

## `load-skill.test.sh`

Self-contained test suite. Discovers the real skill set from the filesystem (no hardcoded
counts) and exits non-zero on any failure.

```bash
bash tools/omnigent/load-skill.test.sh
```

It verifies: resolution of an architect, scalardb, and (nested) product skill; the bare-name
default; the `/plugin:name` slash form; the preamble's `--auto` rule (a question takes its
documented default and is recorded `unasked`; a gate on a push, pull/merge request, merge or
remote Issue is skipped only by its own typed flag); the root taken from the script's own
location for a vendored copy, with git as the fallback; `${CLAUDE_PLUGIN_ROOT}` substitution (and that no literal token remains);
missing-skill handling (non-zero exit + stderr message); unknown-plugin rejection; that
`--list` returns more than zero entries, exits 0, and enumerates every `SKILL.md` on disk;
and that resolution still works from a non-repo-root CWD.

## Dependencies

POSIX `bash` + coreutils (`find`, `grep`, `sed`, `basename`, `dirname`) and `git` for root
detection (with a non-git fallback). No additional language runtime is required to run the
loader or the tests. The validation hooks referenced by `AGENTS.md`
(`hooks/validate-frontmatter.sh`, `hooks/validate-mermaid.sh`,
`hooks/validate-security-masking.sh`) use `python3` (and `jq` when it is installed) exactly
as they already do under Claude Code; the loader itself does not. The token-usage hook has no
hand-run mode, so an orchestrator that stamps `work/pipeline-progress.json` appends the `PHASE_*`
audit events itself — `python3 tools/lib/audit_log.py <project_dir> PHASE_STARTED phase=<name>` before a
phase and `PHASE_COMPLETED` / `PHASE_FAILED` / `PHASE_SKIPPED` after it (the event names, not the
registry's status words; `skills/common/progress-registry.md` § Audit Log).
