#!/usr/bin/env python3
"""Tie the probe ids that rule files cite to the probes the ScalarDB samples run.

Three samples assert what a ScalarDB version does on real clusters, one probe per claim, and rule
files cite those probes by id (`(C4)`, `probes E1–E4`, `O:H5`). Nothing connected the two: a probe
that failed after a version bump did not say which rule sentences to revisit, and a rule could
cite an id its sample no longer had.

    python3 tools/lib/probe_citations.py check
    python3 tools/lib/probe_citations.py map [sample=<key>]
    python3 tools/lib/probe_citations.py for sample=<key> ids=<id>[,<id>...]
    python3 tools/lib/probe_citations.py uncited [sample=<key>]

`check` exits 1 when a rule cites an id that the sample's committed result files do not list.
`map` prints each probe with the rule lines that cite it; `for` prints the rule lines to revisit
for the given probes (what a sample's report prints when a probe fails); `uncited` lists probes no
rule cites. Sample keys: interface, access, oidc. Exit 2 on a usage error.

Which sample a citation belongs to: an id written `O:<id>` is the OIDC sample's; in
`rules/scalardb-access-control.md` a bare id is the access-control sample's; in the other rules a
bare id belongs to the sample whose directory was named last above it in the file. Any bare word of
that shape in these rules (a letter A to I and one or two digits) is read as a citation, so a word
such as a product name is written in backticks.
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SAMPLES = {
    "interface": ("samples/scalardb-interface-patterns", "docs/scalardb-interface-verification/*.md", None),
    "access": ("samples/scalardb-access-control", "docs/scalardb-access-control-verification/*.md", False),
    "oidc": ("samples/scalardb-oidc-access-control", "docs/scalardb-access-control-verification/*.md", True),
}
# rule file -> the sample a bare id belongs to before any sample directory is named in the file
RULES = {
    "rules/scalardb-access-control.md": "access",
    "rules/scalardb-postgres-frontend-patterns.md": None,
    "rules/scalardb-cross-service-transactions.md": None,
}
FIXED_DEFAULT = {"rules/scalardb-access-control.md"}

ID = r"[A-I]\d{1,2}"
TOKEN = re.compile(r"(?<![\w.:`-])(O:)?(%s)(?:\s*(?:…|–|-)\s*(?:O:)?(%s))?(?![\w.-])" % (ID, ID))
ROW = re.compile(r"^\|\s*(%s)\s*\|" % ID, re.M)
SAMPLE_DIR = re.compile(r"samples/(scalardb-[a-z-]+)/")
DIR_KEY = {os.path.basename(v[0]): k for k, v in SAMPLES.items()}


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as handle:
        return handle.read()


def probes(sample):
    """The ids the sample's committed result files list."""
    _, pattern, oidc = SAMPLES[sample]
    found = set()
    for path in glob.glob(os.path.join(ROOT, pattern)):
        if oidc is not None and ("-oidc-" in os.path.basename(path)) != oidc:
            continue
        with open(path, encoding="utf-8") as handle:
            found.update(ROW.findall(handle.read()))
    return found


def expand(first, last):
    if not last:
        return [first]
    if first[0] != last[0]:
        return [first, last]        # a span across groups (A1 … F6) names its two ends only
    return ["%s%d" % (first[0], n) for n in range(int(first[1:]), int(last[1:]) + 1)]


def citations():
    """[(sample, id, rule file, line number, line text)] for every id a rule cites."""
    out = []
    for rule, default in RULES.items():
        current = default
        for number, line in enumerate(read(rule).splitlines(), 1):
            events = [(m.start(), "dir", DIR_KEY.get(m.group(1))) for m in SAMPLE_DIR.finditer(line)]
            events += [(m.start(), "id", m) for m in TOKEN.finditer(line)]
            for _, kind, value in sorted(events, key=lambda e: e[0]):
                if kind == "dir":
                    if value and rule not in FIXED_DEFAULT:
                        current = value
                    continue
                sample = "oidc" if value.group(1) else current
                if sample is None:
                    continue
                for probe in expand(value.group(2), value.group(3)):
                    out.append((sample, probe, rule, number, line.strip()))
    return out


def unknown(found=None):
    known = {sample: probes(sample) for sample in SAMPLES}
    return [c for c in (found if found is not None else citations()) if c[1] not in known[c[0]]]


def lines_for(sample, ids):
    wanted = set(ids)
    return [c for c in citations() if c[0] == sample and c[1] in wanted]


def uncited(sample):
    cited = {c[1] for c in citations() if c[0] == sample}
    return sorted(probes(sample) - cited, key=lambda i: (i[0], int(i[1:])))


def main(argv):
    if not argv or argv[0] not in ("check", "map", "for", "uncited"):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    args = {}
    for item in argv[1:]:
        key, sep, value = item.partition("=")
        if not sep or key not in ("sample", "ids"):
            print("probe_citations.py takes sample=<key> and ids=<list>, got: %s" % item, file=sys.stderr)
            return 2
        args[key] = value
    sample = args.get("sample")
    if sample is not None and sample not in SAMPLES:
        print("unknown sample %r: one of %s" % (sample, ", ".join(SAMPLES)), file=sys.stderr)
        return 2
    chosen = [sample] if sample else list(SAMPLES)
    if argv[0] == "check":
        bad = unknown()
        for s, probe, rule, number, _ in bad:
            print("%s:%d cites %s, which %s does not run" % (rule, number, probe, SAMPLES[s][0]))
        print("%d citation(s), %d unknown" % (len(citations()), len(bad)))
        return 1 if bad else 0
    if argv[0] == "for":
        if not sample or not args.get("ids"):
            print("for needs sample=<key> ids=<id>[,<id>...]", file=sys.stderr)
            return 2
        for _, probe, rule, number, text in lines_for(sample, args["ids"].split(",")):
            print("%s  %s:%d  %s" % (probe, rule, number, text[:160]))
        return 0
    if argv[0] == "uncited":
        for s in chosen:
            print("%s: %s" % (s, " ".join(uncited(s)) or "(every probe is cited)"))
        return 0
    found = citations()
    for s in chosen:
        print("# %s" % SAMPLES[s][0])
        for probe in sorted(probes(s), key=lambda i: (i[0], int(i[1:]))):
            where = sorted({"%s:%d" % (c[2], c[3]) for c in found if c[0] == s and c[1] == probe})
            print("%-4s %s" % (probe, ", ".join(where) or "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
