#!/usr/bin/env python3
"""Contract test for `adr_records.py` — the ADR directory rules of
@rules/design/architecture-decision-records.md §2–§4, each exercised with one well-formed record and
the defect it rejects. Exit 1 on any failure."""

import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adr_records as A  # noqa: E402

checks = failures = 0


def check(label, condition, detail=""):
    global checks, failures
    checks += 1
    if condition:
        print("  ok    %s" % label)
    else:
        failures += 1
        print("  FAIL  %s%s" % (label, (" — %s" % detail) if detail else ""))


def record(rid="ADR-001", status="accepted", upstream="[CTX-001, NFR-002]", supersedes="[]",
           body=None, skill="redesign", decided="2026-08-29", schema="1", extra=""):
    body = body if body is not None else (
        "\n## Context\n\nforces\n\n## Decision\n\nWe will.\n\n"
        "## Alternatives considered\n\n| A | why |\n|---|---|\n\n## Consequences\n\nnone\n")
    return ("---\nid: %s\ntitle: \"A decision\"\nstatus: %s\nskill: %s\ndecided_at: \"%s\"\n"
            "upstream: %s\nsupersedes: %s\nschema_version: %s\n%s---\n%s"
            % (rid, status, skill, decided, upstream, supersedes, schema, extra, body))


def index(*ids):
    rows = "".join("| %s | t | accepted | redesign | 2026-08-29 | CTX-001 |\n" % i for i in ids)
    return "| ID | Title | Status | Skill | Decided | Upstream |\n|---|---|---|---|---|---|\n" + rows


def errors_of(records, index_text):
    return A.validate_directory(records, index_text)[1]


print("A well-formed directory passes")
ok = {"adr-001-context-split.md": record()}
check("one record + index → no violations", errors_of(ok, index("ADR-001")) == [],
      errors_of(ok, index("ADR-001")))
check("empty directory with no index → no violations", errors_of({}, None) == [])

print("Record shape (§2)")
for label, name, text, needle in [
    ("file name must be adr-NNN-slug", "ADR-1.md", record(), "file name"),
    ("id must match ADR-###", "adr-001-x.md", record(rid="ADR-1"), "ADR-###"),
    ("id equals the number in the file name", "adr-002-x.md", record(rid="ADR-001"), "does not match"),
    ("status is one of the four", "adr-001-x.md", record(status="done"), "status"),
    ("decided_at is a date", "adr-001-x.md", record(decided="yesterday"), "decided_at"),
    ("schema_version is 1", "adr-001-x.md", record(schema="2"), "schema_version"),
    ("upstream must be non-empty", "adr-001-x.md", record(upstream="[]"), "preference"),
    ("upstream entries are traceability ids or reports/ paths", "adr-001-x.md", record(upstream="[the boss said so]"), "neither a traceability id"),
    ("decided_at must be a real date", "adr-001-x.md", record(decided="2026-13-99garbage"), "decided_at"),
    ("the four body headings are present", "adr-001-x.md", record(body="\n## Context\n\nx\n"), "missing section"),
    ("frontmatter must be present", "adr-001-x.md", "# no frontmatter\n", "frontmatter"),
    ("supersedes itself is rejected", "adr-001-x.md", record(supersedes="[ADR-001]"), "itself"),
]:
    errs = errors_of({name: text}, index("ADR-001"))
    check(label, any(needle in e for e in errs), errs)

legacy = {"adr-001-x.md": record(upstream="[reports/02_evaluation/unified-improvement-plan.md#finding-3]")}
check("a reports/ path is an acceptable driver on the legacy path", errors_of(legacy, index("ADR-001")) == [],
      errors_of(legacy, index("ADR-001")))
ja = {"adr-001-x.md": record(upstream="[reports/review/individual/review-scalardb.json, reports/03_design/target-architecture.md#5.2-トランザクション機構]")}
check("a review .json and a Japanese #anchor are acceptable too", errors_of(ja, index("ADR-001")) == [],
      errors_of(ja, index("ADR-001")))
block = {"adr-001-x.md": record().replace("upstream: [CTX-001, NFR-002]", "upstream:\n  - CTX-001\n  - NFR-002")}
check("a block-style YAML list is parsed like a flow-style one", errors_of(block, index("ADR-001")) == [],
      errors_of(block, index("ADR-001")))

print("Cross-record rules (§4)")
errs = errors_of({"adr-003-a.md": record(rid="ADR-003"), "adr-0003-b.md": record(rid="ADR-0003")}, index("ADR-003"))
check("ADR-003 and ADR-0003 are one number, hence a duplicate", any("duplicate id" in e for e in errs), errs)
errs = errors_of({"adr-001-a.md": record(), "adr-002-b.md": record(rid="ADR-001")}, index("ADR-001"))
check("duplicate id across files is rejected", any("duplicate id" in e for e in errs), errs)
errs = errors_of({"adr-002-b.md": record(rid="ADR-002", supersedes="[ADR-001]")}, index("ADR-002"))
check("supersedes must name an existing record", any("does not exist" in e for e in errs), errs)
errs = errors_of({"adr-001-a.md": record(), "adr-002-b.md": record(rid="ADR-002", supersedes="[ADR-001]")},
                 index("ADR-001", "ADR-002"))
check("a superseded record must carry status superseded", any("not superseded" in e for e in errs), errs)
good = {"adr-001-a.md": record(status="superseded"),
        "adr-002-b.md": record(rid="ADR-002", supersedes="[ADR-001]")}
check("a coherent supersession chain passes", errors_of(good, index("ADR-001", "ADR-002")) == [],
      errors_of(good, index("ADR-001", "ADR-002")))
errs = errors_of({"adr-001-a.md": record(status="superseded")}, index("ADR-001"))
check("status superseded without a successor is rejected", any("no record supersedes" in e for e in errs), errs)

print("The index is a view of the directory (§3)")
errs = errors_of(ok, None)
check("index missing when records exist", any("index.md is missing" in e for e in errs), errs)
errs = errors_of(ok, index())
check("a record absent from the index", any("not listed" in e for e in errs), errs)
errs = errors_of(ok, index("ADR-001", "ADR-009"))
check("an index row with no record", any("no record" in e for e in errs), errs)
two = {"adr-001-a.md": record(), "adr-002-b.md": record(rid="ADR-002")}
cited_only = index("ADR-002").replace("| CTX-001 |", "| ADR-001 |")
errs = errors_of(two, cited_only)
check("a record cited in another row's Upstream cell still needs its own row",
      any("ADR-001 is not listed" in e for e in errs), errs)
prose = index("ADR-001") + "\nADR-009 was withdrawn before it was written.\n"
check("prose mentioning an id is not a row", errors_of(ok, prose) == [], errors_of(ok, prose))

print("CLI envelope")
tmp = tempfile.mkdtemp()
try:
    check("no adr/ directory → exit 0",
          subprocess.run([sys.executable, A.__file__, tmp], capture_output=True).returncode == 0)
    adr = os.path.join(tmp, A.ADR_DIR)
    os.makedirs(adr)
    with open(os.path.join(adr, "adr-001-a.md"), "w", encoding="utf-8") as f:
        f.write(record())
    r = subprocess.run([sys.executable, A.__file__, tmp], capture_output=True, text=True)
    check("missing index → exit 1 with the violation printed", r.returncode == 1 and "index.md" in r.stdout, r.stdout)
    with open(os.path.join(adr, "index.md"), "w", encoding="utf-8") as f:
        f.write(index("ADR-001"))
    r = subprocess.run([sys.executable, A.__file__, tmp], capture_output=True, text=True)
    check("well-formed → exit 0 with a summary", r.returncode == 0 and "1 records" in r.stdout, r.stdout)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print()
print("Deciders and approvers (schema_version 2, docs/decision-roles.md)")
v2 = {"adr-001-a.md": record(schema="2", extra="deciders: [architect, product owner]\napproved_by: [\"A. Owner\"]\n")}
check("a v2 record with deciders and approved_by passes", errors_of(v2, index("ADR-001")) == [],
      errors_of(v2, index("ADR-001")))
errs = errors_of({"adr-001-a.md": record(schema="2")}, index("ADR-001"))
check("v2 without deciders is rejected", any("deciders is required" in e for e in errs), errs)
errs = errors_of({"adr-001-a.md": record(schema="2", extra="deciders: [architect]\n")}, index("ADR-001"))
check("v2 accepted without approved_by is rejected", any("requires approved_by" in e for e in errs), errs)
prop = {"adr-001-a.md": record(schema="2", status="proposed", extra="deciders: [architect]\n")}
check("v2 proposed needs no approver yet", errors_of(prop, index("ADR-001")) == [],
      errors_of(prop, index("ADR-001")))
check("a v1 record without the fields still passes", errors_of(ok, index("ADR-001")) == [])
errs = errors_of({"adr-001-a.md": record(extra="deciders: []\n")}, index("ADR-001"))
check("an empty deciders list is malformed at any schema", any("non-empty list" in e for e in errs), errs)
one = {"adr-001-a.md": record(schema="2", extra="deciders: architect\napproved_by: A. Owner\nevidence: reports/x.md\n")}
check("a bare scalar is read as a one-item list", errors_of(one, index("ADR-001")) == [],
      errors_of(one, index("ADR-001")))
errs = errors_of({"adr-001-a.md": record(schema="3")}, index("ADR-001"))
check("schema_version 3 is unknown", any("schema_version must be 1 or 2" in e for e in errs), errs)

print("%d check(s), %d failure(s)" % (checks, failures))
sys.exit(1 if failures else 0)
