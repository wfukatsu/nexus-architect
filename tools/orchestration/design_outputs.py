"""Resolve the API phase's variable output directory into validated, immutable report files."""
import json
from pathlib import Path
import re
import subprocess
import sys

from adapters import require
from inputs import MAX_BYTES, TOOLS, safe_path
import api_style_decisions as styles

PREFIX = "reports/03_design/"
SPECS = PREFIX + "api-specifications/"
STYLE = PREFIX + "api-style-decisions"
RULES = (
    " Use the non-ScalarDB data layer. Produce design documents only. "
    "If an external version, environment or policy cannot be verified offline, record it as unasked. "
    "When the investigation is supplied, trace every critical issue by ID to a mitigation and a "
    "verification step in the improvement plan, transformation plan or security design you own. "
    "Flag any unresolved critical issue explicitly. "
    "Do not invent verification or perform deployment. For infrastructure first read "
    "knowledge/okf-k8s-tf/index.md in the kit and distinguish observed facts from proposals. "
)
API = (
    " Supply api-style-decisions.json with a surfaces array. Each surface needs string fields "
    "surface_id, " + ", ".join(styles.STRING_FIELDS) + ", nonempty string arrays "
    + ", ".join(styles.STRING_LIST_FIELDS) + " and boolean scalardb_backed=false. "
    "The coordinator renders api-style-decisions.md from JSON. Do not cite that generated file "
    "in handoff.json. Under api-specifications/ write operation-contracts.md and problem-types.md "
    "and the selected contracts. Use openapi/*.yaml for REST, asyncapi/*.yaml for events, "
    "grpc/*.proto for gRPC and graphql/*.md for GraphQL operation inventories. "
    "Use simple filenames with letters, digits, underscore, hyphen or dot. "
    "Use unique surface_id strings, lowercase selected_style and nonempty string arrays. "
    "For REST, give each operation a unique operationId, security and x-authorization. "
    "Reference named request and success schemas via $ref. Provide media-level examples for "
    "a success and an application/problem+json error per operation. Check the problem URI "
    "and numeric status against both the registry and the response code. "
)
CONTRACTS = {"rest": "openapi", "asyncapi": "asyncapi", "grpc": "grpc", "graphql": "graphql"}
FAILED = "API checks failed: "
REFERENCES = "Cross-reference checks failed: "
INVALID = "invalid API style decisions"
STYLE_FIELDS = ("surface_id", "scalardb_backed", *styles.STRING_FIELDS, *styles.STRING_LIST_FIELDS)
# Validator stderr can contain arbitrary worker-authored identifiers, YAML, or file content.
# Only these fixed labels may enter execution.json or a later worker's prompt.
LABELS = ("no operationId", "operationId also used", "no security", "no x-authorization",
          "inline request schema", "inline success schema", "no success response", "no error response",
          "no success example", "no error example", "error response is not application/problem+json",
          "is not in problem-types.md", "the registry allows", "unresolved", "cannot read",
          "[problem-status]", "[problem-slug]", "[op-total]", "[phantom-ref]", "[ns-variant]", "[schema-count]")


class Rejection(ValueError):
    """Persist counts of trusted checks, never a worker's file contents or stderr."""
    def __init__(self, validator, message, counts):
        super().__init__(message + (" (" + ", ".join(counts) + ")" if counts else ""))
        self.diagnostics = {"validator": validator, "counts": counts or {"unclassified": 1}}


def retry_guidance(history):
    errors = [a.get("error") or "" for a in history]
    guidance = ""
    if any(error.startswith(INVALID) for error in errors):
        guidance = (" Recheck the surfaces array before submission. Each surface_id must be unique "
                    "and match [A-Za-z0-9][A-Za-z0-9._-]*. Use a lowercase selected_style of rest, "
                    "graphql, hybrid, grpc or asyncapi. Set scalardb_backed to the JSON boolean false. "
                    "Use nonempty arrays of nonempty strings for " + ", ".join(styles.STRING_LIST_FIELDS) +
                    ". All remaining required fields must be nonempty strings, even in Japanese. ")
    checks = [error for error in errors if error.startswith(FAILED) or
              (error.startswith(REFERENCES) and any(tag in error for tag in ("[problem-status]", "[problem-slug]")))]
    if any(error.startswith(REFERENCES) for error in errors):
        guidance += (" Recheck each section reference against its numbered heading. Qualify external "
                     "references with the Markdown filename. Check totals against the supplied contracts. ")
    return guidance + contract_guidance(checks)


def contract_guidance(checks):
    if not checks:
        return ""
    labels = [label for label in LABELS if any(label in error for error in checks)]
    return (" The previous contract failed validation. " +
            ("Check especially: " + ", ".join(labels) + ". " if labels else "") +
            "Check every operation for unique operationId, security, x-authorization, resolved $refs "
            "and named request and success schemas via $ref. Include a media-level 2xx success example "
            "and a non-2xx application/problem+json example per operation. Match numeric status and type "
            "to the response code and problem-types.md. Use rows like "
            "| https://example.org/problems/not-found | Not found | 404 | Missing | No | Orders | "
            "with the project's actual problem base. ")


MODEL_GUIDANCE = (
    " For an aggregate with a lifecycle reserve its STM ID in the aggregate manifest and "
    "document before handoff. Supply the event catalog and its projection with the aggregates. "
    "The state machine phase must honor these IDs. Write each declared model document in its own "
    "output directory and keep upstream artifacts immutable. Report missing links as questions. ")


def model_paths(base, outputs, phase):
    """Read only the declared manifest and the projections named by it."""
    aggregate = phase == "design-aggregate"
    folder = PREFIX + ("aggregates/" if aggregate else "state-machines/")
    stem = "aggregate" if aggregate else "state-machine"
    manifest = folder + stem + "-manifest.json"
    require(folder in outputs and manifest in outputs, "missing lifecycle output")
    path = safe_path(base, manifest)
    require(path.is_file() and path.stat().st_nlink == 1 and path.stat().st_size <= MAX_BYTES,
            "invalid model manifest")
    data = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(data, dict), "invalid model manifest")
    models = data.get("aggregates" if aggregate else "machines")
    require(isinstance(models, list) and 0 < len(models) <= 255, "invalid lifecycle models")
    documents = set()
    for model in models:
        doc = model.get("document") if isinstance(model, dict) else None
        require(isinstance(doc, str) and re.fullmatch(re.escape(folder + stem) + r"-[\w-]+\.md", doc)
                and doc not in documents, "invalid or duplicate model document")
        documents.add(doc)
    actual = {p.relative_to(base).as_posix() for p in path.parent.iterdir()}
    require(actual == documents | {manifest}, "unexpected or missing lifecycle projection")
    return sorted(documents | (set(outputs) - {folder}))


def expand(base, outputs):
    """Do not recurse through worker paths, follow links or ingest arbitrary auxiliary files."""
    require(SPECS in outputs and STYLE + ".json" in outputs and STYLE + ".md" in outputs,
            "unexpected API manifest")
    paths = [p for p in outputs if p != SPECS]
    root = safe_path(base, SPECS)
    require(root.is_dir(), "missing API specifications")
    pattern = re.compile(r"(?:(?:openapi|asyncapi)/[\w.-]+\.yaml|grpc/[\w.-]+\.proto|"
                         r"graphql/[\w.-]+\.md|operation-contracts\.md|problem-types\.md)")
    for item in root.iterdir():
        safe_path(base, SPECS + item.name)
        if item.is_dir():
            require(item.name in CONTRACTS.values(), "unexpected API directory")
        for file in item.iterdir() if item.is_dir() else [item]:
            rel = file.relative_to(root).as_posix()
            require(len(paths) < 256 and pattern.fullmatch(rel), "unexpected API file or too many contracts")
            paths.append(SPECS + rel)
    require(all(SPECS + p in paths for p in ("operation-contracts.md", "problem-types.md")),
            "missing operation contracts or problem types")
    return sorted(paths)


def render(files, language):
    try:
        document = json.loads(files[STYLE + ".json"])
    except (ValueError, RecursionError):
        raise Rejection("api-style-decisions", INVALID, {"invalid JSON": 1}) from None
    errors = styles.validate_document(document)
    if errors:
        # Surface names and malformed JSON values can contain arbitrary instructions.
        counts = {field: sum("." + field + ":" in s for s in errors) for field in STYLE_FIELDS}
        raise Rejection("api-style-decisions", INVALID, {k: v for k, v in counts.items() if v})
    protocols = {Path(p).parent.name for p in files if p.startswith(SPECS)} & set(CONTRACTS.values())
    for surface in document["surfaces"]:
        style = surface["selected_style"]
        require(not surface["scalardb_backed"], "full-design requires the non-ScalarDB data layer")
        require(len(protocols) >= 2 if style == "hybrid" else CONTRACTS[style] in protocols,
                "missing API contract for selected style")
    return styles.render_markdown(document, language)


def validate(stage, files):
    """Use trusted validators only on the coordinator's private copy."""
    import aggregate_manifest
    import state_machine_manifest
    import domain_event_catalog
    for validator, key in ((aggregate_manifest, aggregate_manifest.MANIFEST_PATH),
                           (state_machine_manifest, state_machine_manifest.MANIFEST_PATH),
                           (domain_event_catalog, domain_event_catalog.CATALOG_PATH)):
        if key in files:
            _, errors = validator.load_and_validate(str(stage))
            require(not errors, "invalid lifecycle model: " + key)
    checks = [("validate-cross-references.py", REFERENCES)]
    if any(p.startswith(SPECS + "openapi/") for p in files):
        checks.insert(0, ("validate-openapi-contract.py", FAILED))
    for tool, prefix in checks:
        checked = subprocess.run([sys.executable, str(TOOLS / tool), str(stage)], capture_output=True,
                                 timeout=60)
        if checked.returncode:
            counts = {label: checked.stderr.count(label.encode()) for label in LABELS}
            raise Rejection(tool, prefix + tool, {k: v for k, v in counts.items() if v})
