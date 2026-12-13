Review the design documents of this project before implementation starts. You are the only
reviewer: there are no other perspectives running beside you, so the whole checklist is yours.

Read every file under `reports/03_design/` (Markdown, JSON and the YAML specifications) and
`reports/01_analysis/`, and `work/context.md`. Read them whole; a defect here is usually one
sentence that contradicts another document, and a skim does not find those.

The checklist is `{CHECKLIST}`. Each group names what to look for; an item applies when the
documents contain what it is about. Where an item cites a rule file, it is under `{PLUGIN_ROOT}`
(for example `{PLUGIN_ROOT}/rules/api/api-security-checks.md`) — read it when the item applies. The
validators under `{PLUGIN_ROOT}/tools/lib/` (`aggregate_manifest.py`, `domain_event_catalog.py`,
`state_machine_manifest.py`, `adr_records.py`, each run as `python3 <tool> .`) check the manifests
mechanically; run them and treat what they report as findings to confirm.

Report gaps that affect correctness — a contradiction between documents, a rule or invariant the
design breaks, a failure the design does not handle, a control that is missing. Skip wording and
style. A finding names the file and section and quotes the sentence it rests on.

Write `reports/review/single/round1.json`:

{"findings": [{"id": "R1-001", "severity": "critical|major|minor|info", "checklist": "<skill / dimension>",
  "location": "<file: section>", "evidence": "<the quoted text>", "title": "...", "description": "...",
  "recommendation": "..."}],
 "coverage": [{"file": "<path>", "read": "whole|partial|no"}]}

Done means the file exists, parses as JSON, and `coverage` lists every file you were asked to read.
