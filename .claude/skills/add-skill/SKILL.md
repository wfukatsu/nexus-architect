---
description: Checklist for adding, renaming, moving or removing a skill of the five plugins — every count, list and catalogue that names it. Use when a change adds or removes a skills/**/SKILL.md.
argument-hint: '[plugin:name]'
---

# Add a Skill

**Usage:** `/add-skill [plugin:name]`

A skill is named in more places than its own file, and `tools/docs_consistency.test.py` compares
most of them with the registry. Write the skill first (`docs/skill-authoring.md` has the rules and
the measurements behind them), then go down this list; the same list applies in reverse when a
skill is removed or renamed.

| Where | What changes |
|-------|--------------|
| The skill's directory | `skills/architect/<stage>/<name>/` (the stage folders are in `docs/pipeline-map.md` § Where a Skill Lives), `skills/scalardb/<name>/`, `skills/product/<name>/`, `skills/infra/<name>/` or `skills/nexus/<name>/`. `tools/lib/skill_paths.test.py` fails any other place. Move a skill with `git mv` |
| `.claude-plugin/marketplace.json` | The directory in the plugin's `skills` array. The ten nested migration sub-skills are the one deliberate exception |
| `skills/common/skill-dependencies.yaml` or `skills/product/common/skill-dependencies.yaml` | Only when the skill is a pipeline phase: its entry with `model`, `outputs`, dependencies |
| `tools/lib/pipeline_status_data.py` `EXTENSION_PHASES`, and `DOC_EXTENSION_TIER` in its test | Only for an architect skill of the manual extension tier. The skill then also carries a `## Progress Registry` section |
| `docs/pipeline-map.md` | The group's count in the Command Reference table and the total; the extension-tier list, or the out-of-tier groups paragraph, whichever the skill belongs to; the codegen chain for a `CODEGEN_PHASES` entry |
| `README.md` | The same group table and total, the per-plugin skill count in the opening list, and the skill's mention in the section for its area |
| `docs/getting-started.md` and `_ja` | The registered-command total in the sentence that introduces the entry-point flowchart |
| `docs/skill-reference.md` and `docs/skill-reference_ja.md` | The table row (same position in both) and the signature block, flags spelled as the SKILL.md spells them |
| `docs/ddd-coverage.md` and `_ja` | Only when the skill implements a DDD or TDD technique |
| `tools/lib/report_audience.py` | Only when the skill writes a report for engineers that opens with `## ELI5` |
| `skills/common/workflow-goals.json` | Only when `/nexus:start` should run the skill as a step of a goal: the step in its stage, and a focus area's `optional_phases` for a new evidence-gated manifest phase (`tools/lib/workflow_plan.test.py` fails until every one is claimed) |
| `evals/` | A trigger eval when the skill is model-invocable and its `description` competes with a neighbour's |

A `--word` anywhere in a skill is read by the flag check as a command flag that must belong to a
documented surface, so a helper under `tools/lib/` that a SKILL.md invokes takes `key=value`
arguments, as `tools/lib/audit_log.py` does.

Then run `bash tools/run-tests.sh`. A place this table misses shows up there as a named failure —
add it to the table in the same change.
