"""Cross-check REST operation requirements against the declared surfaces and their rendered view."""
import json
import re

from design_outputs import STYLE, styles
from milestones import TOKEN
from operation_contracts import API, operations
from open_questions import STORE, split_cells

SOURCE = STYLE + ".json"
PROJECTION = STYLE + ".md"
KEY = "x-nexus-requirements"


def prompt(phase):
    if phase != "design-api":
        return ""
    return (" For each REST operation put applicable requirement IDs in a nonempty x-nexus-requirements "
            "array. Include the investigation issue IDs that this operation addresses, including search, "
            "ownership, credential handling and administrator restrictions, plus the relevant OQ IDs. "
            "In operation-contracts.md include one row per REST operation in a pipe table with operationId "
            "and requirement_ids columns. List the same IDs separated by commas. Use each operationId once "
            "in the corresponding surface's operations array. The surface requirement_ids are the union "
            "of its operations' IDs. Use stable IDs only, never placeholder or line numbers. ")


def finding(kind, op, path, line=None):
    # Use fixed diagnostics. Do not echo a malformed cell or worker-supplied list.
    return dict(topic="api-requirements", kind=kind, severity="critical",
                operations=[op if isinstance(op, str) and re.fullmatch(TOKEN, op) else "*"],
                locations=[dict(path=path, line=line)])


def identifiers(values):
    if not isinstance(values, list) or not values:
        return None
    if not all(isinstance(v, str) and re.fullmatch(TOKEN, v)
               and v.lower() not in {"unknown", "none", "unasked", "tbd", "undecided"} for v in values):
        return None
    unique = set(values)
    return unique if len(unique) == len(values) else None


def table_lines(text):
    fence = None
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if fence:
            if line.startswith(fence) and not line.strip(fence[0]):
                fence = None
        elif match := re.match(r"(\x60{3,}|~{3,})", line):
            fence = match[1]
        elif line.startswith("|"):
            yield n, [c.strip(" *\x60") for c in split_cells(line)]


def contract_rows(files):
    """Allow descriptive columns and either report language. Ignore other operation tables."""
    last, header = 0, None
    for n, cells in table_lines(files.get(API, "")):
        if last + 1 != n:
            header = None
        last = n
        if "operationId" in cells:
            header = None
            for title in ("requirement_ids", "要件"):
                if title in cells:
                    header = cells.index("operationId"), cells.index(title), len(cells)
                    break
        elif header and not all(re.fullmatch(r":?-+:?", c) for c in cells):
            op, ids, width = header
            if len(cells) != width:
                yield n, "*", None
            else:
                values = [v.strip(" \x60") for v in re.split("[,、]", cells[ids])]
                yield n, cells[op], identifiers(values)


def referenced_ids(files):
    """Only verify namespaces whose source inventories are part of this snapshot."""
    if STORE in files:
        yield r"OQ-\d+", {row[0] for _, row in table_lines(files[STORE]) if len(row) >= 4}
    issues = [p for p in files if p.startswith("reports/before/") and p.endswith("/issues-and-debt.md")]
    if issues:
        yield r"(?:SEC|DEBT)-\d+", {row[0] for path in issues for _, row in table_lines(files[path])
                                     if len(row) >= 2}


def audit(files, parsed, rows):
    try:
        doc = json.loads(files[SOURCE])
        if styles.validate_document(doc):
            raise ValueError
        if not any(files.get(PROJECTION) == styles.render_markdown(doc, lang) for lang in ("en", "ja")):
            yield finding("style_projection_drift", "*", PROJECTION)
    except (KeyError, ValueError, RecursionError):
        yield finding("invalid_api_requirements_source", "*", SOURCE)
        return

    inventories = list(referenced_ids(files))
    expected = {}
    for op, loc, _, spec in parsed:
        if op in expected:
            yield finding("style_operation_conflict", op, loc["path"], loc["line"])
        ids = identifiers(spec.get(KEY))
        expected[op] = ids
        if not ids:
            yield finding("invalid_operation_requirements", op, loc["path"], loc["line"])
        elif any(re.fullmatch(pattern, key) and key not in known
                 for pattern, known in inventories for key in ids):
            yield finding("unknown_requirement", op, loc["path"], loc["line"])

    seen = set()
    for n, op, ids in rows:
        if op in seen or not ids or ids != expected.get(op):
            yield finding("contract_requirement_conflict", op, API, n)
        seen.add(op)
    for op in sorted(expected.keys() - seen):
        yield finding("missing_operation_requirements", op, API)
    yield from surface_gaps(doc, expected)


def surface_gaps(doc, expected):
    covered = set()
    for surface in doc["surfaces"]:
        style = surface["selected_style"]
        if style not in ("rest", "hybrid"):
            continue
        union = set()
        for op in surface["operations"]:
            if style == "hybrid" and op not in expected:
                continue  # A mixed surface also lists non-HTTP coordinates.
            if op not in expected or op in covered:
                yield finding("style_operation_conflict", op, SOURCE)
            covered.add(op)
            union.update(expected.get(op) or ())
        declared = identifiers(surface["requirement_ids"])
        if not declared or not union <= declared or (style == "rest" and union != declared):
            yield finding("surface_requirement_conflict", surface["surface_id"], SOURCE)
    for op in sorted(expected.keys() - covered):
        yield finding("style_operation_conflict", op, SOURCE)


def require_plan(files, phase):
    """New API drafts must include the mapping, even if both authors' tables are empty."""
    if phase == "design-api":
        first = next(audit(files, operations(files), contract_rows(files)), None)
        if first:
            raise ValueError("invalid API requirements: " + first["kind"])


def check(files, parsed):
    """Earlier design snapshots may have neither the extension nor the new heading."""
    if not any(KEY in spec for _, _, _, spec in parsed) and "requirement_ids" not in files.get(API, ""):
        return []
    return list(audit(files, parsed, contract_rows(files)))
