#!/usr/bin/env python3
"""Scalar product icons in system configuration diagrams (rules/reports/scalar-product-icons.md).

The icon set is vendored under templates/scalar-cloud-icons/: seven Scalar components, each
drawn in four styles that sit beside a cloud's own icons (AWS, Azure, Google Cloud, OCI), plus
the draw.io libraries and standard diagrams. A report references an icon by a path relative to
itself, so the icons a diagram uses are first copied into the project being worked on:

    scalar_icons.py list
    scalar_icons.py install PROJECT_DIR --style aws|azure|gcp|oci [--for REPORT.md] [--drawio]
    scalar_icons.py inline FILE [-o OUT]

`install` copies the style's SVG files to PROJECT_DIR/reports/assets/scalar-icons/<style>/ and
prints, per product, the Mermaid flowchart node that shows the icon — with the path relative
to the directory of `--for` (a report path, absolute or relative to PROJECT_DIR; the file need
not exist yet). `--drawio` also copies the cloud's draw.io library and standard diagram to
reports/assets/scalar-icons/drawio/.

`inline` rewrites every local `img:` of a Mermaid image node (in a Markdown file's mermaid
fences, or in a bare `.mmd` file) into a data URI, for a renderer that cannot resolve a path
relative to the document — `mmdc` is one. tools/build-report.py and the docs site do the same
through `inline_images()`. An image that cannot be read is not left to fail the diagram: its
node becomes a plain labelled box and the path is reported on stderr.

Exit 0 on success, 1 on a usage error or a missing directory.
"""
import argparse
import base64
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ICON_ROOT = os.path.join(ROOT, "templates", "scalar-cloud-icons")
PROJECT_ICON_DIR = os.path.join("reports", "assets", "scalar-icons")

# Icon ID (the file-name stem the icon set defines) -> the label a diagram writes under it.
PRODUCTS = (
    ("ScalarDB_Cluster", "ScalarDB Cluster"),
    ("ScalarDB_Saga", "ScalarDB Saga"),
    ("ScalarDB_Analytics", "ScalarDB Analytics"),
    ("ScalarDL_Ledger", "ScalarDL Ledger"),
    ("ScalarDL_Auditor", "ScalarDL Auditor"),
    ("Scalar_Envoy", "Scalar Envoy"),
    ("Scalar_Manager", "Scalar Manager"),
)
# Style (the directory under icons/) -> (file-name suffix, draw.io file-name part).
STYLES = {
    "aws": ("AWS", "AWS"),
    "azure": ("AZURE", "Azure"),
    "gcp": ("GCP", "GoogleCloud"),
    "oci": ("OCI", "OCI"),
}
ICON_SIZE = 56

MIME = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg", ".gif": "image/gif"}
# `Id@{ img: "…", label: "…", … }` — Mermaid's image node (flowchart, v11.3+). The attribute
# block holds no braces, so one node is one match even when it spans lines.
IMG_NODE = re.compile(
    r'(?P<id>[A-Za-z_][\w-]*)@\{(?P<attrs>[^{}]*?\bimg:\s*"(?P<src>[^"]*)"[^{}]*)\}')
LABEL = re.compile(r'\blabel:\s*"([^"]*)"')
MERMAID_FENCE = re.compile(r"(^```mermaid[^\n]*\n)(.*?)(^```[ \t]*$)", re.M | re.S)
REMOTE = ("http://", "https://", "data:")


def icon_file(product_id, style):
    return "%s_%s.svg" % (product_id, STYLES[style][0])


def node_id(product_id):
    return product_id.replace("_", "")


def node_line(product_id, label, src):
    """The Mermaid flowchart node showing one icon with the product name under it."""
    return ('%s@{ img: "%s", label: "%s", pos: "b", w: %d, h: %d, constraint: "on" }'
            % (node_id(product_id), src, label, ICON_SIZE, ICON_SIZE))


def install(project_dir, style, report=None, drawio=False):
    """Copy one style's icons into the project. Returns (destination, rows, drawio_files);
    a row is (label, mermaid_node) with the image path relative to the report's directory."""
    if style not in STYLES:
        raise ValueError("unknown style %r (one of: %s)" % (style, ", ".join(STYLES)))
    if not os.path.isdir(project_dir):
        raise ValueError("no such project directory: %s" % project_dir)
    source = os.path.join(ICON_ROOT, "icons", style, "svg")
    dest = os.path.join(project_dir, PROJECT_ICON_DIR, style)
    os.makedirs(dest, exist_ok=True)

    if report:
        report_path = report if os.path.isabs(report) else os.path.join(project_dir, report)
        base = os.path.dirname(os.path.abspath(report_path))
    else:
        # reports/<phase>/<file>.md — where all but the nested reports live.
        base = os.path.join(os.path.abspath(project_dir), "reports", "_phase")
    rows = []
    for product_id, label in PRODUCTS:
        name = icon_file(product_id, style)
        shutil.copy2(os.path.join(source, name), os.path.join(dest, name))
        rel = os.path.relpath(os.path.join(os.path.abspath(dest), name), base)
        rows.append((label, node_line(product_id, label, rel.replace(os.sep, "/"))))

    copied = []
    if drawio:
        part = STYLES[style][1]
        drawio_dest = os.path.join(project_dir, PROJECT_ICON_DIR, "drawio")
        os.makedirs(drawio_dest, exist_ok=True)
        for sub, name in (("libraries", "Scalar_%s_library.xml" % part),
                          ("diagrams", "Scalar_on_%s.drawio" % part)):
            shutil.copy2(os.path.join(ICON_ROOT, "drawio", sub, name),
                         os.path.join(drawio_dest, name))
            copied.append(os.path.join(drawio_dest, name))
    return dest, rows, copied


def _local_path(src, base_dir):
    if src.startswith("file://"):
        return src[len("file://"):]
    return os.path.normpath(os.path.join(base_dir, src))


def inline_images(body, base_dir, warn=None):
    """One Mermaid diagram body with every local image embedded as a data URI. A node whose
    image cannot be read becomes `Id["label"]`, so the rest of the diagram still renders."""
    def repl(m):
        src = m.group("src")
        if src.startswith(REMOTE):
            return m.group(0)
        path = _local_path(src, base_dir)
        mime = MIME.get(os.path.splitext(path)[1].lower())
        try:
            if mime is None:
                raise OSError("unsupported image type")
            with open(path, "rb") as fh:
                data = base64.b64encode(fh.read()).decode("ascii")
        except OSError:
            if warn:
                warn(src)
            label = LABEL.search(m.group("attrs"))
            return '%s["%s"]' % (m.group("id"), label.group(1) if label else m.group("id"))
        attrs = m.group("attrs").replace('"%s"' % src, '"data:%s;base64,%s"' % (mime, data), 1)
        return "%s@{%s}" % (m.group("id"), attrs)

    return IMG_NODE.sub(repl, body)


def rebase_images(body, base_dir, out_dir):
    """One Mermaid diagram body with every relative image path re-based from the document's
    directory onto another directory — for a copy of the document that lives elsewhere."""
    def repl(m):
        src = m.group("src")
        if src.startswith(REMOTE + ("/", "file://")):
            return m.group(0)
        rel = os.path.relpath(os.path.normpath(os.path.join(base_dir, src)), out_dir)
        attrs = m.group("attrs").replace('"%s"' % src, '"%s"' % rel.replace(os.sep, "/"), 1)
        return "%s@{%s}" % (m.group("id"), attrs)

    return IMG_NODE.sub(repl, body)


def inline_markdown(text, base_dir, warn=None):
    """A Markdown document with the images of every mermaid fence embedded."""
    return MERMAID_FENCE.sub(
        lambda m: m.group(1) + inline_images(m.group(2), base_dir, warn) + m.group(3), text)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Scalar product icons for system configuration diagrams.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="the products that have an icon, and the styles")
    p_install = sub.add_parser("install", help="copy one style's icons into a project")
    p_install.add_argument("project_dir")
    p_install.add_argument("--style", required=True, choices=sorted(STYLES))
    p_install.add_argument("--for", dest="report", default=None,
                           help="the report that will hold the diagram; image paths are "
                                "printed relative to its directory")
    p_install.add_argument("--drawio", action="store_true",
                           help="also copy the cloud's draw.io library and standard diagram")
    p_inline = sub.add_parser("inline", help="embed local diagram images as data URIs")
    p_inline.add_argument("file")
    p_inline.add_argument("-o", "--output", default=None, help="default: standard output")
    args = parser.parse_args(argv)

    if args.command == "list":
        print("Styles: %s" % ", ".join(sorted(STYLES)))
        for product_id, label in PRODUCTS:
            print("%-20s %s" % (product_id, label))
        return 0

    if args.command == "install":
        try:
            dest, rows, copied = install(args.project_dir, args.style, args.report, args.drawio)
        except (ValueError, OSError) as exc:
            print("scalar_icons: %s" % exc, file=sys.stderr)
            return 1
        print("Installed %d icons (style: %s) -> %s" % (len(rows), args.style, dest))
        for path in copied:
            print("Copied %s" % path)
        where = ("the directory of %s" % args.report if args.report
                 else "a report at reports/<phase>/<file>.md (pass --for for a nested one)")
        print("Mermaid flowchart nodes, image paths relative to %s:\n" % where)
        for label, line in rows:
            print("    %s" % line)
        return 0

    try:
        with open(args.file, encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        print("scalar_icons: %s" % exc, file=sys.stderr)
        return 1
    base_dir = os.path.dirname(os.path.abspath(args.file))

    def warn(src):
        print("scalar_icons: %s: image not found, node drawn as a plain box: %s"
              % (args.file, src), file=sys.stderr)

    if args.file.lower().endswith((".md", ".markdown")):
        out = inline_markdown(text, base_dir, warn)
    else:
        out = inline_images(text, base_dir, warn)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(out)
    else:
        sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main())
