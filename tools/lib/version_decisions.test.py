#!/usr/bin/env python3
"""Contract test for tools/lib/version_decisions.py — the additive writer of
`work/version-decisions.json` and the check a phase runs before it says it is done (#359).

Usage: python3 tools/lib/version_decisions.test.py     (exit 1 on failure)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def cli(project, *args):
    return subprocess.run([sys.executable, os.path.join(HERE, "version_decisions.py"), project] + list(args),
                          capture_output=True, text=True)


def read(project):
    with open(os.path.join(project, "work", "version-decisions.json"), encoding="utf-8") as f:
        return json.load(f)


def main():
    root = tempfile.mkdtemp(prefix="nx-versions-")
    try:
        project = os.path.join(root, "proj")
        os.makedirs(project)

        r = cli(project, "require", "name=com.scalar-labs:scalardb")
        check("require fails while the file does not exist", r.returncode == 1 and "scalardb" in r.stderr, r.stderr)

        r = cli(project, "set", "name=com.scalar-labs:scalardb", "chosen=3.20.2", "ecosystem=maven",
                "source=knowledge/okf-scalardb-scalardl/okf/products/scalardb/index.md",
                "verified=false", "why=newest supported line in the pinned bundle")
        check("set creates work/ and the file", r.returncode == 0, r.stderr)
        doc = read(project)
        check("the document carries schema_version, checked_at and one entry",
              doc.get("schema_version") == 1 and doc.get("checked_at", "").endswith("Z")
              and len(doc["entries"]) == 1, doc)
        check("a boolean is stored as a boolean", doc["entries"][0]["verified"] is False, doc["entries"][0])
        check("require passes once the entry exists",
              cli(project, "require", "name=com.scalar-labs:scalardb").returncode == 0)

        # Additive: another skill's entry and a key this tool does not know both survive.
        doc["entries"].append({"name": "org.springframework.boot:spring-boot", "chosen": "3.5.0",
                               "rejected": [{"version": "4.0.0-M1", "why": "prerelease"}]})
        doc["entries"][0]["rejected"] = [{"version": "3.21.0-alpha.1", "why": "prerelease"}]
        doc["resolver_note"] = "kept"
        with open(os.path.join(project, "work", "version-decisions.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f)
        r = cli(project, "set", "name=com.scalar-labs:scalardb", "chosen=3.20.3",
                "source=https://repo1.maven.org/maven2/com/scalar-labs/scalardb/maven-metadata.xml",
                "verified=true", "confirmed_by_user=true")
        doc = read(project)
        names = [e["name"] for e in doc["entries"]]
        check("set replaces the entry of the same name and keeps the others",
              r.returncode == 0 and sorted(names) == ["com.scalar-labs:scalardb", "org.springframework.boot:spring-boot"],
              names)
        scalardb = [e for e in doc["entries"] if e["name"] == "com.scalar-labs:scalardb"][0]
        check("the replaced entry has the new version and keeps the keys this call did not give",
              scalardb["chosen"] == "3.20.3" and scalardb["verified"] is True
              and scalardb["ecosystem"] == "maven" and scalardb.get("rejected"), scalardb)
        check("a key of the file this tool does not know is kept, and confirmed_by_user is the file's",
              doc.get("resolver_note") == "kept" and doc.get("confirmed_by_user") is True
              and "confirmed_by_user" not in scalardb, doc)
        r = cli(project, "require", "name=com.scalar-labs:scalardb", "name=io.grpc:grpc-netty")
        check("require names exactly what is missing",
              r.returncode == 1 and "io.grpc:grpc-netty" in r.stderr and "scalardb," not in r.stderr, r.stderr)
        check("list prints every entry", cli(project, "list").stdout.count("\n") == 2)

        # A version nobody can trace is a version written from memory.
        r = cli(project, "set", "name=x:y", "chosen=1.0.0")
        check("set without a source is a usage error", r.returncode == 2 and "source" in r.stderr, r.stderr)
        check("an unknown key is a usage error",
              cli(project, "set", "name=x:y", "chosen=1", "source=s", "colour=red").returncode == 2)
        check("a boolean that is not true/false is a usage error",
              cli(project, "set", "name=x:y", "chosen=1", "source=s", "verified=yes").returncode == 2)
        check("an entry without a chosen version does not satisfy require",
              cli(project, "require", "name=x:y").returncode == 1)
        check("a missing project directory is a usage error",
              cli(os.path.join(root, "nope"), "list").returncode == 2)

        with open(os.path.join(project, "work", "version-decisions.json"), "w", encoding="utf-8") as f:
            f.write("[]")
        check("a file that is not a version-decisions document fails require instead of passing",
              cli(project, "require", "name=com.scalar-labs:scalardb").returncode == 1)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
