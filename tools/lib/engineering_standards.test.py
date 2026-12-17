#!/usr/bin/env python3
"""Contract test for tools/lib/engineering_standards.py — conventions, the stack and the advice on it —
and for the skills that have to read them.

Usage: python3 tools/lib/engineering_standards.test.py     (exit 1 on failure)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import audit_log as A  # noqa: E402
import engineering_standards as S  # noqa: E402

FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def cli(project, *args):
    return subprocess.run([sys.executable, os.path.join(HERE, "engineering_standards.py"), project] + list(args),
                          capture_output=True, text=True)


def refused(call, *args, **kw):
    try:
        call(*args, **kw)
    except (ValueError, KeyError):
        return True
    return False


def project(root, name, **options):
    path = os.path.join(root, name)
    os.makedirs(os.path.join(path, "work"))
    with open(os.path.join(path, "work", "pipeline-progress.json"), "w") as fh:
        json.dump({"project_name": name, "phases": {}, "options": options}, fh)
    return path


def stack(proj, name, level="required", layer="project", category="database", **kw):
    return S.add(proj, [("stack", dict(kw, category=category, name=name, level=level))], layer)[0]


def names(proj, part=None, category="database"):
    return sorted(e["name"] for e in S.effective(proj, part) if e.get("category") == category)


def company(root, name):
    """A project on a company store of its own, which starts empty."""
    proj = project(root, name, company_standards_path="../%s-co.json" % name)
    with open(os.path.join(root, name + "-co.json"), "w") as fh:
        json.dump({"schema_version": 1, "entries": []}, fh)
    return proj


def stores(root):
    print("entries")
    p = project(root, "plain")
    out = cli(p, "list")
    check("nothing set says so, and to take the newest stable release",
          out.returncode == 0 and "no standards set" in out.stdout and "newest stable" in out.stdout, out.stdout)
    conv = S.add(p, [("convention", {"area": "naming", "rule": "Tables are singular snake_case.",
                                     "good": "order_item", "bad": "OrderItems"})], by="Dana")[0]
    check("a convention is STD-P001, must by default, stamped with who set it",
          (conv["id"], conv["level"], conv["added_by"]) == ("STD-P001", "must", "Dana"), conv)
    pg = stack(p, "PostgreSQL")
    check("a stack entry without a version means the latest stable",
          pg["id"] == "STD-P002" and pg["version"] is None and "(latest stable)" in cli(p, "list", "kind=stack").stdout)
    check("version=latest is the same as none", stack(p, "Redis", "allowed", category="library", version="latest")["version"] is None)
    check("a pinned version is printed", "21" in S.summary(stack(p, "Java", category="language", version="21")))
    check("the same thing twice is refused, naming the entry", "STD-P002" in cli(p, "add", "stack", "category=database", "name=postgresql").stderr)
    for label, kind, fields in (("an unknown area", "convention", {"area": "colour", "rule": "x"}),
                                ("an unknown category", "stack", {"category": "colour", "name": "x"}),
                                ("a stack level on a convention", "convention", {"area": "api", "rule": "x", "level": "required"}),
                                ("a convention without a rule", "convention", {"area": "api"}),
                                ("an unknown field", "stack", {"category": "ci", "name": "x", "colour": "y"})):
        check("%s is refused" % label, refused(S.add, p, [(kind, fields)]))
    check("a company entry without a company store is refused", refused(stack, p, "x", layer="company"))

    print("import and retire")
    path = os.path.join(root, "in.json")
    entries = [{"kind": "stack", "category": "ci", "name": "GitLab CI"}, {"kind": "convention", "area": "api"}]
    with open(path, "w") as fh:
        json.dump(entries, fh)
    before = len(S.effective(p))
    check("one bad entry imports none", cli(p, "import", path).returncode == 2 and len(S.effective(p)) == before)
    entries[1]["rule"] = "Paths are plural nouns."
    with open(path, "w") as fh:
        json.dump(entries, fh)
    check("a good list imports all", cli(p, "import", path).returncode == 0 and len(S.effective(p)) == before + 2)
    check("retiring needs a reason", cli(p, "retire", "STD-P001").returncode == 2)
    check("a retired entry is no longer in force and stays on file",
          cli(p, "retire", "STD-P001", "reason=dropped").returncode == 0
          and "STD-P001" not in [e["id"] for e in S.effective(p)]
          and S.load(S.store_path(p))["entries"][0]["status"] == "retired")
    check("every change is an audit event",
          {"STANDARD_ADDED", "STANDARD_RETIRED"} <= {e["event"] for e in A.read_events(p)})

    print("where the store is")
    moved = project(root, "moved", standards_path="docs/standards.json")
    stack(moved, "MySQL")
    check("options.standards_path moves the project store",
          os.path.isfile(os.path.join(moved, "docs", "standards.json")) and names(moved) == ["MySQL"])
    gone = project(root, "gone", company_standards_path="../nowhere.json")
    out = cli(gone, "list")
    check("a company store that is not there is an error, never 'no standards'",
          out.returncode == 1 and "does not exist" in out.stderr and "no standards" not in out.stdout, out.stderr)


def layers(root):
    print("the two layers")
    p = company(root, "narrow")
    for name in ("PostgreSQL", "MySQL"):
        stack(p, name, "allowed", "company", version="17" if name == "PostgreSQL" else None)
    check("the company's choices are in force", names(p) == ["MySQL", "PostgreSQL"])
    stack(p, "PostgreSQL")
    mine = [e for e in S.effective(p) if e["category"] == "database"]
    check("a project requirement out of them narrows the choice and keeps the company's version",
          [(e["name"], e["level"], e["version"]) for e in mine] == [("PostgreSQL", "required", "17")]
          and not S.conflicts(p), (mine, S.conflicts(p)))

    p = company(root, "clash")
    stack(p, "PostgreSQL", layer="company")
    stack(p, "MySQL")
    out = cli(p, "check")
    check("a project choice outside the company's is a conflict",
          out.returncode == 1 and "STD-P001" in out.stdout and "STD-C001" in out.stdout, out.stdout)
    check("list prints the conflict too", "conflict:" in cli(p, "list").stdout)
    S.retire(p, "STD-P001", "wrong")
    check("an override needs a reason", refused(stack, p, "MySQL", overrides="STD-C001"))
    check("an override names an active company entry", refused(stack, p, "MySQL", overrides="STD-C009", reason="x"))
    stack(p, "DynamoDB", overrides="STD-C001", reason="key-value load", applies_to="sessions")
    general = [e for e in S.effective(p) if e["id"] == "STD-C001"]
    check("an override for one part leaves the company entry in force elsewhere",
          not S.conflicts(p) and general and general[0]["except"] == ["sessions"]
          and names(p, "sessions") == ["DynamoDB"] and names(p, "orders") == ["PostgreSQL"], S.conflicts(p))
    stack(p, "MySQL", overrides="STD-C001", reason="estate")
    check("an override for everything removes it", "PostgreSQL" not in names(p) and not S.conflicts(p))
    S.retire(p, "STD-C001", "company moved on")
    check("an override of a retired entry is reported", any("not an active company entry" in c for c in S.conflicts(p)))

    p = company(root, "version")
    stack(p, "Java", layer="company", category="language", version="21")
    stack(p, "Java", category="language", version="17")
    check("a version other than the company's is a conflict", "sets 21" in cli(p, "check").stdout)

    p = company(root, "parts")
    stack(p, "Java", layer="company", category="language")
    stack(p, "TypeScript", layer="company", category="language", applies_to="Frontend")
    check("in one layer the entry for a part wins over the general one",
          not S.conflicts(p) and names(p, "frontend", "language") == ["TypeScript"]
          and names(p, "backend", "language") == ["Java"], S.conflicts(p))
    stack(p, "Kotlin", category="language", overrides="STD-C001", reason="team")
    check("a general project entry does not reach a part the company set",
          names(p, "frontend", "language") == ["TypeScript"] and names(p, "backend", "language") == ["Kotlin"])

    p = project(root, "single")
    stack(p, "Java", category="language")
    stack(p, "Go", category="language")
    stack(p, "JUnit", category="testing")
    stack(p, "Mockito", category="testing")
    clashes = S.conflicts(p)
    check("two required languages are a conflict, two required test libraries are not",
          len(clashes) == 1 and "Java and Go" in clashes[0], clashes)


def advice(root):
    print("advice")
    p = company(root, "advice")
    stack(p, "MySQL", layer="company", version="5.7")
    ask = dict(alternative="PostgreSQL", trigger="eol", why="5.7 is past its end of life",
               evidence="https://endoflife.date/mysql")
    first, created = S.advise(p, "STD-C001", by="design-data-layer", **ask)
    check("advice is ADV-001, open, and says what was specified",
          created and first["id"] == "ADV-001" and first["status"] == "open" and "MySQL 5.7" in first["specified"])
    check("open advice changes nothing in force", names(p) == ["MySQL"])
    check("list says that advice waits", "1 advice open" in cli(p, "list").stdout)
    check("the same advice again is not a second one", S.advise(p, "STD-C001", **ask)[1] is False)
    for label, change in (("without evidence", {"evidence": ""}), ("without a why", {"why": ""}),
                          ("with an unknown trigger", {"trigger": "taste"})):
        check("advice %s is refused" % label, refused(S.advise, p, "STD-C001", **dict(ask, **change)))
    check("advice about nothing is refused", refused(S.advise, p, "STD-C009", **ask))
    S.decide(p, "ADV-001", "declined", "Dana", "migrating next year")
    check("a declined advice is not raised again",
          S.advise(p, "STD-C001", **ask) == (S.load(S.store_path(p))["advice"][0], False) and names(p) == ["MySQL"])
    second, created = S.advise(p, "STD-C001", reopen="extended support ended", **ask)
    check("unless what changed is named", created and second["reopens"] == "ADV-001")
    company_before = open(S.store_path(p, "company")).read()
    done = S.decide(p, second["id"], "accepted", "Dana")
    entry = next(e for e in S.effective(p) if e.get("category") == "database")
    check("accepting puts a project entry in its place, at the same level and its own version",
          done["became"] == entry["id"] == "STD-P001" and names(p) == ["PostgreSQL"]
          and entry["level"] == "required" and entry["version"] is None and entry["overrides"] == ["STD-C001"]
          and not S.conflicts(p), entry)
    check("the company store is not touched", open(S.store_path(p, "company")).read() == company_before)
    check("a decided advice is not decided twice", refused(S.decide, p, second["id"], "declined"))
    check("raised, declined and accepted are audit events",
          [e["event"] for e in A.read_events(p) if e["event"].startswith("ADVICE")]
          == ["ADVICE_RAISED", "ADVICE_DECLINED", "ADVICE_RAISED", "ADVICE_ACCEPTED"])

    p = company(root, "swap")
    stack(p, "PostgreSQL", "allowed", "company")
    stack(p, "MySQL", "allowed", "company", version="5.7")
    S.advise(p, "STD-C002", "MySQL", "eol", "5.7 is past its end of life", "https://endoflife.date/mysql", version="8.4")
    S.decide(p, "ADV-001", "accepted")
    check("accepting a newer line of one choice leaves the company's other choices",
          sorted((e["name"], e["version"]) for e in S.effective(p)) == [("MySQL", "8.4"), ("PostgreSQL", None)]
          and not S.conflicts(p), S.effective(p))
    S.retire(p, "STD-P001", "again")
    stack(p, "DynamoDB", overrides="STD-C002", reason="key-value load")
    check("a project requirement that overrides one choice closes the others", names(p) == ["DynamoDB"], names(p))

    p = project(root, "own")
    stack(p, "Redis", "allowed")
    stack(p, "MySQL", "allowed")
    S.advise(p, "STD-P001", "Valkey", "licence", "licence change", "https://example.com/licence")
    S.decide(p, "ADV-001", "accepted")
    check("accepting advice on a project choice replaces that choice only", names(p) == ["MySQL", "Valkey"], names(p))
    S.add(p, [("convention", {"area": "naming", "rule": "Tables are plural.", "good": "orders"})])
    S.advise(p, "STD-P004", "Tables are singular.", "incompatibility", "the ORM expects it", "docs")
    S.decide(p, "ADV-002", "accepted")
    rules = [(e["rule"], e["good"]) for e in S.effective(p) if e["kind"] == "convention"]
    check("advice on a convention replaces its wording and its examples", rules == [("Tables are singular.", None)], rules)
    view = open(os.path.join(p, cli(p, "render").stdout.strip())).read()
    check("the view holds the stack, the conventions and the advice",
          all(t in view for t in ("Valkey", "Tables are singular.", "ADV-002", "latest stable")))
    check("usage errors exit 2", cli(p, "dance").returncode == 2 and cli(p, "advice", "status=maybe").returncode == 2)


# The skills that decide a technology, write code or judge it. Each names the store and the rule.
READERS = """
architect/design/redesign architect/design/design-aggregate architect/design/design-microservices
architect/design/design-api architect/design/design-graphql architect/design/design-data-layer
architect/design/design-scalardb architect/design/design-implementation architect/design/design-infrastructure
architect/design/design-observability architect/design/design-security
architect/codegen/generate-test-specs architect/codegen/generate-scalardb-code architect/codegen/generate-api-code
architect/codegen/generate-graphql-code architect/codegen/generate-contract-tests
architect/codegen/generate-acceptance-tests architect/codegen/generate-characterization-tests
architect/codegen/generate-infra-code architect/codegen/verify-implementation
architect/migration/implement-sql-migration architect/backlog/implement-backlog architect/backlog/review-issue
architect/review/review-consistency product/design-architecture product/generate-frontend
scalardb/scaffold scalardb/build-app scalardb/model scalardb/review-code
infra/design infra/implement infra/review
""".split()
LIST = re.compile(r"engineering_standards\.py\"\s+<project_dir>\s+list")
RULE = "@rules/delivery/engineering-standards.md"


def readers():
    print("the skills that read them")
    text = {s: open(os.path.join(ROOT, "skills", s, "SKILL.md"), encoding="utf-8").read() for s in READERS}
    silent = [s for s, body in text.items() if not LIST.search(body) or RULE not in body]
    check("each names the list command and the rule", not silent, silent)
    for entry in ("architect/entry/start", "product/start"):
        body = open(os.path.join(ROOT, "skills", entry, "SKILL.md"), encoding="utf-8").read()
        check("%s asks for standards and settles open advice" % entry,
              "define-standards" in body and "advice status=open" in body)
    body = open(os.path.join(ROOT, "skills/architect/entry/pipeline/SKILL.md"), encoding="utf-8").read()
    check("the pipeline lists open advice at the end", "advice status=open" in body)
    versions = open(os.path.join(ROOT, "rules/delivery/dependency-versions.md"), encoding="utf-8").read()
    check("the version rule puts the standards before its own choice", "engineering-standards.md" in versions)
    rule = open(os.path.join(ROOT, "rules/delivery/engineering-standards.md"), encoding="utf-8").read()
    missing = [w for w in S.AREAS + S.CATEGORIES + S.TRIGGERS if "`%s`" % w not in rule]
    check("the rule names every area, category and trigger the tool takes", not missing, missing)


def main():
    root = tempfile.mkdtemp(prefix="nx-std-")
    try:
        stores(root)
        layers(root)
        advice(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    readers()
    print("FAIL: %d" % FAILURES if FAILURES else "PASS")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
