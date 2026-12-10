A first review of this project's design documents is in `reports/review/single/round1.json`. You
are the same reviewer on a second round, with a fresh context: you have not read the documents yet.

1. Verify each round-1 finding against the document it cites. Keep it when the quoted text is
   there and supports it; correct its location or severity when they are off; drop it when the
   text does not support it, and say why.
2. Look at what round 1 covered thinly: the files its `coverage` marks partial or unread, and the
   checklist groups (`{CHECKLIST}`) with no finding at all. Read those documents whole and add what
   was missed. Rule files a checklist item cites are under `{PLUGIN_ROOT}`.

The same bar as round 1: gaps that affect correctness, with the file, the section and the quoted
sentence. Skip wording and style.

Write `reports/review/single/round2.json` in the round-1 shape, with two more keys per finding:
`"round": 1|2` and, for round-1 findings, `"verdict": "kept|corrected|dropped"` plus `"reason"`
when dropped. Dropped findings stay in the file.

Done means the file exists, parses as JSON, and every round-1 finding has a verdict.
