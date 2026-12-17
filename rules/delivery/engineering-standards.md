---
description: The coding conventions, naming rules and software stack a company or project sets — must-use versus selectable entries, how they bind the skills, and how to advise a better fit without deviating. Read before choosing a technology, naming anything or writing code.
---

# Engineering Standards

What a company or a project has already decided about how software is written and what it is built
on. `/architect:define-standards` records it; every skill that chooses a technology, names something
or writes code reads it first:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list [applies_to=backend]
```

The command finds the stores itself, prints what is in force and names the conflicts. Nothing set
is a normal answer: choose on the merits, and take versions as §3 says. Exit 1 means a store the
project names cannot be read: stop and say so, because it is not the same as having no standards.

## 1. Two layers

| Layer | File | IDs |
|-------|------|-----|
| Company | the file `options.company_standards_path` names; many projects read the same one | `STD-C###` |
| Project | `work/engineering-standards.json`, or `options.standards_path` | `STD-P###` |

`work/` is git-ignored, so a team that wants its standards reviewed and versioned puts
`standards_path` inside its source tree. Every change goes through the tool. An entry is never
edited or deleted: it is retired with a reason and a new one added.

The company layer holds unless the project says otherwise **with a reason**. A project entry may:

- **narrow** the company's selectable entries to one or some of them, with nothing more to say;
- **override** a company entry by naming it (`overrides=STD-C001`) and giving `reason=`, for
  everything or for one part of the system (`applies_to=`).

Any other disagreement is a conflict, which `list` and `check` report. Until a person settles it
the company entry holds.

## 2. What an entry says

**Convention** — `area` (`naming`, `code`, `api`, `database`, `testing`, `security`,
`infrastructure`, `frontend`, `git`, `documentation`, `other`), one checkable `rule`, a `good` and a
`bad` example where they help, and a level:

- `must` — output that breaks it is wrong: fix it before finishing; a review reports it as a major
  finding.
- `should` — follow it, or say in the output why not; a review reports it as a minor one.

`enforced_by` names the formatter or linter configuration that checks it. Generated projects wire
that file into their build instead of writing another, and the rule is then checked by the tool.

**Stack entry** — `category`, `name`, an optional `version`, an optional `applies_to` (a part of the
system: `backend`, `frontend`, a service name) and a level:

- `required` — **a constraint.** Use it. Where it does not fit, use it all the same and advise (§4).
- `allowed` — **a choice.** Pick among the allowed entries of that category, and record why that
  one. Something outside the list is advice (§4), not a choice.

A category is one of two kinds. A part of the system has one of each of these: `language`,
`runtime`, `framework`, `build-tool`, `database`, `messaging`, `cloud`, `orchestration`, `iac`, `ci`,
`identity` — so two required entries there are a conflict unless `applies_to` separates them. It
has as many as it needs of these: `library`, `testing`, `observability`, `security`, `other`.

A category with no entry is open: the skill chooses, and records the choice as it always has.

Standards do not outrank the rules that keep the output correct: the transaction and exception
rules of `rules/scalardb/`, the quality gate and the security checks hold whatever an entry says.
Report an entry that contradicts one of them as advice with trigger `incompatibility`.

## 3. Versions

| The entry | Version used |
|-----------|--------------|
| names a version (`21`, `3.4.x`, `>=16 <18`) | the newest stable release inside it; an exact one as it stands |
| names none | the newest stable release of a supported line, looked up (@rules/delivery/dependency-versions.md §1–§2) |
| does not exist (nothing set for the category) | the same: looked up, newest stable, LTS where the ecosystem has one |

In a codebase that exists, its lockfile or BOM still says what is pinned today. When that disagrees
with an entry that names a version, report both and ask; do not bump it as a side effect, and do not
quietly keep it either. The confirmation setting of @rules/delivery/dependency-versions.md §4 applies
unchanged.

## 4. Advice: follow the standard, and say what would be better

When something suits the project better than what was specified, **use what was specified and
record the advice**. This holds for `required` and `allowed` entries and for conventions, in every
mode.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> advise about=STD-C001 \
  alternative="PostgreSQL" trigger=eol why="…" evidence="…" cost="…" by=<this skill>
```

Advise only on a reason this project can check, and give the evidence — a URL that was read, an
`NFR-` / `FR-` id, a measured figure:

| `trigger` | When |
|-----------|------|
| `eol` | the line is past its end of support, or will be before the system goes live |
| `vulnerability` | a known high or critical vulnerability with no fixed release inside the constraint |
| `licence` | the licence does not allow the intended use, or changed |
| `requirement` | a recorded requirement it cannot meet |
| `incompatibility` | it does not work with another entry, the pinned ScalarDB edition or a rule here |
| `cost` | a material difference in running or licence cost, with the figures |
| `fit` | the project's recorded needs match the alternative clearly better; name the needs and what the specified one lacks |

Newer, more popular or more familiar is not a reason. `cost=` says what moving would take, so the
person deciding sees both sides. Advise once per alternative: the tool returns the advice already on
file, and a declined one stays declined unless `reopen=` names what has changed since.

**Who decides.** A person, and nobody else: `decide ADV-001 accepted|declined`. An interactive skill
puts a new advice to the user with AskUserQuestion before it writes the output the answer would
change — the specified item first, the alternative with its evidence and cost second. An unattended
run leaves it open, carries on with what was specified, and lists it in its final message;
`/architect:start` and `/product:start` settle the open ones before the next design phase.

Accepting writes a project entry in place of the one the advice is about, at the same level. The
company store is never changed by it: whoever owns the standard changes it there.

## 5. In the output

- Cite the id where an entry decided something (`PostgreSQL — STD-C001, required`), in the decision
  record or the technology table the skill already writes. An ADR names it as a constraint.
- Advice raised in the run goes in the same place, one line each, with its `ADV-` id and status.
- A skill that hands work to a sub-agent passes the entries with it; a sub-agent does not know them
  otherwise.
- A review checks `must` and `required` entries against what was produced and names the id in the
  finding. An entry with accepted advice is reviewed against its replacement.
