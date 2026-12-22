#!/usr/bin/env python3
"""Contract test for tools/lib/scalar_icons.py — the vendored Scalar icon set, its install
into a project, and the embedding of diagram images (rules/reports/scalar-product-icons.md).

Usage: python3 tools/lib/scalar_icons.test.py     (exit 1 on failure)
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import scalar_icons as S  # noqa: E402

FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


print("The vendored set holds every product in every style")
missing = [S.icon_file(p, s) for s in S.STYLES for p, _ in S.PRODUCTS
           if not os.path.isfile(os.path.join(S.ICON_ROOT, "icons", s, "svg", S.icon_file(p, s)))]
check("7 products x 4 styles as SVG", not missing and len(S.PRODUCTS) == 7 and len(S.STYLES) == 4,
      missing)
extra = sorted(set(f for s in S.STYLES
                   for f in os.listdir(os.path.join(S.ICON_ROOT, "icons", s, "svg")))
               - set(S.icon_file(p, s) for s in S.STYLES for p, _ in S.PRODUCTS))
check("no SVG in the set is left out of PRODUCTS", not extra, extra)
drawio = [n for _, part in S.STYLES.values()
          for n in ("libraries/Scalar_%s_library.xml" % part, "diagrams/Scalar_on_%s.drawio" % part)
          if not os.path.isfile(os.path.join(S.ICON_ROOT, "drawio", n))]
check("a draw.io library and a standard diagram per style", not drawio, drawio)

print("The rule names the same products and styles")
rule = read("rules/reports/scalar-product-icons.md")
check("every icon ID is in the rule", all("`%s`" % p in rule for p, _ in S.PRODUCTS),
      [p for p, _ in S.PRODUCTS if "`%s`" % p not in rule])
check("every style is in the rule", all("`%s`" % s in rule for s in S.STYLES))
check("the rule's node example is the one the tool prints",
      S.node_line("ScalarDB_Cluster", "ScalarDB Cluster",
                  "../assets/scalar-icons/aws/ScalarDB_Cluster_AWS.svg") in rule)

print("install copies one style and prints nodes relative to the report")
with tempfile.TemporaryDirectory() as project:
    report = os.path.join("reports", "03_design", "adr", "ADR-001.md")
    dest, rows, copied = S.install(project, "azure", report, drawio=True)
    names = sorted(os.listdir(dest))
    check("seven SVG files under reports/assets/scalar-icons/<style>/",
          os.path.normpath(dest) == os.path.join(project, "reports", "assets", "scalar-icons", "azure")
          and len(names) == 7 and all(n.endswith("_AZURE.svg") for n in names), names)
    check("only the files, no Markdown that the report hooks would validate",
          not [f for _, _, fs in os.walk(os.path.join(project, "reports")) for f in fs
               if f.endswith(".md")])
    srcs = [re.search(r'img: "([^"]+)"', line).group(1) for _, line in rows]
    check("each path resolves from the report's directory",
          all(os.path.isfile(os.path.normpath(os.path.join(project, os.path.dirname(report), s)))
              for s in srcs)
          and srcs[0].startswith("../../assets/"), srcs)
    check("--drawio copies the library and the standard diagram",
          sorted(os.path.basename(c) for c in copied)
          == ["Scalar_Azure_library.xml", "Scalar_on_Azure.drawio"], copied)
    _, rows, _ = S.install(project, "gcp")
    check("without --for, paths assume reports/<phase>/<file>.md",
          'img: "../assets/scalar-icons/gcp/ScalarDB_Cluster_GCP.svg"' in rows[0][1], rows[0])
    r = subprocess.run([sys.executable, os.path.join(HERE, "scalar_icons.py"), "install",
                        os.path.join(project, "absent"), "--style", "aws"],
                       capture_output=True, text=True)
    check("a missing project directory exits 1", r.returncode == 1 and "no such project" in r.stderr,
          r.stderr)

    print("inline_images embeds what it can read and degrades what it cannot")
    doc_dir = os.path.join(project, "reports", "08_infrastructure")
    os.makedirs(doc_dir)
    body = ('flowchart LR\n'
            '    App["Application"] --> ScalarDBCluster\n'
            '    %s\n'
            '    Gone@{ img: "../assets/absent.svg", label: "Ledger (prod)", pos: "b" }\n'
            '    Web@{ img: "https://example.com/x.png", label: "Remote" }\n'
            '    Multi@{\n        img: "../assets/scalar-icons/gcp/Scalar_Envoy_GCP.svg",\n'
            '        label: "Scalar Envoy"\n    }\n' % rows[0][1])
    warned = []
    out = S.inline_images(body, doc_dir, warned.append)
    check("a readable image becomes a data URI, attributes kept",
          'ScalarDBCluster@{ img: "data:image/svg+xml;base64,' in out
          and 'label: "ScalarDB Cluster", pos: "b", w: 56, h: 56, constraint: "on" }' in out)
    check("a node spanning lines is embedded too",
          re.search(r'Multi@\{\s+img: "data:image/svg\+xml;base64,', out) is not None)
    check("a missing image leaves a plain labelled node and is reported",
          'Gone["Ledger (prod)"]' in out and warned == ["../assets/absent.svg"], warned)
    check("a remote image and the rest of the diagram are untouched",
          'Web@{ img: "https://example.com/x.png", label: "Remote" }' in out
          and 'App["Application"] --> ScalarDBCluster' in out)
    check("a body without image nodes is returned unchanged",
          S.inline_images("flowchart LR\n  A --> B{ok}\n", doc_dir) == "flowchart LR\n  A --> B{ok}\n")

    md = "# T\n\n```mermaid\n%s```\n\n```text\n%s\n```\n" % (body, rows[0][1])
    out_md = S.inline_markdown(md, doc_dir)
    check("inline_markdown touches mermaid fences only",
          out_md.count("data:image/svg+xml;base64,") == 2 and out_md.rstrip().endswith(
              "```text\n%s\n```" % rows[0][1]))

    rebased = S.rebase_images(body, doc_dir, os.path.join(project, "reports", "00_summary", "x"))
    check("rebase_images re-bases relative paths onto another directory",
          'img: "../../assets/scalar-icons/gcp/ScalarDB_Cluster_GCP.svg"' in rebased
          and 'img: "https://example.com/x.png"' in rebased, rebased)

    print("The CLI")
    mmd = os.path.join(doc_dir, "d.mmd")
    with open(mmd, "w", encoding="utf-8") as fh:
        fh.write(body)
    r = subprocess.run([sys.executable, os.path.join(HERE, "scalar_icons.py"), "inline", mmd],
                       capture_output=True, text=True)
    check("inline writes the embedded diagram to stdout and warns on stderr",
          r.returncode == 0 and "data:image/svg+xml;base64," in r.stdout
          and "absent.svg" in r.stderr, r.stderr)
    r = subprocess.run([sys.executable, os.path.join(HERE, "scalar_icons.py"), "list"],
                       capture_output=True, text=True)
    check("list names the styles and the seven products",
          r.returncode == 0 and "aws, azure, gcp, oci" in r.stdout
          and len(r.stdout.strip().splitlines()) == 8, r.stdout)

print("\n%s" % ("FAILED: %d" % FAILURES if FAILURES else "all checks passed"))
sys.exit(1 if FAILURES else 0)
