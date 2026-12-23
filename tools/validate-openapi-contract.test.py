#!/usr/bin/env python3
"""Contract test for tools/validate-openapi-contract.py — the mechanical part of design-api's
Contract Verifiability checklist as a repository tool (#371).

Usage: python3 tools/validate-openapi-contract.test.py     (exit 1 on failure; SKIP without PyYAML)
"""
import copy
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    import yaml
except ImportError:
    print("SKIP: PyYAML is not installed (requirements.txt)")
    sys.exit(0)

FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


PROBLEM = {"description": "x", "content": {"application/problem+json": {
    "schema": {"$ref": "#/components/schemas/Problem"},
    "examples": {"e": {"value": {"type": "https://example.com/problems/out-of-stock", "status": 409}}}}}}
GOOD = {
    "openapi": "3.1.0", "security": [{"bearer": []}],
    "paths": {"/orders": {"post": {
        "operationId": "placeOrder", "x-authorization": {"role": "customer"},
        "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/PlaceOrder"}}}},
        "responses": {
            "201": {"description": "x", "content": {"application/json": {
                "schema": {"$ref": "#/components/schemas/Order"}, "examples": {"ok": {"value": {"id": 1}}}}}},
            "409": PROBLEM}}}},
    "components": {"schemas": {"PlaceOrder": {"type": "object"}, "Order": {"type": "object"},
                               "Problem": {"type": "object"}}},
}
REGISTRY = "| # | type | title | status |\n|---|---|---|---|\n| 1 | `out-of-stock` | Out of stock | 409 |\n"


def main():
    root = tempfile.mkdtemp(prefix="nx-openapi-")
    try:
        specs = os.path.join(root, "reports", "03_design", "api-specifications")
        os.makedirs(os.path.join(specs, "openapi"))
        tool = os.path.join(HERE, "validate-openapi-contract.py")

        def run(doc=GOOD, registry=REGISTRY, second=None):
            for name in os.listdir(os.path.join(specs, "openapi")):
                os.remove(os.path.join(specs, "openapi", name))
            with open(os.path.join(specs, "openapi", "order-service.yaml"), "w") as f:
                yaml.safe_dump(doc, f)
            if second is not None:
                with open(os.path.join(specs, "openapi", "other-service.yaml"), "w") as f:
                    yaml.safe_dump(second, f)
            path = os.path.join(specs, "problem-types.md")
            if registry is None:
                if os.path.exists(path):
                    os.remove(path)
            else:
                with open(path, "w") as f:
                    f.write(registry)
            return subprocess.run([sys.executable, tool, root], capture_output=True, text=True)

        def edit(fn):
            doc = copy.deepcopy(GOOD)
            fn(doc["paths"]["/orders"]["post"], doc)
            return doc

        def rejects(name, expect, fn, **kw):
            r = run(edit(fn), **kw)
            check(name, r.returncode == 1 and expect in r.stderr, r.stdout + r.stderr)

        r = run()
        check("a contract that meets the checklist is clean", r.returncode == 0 and "clean" in r.stdout,
              r.stdout + r.stderr)
        # rules/api/api-error-standard.md §2 puts the type URI first, without a row number.
        uri_row = "| `https://example.com/problems/out-of-stock` | Out of stock | 409 | Stock | No | Orders |\n"
        r = run(registry=uri_row)
        check("the documented URI registry is accepted", r.returncode == 0, r.stderr)
        rejects("URI rows still enforce the registered status", "the registry allows [422]",
                lambda op, d: None, registry=uri_row.replace("409", "422"))
        rejects("an unrelated URI cannot supply a matching slug", "is not in problem-types.md",
                lambda op, d: None, registry=uri_row.replace("/problems/", "/other/"))
        rejects("an operation without operationId", "no operationId", lambda op, d: op.pop("operationId"))
        rejects("no security on the operation or the document", "placeOrder: no security",
                lambda op, d: d.pop("security"))
        rejects("no x-authorization", "no x-authorization", lambda op, d: op.pop("x-authorization"))
        rejects("an inline request schema", "inline request schema",
                lambda op, d: op["requestBody"]["content"]["application/json"].update(schema={"type": "object"}))
        rejects("an inline success schema", "201: inline success schema",
                lambda op, d: op["responses"]["201"]["content"]["application/json"].update(schema={"type": "object"}))
        rejects("a $ref that resolves to nothing", "unresolved $ref #/components/schemas/Gone",
                lambda op, d: op["responses"]["201"]["content"]["application/json"].update(
                    schema={"$ref": "#/components/schemas/Gone"}))
        rejects("an error response that is not problem+json", "409: error response is not application/problem+json",
                lambda op, d: op["responses"].update({"409": {"description": "x", "content": {
                    "application/json": {"schema": {"$ref": "#/components/schemas/Problem"}}}}}))
        rejects("no success example", "no success example",
                lambda op, d: op["responses"]["201"]["content"]["application/json"].pop("examples"))
        rejects("no error response at all", "no error response declared", lambda op, d: op["responses"].pop("409"))
        rejects("no error example", "no error example",
                lambda op, d: op["responses"]["409"]["content"]["application/problem+json"].pop("examples"))
        rejects("a problem type the registry does not hold", "'out-of-stock' is not in problem-types.md",
                lambda op, d: None, registry=REGISTRY.replace("out-of-stock", "other"))
        rejects("an example whose status is not the response code", "'out-of-stock' example has status 400",
                lambda op, d: op["responses"]["409"]["content"]["application/problem+json"]["examples"]["e"]["value"]
                .update(status=400))
        rejects("a status the registry row does not allow", "the registry allows [422]",
                lambda op, d: None, registry=REGISTRY.replace("409", "422"))
        r = run(second=copy.deepcopy(GOOD))
        check("an operationId used in two files", r.returncode == 1 and "operationId also used in" in r.stderr,
              r.stderr)
        r = run(registry=None)
        check("a missing registry is a finding, not a silent pass",
              r.returncode == 1 and "problem types were not checked" in r.stderr, r.stderr)
        r = run(registry=REGISTRY + "| 2 | `rate-limited` | Too many | 429 |\n")
        check("a registry row no example uses is a note and does not fail",
              r.returncode == 0 and "note: problem-types.md: 'rate-limited'" in r.stdout, r.stdout + r.stderr)
        def other(change=None):
            doc = copy.deepcopy(GOOD)
            doc["paths"]["/orders"]["post"]["operationId"] = "placeOtherOrder"
            if change:
                change(doc["components"]["schemas"])
            return doc

        r = run(second=other())
        check("a schema two services declare identically is not remarked on",
              r.returncode == 0 and "different definitions" not in r.stdout, r.stdout + r.stderr)
        drifted = sorted(GOOD["components"]["schemas"])[0]
        r = run(second=other(lambda schemas: schemas.update({drifted: {"type": "string", "maxLength": 3}})))
        check("a schema name with two definitions is a note naming the files, and does not fail",
              r.returncode == 0 and ("note: schema '%s' is declared with 2 different definitions: "
                                     "order-service.yaml | other-service.yaml" % drifted) in r.stdout,
              r.stdout + r.stderr)
        before = sorted(os.listdir(root))
        check("the tool writes nothing", sorted(os.listdir(root)) == before and not os.path.exists(
            os.path.join(root, "work")))
        shutil.rmtree(os.path.join(specs, "openapi"))
        check("no OpenAPI files is 'cannot run'",
              subprocess.run([sys.executable, tool, root], capture_output=True).returncode == 2)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
