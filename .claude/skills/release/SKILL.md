---
description: Cut a release of the five plugins — release branch, version bump, both changelogs, merge, tag, GitHub release. Run only when the user asks for a release.
argument-hint: '[x.y.z]'
disable-model-invocation: true
---

# Release

**Usage:** `/release [x.y.z]`

All five plugins ship under one version number. A release is its own pull request, opened after
the pull requests it releases are merged: the release commit touches three files and nothing else.

## Before starting

- `main` holds everything to be released, the working tree is clean, and the last run on `main` is
  green: `gh run list --branch main --limit 3`. Only the macOS capacity exception below may
  replace a hosted result. Do not tag with any other failing or unfinished check.
- The version, when not given: patch for fixes and documentation, minor for a new skill, flag or
  rule, read from what `git log v<last>..main` contains. Say which you chose and why.

## macOS capacity fallback

Use this exception for the feature PR, release PR and both merge commits. If an otherwise
successful contracts run has unassigned macOS portability jobs, use a local Mac instead of
waiting for hosted capacity. Check the trusted target SHA, then run from that checkout:

```bash
python3 tools/release_macos.py --run "$run_id" --sha "$sha" \
  --python-39 "$python39" --python-3x "$current_python" > "$evidence_file"
```

For a queued job, also pass `--capacity-job=<job-id>` from a recent macOS cancellation
with a hosted capacity annotation in this repository. For cancellations the tool checks
the job's own annotation. Match the CI interpreter versions as closely as available.
Keep evidence outside the release commit. Record the SHA, job IDs, interpreter versions
and results separately from hosted successes. Check all other workflows and recheck the
head and job states before merging or tagging. Never substitute an executed failure,
a running test, a different job or a different commit. Do not change GitHub checks.
If the helper fails, resolve the problem or wait for hosted results.

## Steps

1. `git switch -c release/x.y.z` from an up-to-date `main`.
2. Set `version` on all five plugins in `.claude-plugin/marketplace.json`, and `metadata.version`
   to the same number — five values, kept equal by `tools/docs_consistency.test.py`.
3. Add the `## [x.y.z] - YYYY-MM-DD` section at the top of `CHANGELOG.md` and of `CHANGELOG_ja.md`:
   one opening sentence naming the pull requests, then Keep a Changelog headings. The two files
   say the same thing; the Japanese one is written, not machine-translated line by line. Describe
   what changed for someone using the plugins, and name the files.
4. `bash tools/run-tests.sh` — every suite passes.
5. Commit `chore(release): x.y.z`, push, open the pull request against `main`. Wait for the checks:
   they take about half a minute to appear after `gh pr create`, so poll `gh pr checks <n>` until
   they are listed before watching them.
6. **Stop and ask before merging.** Merging, tagging and publishing are the user's decision each
   time; an earlier go-ahead does not carry to this release.
7. Once approved: merge with a merge commit (`gh pr merge <n> --merge`), `git switch main && git pull`,
   then the annotated tag `git tag -a vx.y.z -m "vx.y.z — <one-line summary>"` and `git push origin vx.y.z`.
8. `gh release create vx.y.z --title vx.y.z --notes-file <file>` with the English changelog section
   as the notes.
9. Report the release URL. The plugins installed on this machine still run the previous version;
   updating them is `claude plugin marketplace update nexus-architect` followed by
   `claude plugin update <name>@nexus-architect` for each of the five — `/reload-plugins` alone
   re-reads the cache and fetches nothing.
