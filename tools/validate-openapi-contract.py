#!/usr/bin/env python3
"""Check the OpenAPI files `/architect:design-api` writes against the mechanical part of its
Contract Verifiability checklist (rules/api/api-contract-fidelity.md §3). Reads only.

`design-api` used to verify these by writing a checker of its own into the project's `work/`,
different on every run and not runnable under a strict permission allow list (#371). This is that
check, in the repository.

    python3 tools/validate-openapi-contract.py [project_root]

Over `reports/03_design/api-specifications/openapi/*.yaml`:
  - every local `$ref` resolves;
  - every operation has an `operationId`, unique across the files;
  - every operation declares `security` (its own or the document's) and `x-authorization`;
  - request and success-response schemas are named (`$ref`), never inline;
  - every operation declares at least one success and one error response;
  - every non-2xx response carries `application/problem+json`;
  - every operation has at least one success example and one error example;
  - every problem example has a `type` registered in `problem-types.md`, with a `status` equal
    to the response code and allowed by the registry row;
A registry row no example uses is printed as a `note:` and does not fail the check: a type a
component outside these files returns (a gateway's rate limit) is a legitimate row, and the skill
decides whether each one is that or a leftover.
A schema name that two files declare with different definitions is a `note:` as well: two
services may each own a different `Summary`, and a shared `Money` that drifted between them is the
defect, which the skill tells apart.
The checklist items that need judgement — constraints, nullability, the replay-branch
authorization, placement against the transaction design — stay with the skill.

Exit 0 = clean, 1 = findings (one line each on stderr), 2 = cannot run (no OpenAPI files, no
PyYAML, a file that is not YAML).
"""
import glob
import json
import os
import re
import sys

SPEC_DIR = os.path.join("reports", "03_design", "api-specifications")
OPENAPI_GLOB = os.path.join(SPEC_DIR, "openapi", "*.yaml")
REGISTRY_MD = os.path.join(SPEC_DIR, "problem-types.md")
METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")
REGISTRY_ROW = re.compile(r"^\|\s*\d+\s*\|\s*`([a-z0-9-]+)`\s*\|[^|]*\|\s*([0-9 /]+)\|", re.M)


def resolve(doc, ref):
    node = doc
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def deref(doc, node):
    if isinstance(node, dict) and isinstance(node.get("$ref"), str) and node["$ref"].startswith("#/"):
        return resolve(doc, node["$ref"]) or {}
    return node if isinstance(node, dict) else {}


def unresolved_refs(doc, node, path, out):
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/") and resolve(doc, ref) is None:
            out.append("unresolved $ref %s at %s" % (ref, path or "/"))
        for key, value in node.items():
            unresolved_refs(doc, value, "%s/%s" % (path, key), out)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            unresolved_refs(doc, value, "%s/%d" % (path, index), out)


def read_registry(root):
    """{slug: set of statuses}, or None when the registry file does not exist."""
    path = os.path.join(root, REGISTRY_MD)
    if not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return {m.group(1): set(int(s) for s in re.findall(r"\d{3}", m.group(2)))
                for m in REGISTRY_ROW.finditer(f.read())}


def check(root, docs, registry):
    """docs: {file name: parsed document}. Returns (findings, notes), one string each."""
    out, notes, seen, used = [], [], {}, set()
    for name in sorted(docs):
        doc = docs[name]
        if not isinstance(doc, dict):
            out.append("%s: not an OpenAPI document" % name)
            continue
        refs = []
        unresolved_refs(doc, doc, "", refs)
        out.extend("%s: %s" % (name, r) for r in refs)
        for path, item in sorted((doc.get("paths") or {}).items()):
            for method, op in sorted(deref(doc, item).items()):
                if method not in METHODS or not isinstance(op, dict):
                    continue
                oid = op.get("operationId")
                label = oid if isinstance(oid, str) and oid else "%s %s %s" % (name, method.upper(), path)
                if not isinstance(oid, str) or not oid:
                    out.append("%s: no operationId" % label)
                elif oid in seen:
                    out.append("%s: operationId also used in %s" % (oid, seen[oid]))
                else:
                    seen[oid] = name
                if "security" not in op and "security" not in doc:
                    out.append("%s: no security" % label)
                if "x-authorization" not in op:
                    out.append("%s: no x-authorization" % label)
                body = deref(doc, op.get("requestBody"))
                for media_type, media in sorted((body.get("content") or {}).items()):
                    if "$ref" not in (deref({}, media).get("schema") or {}):
                        out.append("%s: inline request schema (%s)" % (label, media_type))
                ok_example = error_example = any_success = any_error = False
                for code, raw in sorted((op.get("responses") or {}).items(), key=lambda kv: str(kv[0])):
                    code = str(code)
                    content = deref(doc, raw).get("content") or {}
                    if code.startswith("2"):
                        any_success = True
                        for media_type, media in sorted(content.items()):
                            media = media if isinstance(media, dict) else {}
                            if media.get("examples") or "example" in media:
                                ok_example = True
                            if "$ref" not in (media.get("schema") or {}):
                                out.append("%s %s: inline success schema (%s)" % (label, code, media_type))
                        continue
                    if code.startswith("3"):
                        continue
                    any_error = True
                    media = content.get("application/problem+json")
                    if not isinstance(media, dict):
                        out.append("%s %s: error response is not application/problem+json" % (label, code))
                        continue
                    values = [deref(doc, e).get("value") for e in (media.get("examples") or {}).values()]
                    if "example" in media:
                        values.append(media["example"])
                    for value in values:
                        if not isinstance(value, dict) or not isinstance(value.get("type"), str):
                            out.append("%s %s: problem example without a type" % (label, code))
                            continue
                        error_example = True
                        slug = value["type"].rstrip("/").rsplit("/", 1)[-1]
                        used.add(slug)
                        if registry is None:
                            continue
                        if slug not in registry:
                            out.append("%s %s: problem type '%s' is not in problem-types.md" % (label, code, slug))
                        elif not code.isdigit() or int(code) not in registry[slug] or value.get("status") != int(code):
                            out.append("%s %s: '%s' example has status %r; the response is %s and the registry "
                                       "allows %s" % (label, code, slug, value.get("status"), code,
                                                      sorted(registry[slug])))
                if not any_success:
                    out.append("%s: no success response declared" % label)
                if not any_error:
                    out.append("%s: no error response declared" % label)
                if any_success and not ok_example:
                    out.append("%s: no success example" % label)
                if any_error and not error_example:
                    out.append("%s: no error example" % label)
    # One name, two shapes: a schema several services declare under the same name is read as
    # the same thing by whoever generates a client from one file and a server from another.
    shapes = {}
    for name in sorted(docs):
        doc = docs[name]
        schemas = (doc.get("components") or {}).get("schemas") if isinstance(doc, dict) else None
        for schema_name, schema in (schemas or {}).items() if isinstance(schemas, dict) else []:
            shapes.setdefault(schema_name, {}).setdefault(
                json.dumps(schema, sort_keys=True, default=str), []).append(name)
    for schema_name in sorted(shapes):
        if len(shapes[schema_name]) > 1:
            groups = sorted(", ".join(files) for files in shapes[schema_name].values())
            notes.append("schema '%s' is declared with %d different definitions: %s"
                         % (schema_name, len(groups), " | ".join(groups)))
    if registry is None:
        out.append("%s: missing, so problem types were not checked" % REGISTRY_MD)
    else:
        notes.extend("problem-types.md: '%s' is used by no OpenAPI example" % slug
                     for slug in sorted(set(registry) - used))
    return out, notes


def main(argv):
    root = argv[1] if len(argv) > 1 else "."
    try:
        import yaml
    except ImportError:
        print("validate-openapi-contract: PyYAML is not installed (requirements.txt)", file=sys.stderr)
        return 2
    paths = sorted(glob.glob(os.path.join(root, OPENAPI_GLOB)))
    if not paths:
        print("validate-openapi-contract: no %s under %s" % (OPENAPI_GLOB, root), file=sys.stderr)
        return 2
    docs = {}
    for path in paths:
        try:
            with open(path, "r", encoding="utf-8") as f:
                docs[os.path.basename(path)] = yaml.safe_load(f)
        except (OSError, yaml.YAMLError) as e:
            print("validate-openapi-contract: cannot read %s: %s" % (path, e), file=sys.stderr)
            return 2
    findings, notes = check(root, docs, read_registry(root))
    for line in notes:
        print("note: " + line)
    for line in findings:
        print(line, file=sys.stderr)
    if findings:
        print("validate-openapi-contract: %d finding(s)" % len(findings), file=sys.stderr)
        return 1
    print("validate-openapi-contract: clean")
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    raise SystemExit(main(sys.argv))
