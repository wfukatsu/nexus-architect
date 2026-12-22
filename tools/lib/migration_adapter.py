#!/usr/bin/env python3
"""Verification adapters: one business scenario, run against two systems that share nothing.

A legacy system and its replacement have different APIs and different schemas, so they cannot be
compared until both are driven through the same vocabulary. `migration-adapters.json`
(@rules/migration/system-migration-verification.md §12) holds that vocabulary — the `canonical` actions, state entities,
effects and error classes — and one adapter per system binding it to calls and projections. This
module is the runtime that interprets an adapter, and the check of what an adapter may say.

The protocol has four operations, and `run_scenario` performs them in this order:

  reset    return the system to empty, by the adapter's `reset` calls
  prepare  load the scenario's initial state, one `prepare` call per canonical row, then read the
           state back and compare it — a system that did not start where the scenario says is
           `blocked`, not compared
  execute  each step's action, by its `calls`, projecting what came back to canonical fields
  observe  every canonical entity and effect, after the last step

An adapter is data, and the runtime is fixed code, so an adapter cannot carry business logic the
way hand-written glue can. A binding may substitute `${input.x}`, `${row.x}` and `${env:NAME}`; a
projection may rename a field, cast it, and translate a code through a table. There is no
expression, no condition and no default. A query that observes state is a plain column list.

Nothing is dropped silently. Every leaf of what a system returns is either projected, or ignored
with a reason; a leaf that is neither stops the run. A canonical field the system cannot show is
declared `unobservable` and comes out as `{"$not_observed": reason}`, never as an absent key. An
error the adapter has no class for is reported `unclassified`. A transport that failed — refused
connection, missing executable, timeout — is a `transport_error` and blocks the scenario; it is
never read as the system refusing the business action.

Defaults are deny: an adapter's environment cannot be production; HTTP goes to loopback unless the
adapter lists the host and is not `offline`; an outbound effect is `stub` or `blocked`, and `real`
needs the manifest's production authorization. Credentials are `${env:NAME}` references resolved at
call time, fail when unset, and are masked in everything the runtime returns or prints.

Usage:
  python3 tools/lib/migration_adapter.py check <project_dir>
  python3 tools/lib/migration_adapter.py run   <project_dir> adapter=<ADP-id> scenario=<json file> [out=<path under the project>]
"""

import decimal
import json
import os
import re
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import system_migration_artifacts as artifacts  # noqa: E402

ADAPTERS = "migration_adapters"
TEMPLATE = re.compile(r"\$\{([^}]*)\}")
ALLOWED_TEMPLATE = re.compile(r"(input|row)\.[a-z][a-z0-9_]*|env:[A-Z][A-Z0-9_]*")
ENV_ONLY = re.compile(r"\$\{env:[A-Z][A-Z0-9_]*\}")
STEP_REF = re.compile(r"\$\{steps\.([a-z][a-z0-9_]*)\.response\.([a-z][a-z0-9_]*)\}")
SECRET_HEADERS = ("authorization", "proxy-authorization", "cookie", "x-api-key", "x-auth-token")
LOOPBACK = ("127.0.0.1", "localhost", "::1")
PLAIN_SELECT = re.compile(r"\s*select\s+(?P<columns>.+?)\s+from\s+(?P<rest>.+)", re.I | re.S)
COLUMN = re.compile(r"\*|[A-Za-z_][A-Za-z0-9_.]*(\s+as\s+[A-Za-z_][A-Za-z0-9_]*)?", re.I)
NOT_OBSERVED = "$not_observed"
TIMEOUT = 30


class TransportError(Exception):
    """The system could not be reached or the call could not be made. Not a business outcome."""


class AdapterError(Exception):
    """The adapter and what the system returned do not fit: the run stops and reports it."""


# --- what an adapter may say -------------------------------------------------------------------

def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _template_errors(owner, value, allow_row=False):
    errors = []
    for text in _strings(value):
        for inner in TEMPLATE.findall(text):
            if not ALLOWED_TEMPLATE.fullmatch(inner) or (inner.startswith("row.") and not allow_row):
                errors.append("%s: ${%s} is not a substitution an adapter may make — only ${input.<field>}, "
                              "${row.<field>} in prepare, and ${env:<NAME>}; an adapter does not compute" % (owner, inner))
    return errors


def _call_errors(owner, call, transports, observing=False, allow_row=False):
    errors = _template_errors(owner, call, allow_row)
    transport = transports.get(call["transport"])
    if transport is None:
        return errors + ["%s: transport %s is not one of the adapter's transports" % (owner, call["transport"])]
    needs = {"http": ("method", "path"), "cli": ("args",), "db": ()}[transport["kind"]]
    for key in needs:
        if key not in call:
            errors.append("%s: a %s call needs %s" % (owner, transport["kind"], key))
    if transport["kind"] == "db" and "sql" not in call and "file" not in call:
        errors.append("%s: a db call needs sql or file" % owner)
    for name, value in call.get("headers", {}).items():
        if name.lower() in SECRET_HEADERS and not (isinstance(value, str) and ENV_ONLY.search(value)):
            errors.append("%s: header %s carries a credential and is not an ${env:NAME} reference" % (owner, name))
    if observing and transport["kind"] == "db":
        match = PLAIN_SELECT.fullmatch(call.get("sql", ""))
        columns = match and [column.strip() for column in match.group("columns").split(",")]
        if not match or not all(COLUMN.fullmatch(column) for column in columns):
            errors.append("%s: a query that observes state is a plain column list (SELECT a, b AS c FROM ...) — an "
                          "expression, a function or a CASE there is business logic inside the adapter" % owner)
    if observing and transport["kind"] == "http" and call.get("method") != "GET":
        errors.append("%s: an HTTP call that observes is a GET; %s would change what it observes" % (owner, call.get("method")))
    return errors


def _projection_errors(owner, projection, fields):
    errors = []
    projected = [entry["field"] for entry in projection["fields"]]
    hidden = [entry["field"] for entry in projection.get("unobservable", [])]
    if artifacts.duplicates(projected + hidden):
        errors.append("%s: a canonical field is projected or declared unobservable twice" % owner)
    for name in fields:
        if name not in projected and name not in hidden:
            errors.append("%s: canonical field %s is neither projected nor declared unobservable — an adapter "
                          "does not leave an observation out" % (owner, name))
    for name in projected + hidden:
        if name not in fields:
            errors.append("%s: %s is not a field of the canonical model" % (owner, name))
    for entry in projection["fields"]:
        if artifacts.duplicates([json.dumps(pair["raw"], sort_keys=True) for pair in entry.get("map", [])]):
            errors.append("%s: the map of %s translates one raw value twice" % (owner, entry["field"]))
        if "scale" in entry and entry.get("cast") != "decimal":
            errors.append("%s: %s has a scale, which only a decimal cast reads" % (owner, entry["field"]))
        if "map" in entry and "cast" in entry:
            errors.append("%s: %s has both a map and a cast" % (owner, entry["field"]))
    return errors


def _is_loopback(url):
    return (urllib.parse.urlsplit(url).hostname or "") in LOOPBACK


def spec_errors(document, documents=None):
    """Violations of @rules/migration/system-migration-verification.md §12 in a schema-valid `migration-adapters.json`."""
    errors = []
    canonical = document["canonical"]
    actions = {action["name"]: action for action in canonical["actions"]}
    entities = {entity["name"]: entity for entity in canonical["entities"]}
    effects = {effect["name"]: effect for effect in canonical["effects"]}
    for what, names in (("action", list(actions)), ("entity", list(entities)), ("effect", list(effects))):
        if len(names) != len(canonical[{"action": "actions", "entity": "entities", "effect": "effects"}[what]]):
            errors.append("%s: a canonical %s name appears twice" % (artifacts.BY_NAME[ADAPTERS].file, what))
    for entity in entities.values():
        missing = [key for key in entity["key"] if key not in entity["fields"]]
        if missing:
            errors.append("canonical entity %s: key %s is not one of its fields" % (entity["name"], ", ".join(missing)))
    contracts = {c["id"] for c in (documents or {}).get("behavioral_contracts", {}).get("contracts", [])}
    if documents is not None and "behavioral_contracts" in documents:
        for action in actions.values():
            for ref in action.get("contracts", []):
                if ref not in contracts:
                    errors.append("canonical action %s: contracts cites %s, which is not in %s" % (
                        action["name"], ref, artifacts.BY_NAME["behavioral_contracts"].file))
    manifest = (documents or {}).get(artifacts.MANIFEST, {})
    authorized = manifest.get("execution", {}).get("production_mutation", {}).get("authorized") is True
    if artifacts.duplicates([adapter["id"] for adapter in document["adapters"]]):
        errors.append("%s: an adapter id appears twice" % artifacts.BY_NAME[ADAPTERS].file)

    for adapter in document["adapters"]:
        aid = adapter["id"]
        normalized = adapter["location"].replace("\\", "/")
        if "src/main" in normalized or normalized.startswith(("/", "..")):
            errors.append("%s: location %s is not a verification location — an adapter is kept apart from "
                          "production code and from the anti-corruption layer the target ships" % (aid, adapter["location"]))
        transports = {transport["name"]: transport for transport in adapter["transports"]}
        if len(transports) != len(adapter["transports"]):
            errors.append("%s: a transport name appears twice" % aid)
        for transport in adapter["transports"]:
            owner = "%s transport %s" % (aid, transport["name"])
            errors += _template_errors(owner, transport)
            url = transport.get("base_url", "")
            if transport["kind"] == "http" and not TEMPLATE.search(url):
                parts = urllib.parse.urlsplit(url)
                if parts.username or parts.password:
                    errors.append("%s: base_url carries a credential — use an ${env:NAME} reference" % owner)
                if not _is_loopback(url) and (adapter["environment"] == "offline"
                                              or parts.hostname not in transport.get("allowed_hosts", [])):
                    errors.append("%s: %s is not loopback — an offline adapter talks to this machine only, and "
                                  "any other host has to be listed in allowed_hosts" % (owner, parts.hostname))
        for outbound in adapter["outbound"]:
            if outbound["mode"] == "real" and not authorized:
                errors.append("%s: outbound %s is real, and the manifest authorizes no production mutation — an "
                              "outbound effect is stubbed or blocked by default" % (aid, outbound["name"]))

        for number, call in enumerate(adapter["reset"], 1):
            errors += _call_errors("%s reset[%d]" % (aid, number), call, transports)
        if artifacts.duplicates([entry["entity"] for entry in adapter["prepare"]]):
            errors.append("%s: an entity is prepared twice" % aid)
        for entry in adapter["prepare"]:
            owner = "%s prepare %s" % (aid, entry["entity"])
            if entry["entity"] not in entities:
                errors.append("%s: not an entity of the canonical model" % owner)
            errors += _call_errors(owner, entry["call"], transports, allow_row=True)

        bound = [entry["action"] for entry in adapter["actions"]]
        if artifacts.duplicates(bound):
            errors.append("%s: an action is bound twice" % aid)
        for name in actions:
            if name not in bound:
                errors.append("%s: canonical action %s has no binding — bind it, or declare it unsupported with "
                              "the reason" % (aid, name))
        for entry in adapter["actions"]:
            owner = "%s action %s" % (aid, entry["action"])
            if entry["action"] not in actions:
                errors.append("%s: not an action of the canonical model" % owner)
                continue
            if "unsupported" in entry:
                if "calls" in entry:
                    errors.append("%s: declared unsupported and bound at once" % owner)
                continue
            if "calls" not in entry or "response" not in entry:
                errors.append("%s: needs calls and a response projection, or unsupported with the reason" % owner)
                continue
            for number, call in enumerate(entry["calls"], 1):
                errors += _call_errors("%s call %d" % (owner, number), call, transports)
            errors += _projection_errors(owner, entry["response"], actions[entry["action"]]["response"])
            for rule in entry.get("errors", []):
                if rule["error"] not in canonical["errors"]:
                    errors.append("%s: error class %s is not in the canonical model" % (owner, rule["error"]))
                if not rule["when"]:
                    errors.append("%s: an error rule with an empty `when` would match everything" % owner)

        for kind, known, key in (("state", entities, "entity"), ("effects", effects, "effect")):
            seen = [entry[key] for entry in adapter[kind]]
            if artifacts.duplicates(seen):
                errors.append("%s: %s observes one %s twice" % (aid, kind, key))
            for name in known:
                if name not in seen:
                    errors.append("%s: canonical %s %s is not observed — bind it, or declare it unobservable with "
                                  "the reason" % (aid, key, name))
            for entry in adapter[kind]:
                owner = "%s %s %s" % (aid, key, entry[key])
                if entry[key] not in known:
                    errors.append("%s: not in the canonical model" % owner)
                    continue
                if "unobservable" in entry:
                    if "call" in entry:
                        errors.append("%s: declared unobservable and bound at once" % owner)
                    continue
                if "call" not in entry or "projection" not in entry:
                    errors.append("%s: needs a call and a projection, or unobservable with the reason" % owner)
                    continue
                errors += _call_errors(owner, entry["call"], transports, observing=True)
                errors += _projection_errors(owner, entry["projection"], known[entry[key]]["fields"])
    return errors


# --- the runtime -------------------------------------------------------------------------------

def _get(value, path):
    """(found, value) at `a.b[0].c`."""
    for part in re.findall(r"[^.\[\]]+|\[\d+\]", path):
        if part.startswith("["):
            index = int(part[1:-1])
            if not isinstance(value, list) or index >= len(value):
                return False, None
            value = value[index]
        elif isinstance(value, dict) and part in value:
            value = value[part]
        else:
            return False, None
    return True, value


def _cast(value, kind, owner, scale=0):
    try:
        if kind == "string":
            return value if isinstance(value, str) else json.dumps(value)
        if kind == "integer":
            if isinstance(value, bool) or (isinstance(value, float) and value != int(value)):
                raise ValueError
            return int(value)
        if kind == "decimal":
            # Exact: a decimal is carried as its canonical string, never through a binary float.
            if isinstance(value, (bool, float)):
                raise ValueError  # a float has already lost the digits an exact comparison needs
            number = decimal.Decimal(str(value)).scaleb(-scale)  # `scale`: the raw value counts 10^-scale units
            return format(number.normalize(), "f")
        if kind == "boolean":
            if isinstance(value, bool):
                return value
            raise ValueError
    except (ValueError, TypeError, decimal.InvalidOperation):
        pass
    raise AdapterError("%s: %s cannot be read as %s" % (owner, json.dumps(value), kind))


def project(raw, projection, owner):
    """Canonical fields of one raw object. Raises when a raw leaf is neither projected nor ignored."""
    result = {}
    used = []
    for entry in projection["fields"]:
        found, value = _get(raw, entry["from"])
        used.append(entry["from"])
        if not found:
            result[entry["field"]] = {NOT_OBSERVED: "%s was not in what the system returned" % entry["from"]}
            continue
        if "map" in entry:
            for pair in entry["map"]:
                if pair["raw"] == value and type(pair["raw"]) is type(value):
                    value = pair["canonical"]
                    break
            else:
                raise AdapterError("%s: %s has the value %s, which its map does not translate" % (
                    owner, entry["field"], json.dumps(value)))
        elif "cast" in entry and value is not None:
            value = _cast(value, entry["cast"], "%s field %s" % (owner, entry["field"]), entry.get("scale", 0))
        result[entry["field"]] = value
    for entry in projection.get("unobservable", []):
        result[entry["field"]] = {NOT_OBSERVED: entry["reason"]}
    covered = used + [entry["path"] for entry in projection.get("ignore", [])]
    dropped = [path for path, _ in artifacts._leaves(raw)
               if not any(path == prefix or path.startswith(prefix + ".") or path.startswith(prefix + "[")
                          for prefix in covered)]
    if dropped:
        raise AdapterError("%s: the system returned %s, which the adapter neither projects nor ignores with a "
                           "reason — an observation is not dropped" % (owner, ", ".join(sorted(dropped))))
    return result


class Adapter:
    """One adapter of `migration-adapters.json`, bound to an environment."""

    def __init__(self, spec, canonical, env=None, base_dir="."):
        self.spec, self.canonical, self.base_dir = spec, canonical, base_dir
        self.env = dict(os.environ if env is None else env)
        self.transports = {transport["name"]: transport for transport in spec["transports"]}
        self.secrets = {}

    # -- substitution

    def _fill(self, value, scope):
        if isinstance(value, dict):
            return {key: self._fill(item, scope) for key, item in value.items()}
        if isinstance(value, list):
            return [self._fill(item, scope) for item in value]
        if not isinstance(value, str):
            return value
        whole = TEMPLATE.fullmatch(value)
        if whole and not whole.group(1).startswith("env:"):
            return self._lookup(whole.group(1), scope)  # a whole-value substitution keeps its JSON type
        return TEMPLATE.sub(lambda match: str(self._lookup(match.group(1), scope)), value)

    def _lookup(self, inner, scope):
        if inner.startswith("env:"):
            name = inner[4:]
            if name not in self.env or self.env[name] == "":
                raise TransportError("environment variable %s is not set — the adapter has no fallback for it" % name)
            self.secrets[name] = self.env[name]
            return self.env[name]
        kind, _, field = inner.partition(".")
        if kind not in scope or field not in scope[kind]:
            raise AdapterError("${%s} has no value in this call" % inner)
        return scope[kind][field]

    def mask(self, text):
        """`text` with every resolved environment value replaced by its reference."""
        for name, value in sorted(self.secrets.items(), key=lambda item: -len(item[1])):
            if len(value) >= 4:
                text = text.replace(value, "[env:%s]" % name)
        return text

    # -- transports

    def call(self, call, scope):
        transport = self.transports[call["transport"]]
        try:
            return getattr(self, "_" + transport["kind"])(transport, call, scope)
        except (OSError, subprocess.TimeoutExpired, sqlite3.OperationalError, sqlite3.DatabaseError) as exc:
            if isinstance(exc, urllib.error.HTTPError):
                raise
            raise TransportError(self.mask("%s: %s" % (transport["name"], exc)))

    def _http(self, transport, call, scope):
        base = self._fill(transport["base_url"], scope)
        host = urllib.parse.urlsplit(base).hostname
        if host not in LOOPBACK and (self.spec["environment"] == "offline" or host not in transport.get("allowed_hosts", [])):
            raise TransportError("%s is not loopback and is not an allowed host of this adapter" % host)
        body = self._fill(call["body"], scope) if "body" in call else None
        headers = {name: str(self._fill(value, scope)) for name, value in call.get("headers", {}).items()}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers.setdefault("Content-Type", "application/json")
        path = urllib.parse.quote(str(self._fill(call["path"], scope)), safe="/?=&{}:")
        request = urllib.request.Request(base.rstrip("/") + path, data=data, method=call["method"], headers=headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=transport.get("timeout_seconds", TIMEOUT)) as response:
                status, text = response.status, response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            status, text = exc.code, exc.read().decode("utf-8", errors="replace")
        return {"status": status, "body": _parse(text)}

    def _cli(self, transport, call, scope):
        argv = [str(self._fill(part, scope)) for part in transport["command"] + call["args"]]
        done = subprocess.run(argv, input=self._fill(call["stdin"], scope) if "stdin" in call else None,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=self.base_dir,
                              timeout=transport.get("timeout_seconds", TIMEOUT),
                              env={**self.env, "PATH": self.env.get("PATH", os.environ.get("PATH", ""))})
        return {"exit_code": done.returncode, "body": _parse(done.stdout), "stderr": done.stderr.strip()}

    def _db(self, transport, call, scope):
        sql = call.get("sql")
        if sql is None:
            with open(os.path.join(self.base_dir, self._fill(call["file"], scope)), encoding="utf-8") as handle:
                sql = handle.read()
        params = [self._fill(param, scope) for param in call.get("params", [])]
        if TEMPLATE.search(sql):
            raise AdapterError("values reach SQL through params, not by substitution into the statement")
        if transport["driver"] == "sqlite":
            path = self._fill(transport["database"], scope)
            if not os.path.isabs(path):
                path = os.path.join(self.base_dir, path)
            if not os.path.isfile(path):
                raise TransportError("%s: database file does not exist" % transport["name"])
            connection = sqlite3.connect(path, timeout=transport.get("timeout_seconds", TIMEOUT))
            connection.row_factory = sqlite3.Row
            failure = None
            try:
                if "file" in call:
                    connection.executescript(sql)
                    rows = []
                else:
                    rows = [dict(row) for row in connection.execute(sql, params).fetchall()]
                connection.commit()
            except sqlite3.IntegrityError as exc:
                # The database refused the statement: an outcome of the system, not a failure to reach it.
                connection.rollback()
                failure = str(exc)
            finally:
                connection.close()
            if failure is not None:
                return {"exit_code": 1, "body": failure, "rows": []}
            return {"rows": rows}
        argv = [str(self._fill(part, scope)) for part in transport["command"]]
        done = subprocess.run(argv, input=json.dumps({"sql": sql, "params": params}), capture_output=True, text=True, encoding="utf-8", errors="replace",
                              cwd=self.base_dir, timeout=transport.get("timeout_seconds", TIMEOUT),
                              env={**self.env, "PATH": self.env.get("PATH", os.environ.get("PATH", ""))})
        if done.returncode != 0:
            raise TransportError(self.mask("%s: the database command exited %d: %s" % (
                transport["name"], done.returncode, done.stderr.strip()[:300])))
        return {"rows": [json.loads(line) for line in done.stdout.splitlines() if line.strip()]}

    # -- the protocol

    def reset(self):
        for call in self.spec["reset"]:
            self.call(call, {})

    def prepare(self, initial_state):
        bindings = {entry["entity"]: entry["call"] for entry in self.spec["prepare"]}
        for entity, rows in initial_state.items():
            if entity not in bindings:
                raise AdapterError("the scenario gives %s an initial state, and the adapter cannot prepare it" % entity)
            encode = next(entry.get("encode", []) for entry in self.spec["prepare"] if entry["entity"] == entity)
            for row in rows:
                row = dict(row)
                for rule in encode:
                    pairs = [pair["raw"] for pair in rule["map"]
                             if pair["canonical"] == row.get(rule["field"]) and type(pair["canonical"]) is type(row.get(rule["field"]))]
                    if not pairs:
                        raise AdapterError("prepare %s: %s has the value %s, which its encode map does not translate" % (
                            entity, rule["field"], json.dumps(row.get(rule["field"]))))
                    row[rule["field"]] = pairs[0]
                self.call(bindings[entity], {"row": row})

    def execute(self, action, inputs):
        """{outcome, response?, error?} for one canonical action."""
        binding = next(entry for entry in self.spec["actions"] if entry["action"] == action)
        if "unsupported" in binding:
            return {"outcome": "unsupported", "reason": binding["unsupported"]}
        raw = None
        for call in binding["calls"]:
            raw = self.call(call, {"input": inputs})
            failed = _failed(raw)
            if failed:
                break
        if _failed(raw):
            text = json.dumps(raw.get("body")) + " " + str(raw.get("stderr", ""))
            for rule in binding.get("errors", []):
                when = rule["when"]
                if all((key != "status" or raw.get("status") == value)
                       and (key != "exit_code" or raw.get("exit_code") == value)
                       and (key != "contains" or value in text) for key, value in when.items()):
                    return {"outcome": "error", "error": rule["error"]}
            return {"outcome": "error", "error": "unclassified",
                    "raw": self.mask(json.dumps({k: raw[k] for k in ("status", "exit_code", "body", "stderr") if k in raw})[:600])}
        body = raw.get("body") if "rows" not in raw else (raw["rows"][0] if raw["rows"] else {})
        owner = "%s action %s" % (self.spec["id"], action)
        if not isinstance(body, dict):
            raise AdapterError("%s: the system returned %s, not an object the adapter can project" % (
                owner, self.mask(json.dumps(body)[:200])))
        return {"outcome": "ok", "response": project(body, binding["response"], owner)}

    def _observe(self, kind, key, known):
        result = {}
        for entry in self.spec[kind]:
            name = entry[key]
            if "unobservable" in entry:
                result[name] = {NOT_OBSERVED: entry["unobservable"]}
                continue
            raw = self.call(entry["call"], {})
            owner = "%s %s %s" % (self.spec["id"], key, name)
            if _failed(raw):
                raise TransportError("%s: the observation call failed (%s)" % (
                    owner, raw.get("status", raw.get("exit_code"))))
            rows = raw["rows"] if "rows" in raw else raw.get("body")
            if "rows" in entry:
                found, rows = _get(rows, entry["rows"])
                if not found:
                    raise AdapterError("%s: %s is not in what the system returned" % (owner, entry["rows"]))
            if not isinstance(rows, list):
                raise AdapterError("%s: the system returned %s, not a list of rows" % (owner, type(rows).__name__))
            projected = [project(row, entry["projection"], owner) for row in rows]
            if known[name].get("ordered"):
                result[name] = projected  # an ordered effect keeps the order the system produced it in
                continue
            order = known[name].get("key") or known[name]["fields"]
            result[name] = sorted(projected, key=lambda row: json.dumps([row.get(field) for field in order], sort_keys=True))
        return result

    def observe_state(self):
        return self._observe("state", "entity", {e["name"]: e for e in self.canonical["entities"]})

    def observe_effects(self):
        return self._observe("effects", "effect", {e["name"]: e for e in self.canonical["effects"]})


def _parse(text):
    try:
        return json.loads(text)
    except ValueError:
        return text.strip()


def _failed(raw):
    return ("status" in raw and not 200 <= raw["status"] < 300) or raw.get("exit_code", 0) != 0


def _resolve_steps(value, responses):
    """Scenario inputs with `${steps.<name>.response.<field>}` replaced by what that step returned here —
    each system keeps its own identifiers, and the scenario never names one."""
    if isinstance(value, dict):
        return {key: _resolve_steps(item, responses) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve_steps(item, responses) for item in value]
    if not isinstance(value, str):
        return value

    def lookup(match):
        step, field = match.group(1), match.group(2)
        found = responses.get(step, {}).get(field)
        if found is None or isinstance(found, dict):
            raise AdapterError("${steps.%s.response.%s} has no value: that step did not return it" % (step, field))
        return found

    whole = STEP_REF.fullmatch(value)
    return lookup(whole) if whole else STEP_REF.sub(lambda match: str(lookup(match)), value)


def not_observed_paths(value, path=""):
    """Where an observation says `$not_observed`, so a comparison can refuse to pass over it."""
    if isinstance(value, dict):
        if NOT_OBSERVED in value:
            return [path]
        return [found for key in value for found in not_observed_paths(value[key], "%s.%s" % (path, key) if path else key)]
    if isinstance(value, list):
        return [found for index, item in enumerate(value) for found in not_observed_paths(item, "%s[%d]" % (path, index))]
    return []


def run_scenario(adapter, scenario):
    """The canonical observation of one scenario on one system. Never raises for what the system or
    the adapter did: a run that could not be completed is `blocked` with the reason."""
    observation = {"adapter": adapter.spec["id"], "system": adapter.spec["system"], "scenario": scenario["id"],
                   "status": "completed", "initial_state_verified": False, "steps": [], "state": {}, "effects": {}}

    def blocked(reason):
        observation.update(status="blocked", blocked_reason=str(reason))
        return json.loads(adapter.mask(json.dumps(observation)))  # the steps before the block are masked too

    try:
        adapter.reset()
        adapter.prepare(scenario.get("initial_state", {}))
        started = adapter.observe_state()
        expected = {name: sorted(rows, key=lambda row: json.dumps(row, sort_keys=True))
                    for name, rows in scenario.get("initial_state", {}).items()}
        actual = {name: sorted(rows, key=lambda row: json.dumps(row, sort_keys=True)) if isinstance(rows, list) else rows
                  for name, rows in started.items()}
        for name, rows in actual.items():
            if isinstance(rows, list) and rows != expected.get(name, []):
                return blocked("initial state mismatch: %s is %s after reset and prepare, and the scenario says %s" % (
                    name, json.dumps(rows), json.dumps(expected.get(name, []))))
        observation["initial_state_verified"] = True
        responses = {}
        for number, step in enumerate(scenario["steps"], 1):
            name = step.get("name", "step_%d" % number)
            inputs = _resolve_steps(step.get("input", {}), responses)
            result = adapter.execute(step["action"], inputs)
            observation["steps"].append(dict({"name": name, "action": step["action"]}, **result))
            if result["outcome"] == "unsupported":
                return blocked("action %s is unsupported by this adapter: %s" % (step["action"], result["reason"]))
            responses[name] = result.get("response", {})
        observation["state"] = adapter.observe_state()
        observation["effects"] = adapter.observe_effects()
    except TransportError as exc:
        return blocked("transport error: %s" % exc)
    except AdapterError as exc:
        return blocked("adapter error: %s" % exc)
    observation["not_observed"] = not_observed_paths({k: observation[k] for k in ("steps", "state", "effects")})
    return json.loads(adapter.mask(json.dumps(observation)))


def scenario_errors(scenario, canonical):
    """Why a scenario file cannot be run against this canonical model."""
    errors = []
    if not isinstance(scenario, dict) or not isinstance(scenario.get("id"), str) or not isinstance(scenario.get("steps"), list) \
            or not scenario["steps"]:
        return ["a scenario is an object with an id and at least one step"]
    actions = {action["name"]: action for action in canonical["actions"]}
    entities = {entity["name"]: entity for entity in canonical["entities"]}
    for name, rows in scenario.get("initial_state", {}).items():
        if name not in entities:
            errors.append("initial_state names %s, which is not a canonical entity" % name)
        elif any(sorted(row) != sorted(entities[name]["fields"]) for row in rows):
            errors.append("initial_state %s: every row carries exactly the entity's canonical fields" % name)
    seen = []
    for number, step in enumerate(scenario["steps"], 1):
        action = actions.get(step.get("action"))
        if action is None:
            errors.append("step %d: %s is not a canonical action" % (number, step.get("action")))
            continue
        if sorted(step.get("input", {})) != sorted(action["input"]):
            errors.append("step %d: the input of %s is exactly %s" % (number, action["name"], ", ".join(action["input"])))
        for text in _strings(step.get("input", {})):
            for ref in STEP_REF.findall(text):
                if ref[0] not in seen:
                    errors.append("step %d: refers to step %s, which does not come before it" % (number, ref[0]))
        seen.append(step.get("name", "step_%d" % number))
    return errors


def load(project_dir):
    """(adapters document, all documents, errors)."""
    errors = artifacts.validate_project(project_dir)
    if errors:
        return None, None, ["the migration artifacts do not validate; nothing was run"] + errors
    documents, _, _ = artifacts.read_artifacts(project_dir)
    if ADAPTERS not in documents:
        return None, None, ["%s does not exist — there is no adapter to run" % artifacts.BY_NAME[ADAPTERS].file]
    return documents[ADAPTERS], documents, []


def main(argv):
    options = dict(arg.partition("=")[::2] for arg in argv[1:] if re.match(r"(out|adapter|scenario)=", arg))
    args = [arg for arg in argv if not re.match(r"(out|adapter|scenario)=", arg)]
    if len(args) != 2 or args[0] not in ("check", "run") or (args[0] == "run" and not {"adapter", "scenario"} <= set(options)):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    command, project_dir = args
    document, _, errors = load(project_dir)
    if errors:
        return artifacts._fail(errors)
    if command == "check":
        systems = sorted({adapter["system"] for adapter in document["adapters"]})
        print("%d adapter(s) for %s; %d action(s), %d entity(ies), %d effect(s) in the canonical model" % (
            len(document["adapters"]), " and ".join(systems) or "no system", len(document["canonical"]["actions"]),
            len(document["canonical"]["entities"]), len(document["canonical"]["effects"])))
        return 0
    spec = next((adapter for adapter in document["adapters"] if adapter["id"] == options["adapter"]), None)
    if spec is None:
        print("%s is not an adapter of this project" % options["adapter"])
        return 2
    try:
        with open(options["scenario"], encoding="utf-8") as handle:
            scenario = json.load(handle)
    except (OSError, ValueError) as exc:
        print("the scenario could not be read: %s" % exc)
        return 2
    errors = scenario_errors(scenario, document["canonical"])
    if errors:
        return artifacts._fail(errors)
    observation = run_scenario(Adapter(spec, document["canonical"], base_dir=project_dir), scenario)
    if "out" in options:
        target = os.path.realpath(os.path.join(project_dir, options["out"]))
        if not target.startswith(os.path.realpath(project_dir) + os.sep):
            print("out= must stay inside the project")
            return 2
        artifacts._write_json(target, observation)
    print(json.dumps(observation, indent=2, ensure_ascii=False))
    return 0 if observation["status"] == "completed" else 1


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
