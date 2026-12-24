#!/usr/bin/env python3
"""Cross-reference lint for design artifacts.

Catches the mechanical inconsistency classes that shipped as review findings once:
  1. schema-doc table counts that disagree with the tables actually defined
  2. hand-written operation totals that disagree with the OpenAPI files
  3. problem-type slugs used in OpenAPI but absent from the registry (and
     example status codes that disagree with the registry row)
  4. bare section references (e.g. "§3.1") that resolve to no heading in the
     same file (phantom self-references); a § inside a fenced code block, or one
     that belongs to an external standard ("RFC 9457 §3.1", "NIST SP 800-63B §5.1")
     or to another file, is not a self-reference
  5. singular/plural near-misses of namespace names across design docs

Usage:  validate-cross-references.py [project_root [path ...]]
Exit 0 = clean, 1 = findings, 2 = cannot run.

With paths after the root (files or directories, relative to it), the whole project is still read
and only the findings in those files are reported — what a skill runs over the files it wrote, so
that each phase fixes its own references instead of leaving them for the next one (#372).
"""

import glob
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import problem_registry  # noqa: E402

DESIGN = "reports/03_design"
SCHEMA_MD = os.path.join(DESIGN, "scalardb-schema.md")
REGISTRY_MD = os.path.join(DESIGN, "api-specifications", "problem-types.md")
OPENAPI_GLOB = os.path.join(DESIGN, "api-specifications", "openapi", "*.yaml")

findings = []


def finding(check, path, message):
    findings.append("[%s] %s: %s" % (check, path, message))


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


# --- 1. schema table counts -------------------------------------------------

def check_schema_counts(root):
    path = os.path.join(root, SCHEMA_MD)
    if not os.path.isfile(path):
        return set()
    text = read(path)
    # namespace summary rows: | `name` | owner | <int> |
    declared = {}
    for m in re.finditer(r"^\|\s*`([a-z_][a-z0-9_]*)`\s*\|[^|]*\|\s*(\d+)\s*\|", text, re.M):
        declared[m.group(1)] = int(m.group(2))
    # actual: "#### table" headings inside the "### ... <ns> ..." section
    sections = re.split(r"^###\s+", text, flags=re.M)
    actual = {}
    for sec in sections[1:]:
        header = sec.splitlines()[0]
        body = sec[: len(sec)]
        # stop at the next "## " top-level heading if present
        body = re.split(r"^##\s+", body, flags=re.M)[0]
        for ns in declared:
            if re.search(r"\b%s\b" % re.escape(ns), header):
                actual[ns] = len(re.findall(r"^####\s+\S+", body, flags=re.M))
                break
    for ns, count in declared.items():
        if ns in actual and actual[ns] != count:
            finding("schema-count", SCHEMA_MD,
                    "namespace '%s' declares %d tables but defines %d '####' tables"
                    % (ns, count, actual[ns]))
    return set(declared)


# --- 2. operation totals ------------------------------------------------------

def check_operation_totals(root):
    op_count = 0
    for path in glob.glob(os.path.join(root, OPENAPI_GLOB)):
        op_count += len(re.findall(r"^\s*operationId:\s*\S+", read(path), re.M))
    if op_count == 0:
        return
    for path in glob.glob(os.path.join(root, "reports", "**", "*.md"), recursive=True):
        text = read(path)
        for m in re.finditer(r"operationId\s*総数\s*(\d+)|total of\s*(\d+)\s+operationIds", text):
            stated = int(m.group(1) or m.group(2))
            if stated != op_count:
                finding("op-total", os.path.relpath(path, root).replace(os.sep, "/"),
                        "states %d operationIds but the OpenAPI files define %d"
                        % (stated, op_count))


# --- 3. problem-type slugs ----------------------------------------------------

def check_problem_types(root):
    reg_path = os.path.join(root, REGISTRY_MD)
    if not os.path.isfile(reg_path):
        return
    registry = problem_registry.statuses(read(reg_path))
    if not registry:
        return
    for path in glob.glob(os.path.join(root, OPENAPI_GLOB)):
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        for i, line in enumerate(read(path).splitlines(), 1):
            for m in re.finditer(r"/problems/([a-z0-9-]+)", line):
                slug = m.group(1)
                if slug == "{slug}" or "{" in slug:
                    continue
                if slug not in registry:
                    finding("problem-slug", rel,
                            "line %d uses unregistered problem type '%s'" % (i, slug))
                    continue
                sm = re.search(r"\bstatus:\s*(\d{3})\b", line)
                if sm and int(sm.group(1)) not in registry[slug]:
                    finding("problem-status", rel,
                            "line %d: example pairs '%s' with status %s but the registry row "
                            "allows %s" % (i, slug, sm.group(1),
                                           sorted(registry[slug])))


# --- 4. phantom section self-references ----------------------------------------

FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
# A report may define a short name for another document, e.g. ENV = rules/infra/environments.md.
# This identifies the citation's scope only. Never open a path supplied by the report.
FILE_ALIAS = re.compile(
    r"(?<![\w-])([A-Z][A-Z0-9_-]{1,23})\s*=\s*(?:キットの\s*)?`?"
    r"((?:rules|docs|reports|knowledge|work)/[\w./-]+\.md)(?![\w/-])")
ALIAS_BEFORE = re.compile(r"(?<![\w-])([A-Z][A-Z0-9_-]{1,23})\s+$")
# A § right after an external standard's identifier cites that standard, not this file:
# RFC 9457 §3.1, ISO/IEC 27001 §5, NIST SP 800-63B §5.1.1, OWASP ASVS 4.0 §2, PCI DSS 4.0 §8.3,
# and in a Japanese report the same with the possessive particle between the two.
STANDARD_BEFORE = re.compile(
    r"\b(?:RFC|BCP|STD|ISO|IEC|IEEE|ANSI|ETSI|ITU(?:-T)?|W3C|ECMA|OWASP|ASVS|NIST|FIPS|SP|PCI|DSS|"
    r"CWE|CVE|CIS|SOC|GDPR|HIPAA|JIS)"
    # Each designation part is matched once and kept (a lookahead captures it, the backreference
    # consumes it): `-` and `/` are both a separator and part of a number, so a plain repeated group
    # backtracks exponentially on a run of them that the tail then fails to close.
    r"(?:(?=([\s\-/]?[A-Za-z]*[\s\-/]?[\d.:/\-]+[A-Za-z]?))\1)*[\s,]*(?:の\s*)?$")


def unfenced_lines(text):
    """(line number, line) outside fenced code blocks. A fence opens with ``` or ~~~ and closes
    on the same character repeated at least as many times."""
    fence = None
    for i, line in enumerate(text.splitlines(), 1):
        m = FENCE.match(line)
        if fence is None:
            if m:
                fence = m.group(1)
                continue
            yield i, line
        elif m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) \
                and not line.strip()[len(m.group(1)):].strip():
            fence = None


def check_section_refs(root):
    for path in glob.glob(os.path.join(root, "reports", "**", "*.md"), recursive=True):
        text = read(path)
        headings = set(m.group(1).rstrip(".")
                       for m in re.finditer(r"^#{2,4}\s*(\d+(?:\.\d+)*)[.\s]", text, re.M))
        if not headings:
            headings = set()
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        aliases = set()
        for i, line in unfenced_lines(text):
            aliases.update(name for name, target in FILE_ALIAS.findall(line)
                           if target != rel and ".." not in target.split("/"))
            for m in re.finditer(r"§\s*(\d+(?:\.\d+)*)", line):
                # a §-ref qualified by a file name refers to that file, not this one
                before = line[: m.start()]
                if any(tok in before for tok in
                       (".md", ".html", ".yaml", ".yml", ".json", ".graphqls",
                        "@rules", "@docs")):
                    continue
                alias = ALIAS_BEFORE.search(before)
                if alias and alias[1] in aliases:
                    continue
                # nor does one that cites an external standard
                if STANDARD_BEFORE.search(before[-60:]):
                    continue
                ref = m.group(1)
                if ref not in headings and ref.split(".")[0] not in headings:
                    finding("phantom-ref", rel,
                            "line %d references §%s but no such numbered heading exists "
                            "in this file (qualify it with the target file name, or fix "
                            "the number)" % (i, ref))


# --- 5. namespace near-misses ---------------------------------------------------

def check_namespace_variants(root, namespaces):
    if not namespaces:
        return
    variants = {}
    for ns in namespaces:
        for v in {ns + "s", ns[:-1] if ns.endswith("s") else None} - {None}:
            if v not in namespaces:
                variants[v] = ns
    if not variants:
        return
    for path in glob.glob(os.path.join(root, DESIGN, "**", "*.md"), recursive=True):
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        for i, line in enumerate(read(path).splitlines(), 1):
            # only inspect a window around the word "namespace" — a service named
            # like the singular of a namespace is legitimate elsewhere on the line
            windows = []
            for kw in ("namespace", "名前空間"):
                for km in re.finditer(re.escape(kw), line):
                    windows.append(line[max(0, km.start() - 60): km.end() + 60])
            for window in windows:
                for v, ns in variants.items():
                    if re.search(r"(?<![a-z_])%s(?![a-z_-])" % re.escape(v), window):
                        finding("ns-variant", rel,
                                "line %d mentions '%s' in a namespace context but the "
                                "schema defines '%s'" % (i, v, ns))


def main(argv):
    root = argv[1] if len(argv) > 1 else "."
    if not os.path.isdir(os.path.join(root, "reports")):
        print("validate-cross-references: no reports/ under %s" % root, file=sys.stderr)
        return 2
    namespaces = check_schema_counts(root)
    check_operation_totals(root)
    check_problem_types(root)
    check_section_refs(root)
    check_namespace_variants(root, namespaces)
    only = [os.path.normpath(p) for p in argv[2:]]
    if only:
        def within(line):
            path = os.path.normpath(line.split("] ", 1)[1].split(": ", 1)[0])
            return any(path == p or path.startswith(p + os.sep) for p in only)
        findings[:] = [f for f in findings if within(f)]
    for f in findings:
        print(f, file=sys.stderr)
    if findings:
        print("validate-cross-references: %d finding(s)" % len(findings), file=sys.stderr)
        return 1
    print("validate-cross-references: clean")
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    raise SystemExit(main(sys.argv))
