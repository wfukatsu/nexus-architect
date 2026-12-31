"""Read operation facts only from the submitted OpenAPI snapshot."""
import re

from adapters import require
from ec_profile import REGISTRATION_OPERATIONS

SPECS = "reports/03_design/api-specifications/"
API = SPECS + "operation-contracts.md"
RECOVERY_HEADER = ("operationId", "failure", "durable", "retry", "owner", "action", "completion",
                   "test", "result", "evidence")


def parameters(doc, entries):
    """Resolve local parameter references without fetching external content."""
    for entry in entries:
        seen = set()
        while "$ref" in entry:
            ref = entry["$ref"]
            require(isinstance(ref, str) and ref.startswith("#/components/parameters/")
                    and ref not in seen, "unresolved or cyclic OpenAPI parameter reference")
            seen.add(ref)
            entry = doc["components"]["parameters"][ref.split("/", 3)[3].replace("~1", "/").replace("~0", "~")]
        if entry.get("in") == "header":
            yield entry["name"].lower(), entry.get("required") is True


def operations(files):
    yield from profile_operations(files, "legacy")


def profile_operations(files, profile):
    require(profile in ("generic", "legacy", "ec"), "invalid API profile")
    import yaml
    for path, text in files.items():
        if not path.startswith(SPECS + "openapi/") or not path.endswith((".yaml", ".yml", ".json")):
            continue
        try:
            doc = yaml.safe_load(text)
            lines = {}
            for number, line in enumerate(text.splitlines(), 1):
                match = re.search(r"""(?:^|[ {,])["']?operationId["']?\s*:\s*["']?([^"',}\s]+)""", line)
                if match:
                    lines[match[1]] = number if match[1] not in lines else None
            for route, methods in doc["paths"].items():
                if str(route).startswith("x-"):
                    continue
                for verb, op in methods.items():
                    if verb not in ("get", "head", "options", "trace", "post", "put", "patch", "delete"):
                        continue
                    name = op["operationId"]
                    headers = dict(parameters(doc, methods.get("parameters", [])))
                    headers.update(parameters(doc, op.get("parameters", [])))
                    security = op.get("security", doc.get("security", []))
                    loc = dict(path=path, route=route, method=verb, line=lines.get(name),
                               replay=headers.get("idempotency-key", False),
                               authenticated=bool(security) and all(security),
                               registration=op.get("x-nexus-registration") is True
                               or (profile != "generic" and name in REGISTRATION_OPERATIONS))
                    yield name, loc, doc, op
        except (AttributeError, TypeError, KeyError, RecursionError, yaml.YAMLError) as error:
            raise ValueError("cannot inspect OpenAPI operations: " + path) from error


def writes(files, parsed=None):
    for name, loc, _, _ in operations(files) if parsed is None else parsed:
        if loc["method"] in ("post", "put", "patch", "delete"):
            yield name, loc
