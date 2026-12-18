# Code Intelligence

How a skill reads the structure of a target codebase. A skill names the capability it needs; this
file says which tool provides it on the runtime at hand. No skill depends on one provider being
installed, and no provider is ranked first for every question.

## Capabilities and Providers

| Capability | Question it answers | Claude Code `LSP` tool | Serena MCP | Text route |
|------------|---------------------|------------------------|------------|------------|
| Symbol discovery | Which classes, methods and functions does this file or package declare? | symbols of a file; symbol search across the workspace | `get_symbols_overview`, `find_symbol` | `rg` on the language's declaration pattern, then a targeted read |
| Definition | Where is this symbol declared? | jump to definition | `find_declaration`, `find_symbol` | `rg` on the declaration |
| Reference analysis | Who uses this symbol? | find all references | `find_referencing_symbols` | `rg` on the name, each hit checked against its import or receiver type |
| Implementations | Which classes implement this interface? | find implementations | `find_implementations` | `rg` on `implements` / `extends` / the language's equivalent |
| Call hierarchy | What calls this, and what does it call? | call hierarchy | `find_referencing_symbols`, one level per call | the reference route, repeated |
| Diagnostics | Does it still type-check? | reported after every edit | `get_diagnostics_for_file` | the project's build |
| Semantic edit | Rename or replace one symbol everywhere | none: Edit, then diagnostics | `rename_symbol`, `replace_symbol_body` | Edit, then build and tests |

Dependency and impact analysis are compositions: reference analysis over the symbols of a module
gives its fan-in and fan-out; the call hierarchy of a changed symbol gives its blast radius.

The `LSP` tool exists only under Claude Code, only for a language whose code-intelligence plugin
is installed with its language-server binary on `PATH`, and not in a cloud session. Serena exists
where its MCP server is configured. Codex and Omnigent have the text route, plus Serena when
configured.

## Choosing

1. **Look at the tool list once, at the start.** Note which of `LSP` and the Serena tools are
   present. Install nothing and ask nothing: an absent provider means the next one.
2. **Choose by the question.**
   - *Text facts* — configuration keys, dependency manifests, annotations, SQL, templates, resource
     bundles, string literals, file inventories: Glob, Grep and Read, whatever else is installed.
     A structural tool adds nothing here.
   - *Structure of a few files* — a module under about twenty source files, or a question one file
     answers: Grep and Read. Starting a language server costs more than it returns.
   - *Resolved structure* — who calls a method that shares its name with others, which
     implementation a call reaches, whether a domain symbol references an infrastructure one,
     fan-in and fan-out between modules, whether something is unused: a structural provider.
     Text matching cannot separate `OrderService.create` from `PaymentService.create`.
3. **Between structural providers:** the `LSP` tool when it covers the target's language, since it
   is part of the runtime and adds no MCP tool definitions; Serena when the `LSP` tool is absent
   or lacks the language. With both present, use one per question, not both.
4. **Read outward from symbols, not inward from files.** Symbols of a package first, then the body
   of the few that matter, then their references. A whole file is read when its body is the
   evidence, not to find out what it declares.
5. **A sweep over many packages goes to a sub-agent** (`skills/common/sub-agent-patterns.md`,
   Pattern 1), which returns the symbol map and not the files.

## Evidence

A claim that rests on references — a dependency direction, a coupling count, "unused", a
permission enforced only in one layer — says how the references were found when it was the text
route: `text-matched` beside the figure or in the sentence. A resolved result needs no label. A
score that depends on a `text-matched` count is still computed by its formula; the label tells
the reader which inputs to recheck.

When a structural provider fails mid-run (the server does not start, a query times out, the
language is unsupported), continue on the text route and label what it produces. Do not retry in
a loop and do not stop the skill.

## Using Serena

- Activate the target first: `activate_project` with `target_path`. Without it Serena answers
  about whatever project it had open.
- An analysis skill calls the read-only tools only: `get_symbols_overview`, `find_symbol`,
  `find_declaration`, `find_referencing_symbols`, `find_implementations`,
  `get_diagnostics_for_file`. The editing tools belong to skills that write merge-bound code, and
  there the change is still verified by the project's build and tests.
- Serena keeps its own data in `.serena/` inside the project it analyses. That directory is not a
  deliverable: do not write Serena memories from a skill, do not run its onboarding, and leave
  `.serena/` out of commits to the target.
- Its REPL mode, where one tool executes Python the agent wrote, is not used by any skill. The
  individual tools are.

## What Is Not Measured

Nothing here has been measured on this toolkit: the thresholds above come from published
comparisons, in which structural tools cut tool calls for cross-file work and raised cost on
small edits. `tools/eval-outcomes.sh` records `claude_options` per run, so the same task run with
and without a provider gives the comparison when one is wanted.
