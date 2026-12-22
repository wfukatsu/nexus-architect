#!/usr/bin/env python3
"""Engineering standards: the conventions a company or project sets, and the stack it fixes.

rules/delivery/engineering-standards.md is the rule; this is its store. Two layers are read
together: the project's own (`work/engineering-standards.json`, or `options.standards_path` of
`work/pipeline-progress.json` — a path inside the source tree is how a team commits it) and the
company's (`options.company_standards_path`, one file many projects read). Relative paths are
relative to the project. A company store the options name and that does not exist is an error,
never "no standards".

    python3 tools/lib/engineering_standards.py <project_dir> add convention area=naming rule="…" [level=must|should] [good="…"] [bad="…"] [enforced_by=<config path>]
    python3 tools/lib/engineering_standards.py <project_dir> add stack category=database name=PostgreSQL [level=required|allowed] [version=17] [applies_to=backend]
        both also take: [source="…"] [reason="…"] [layer=project|company] [overrides=STD-C001[,STD-C002]] [by="…"]
    python3 tools/lib/engineering_standards.py <project_dir> import <entries.json> [layer=project|company] [by="…"]
    python3 tools/lib/engineering_standards.py <project_dir> retire STD-P001 reason="…" [by="…"]
    python3 tools/lib/engineering_standards.py <project_dir> list [kind=convention|stack] [area=<area>] [category=<category>] [applies_to=<part>] [format=text|json]
    python3 tools/lib/engineering_standards.py <project_dir> check
    python3 tools/lib/engineering_standards.py <project_dir> advise about=STD-C001 alternative="…" trigger=eol why="…" evidence="…" [cost="…"] [version=…] [applies_to=…] [by=<skill>] [reopen="what changed"]
    python3 tools/lib/engineering_standards.py <project_dir> decide ADV-001 accepted|declined [by="…"] [reason="…"]
    python3 tools/lib/engineering_standards.py <project_dir> advice [status=open|accepted|declined|all] [format=text|json]
    python3 tools/lib/engineering_standards.py <project_dir> render

`list` prints what is in force: the company's entries less what the project overrides, plus the
project's. `import` takes a JSON list of entries with the fields above and a `kind`, all or none.
`check` names the entries that contradict each other. Advice never changes a standard by itself:
`decide … accepted` writes the project entry that replaces the one the advice is about, and a
company store is never changed by it. Exit 0; 1 when `check` finds a conflict or a store cannot
be read; 2 on a usage error.
"""
import contextlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from learned_rules import PROGRESS, _kv, locked, normalize, now_iso, save  # noqa: E402
try:
    import audit_log as AUDIT  # noqa: E402
except Exception:  # pragma: no cover
    AUDIT = None

STORE = "work/engineering-standards.json"
VIEW = "work/engineering-standards.md"
OPTION = {"project": "standards_path", "company": "company_standards_path"}
LETTER = {"company": "C", "project": "P"}
AREAS = ("naming", "code", "api", "database", "testing", "security", "infrastructure", "frontend",
         "git", "documentation", "other")
# A part of the system has one of these; of the rest it has as many as it needs.
SINGLE = ("language", "runtime", "framework", "build-tool", "database", "messaging", "cloud",
          "orchestration", "iac", "ci", "identity")
MULTI = ("library", "testing", "observability", "security", "other")
CATEGORIES = SINGLE + MULTI
LEVELS = {"convention": ("must", "should"), "stack": ("required", "allowed")}
TRIGGERS = ("eol", "vulnerability", "licence", "requirement", "incompatibility", "cost", "fit")
ADVICE_STATUS = ("open", "accepted", "declined")
COMMON = ("level", "source", "reason", "overrides")
FIELDS = {"convention": ("area", "rule", "good", "bad", "enforced_by") + COMMON,
          "stack": ("category", "name", "version", "applies_to") + COMMON}
LATEST = "latest stable"


class StoreError(Exception):
    """A store that should be there and cannot be read."""


def _options(project_dir):
    try:
        with open(os.path.join(project_dir, PROGRESS), encoding="utf-8") as fh:
            options = (json.load(fh) or {}).get("options")
    except (OSError, ValueError, AttributeError):
        options = None
    return options if isinstance(options, dict) else {}


def store_path(project_dir, layer="project"):
    """The layer's store file; None for a company layer no option names."""
    named = _options(project_dir).get(OPTION[layer])
    if isinstance(named, str) and named.strip():
        return os.path.join(project_dir, os.path.expanduser(named.strip()))
    return os.path.join(project_dir, STORE) if layer == "project" else None


def load(path):
    """The store at `path`; an empty one when there is no file."""
    if not os.path.exists(path):
        return {"schema_version": 1, "entries": [], "advice": []}
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise StoreError("%s: %s" % (path, exc))
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise StoreError("%s is not an engineering-standards store" % path)
    data.setdefault("advice", [])
    return data


def load_layer(project_dir, layer):
    """The layer's active entries, each stamped with its `layer`."""
    path = store_path(project_dir, layer)
    if path is None:
        return []
    if layer == "company" and not os.path.isfile(path):
        raise StoreError("options.%s names %s, which does not exist" % (OPTION[layer], path))
    return [dict(e, layer=layer) for e in load(path)["entries"] if e.get("status") == "active"]


@contextlib.contextmanager
def _writing(path):
    with locked(path):
        data = load(path)
        yield data
        save(path, data)


def _audit(project_dir, event, ref, by, detail, phase=None):
    if AUDIT is None:
        return
    try:
        AUDIT.append_event(project_dir, event, phase=phase, ref=ref, actor=by, detail=detail)
    except Exception:
        pass


def _next_id(records, prefix):
    found = [re.match(re.escape(prefix) + r"(\d+)$", r.get("id", "")) for r in records]
    return "%s%03d" % (prefix, max([int(m.group(1)) for m in found if m] or [0]) + 1)


def _ids(entry):
    return entry.get("overrides") or []


def _area(entry):
    return entry.get("applies_to") or None


def _build(kind, fields):
    """A validated entry without id or stamps."""
    if kind not in FIELDS:
        raise ValueError("the kind must be convention or stack")
    unknown = sorted(set(fields) - set(FIELDS[kind]))
    if unknown:
        raise ValueError("a %s entry has no field %s" % (kind, ", ".join(unknown)))
    overrides = fields.get("overrides") or []
    if isinstance(overrides, str):
        overrides = [i.strip() for i in overrides.split(",") if i.strip()]
    entry = {"kind": kind}
    for field in FIELDS[kind]:
        value = fields.get(field)
        entry[field] = (str(value).strip() or None) if value is not None else None
    entry["overrides"] = overrides
    entry["level"] = entry["level"] or LEVELS[kind][0]
    if entry["level"] not in LEVELS[kind]:
        raise ValueError("the level of a %s is %s" % (kind, " or ".join(LEVELS[kind])))
    if kind == "convention":
        if entry["area"] not in AREAS:
            raise ValueError("area must be one of %s" % ", ".join(AREAS))
        if not entry["rule"]:
            raise ValueError("rule= is required")
    else:
        if entry["category"] not in CATEGORIES:
            raise ValueError("category must be one of %s" % ", ".join(CATEGORIES))
        if not entry["name"]:
            raise ValueError("name= is required")
        if entry["applies_to"]:
            entry["applies_to"] = entry["applies_to"].lower()
        if entry["version"] and normalize(entry["version"]) in ("latest", LATEST, "latest-stable", "stable"):
            entry["version"] = None
    return entry


def _same(a, b):
    """Two entries that say the same thing about the same thing."""
    if a["kind"] != b["kind"]:
        return False
    if a["kind"] == "convention":
        return a["area"] == b["area"] and normalize(a["rule"]) == normalize(b["rule"])
    return (a["category"], normalize(a["name"]), _area(a)) == (b["category"], normalize(b["name"]), _area(b))


def add(project_dir, items, layer="project", by=None, extra=None):
    """Add `[(kind, fields)]` to a layer, all or none. Returns the stored entries."""
    if layer not in OPTION:
        raise ValueError("layer must be project or company")
    path = store_path(project_dir, layer)
    if path is None:
        raise ValueError("options.%s names no company store" % OPTION["company"])
    built = [_build(kind, fields) for kind, fields in items]
    company = {e["id"]: e for e in load_layer(project_dir, "company")} if any(map(_ids, built)) else {}
    for entry in built:
        if not entry["overrides"]:
            continue
        if layer == "company":
            raise ValueError("overrides= is for a project entry")
        if not entry["reason"]:
            raise ValueError("overriding a company entry needs reason=")
        for ident in entry["overrides"]:
            if ident not in company or company[ident]["kind"] != entry["kind"]:
                raise ValueError("%s is not an active company %s" % (ident, entry["kind"]))
    by = by or (AUDIT.actor_name(project_dir) if AUDIT else None)
    with _writing(path) as data:
        for entry in built:
            twin = next((e for e in data["entries"] if e.get("status") == "active" and _same(e, entry)), None)
            if twin:
                raise ValueError("%s already says this: retire it first to change it" % twin["id"])
            entry.update({"id": _next_id(data["entries"], "STD-" + LETTER[layer]), "status": "active",
                          "added_at": now_iso(), "added_by": by}, **(extra or {}))
            data["entries"].append(entry)
    for entry in built:
        _audit(project_dir, "STANDARD_ADDED", entry["id"], by, summary(entry))
    return built


def _retire(data, ident, reason, by, replaced_by=None):
    entry = next((e for e in data["entries"] if e.get("id") == ident and e.get("status") == "active"), None)
    if entry is None:
        raise KeyError(ident)
    entry.update(status="retired", retired_at=now_iso(), retired_by=by, retired_reason=reason,
                 replaced_by=replaced_by)
    return entry


def retire(project_dir, ident, reason, by=None):
    if not (reason or "").strip():
        raise ValueError("reason= is required")
    layer = "company" if ident.startswith("STD-C") else "project"
    path = store_path(project_dir, layer)
    if path is None:
        raise KeyError(ident)
    by = by or (AUDIT.actor_name(project_dir) if AUDIT else None)
    with _writing(path) as data:
        entry = _retire(data, ident, reason.strip(), by)
    _audit(project_dir, "STANDARD_RETIRED", ident, by, reason.strip())
    return entry


def _covers(outer, inner):
    return _area(outer) is None or _area(outer) == _area(inner)


def _overlap(a, b):
    return _covers(a, b) or _covers(b, a)


def effective(project_dir, applies_to=None):
    """The entries in force, optionally for one part of the system.

    An overridden company entry is gone where its override applies, and carries the parts it no
    longer holds for in `except`. Within a layer the entry for a part wins over the general one
    of its category. A project entry that names one of the company's allowed choices narrows the
    choice to what the project names.
    """
    company, project = load_layer(project_dir, "company"), load_layer(project_dir, "project")
    part = applies_to.strip().lower() if applies_to else None
    if part:
        company, project = ([e for e in layer if e["kind"] == "convention" or _area(e) in (None, part)]
                            for layer in (company, project))
        for layer in (company, project):
            special = {e["category"] for e in layer if e["kind"] == "stack" and _area(e)}
            layer[:] = [e for e in layer if e["kind"] == "convention" or e["category"] in MULTI
                        or _area(e) or e["category"] not in special]
    covers = (lambda p, c: True) if part else _covers
    held = []
    for entry in company:
        overriding = [p for p in project if entry["id"] in _ids(p)]
        if any(entry["kind"] == "convention" or covers(p, entry) for p in overriding):
            continue
        if overriding:
            entry["except"] = sorted(_area(p) for p in overriding)
        if entry["kind"] == "stack":
            names = {normalize(c["name"]) for c in company
                     if c["kind"] == "stack" and c["category"] == entry["category"]}
            mine = [p for p in project if p["kind"] == "stack" and p["category"] == entry["category"]
                    and covers(p, entry)]
            twin = next((p for p in mine if normalize(p["name"]) == normalize(entry["name"])), None)
            if twin:
                twin["version"] = twin["version"] or entry["version"]
                twin["narrows"] = entry["id"]
                continue
            if entry["category"] in SINGLE and entry["level"] == "allowed" \
                    and any(p["level"] == "required" and _ids(p)
                            or normalize(p["name"]) in names and not _ids(p) for p in mine):
                continue   # settled or narrowed; an `allowed` override only swaps the entry it names
        held.append(entry)
    if part:   # a general project entry does not reach a part the company set on its own
        theirs = {e["category"] for e in held if e["kind"] == "stack" and e["category"] in SINGLE and _area(e)}
        project = [p for p in project if p["kind"] == "convention" or _area(p) or p["category"] not in theirs]
    return held + project


def conflicts(project_dir):
    """Sentences naming entries that cannot both be followed."""
    company, project = load_layer(project_dir, "company"), load_layer(project_dir, "project")
    out = []
    ids = {e["id"] for e in company}
    for p in project:
        for gone in [i for i in _ids(p) if i not in ids]:
            out.append("%s overrides %s, which is not an active company entry" % (p["id"], gone))
    for layer in (company, project):
        stack = [e for e in layer if e["kind"] == "stack" and e["category"] in SINGLE]
        for i, a in enumerate(stack):
            for b in stack[i + 1:]:
                if a["category"] != b["category"] or _area(a) != _area(b) or "required" not in (a["level"], b["level"]):
                    continue
                why = "both required" if a["level"] == b["level"] else "one required, the other a choice"
                out.append("%s and %s: %s and %s are %s for one %s%s" % (
                    a["id"], b["id"], a["name"], b["name"], why, a["category"],
                    " (%s)" % _area(a) if _area(a) else ""))
    for p in [e for e in project if e["kind"] == "stack"]:
        theirs = [c for c in company if c["kind"] == "stack" and c["category"] == p["category"] and _overlap(p, c)]
        settled = {i for q in project if _covers(q, p) for i in _ids(q)}
        twins = [c for c in theirs if normalize(c["name"]) == normalize(p["name"]) and c["id"] not in settled]
        for c in twins:
            if c["version"] and p["version"] and c["version"] != p["version"]:
                out.append("%s sets %s %s, the company's %s sets %s: override it with a reason or drop the version" % (
                    p["id"], p["name"], p["version"], c["id"], c["version"]))
            if c["level"] == "required" and p["level"] == "allowed":
                out.append("%s makes %s a choice, the company's %s requires it" % (p["id"], p["name"], c["id"]))
        open_ = [c for c in theirs if c["id"] not in settled]
        if p["category"] in SINGLE and not twins and open_ and not set(_ids(p)) & {c["id"] for c in theirs}:
            out.append("%s sets %s, the company's %s set %s: override with a reason or retire it" % (
                p["id"], p["name"], ", ".join(c["id"] for c in open_), ", ".join(c["name"] for c in open_)))
    return out


def advise(project_dir, about, alternative, trigger, why, evidence, cost=None, version=None,
           applies_to=None, by=None, reopen=None):
    """Record advice against an active entry. Returns (advice, created); a declined one is
    returned as it is unless `reopen` says what changed."""
    for name, value in (("alternative", alternative), ("why", why), ("evidence", evidence)):
        if not (value or "").strip():
            raise ValueError("%s= is required" % name)
    if trigger not in TRIGGERS:
        raise ValueError("trigger must be one of %s" % ", ".join(TRIGGERS))
    entry = next((e for layer in OPTION for e in load_layer(project_dir, layer) if e["id"] == about), None)
    if entry is None:
        raise KeyError(about)
    with _writing(store_path(project_dir)) as data:
        twins = [a for a in data["advice"] if a["about"] == about
                 and normalize(a["alternative"]) == normalize(alternative)]
        if twins and not (twins[-1]["status"] == "declined" and (reopen or "").strip()):
            return twins[-1], False
        record = {"id": _next_id(data["advice"], "ADV-"), "status": "open", "about": about,
                  "specified": summary(entry), "alternative": alternative.strip(),
                  "version": version or None, "applies_to": (applies_to or "").strip().lower() or None,
                  "trigger": trigger, "why": why.strip(), "evidence": evidence.strip(), "cost": cost or None,
                  "reopens": twins[-1]["id"] if twins else None, "reopened_because": reopen if twins else None,
                  "raised_at": now_iso(), "raised_by": by, "decided_at": None, "decided_by": None,
                  "decision_reason": None, "became": None}
        data["advice"].append(record)
    _audit(project_dir, "ADVICE_RAISED", record["id"], by,
           "%s: %s instead (%s)" % (about, record["alternative"], trigger), phase=by)
    return record, True


def decide(project_dir, ident, status, by=None, reason=None):
    """Record a person's answer. Accepting replaces the entry the advice is about, in the project."""
    if status not in ("accepted", "declined"):
        raise ValueError("status must be accepted or declined")
    path = store_path(project_dir)
    by = by or (AUDIT.actor_name(project_dir) if AUDIT else None)
    reason = (reason or "").strip() or None
    with _writing(path) as data:
        record = next((a for a in data["advice"] if a.get("id") == ident), None)
        if record is None:
            raise KeyError(ident)
        if record["status"] != "open":
            raise ValueError("%s is already %s" % (ident, record["status"]))
        if status == "accepted":
            about = next((e for layer in OPTION for e in load_layer(project_dir, layer)
                          if e["id"] == record["about"]), None)
            if about is None:
                raise ValueError("%s, which %s is about, is no longer active" % (record["about"], ident))
            fields = {k: about.get(k) for k in FIELDS[about["kind"]]}
            fields.update(reason=reason or record["why"], source="%s, %s" % (ident, record["evidence"]))
            if about["kind"] == "convention":
                fields.update(rule=record["alternative"], good=None, bad=None, enforced_by=None)
            else:
                fields.update(name=record["alternative"], version=record["version"],
                              applies_to=record["applies_to"] or about["applies_to"])
            fields["overrides"] = [about["id"]] if about["layer"] == "company" else _ids(about)
            entry = _build(about["kind"], fields)
            entry.update(id=_next_id(data["entries"], "STD-P"), status="active", added_at=now_iso(),
                         added_by=by, from_advice=ident)
            narrower = about["kind"] == "stack" and _area(entry) != _area(about)
            twin = next((e for e in data["entries"] if e.get("status") == "active" and e["id"] != about["id"]
                         and _same(e, entry)), None)
            if twin:
                raise ValueError("%s already says %s: retire %s instead" % (twin["id"], entry.get("name") or "this", about["id"]))
            if about["layer"] == "project" and not narrower:
                _retire(data, about["id"], "%s accepted" % ident, by, replaced_by=entry["id"])
            data["entries"].append(entry)
            record["became"] = entry["id"]
        record.update(status=status, decided_at=now_iso(), decided_by=by, decision_reason=reason)
    _audit(project_dir, "ADVICE_ACCEPTED" if status == "accepted" else "ADVICE_DECLINED", ident, by,
           reason or record["alternative"])
    return record


def summary(entry):
    """One entry in one line, without its id."""
    if entry["kind"] == "convention":
        return "[%s] %s: %s" % (entry["level"], entry["area"], entry["rule"])
    where = " for %s" % _area(entry) if _area(entry) else ""
    return "[%s] %s%s: %s %s" % (entry["level"], entry["category"], where, entry["name"],
                                 entry.get("version") or "(%s)" % LATEST)


def render_text(entries):
    if not entries:
        return "no standards set: choose what fits, at the newest stable release of a supported line"
    out = []
    for e in entries:
        out.append("%s %s%s" % (e["id"], summary(e),
                                " — except %s" % ", ".join(e["except"]) if e.get("except") else ""))
        for label, key in (("good", "good"), ("bad", "bad"), ("enforced by", "enforced_by"),
                           ("because", "reason")):
            if e.get(key):
                out.append("    %s: %s" % (label, e[key]))
        if e.get("overrides"):
            out.append("    overrides: %s" % ", ".join(e["overrides"]))
    return "\n".join(out)


def render_advice(records):
    if not records:
        return "no advice"
    out = []
    for a in records:
        out.append("%s [%s] %s -> %s%s (%s)" % (a["id"], a["status"], a["about"], a["alternative"],
                                              " " + a["version"] if a.get("version") else "", a["trigger"]))
        out.append("    specified: %s" % a["specified"])
        for key in ("why", "evidence", "cost", "reopened_because", "decision_reason"):
            if a.get(key):
                out.append("    %s: %s" % (key.replace("_", " "), a[key]))
    return "\n".join(out)


def render_markdown(project_dir):
    cell = lambda v: str(v or "").replace("|", "\\|").replace("\n", " ")  # noqa: E731
    entries, records = effective(project_dir), load(store_path(project_dir))["advice"]
    inputs = [os.path.relpath(p, project_dir).replace(os.sep, "/") for p in (store_path(project_dir, "company"), store_path(project_dir)) if p]
    lines = ["---", 'title: "Engineering Standards"', "schema_version: 1", "skill: define-standards",
             'generated_at: "%s"' % now_iso(), "input_files:"] + ["  - %s" % p for p in inputs] + [
             "---", "", "# Engineering Standards", "",
             "What is in force for this project (rules/delivery/engineering-standards.md). "
             "A view: change the store, not this file.", "",
             "## Software Stack", ""]
    stack = [e for e in entries if e["kind"] == "stack"]
    if stack:
        lines += ["| ID | Category | Applies to | Name | Version | Level | Why |", "|---|---|---|---|---|---|---|"]
        lines += ["| %s |" % " | ".join(map(cell, (e["id"], e["category"], _area(e) or "all", e["name"],
                  e["version"] or LATEST, e["level"], e["reason"]))) for e in stack]
    else:
        lines.append("_nothing set: each choice is made on its merits, at the newest stable release_")
    lines += ["", "## Conventions", ""]
    rules = [e for e in entries if e["kind"] == "convention"]
    if rules:
        lines += ["| ID | Area | Level | Rule | Good | Bad | Enforced by |", "|---|---|---|---|---|---|---|"]
        lines += ["| %s |" % " | ".join(map(cell, (e["id"], e["area"], e["level"], e["rule"], e["good"],
                  e["bad"], e["enforced_by"]))) for e in rules]
    else:
        lines.append("_none_")
    lines += ["", "## Advice", ""]
    if records:
        lines += ["| ID | Status | About | Alternative | Trigger | Why | Evidence | Decided by |",
                  "|---|---|---|---|---|---|---|---|"]
        lines += ["| %s |" % " | ".join(map(cell, (a["id"], a["status"], a["about"], a["alternative"],
                  a["trigger"], a["why"], a["evidence"], a["decided_by"]))) for a in records]
    else:
        lines.append("_none_")
    clashes = conflicts(project_dir)
    if clashes:
        lines += ["", "## Conflicts", ""] + ["- %s" % c for c in clashes]
    view = os.path.join(project_dir, VIEW)
    os.makedirs(os.path.dirname(view), exist_ok=True)
    with open(view, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return view


def _import(project_dir, path, layer, by):
    try:
        with open(path, encoding="utf-8") as fh:
            items = json.load(fh)
    except (OSError, ValueError) as exc:
        raise ValueError("%s: %s" % (path, exc))
    if not isinstance(items, list) or not items or not all(isinstance(i, dict) for i in items):
        raise ValueError("%s must hold a JSON list of entries" % path)
    return add(project_dir, [(i.get("kind"), {k: v for k, v in i.items() if k != "kind"}) for i in items],
               layer, by)


def _run(project, verb, rest):
    say = lambda value: sys.stdout.write((value if isinstance(value, str)  # noqa: E731
                                          else json.dumps(value, ensure_ascii=False, indent=2)) + "\n")
    if verb == "add":
        if not rest or rest[0] not in FIELDS:
            raise ValueError("add needs convention or stack, then key=value")
        kv = _kv(rest[1:], FIELDS[rest[0]] + ("layer", "by"))
        layer, by = kv.pop("layer", "project"), kv.pop("by", None)
        say(render_text(add(project, [(rest[0], kv)], layer, by)))
    elif verb == "import":
        if not rest:
            raise ValueError("import needs <entries.json>")
        kv = _kv(rest[1:], ("layer", "by"))
        say(render_text(_import(project, rest[0], kv.get("layer", "project"), kv.get("by"))))
    elif verb == "retire":
        if not rest:
            raise ValueError("retire needs <STD-id>")
        kv = _kv(rest[1:], ("reason", "by"))
        say("%s retired" % retire(project, rest[0], kv.get("reason"), kv.get("by"))["id"])
    elif verb == "list":
        kv = _kv(rest, ("kind", "area", "category", "applies_to", "format"))
        for key, allowed in (("kind", tuple(FIELDS)), ("area", AREAS), ("category", CATEGORIES)):
            if key in kv and kv[key] not in allowed:
                raise ValueError("%s must be one of %s" % (key, ", ".join(allowed)))
        entries = [e for e in effective(project, kv.get("applies_to"))
                   if all(e.get(k) == kv[k] for k in ("kind", "area", "category") if k in kv)]
        if kv.get("format") == "json":
            say(entries)
        else:
            say(render_text(entries))
            for clash in conflicts(project):
                say("conflict: " + clash)
            waiting = sum(a["status"] == "open" for a in load(store_path(project))["advice"])
            if waiting:
                say("%d advice open: see the advice verb" % waiting)
    elif verb == "check":
        _kv(rest, ())
        clashes = conflicts(project)
        say("\n".join("conflict: " + c for c in clashes) or "no conflict")
        return 1 if clashes else 0
    elif verb == "advise":
        keys = ("about", "alternative", "trigger", "why", "evidence", "cost", "version", "applies_to", "by", "reopen")
        kv = _kv(rest, keys)
        record, created = advise(project, *[kv.get(k) for k in keys])
        say({"id": record["id"], "created": created, "status": record["status"]})
    elif verb == "decide":
        if len(rest) < 2:
            raise ValueError("decide needs <ADV-id> accepted|declined")
        kv = _kv(rest[2:], ("by", "reason"))
        record = decide(project, rest[0], rest[1], kv.get("by"), kv.get("reason"))
        say({k: record[k] for k in ("id", "status", "decided_by", "became")})
    elif verb == "advice":
        kv = _kv(rest, ("status", "format"))
        status = kv.get("status", "open")
        if status not in ADVICE_STATUS + ("all",):
            raise ValueError("status must be one of %s or all" % ", ".join(ADVICE_STATUS))
        records = [a for a in load(store_path(project))["advice"] if status in ("all", a["status"])]
        say(records if kv.get("format") == "json" else render_advice(records))
    elif verb == "render":
        _kv(rest, ())
        say(os.path.relpath(render_markdown(project), project).replace(os.sep, "/"))
    else:
        raise ValueError("no verb %r" % verb)
    return 0


def main(argv):
    if len(argv) < 2:
        sys.stderr.write(__doc__)
        return 2
    if not os.path.isdir(argv[0]):
        sys.stderr.write("engineering_standards: not a directory: %s\n" % argv[0])
        return 2
    try:
        return _run(argv[0], argv[1], argv[2:])
    except KeyError as exc:
        sys.stderr.write("engineering_standards: no active entry or advice %s\n" % exc.args[0])
        return 2
    except ValueError as exc:
        sys.stderr.write("engineering_standards: %s\n" % exc)
        return 2
    except (StoreError, OSError) as exc:
        sys.stderr.write("engineering_standards: %s\n" % exc)
        return 1


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
