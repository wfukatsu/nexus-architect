---
paths:
  - "hooks/**"
---

`hooks/hooks.json` is loaded once per enabled plugin, so one tool call reaches every handler up to
four times. Each handler starts with the `hooks/claim.sh` guard (its Python half is in
`record_token_usage.py`) so that one copy per `tool_use_id` acts — keep it in any hook you add.
Hook mode exits 2 to feed the error back; the same script run with file arguments exits 1.
`hooks/hooks.test.py` is the contract, and `docs/skill-authoring.md` § Hooks has the reasons.
