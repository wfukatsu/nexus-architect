# Using Nexus Architect with Codex

Nexus Architect remains a Claude Code plugin, but it can also be used from Codex: the repository's `AGENTS.md` is the one entry document for every runtime, and its § Runtimes section carries the Codex translation rules.

### Instruction size

Codex reads `AGENTS.md` whole only up to `project_doc_max_bytes` (32 KiB by default) and truncates it silently past that. The repository keeps the file under 32 KiB — `tools/docs_consistency.test.py` fails when it grows past — so the default is sufficient. If you keep larger instruction files of your own above the repository, raise the budget in `~/.codex/config.toml`:

```toml
project_doc_max_bytes = 65536
```

## Setup

Clone the repository and install optional dependencies:

```bash
git clone https://github.com/wfukatsu/nexus-architect.git
cd nexus-architect
pip install -r requirements.txt
```

Optional, for Mermaid rendering:

```bash
npm install -g @mermaid-js/mermaid-cli
```

## How To Invoke Skills

Claude Code exposes slash commands such as `/nexus:start`, `/product:start`, `/architect:start`, and `/scalardb:model`.

In Codex, use the same command text in chat. Codex maps it through `AGENTS.md` § Runtimes:

- `/nexus:start ./path/to/project` reads `skills/nexus/start/SKILL.md` — the one entry point; its selections become numbered lists ([Workflow Entry Guide](workflow-entry.md))
- `/product:start` reads `skills/product/start/SKILL.md` (product skills are nested under `skills/product/`)
- `/architect:start ./path/to/project` reads `skills/architect/entry/start/SKILL.md`
- `/architect:pipeline ./path/to/project` reads `skills/architect/entry/pipeline/SKILL.md`
- `/scalardb:model` reads `skills/scalardb/model/SKILL.md`
- `/scalardb:review-code ./path/to/app` reads `skills/scalardb/review-code/SKILL.md`

An architect skill sits in the folder of its stage (`skills/architect/<stage>/<name>/`), so its path
is not derivable from its name alone. `python3 tools/lib/skill_paths.py resolve architect <name>`
prints the file `.claude-plugin/marketplace.json` registers; `commands` lists every command.

You can also ask directly, for example:

```text
Use skills/architect/design/design-microservices/SKILL.md to design the target architecture for ./target-app.
```

## Compatibility Rules

Codex interprets Claude Code tool references as local operations:

| Claude Code reference | Codex behavior |
|---|---|
| `Read` | Read files with shell commands such as `sed`, `cat`, or `rg` |
| `Write`, `Edit`, `MultiEdit` | Edit files with `apply_patch` |
| `Bash` | Run shell commands |
| `Glob`, `Grep`, `LS` | Use `rg --files`, `rg`, `find`, or `ls` |
| `WebFetch`, `WebSearch` | Use Codex web access, Context7, or approved `curl` |
| `AskUserQuestion` | Show numbered choices in chat and wait for a reply |
| `Agent` (formerly `Task`), `Subagent` | Run in the main Codex thread unless the user explicitly asks for sub-agents |
| `Skill` | Open the referenced `SKILL.md` and follow it |
| `/ship`, `/steward` (Claude Ship) | Not available: they are Claude Code commands. The delivery skills print no hand-off under Codex. The hosted half of Claude Ship — Code Review, PR Steward, Claude Approvals — acts on the GitHub pull request itself — its documented conditions are all on the GitHub side — so the PRs Codex opens under a person's account are expected to be covered when the repository has it enabled (read from the documentation, not measured), and `tools/lib/claude_ship.py <project> pr <number>` reads their state the same way. PR Steward skips pull requests authored by a bot or app identity: push under a person's GitHub account. `/architect:setup-ship` works unchanged (`rules/delivery/claude-ship.md` § 2) |

## Runtime Paths

Codex treats the repository root as `CLAUDE_PLUGIN_ROOT`. That is a reading rule for `${CLAUDE_PLUGIN_ROOT}` in a skill's text: no shell variable of that name is set, so a command that needs the path is given the repository root itself (the migration skills' STEP 0 says so).

Use these paths for normal outputs:

```text
reports/      analysis and design documents
generated/    generated code
work/         pipeline state and intermediate context
```

Some database migration skills intentionally use `.claude/configuration/databases.env` and `.claude/output/`. These are compatibility paths and can remain in place so Claude Code and Codex can share the same migration configuration.

When a skill refers to installed Claude reference docs under `.claude/docs/` or `.claude/rules/`, Codex uses the repository copies in `skills/common/references/` and the area folders of `rules/` (`docs/rules-index.md`).

When a migration skill refers to subagent prompt templates under `${CLAUDE_PLUGIN_ROOT}/subagents/<db>/` or `${CLAUDE_PLUGIN_ROOT}/skills/common/subagents/<db>/`, Codex uses `skills/common/subagents/<db>/`.

## Validation

Claude Code runs the hooks automatically: the validators as `PostToolUse` hooks, the gate hook as a `PreToolUse` hook on Bash. Codex should run them manually when relevant
(and `hooks/block-on-gate-fail.sh <project>` before a push, a PR/MR creation or a merge in Backlog Delivery —
non-zero means the quality gate verdict is FAIL and the hand-off stops; run it from the Issue's own checkout, which is how
it finds that Issue's verdict when several are delivered at once):

```bash
hooks/validate-frontmatter.sh reports/before/example/technology-stack.md
hooks/validate-mermaid.sh reports/before/example/codebase-structure.md
hooks/validate-security-masking.sh reports/before/example/technology-stack.md
```

The three validators still accept Claude Code hook JSON on stdin, so Claude Code compatibility is preserved.

The fourth hook, `hooks/record_token_usage.py`, reads a Claude Code payload from stdin and does
nothing when run by hand, so under Codex nothing observes `work/pipeline-progress.json`. When a
run stamps a phase there, append the matching audit event yourself
(`skills/common/progress-registry.md` § Audit Log):

```bash
python3 tools/lib/audit_log.py <project_dir> PHASE_STARTED phase=investigate plugin=architect
python3 tools/lib/audit_log.py <project_dir> PHASE_COMPLETED phase=investigate plugin=architect
```

## Claude Code Compatibility

The Claude Code path is unchanged:

```bash
claude plugin marketplace add wfukatsu/nexus-architect
claude plugin install product@nexus-architect --scope user
claude plugin install architect@nexus-architect --scope user
claude plugin install scalardb@nexus-architect --scope user
claude plugin install infra@nexus-architect --scope user
claude plugin install nexus@nexus-architect --scope user
```

After installation, use `/product:*`, `/architect:*`, `/scalardb:*` and `/infra:*` commands as documented in `README.md`.

Claude Code reads the same `AGENTS.md`: on v2.1.277 and later directly, and on every version through the `@AGENTS.md` import that is the whole content of the repository's `CLAUDE.md`. Claude Code never loads an imported `AGENTS.md` twice, whichever **Project instructions** setting is in effect.
