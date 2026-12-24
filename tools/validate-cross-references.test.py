#!/usr/bin/env python3
"""Contract test for tools/validate-cross-references.py — the cross-reference gate that
/architect:design-api and /architect:design-scalardb run over a project.

Usage: python3 tools/validate-cross-references.test.py     (exit 1 on failure)
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "validate-cross-references.py")

FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def run(project):
    """(exit code, finding lines) as the skills run it: from the project, with `.`."""
    p = subprocess.run([sys.executable, TOOL, "."], cwd=project, capture_output=True, text=True)
    return p.returncode, [l for l in p.stderr.splitlines() if l.startswith("[")], p


def project(root, name, files):
    path = os.path.join(root, name)
    os.makedirs(os.path.join(path, "reports"))
    for rel, text in files.items():
        write(path, rel, text)
    return path


DOC = "reports/03_design/api-design.md"
HEADINGS = "# API design\n\n## 1. Scope\n\n## 2. Errors\n\n### 2.1 Problem details\n\n"


def main():
    root = tempfile.mkdtemp(prefix="nx-xref-")
    try:
        print("section references")
        clean = project(root, "clean", {DOC: HEADINGS + (
            "Errors follow §2.1, scope is §1.\n"
            "The security model is in security.md §4 and @rules/api-design.md §7.\n")})
        code, found, p = run(clean)
        check("a self-reference to a numbered heading and a file-qualified reference are clean",
              code == 0 and found == [] and "clean" in p.stdout, p.stderr)

        aliases = project(root, "aliases", {DOC: HEADINGS + (
            "引用の略記: TP = reports/03_design/transformation-plan.md、ENV = キットの rules/infra/environments.md。\n"
            "ENV §0。参照は TP §7。\n"
            "See ENV §1 and §15 here.\n"
            "~~~text\nFAKE = rules/infra/environments.md\n~~~\n"
            "FAKE §16, XENV §17, ENV text §18.\n"
            "LOCAL = configuration\nLOCAL §19.\n"
            "SELF = reports/03_design/api-design.md\nSELF §21.\n"),
            "reports/other.md": "ENV §20\n"})
        code, found, _ = run(aliases)
        check("only a directly preceding Markdown alias declared outside fences in this file qualifies a section",
              code == 1 and len(found) == 7 and all(any("§" + str(i) in f for f in found)
                                                    for i in range(15, 22)), found)

        phantom = project(root, "phantom", {DOC: HEADINGS + "See §9 for retries.\n"})
        code, found, _ = run(phantom)
        check("a § to no heading of the file is a phantom reference: exit 1, line named",
              code == 1 and len(found) == 1 and "[phantom-ref]" in found[0] and "line 9" in found[0]
              and "§9" in found[0], found)

        fenced = project(root, "fenced", {DOC: HEADINGS + (
            "```text\n"
            "§9 inside a backtick fence\n"
            "```\n"
            "~~~\n"
            "§8 inside a tilde fence\n"
            "~~~\n"
            "````markdown\n"
            "```\n"
            "§7 inside a longer fence, after a shorter inner fence line\n"
            "```\n"
            "````\n"
            "After the fences, §6 is a phantom again.\n")})
        code, found, _ = run(fenced)
        check("a § inside ``` or ~~~ fences is not a reference; a shorter inner fence does not close the outer one",
              code == 1 and len(found) == 1 and "§6" in found[0] and "line 20" in found[0], found)

        unclosed = project(root, "unclosed", {DOC: HEADINGS + "~~~\n§9 in a fence\n```\n§8 still inside\n"})
        code, found, _ = run(unclosed)
        check("a fence closes only on its own character", code == 0 and found == [], found)

        standards = project(root, "standards", {DOC: HEADINGS + (
            "Errors are RFC 9457 §3.1 problem details (RFC9457, §4.2 too).\n"
            "Passwords follow NIST SP 800-63B §5.1.1 and OWASP ASVS 4.0 §2.1.\n"
            "Controls map to ISO/IEC 27001 §5, PCI DSS 4.0 §8.3 and CWE-79 §3.\n"
            "エラー形式は RFC 9457 の §3.1 に従う。\n")})
        code, found, _ = run(standards)
        check("a § after an external standard (RFC, NIST, OWASP, ISO, PCI, CWE), in English or Japanese, cites the standard",
              code == 0 and found == [], found)

        mixed = project(root, "mixed", {DOC: HEADINGS + "As RFC 9457 says, see §12 here.\nRFC 9457 and §11 below.\n"})
        code, found, _ = run(mixed)
        check("a standard named earlier in the sentence does not hide a phantom self-reference",
              code == 1 and len(found) == 2 and "§12" in found[0] and "§11" in found[1], found)

        # `-` is both a separator and part of a number in a designation, so a run of them that
        # nothing closes used to backtrack exponentially (13 s at 18 hyphens). The name has to sit
        # within the 60 characters before the § that the check reads.
        hyphens = project(root, "hyphens", {DOC: HEADINGS + "RFC" + "-" * 40 + "! see §12 here.\n"})
        try:
            p = subprocess.run([sys.executable, TOOL, "."], cwd=hyphens, capture_output=True, text=True, timeout=20)
            found = [l for l in p.stderr.splitlines() if l.startswith("[")]
            check("a run of hyphens after a standard's name is decided at once, and the § is still checked",
                  p.returncode == 1 and len(found) == 1 and "§12" in found[0], found)
        except subprocess.TimeoutExpired:
            check("a run of hyphens after a standard's name is decided at once, and the § is still checked",
                  False, "no result after 20 s")

        print("the other checks")
        schema = project(root, "schema", {
            "reports/03_design/scalardb-schema.md": (
                "# Schema\n\n| Namespace | Owner | Tables |\n|---|---|---|\n| `orders` | order team | 2 |\n\n"
                "### orders namespace\n\n#### order_header\n\n## Notes\n"),
            "reports/03_design/data-design.md": "The order namespace holds the headers.\n"})
        code, found, _ = run(schema)
        check("a declared table count that disagrees with the '####' tables, and a namespace near-miss",
              code == 1 and any("[schema-count]" in f and "declares 2" in f and "defines 1" in f for f in found)
              and any("[ns-variant]" in f and "'order'" in f for f in found), found)

        # With paths after the root, the whole project is read and only their findings are reported.
        def only(*paths):
            p = subprocess.run([sys.executable, TOOL, "."] + list(paths), cwd=schema, capture_output=True, text=True)
            return p.returncode, [l for l in p.stderr.splitlines() if l.startswith("[")]
        code, found = only("reports/03_design/data-design.md")
        check("restricted to one file, only that file's findings are reported",
              code == 1 and len(found) == 1 and "[ns-variant]" in found[0], found)
        code, found = only("reports/03_design/state-machines")
        check("restricted to a directory with no findings, the run is clean", code == 0 and found == [], found)
        code, found = only("reports/03_design")
        check("a directory covers the files under it", code == 1 and len(found) == 2, found)

        api = project(root, "api", {
            "reports/03_design/api-specifications/openapi/orders.yaml": (
                "paths:\n  /orders:\n    get:\n      operationId: listOrders\n    post:\n      operationId: createOrder\n"
                "      x-example: {type: https://example.invalid/problems/not-found, status: 400}\n"
                "      x-other: https://example.invalid/problems/teapot\n"),
            "reports/03_design/api-specifications/problem-types.md": (
                "| # | Slug | Title | Status |\n|---|---|---|---|\n| 1 | `not-found` | Not found | 404 |\n"),
            "reports/03_design/api-summary.md": "The API has a total of 3 operationIds.\n"})
        code, found, _ = run(api)
        check("an operation total, an unregistered problem slug and a status the registry does not allow",
              code == 1 and any("[op-total]" in f and "states 3" in f and "define 2" in f for f in found)
              and any("[problem-slug]" in f and "teapot" in f for f in found)
              and any("[problem-status]" in f and "not-found" in f and "400" in f for f in found), found)

        write(api, "reports/03_design/api-specifications/problem-types.md",
              "| https://example.invalid/problems/not-found | Not found | 404 | Missing | No | Orders |\n")
        code, found, _ = run(api)
        check("the documented URI registry checks both slugs and statuses",
              code == 1 and any("[problem-slug]" in f and "teapot" in f for f in found)
              and any("[problem-status]" in f and "not-found" in f for f in found), found)

        print("command line")
        empty = os.path.join(root, "empty")
        os.makedirs(empty)
        p = subprocess.run([sys.executable, TOOL, empty], capture_output=True, text=True)
        check("a directory without reports/ cannot run: exit 2", p.returncode == 2 and "no reports/" in p.stderr, p.stderr)
        p = subprocess.run([sys.executable, TOOL, phantom], capture_output=True, text=True)
        check("the project may be given as a path from elsewhere",
              p.returncode == 1 and "1 finding(s)" in p.stderr, p.stderr)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
