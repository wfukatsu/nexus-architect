# Security Policy

## Supported versions

The five plugins (`nexus`, `product`, `architect`, `scalardb`, `infra`) ship under one version
number. Security fixes land on `main` and go out in the next release; only the latest release is
supported.

## Reporting a vulnerability

Report privately through GitHub: **Security → Report a vulnerability** on this repository
(private vulnerability reporting). Do not open a public issue or pull request for a suspected
vulnerability.

Include:

- the affected file or command (for example a hook under `hooks/`, a script under `tools/`, or a
  skill under `skills/`), and the plugin version or commit
- what an attacker can do, and the steps or input that reproduce it
- the runtime it was observed on (Claude Code, Codex or Omnigent)

## Scope

In scope is what this repository ships: the hooks and tools that run on a user's machine, the
GitHub Actions workflows, and skill instructions that would lead an agent to leak credentials,
run unintended commands or write outside the project being worked on.

Out of scope: vulnerabilities in ScalarDB, ScalarDL, Claude Code or other upstream products —
report those to their maintainers — and the content of reports or code a skill generates for a
project, which that project reviews under its own quality gate.

## Test fixtures that look like secrets

`tools/lib/security_masking.test.py` holds dummy values in the shape of real credentials (AWS,
GitHub, Slack, Google and others) so the masking hook can be tested. None was issued by any
service. A secret-scanning alert on one of them is closed as "used in tests".
