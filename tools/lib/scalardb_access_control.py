#!/usr/bin/env python3
"""Check a ScalarDB access-control design and turn it into the statements that apply it.

    scalardb_access_control.py <project> check [file=<design.json>]
    scalardb_access_control.py <project> sql   [file=<design.json>]
    scalardb_access_control.py <project> matrix [file=<design.json>]

The design is `work/scalardb-access-control.json` of the project, written by
/architect:design-scalardb-access-control (shape: skills/design-scalardb-access-control/
reference/design-schema.md; rules: rules/scalardb-access-control.md).

check   every rule of the design that can be decided from the file; exit 1 on an error, 0 otherwise
        (warnings are printed and do not fail). It also decides each verification case from the
        model and refuses a case whose expectation the design does not produce.
sql     the statements in the order they apply, for a superuser session of ScalarDB SQL. Passwords
        are placeholders ('${NAME_PASSWORD}') to be filled from the secret store when applied.
matrix  who holds which privilege on which table, roles resolved.

Exit 2: usage, or a file that cannot be read.
"""
import json
import os
import re
import sys

DATA = {"SELECT", "INSERT", "UPDATE", "DELETE"}
SCHEMA = {"CREATE", "DROP", "TRUNCATE", "ALTER"}
PRIVILEGES = DATA | SCHEMA
WRITES = {"INSERT", "UPDATE", "DELETE"}
KINDS = {"service", "operator", "administrator", "break_glass", "migration", "analytics"}
EDITIONS_WITH_AUTH = {"enterprise-standard", "enterprise-premium"}
ABAC_DECISIONS = {"adopt", "not_needed", "rejected"}
ACCESS = {"READ_WRITE", "READ_ONLY"}
REQUIRED_PATHS = ("backend_database", "superuser")
NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
TABLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*$")
SHORT_NAME_MAX = 30
# Words ScalarDB SQL reads as keywords, so a user, role, policy, level, compartment or group of
# that name is a syntax error (DB-SQL-10026) when the statements are applied. The list holds the
# ones a design is likely to pick and is not the grammar's whole list: applying the generated
# statements to a non-production cluster is the complete check.
RESERVED = frozenset("""
    ADD ALL ALTER AND AS ASC BEGIN BETWEEN BIGINT BLOB BOOLEAN BY CLUSTERING COLUMN COMMIT CREATE
    DATE DEFAULT DELETE DESC DOUBLE DROP EXISTS FALSE FLOAT FOR FROM GRANT GROUP IF IN INDEX INSERT
    INT INTO IS KEY LIKE LIMIT NAMESPACE NOT NULL ON OPTION OR ORDER PASSWORD POLICY PRIMARY REVOKE
    ROLE ROLES ROLLBACK ROW SELECT SET SHOW TABLE TEXT TIME TIMESTAMP TIMESTAMPTZ TO TRUE TRUNCATE
    UPDATE UPSERT USE USER USERS VALUES WHERE WITH
""".split())


class Findings:
    def __init__(self):
        self.errors, self.warnings = [], []

    def error(self, text):
        self.errors.append(text)

    def warn(self, text):
        self.warnings.append(text)


def as_list(value):
    return value if isinstance(value, list) else []


def by_name(items, key="name"):
    return {item.get(key): item for item in as_list(items) if isinstance(item, dict)}


# --- privileges -------------------------------------------------------------------------------


def grant_objects(grant, tables):
    """The tables a grant reaches: one table, or every table of a namespace."""
    on = str(grant.get("on", ""))
    if on.startswith("namespace:"):
        prefix = on[len("namespace:"):] + "."
        return [name for name in tables if name.startswith(prefix)]
    return [on] if on in tables else []


def role_closure(role, roles, seen=None):
    """A role and every role it is a member of, cycles tolerated."""
    seen = set() if seen is None else seen
    if role in seen or role not in roles:
        return seen
    seen.add(role)
    for parent in as_list(roles[role].get("member_of")):
        role_closure(parent, roles, seen)
    return seen


def effective(user, roles, tables):
    """table -> set of privileges the user holds, directly or through roles."""
    held = {}
    grants = list(as_list(user.get("grants")))
    for membership in as_list(user.get("roles")):
        for role in role_closure(membership.get("name"), roles):
            grants += as_list(roles[role].get("grants"))
    for grant in grants:
        for table in grant_objects(grant, tables):
            held.setdefault(table, set()).update(as_list(grant.get("privileges")))
    return held


def grants_anything(user, roles):
    """True when the user can pass a privilege or a role on."""
    if any(m.get("admin_option") for m in as_list(user.get("roles"))):
        return True
    grants = list(as_list(user.get("grants")))
    for membership in as_list(user.get("roles")):
        for role in role_closure(membership.get("name"), roles):
            grants += as_list(roles[role].get("grants"))
    return any(g.get("grant_option") for g in grants)


def check_grants(owner, grants, tables, namespaces, findings):
    per_object = {}
    for grant in as_list(grants):
        on = str(grant.get("on", ""))
        privileges = set(as_list(grant.get("privileges")))
        unknown = privileges - PRIVILEGES
        if unknown:
            findings.error("%s: unknown privilege %s on %s" % (owner, sorted(unknown), on))
        if not privileges:
            findings.error("%s: a grant on %s names no privilege" % (owner, on))
        if on.startswith("namespace:"):
            if on[len("namespace:"):] not in namespaces:
                findings.error("%s: grant on %s, a namespace no table of the design is in" % (owner, on))
        elif on not in tables:
            findings.error("%s: grant on %s, a table the design does not list" % (owner, on))
        per_object.setdefault(on, set()).update(privileges)
    for on, privileges in per_object.items():
        # ScalarDB refuses these grants (DB-SQL-10028; probes B2, B3).
        if ("INSERT" in privileges) != ("UPDATE" in privileges):
            findings.error("%s: INSERT and UPDATE are granted together or not at all, on %s" % (owner, on))
        if privileges & WRITES and "SELECT" not in privileges:
            findings.error("%s: %s on %s needs SELECT granted on the same object"
                           % (owner, sorted(privileges & WRITES), on))


# --- attribute-based access control -----------------------------------------------------------


def parse_tag(tag):
    """'LEVEL:COMP1,COMP2:GROUP1' -> (level, [compartments], [groups])."""
    parts = (str(tag).split(":") + ["", ""])[:3]
    split = lambda text: [item for item in text.split(",") if item]
    return parts[0], split(parts[1]), split(parts[2])


def descendants(group, groups):
    out, frontier = {group}, [group]
    while frontier:
        current = frontier.pop()
        for name, spec in groups.items():
            if spec.get("parent") == current and name not in out:
                out.add(name)
                frontier.append(name)
    return out


def reachable_groups(user_tag, groups, write):
    out = set()
    for entry in as_list(user_tag.get("groups")):
        if write and entry.get("access") != "READ_WRITE":
            continue
        out |= descendants(entry.get("name"), groups)
    return out


def held_compartments(user_tag, write):
    return {c.get("name") for c in as_list(user_tag.get("compartments"))
            if not write or c.get("access") == "READ_WRITE"}


def abac_decision(policy, user_tag, action, row_tag):
    """allow | deny for one user tag, action and row data tag (probes D4-D10)."""
    if user_tag is None:
        return "deny"
    levels = {l.get("short"): l.get("number") for l in as_list(policy.get("levels"))}
    groups = by_name(policy.get("groups"), "short")
    level, compartments, row_groups = parse_tag(row_tag)
    if level not in levels or user_tag.get("level") not in levels:
        return "deny"
    if levels[user_tag["level"]] < levels[level]:
        return "deny"
    write = action in WRITES
    mine = held_compartments(user_tag, write)
    reach = reachable_groups(user_tag, groups, write)
    if action == "INSERT":
        # An explicit data tag must lie inside the write authorization (DB-ABAC-10036).
        ok = set(compartments) <= mine and set(row_groups) <= reach
    else:
        ok = set(compartments) <= mine and (not row_groups or bool(set(row_groups) & reach))
    return "allow" if ok else "deny"


def policy_tables(policy, tables):
    out = set()
    for target in as_list(policy.get("applies_to")):
        if "table" in target:
            out.add(target["table"])
        elif "namespace" in target:
            out |= {t for t in tables if t.startswith(target["namespace"] + ".")}
    return out


def check_reserved(what, value, findings, where="design"):
    if str(value).upper() in RESERVED:
        findings.error("%s: %s is a ScalarDB SQL keyword and cannot be used as a name" % (where, what))


def check_short(kind, value, where, findings):
    value = str(value or "")
    if not value or len(value) > SHORT_NAME_MAX or ":" in value or "," in value or " " in value:
        findings.error("%s: %s short name %r must be 1-%d characters without colon, comma or space"
                       % (where, kind, value, SHORT_NAME_MAX))
    check_reserved("%s %s" % (kind, value), value, findings, where)


def check_abac(design, tables, users, roles, findings):
    abac = design.get("abac") if isinstance(design.get("abac"), dict) else {}
    decision = abac.get("decision")
    row_level = [name for name, spec in tables.items() if spec.get("row_level")]
    if decision not in ABAC_DECISIONS:
        findings.error("abac.decision must be one of %s" % sorted(ABAC_DECISIONS))
        return {}
    if not str(abac.get("reason", "")).strip():
        findings.error("abac.reason is empty: say why the decision is %s" % decision)
    if decision != "adopt":
        if as_list(abac.get("policies")):
            findings.error("abac.decision is %s but policies are defined" % decision)
        for name in row_level:
            if not str(tables[name].get("row_level_alternative", "")).strip():
                findings.error("%s needs row-level control and ABAC is not adopted: "
                               "row_level_alternative must say what enforces it" % name)
        return {}

    if design.get("edition") != "enterprise-premium" or not design.get("abac_option"):
        findings.error("ABAC is adopted: edition must be enterprise-premium with abac_option true "
                       "(the Enterprise Premium Option is contracted separately)")
    if not abac.get("preview_acknowledged"):
        findings.error("ABAC is adopted: preview_acknowledged must be true "
                       "(the feature is in Public Preview; the design records who accepted that)")
    policies = as_list(abac.get("policies"))
    if not policies:
        findings.error("abac.decision is adopt but no policy is defined")
    covered, columns, names = {}, set(), set()
    for policy in policies:
        name = str(policy.get("name", ""))
        where = "policy %s" % name
        if not NAME.match(name) or name in names:
            findings.error("%s: the name must be an identifier, unique among policies" % where)
        check_reserved("policy name", name, findings, where)
        names.add(name)
        column = policy.get("data_tag_column") or name + "_data_tag"
        if column in columns:
            findings.error("%s: data tag column %s is used by another policy" % (where, column))
        columns.add(column)
        levels = as_list(policy.get("levels"))
        if not levels:
            findings.error("%s: no level; every tag needs one" % where)
        numbers = [l.get("number") for l in levels]
        if len(set(numbers)) != len(numbers) or not all(isinstance(n, int) for n in numbers):
            findings.error("%s: level numbers must be integers, each used once" % where)
        level_numbers = {}
        for level in levels:
            check_short("level", level.get("short"), where, findings)
            level_numbers[level.get("short")] = level.get("number")
        compartments = {c.get("short") for c in as_list(policy.get("compartments"))}
        for short in compartments:
            check_short("compartment", short, where, findings)
        groups = by_name(policy.get("groups"), "short")
        for short, group in groups.items():
            check_short("group", short, where, findings)
            parent, seen = group.get("parent"), {short}
            while parent:
                if parent not in groups:
                    findings.error("%s: group %s has parent %s, which is not defined" % (where, short, parent))
                    break
                if parent in seen:
                    findings.error("%s: group %s is its own ancestor" % (where, short))
                    break
                seen.add(parent)
                parent = groups[parent].get("parent")
        targets = policy_tables(policy, tables)
        if not targets:
            findings.error("%s: applies to no table of the design" % where)
        for table in targets:
            if table not in tables:
                findings.error("%s: applies to %s, a table the design does not list" % (where, table))
            if table in covered:
                findings.warn("%s and policy %s both apply to %s: a row must satisfy both"
                              % (where, covered[table], table))
            covered[table] = name

        tagged = set()
        for tag in as_list(policy.get("user_tags")):
            user = tag.get("user")
            tagged.add(user)
            who = "%s, user %s" % (where, user)
            if user not in users:
                findings.error("%s: not a user of the design" % who)
                continue
            if users[user].get("superuser"):
                findings.warn("%s: a superuser is not subject to the policy; the tag has no effect" % who)
            level = tag.get("level")
            if level not in level_numbers:
                findings.error("%s: level %r is not defined" % (who, level))
                continue
            for field in ("default_level", "row_level"):
                value = tag.get(field)
                if value is None:
                    continue
                if value not in level_numbers:
                    findings.error("%s: %s %r is not defined" % (who, field, value))
                elif level_numbers[value] > level_numbers[level]:
                    findings.error("%s: %s %s is above the user's level %s" % (who, field, value, level))
            for kind, defined in (("compartments", compartments), ("groups", set(groups))):
                for entry in as_list(tag.get(kind)):
                    if entry.get("name") not in defined:
                        findings.error("%s: %s entry %r is not defined" % (who, kind, entry.get("name")))
                    if entry.get("access") not in ACCESS:
                        findings.error("%s: %s entry %r needs access READ_WRITE or READ_ONLY"
                                       % (who, kind, entry.get("name")))
                    if entry.get("row") and entry.get("access") != "READ_WRITE":
                        findings.error("%s: %s entry %r is in the row tag, which needs READ_WRITE"
                                       % (who, kind, entry.get("name")))
            held = effective(users[user], roles, tables)
            if not any("SELECT" in held.get(table, ()) for table in targets):
                findings.warn("%s: has a tag but no SELECT on any table of the policy; "
                              "a tag does not replace the privilege" % who)
        for user_name, user in users.items():
            if user.get("superuser") or user_name in tagged:
                continue
            held = effective(user, roles, tables)
            hit = sorted(t for t in targets if held.get(t))
            if hit:
                findings.warn("%s: user %s holds privileges on %s but has no tag: it reads no row "
                              "and cannot insert" % (where, user_name, ", ".join(hit)))
        tagging = policy.get("tagging") if isinstance(policy.get("tagging"), dict) else {}
        for field in ("who_sets", "initial_load", "declassification"):
            if not str(tagging.get(field, "")).strip():
                findings.error("%s: tagging.%s is empty" % (where, field))
    for name in row_level:
        if name not in covered:
            findings.error("%s needs row-level control and no policy applies to it" % name)
    return covered


# --- the whole design -------------------------------------------------------------------------


def check(design):
    findings = Findings()
    if design.get("schema_version") != 1:
        findings.error("schema_version must be 1")
    if not str(design.get("scalardb_version", "")).strip():
        findings.error("scalardb_version is empty")
    auth = design.get("auth") if isinstance(design.get("auth"), dict) else {}
    if design.get("edition") not in EDITIONS_WITH_AUTH:
        findings.error("edition must be one of %s: authentication and authorization are not in "
                       "the Community edition" % sorted(EDITIONS_WITH_AUTH))
    if auth.get("enabled") is not True:
        findings.error("auth.enabled must be true: no privilege or policy is enforced without it")
    if auth.get("method") not in ("USERPASS", "OIDC"):
        findings.error("auth.method must be USERPASS or OIDC")
    if auth.get("wire_encryption") is not True:
        findings.error("auth.wire_encryption must be true: credentials and tokens cross the wire")
    for field in ("initial_admin_handling", "revocation_delay"):
        if not str(auth.get(field, "")).strip():
            findings.error("auth.%s is empty" % field)

    tables = by_name(design.get("tables"))
    namespaces = {name.split(".")[0] for name in tables if isinstance(name, str)}
    if not tables:
        findings.error("tables is empty")
    for name, table in tables.items():
        if not TABLE.match(str(name)):
            findings.error("table %r must be written <namespace>.<table>" % name)
        for field in ("classification", "owner_service"):
            if not str(table.get(field, "")).strip():
                findings.error("table %s: %s is empty" % (name, field))

    roles = by_name(design.get("roles"))
    for name, role in roles.items():
        if not NAME.match(str(name)):
            findings.error("role %r is not an identifier" % name)
        check_reserved("role name %s" % name, name, findings)
        for parent in as_list(role.get("member_of")):
            if parent not in roles:
                findings.error("role %s: member of %s, which is not defined" % (name, parent))
        check_grants("role %s" % name, role.get("grants"), tables, namespaces, findings)
    for name in roles:
        stack, path = [(name, [name])], None
        while stack and path is None:
            current, trail = stack.pop()
            for parent in as_list(roles.get(current, {}).get("member_of")):
                if parent == name:
                    path = trail + [parent]
                    break
                if parent in roles and parent not in trail:
                    stack.append((parent, trail + [parent]))
        if path:
            findings.error("role hierarchy has a cycle: %s" % " -> ".join(path))
            break

    users = by_name(design.get("users"))
    if set(users) & set(roles):
        findings.error("a user and a role share a name: %s" % sorted(set(users) & set(roles)))
    superusers = [n for n, u in users.items() if u.get("superuser")]
    if not superusers:
        findings.error("no superuser is designed: someone must own users, roles and policies")
    for name, user in users.items():
        who = "user %s" % name
        kind = user.get("kind")
        if not NAME.match(str(name)):
            findings.error("%s: not an identifier" % who)
        check_reserved("user name", name, findings, who)
        if kind not in KINDS:
            findings.error("%s: kind must be one of %s" % (who, sorted(KINDS)))
        if not str(user.get("purpose", "")).strip():
            findings.error("%s: purpose is empty" % who)
        for membership in as_list(user.get("roles")):
            if membership.get("name") not in roles:
                findings.error("%s: role %s is not defined" % (who, membership.get("name")))
        check_grants(who, user.get("grants"), tables, namespaces, findings)
        if user.get("superuser"):
            if kind not in ("administrator", "break_glass"):
                findings.error("%s: a %s account must not be a superuser; a superuser passes every "
                               "privilege check and every ABAC policy" % (who, kind))
            if as_list(user.get("roles")) or as_list(user.get("grants")):
                findings.warn("%s: grants to a superuser have no effect" % who)
            continue
        if kind in ("administrator", "break_glass"):
            findings.warn("%s: kind %s without superuser cannot manage users, roles or policies" % (who, kind))
        held = effective(user, roles, tables)
        if not held:
            findings.warn("%s: holds no privilege" % who)
        can_grant = grants_anything(user, roles)
        if kind in ("service", "analytics"):
            if can_grant:
                findings.error("%s: a %s account must not hold a grant option or a role's admin option" % (who, kind))
            for table, privileges in sorted(held.items()):
                if privileges & SCHEMA:
                    findings.error("%s: schema privilege %s on %s; schema changes belong to a migration "
                                   "account" % (who, sorted(privileges & SCHEMA), table))
        if kind == "analytics":
            for table, privileges in sorted(held.items()):
                if privileges & WRITES:
                    findings.error("%s: an analytics account writes %s" % (who, table))
        if kind == "service":
            service = user.get("service")
            if not service:
                findings.error("%s: a service account names its service" % who)
            reasons = user.get("cross_service") if isinstance(user.get("cross_service"), dict) else {}
            for table, privileges in sorted(held.items()):
                owner = tables[table].get("owner_service")
                if owner == service or not privileges:
                    continue
                if not str(reasons.get(table, "")).strip():
                    text = ("%s: reaches %s of service %s with %s and cross_service gives no reason"
                            % (who, table, owner, sorted(privileges)))
                    (findings.error if privileges & WRITES else findings.warn)(text)

    for name, table in tables.items():
        if not any("SELECT" in effective(u, roles, tables).get(name, ()) for u in users.values()
                   if not u.get("superuser")):
            findings.warn("table %s: no account other than a superuser can read it" % name)

    covered = check_abac(design, tables, users, roles, findings)

    paths = by_name(design.get("bypass_paths"), "id")
    for required in REQUIRED_PATHS:
        if not str(paths.get(required, {}).get("control", "")).strip():
            findings.error("bypass_paths: %s is missing or has no control" % required)
    for path_id, path in paths.items():
        if not str(path.get("control", "")).strip():
            findings.error("bypass_paths: %s has no control" % path_id)

    check_cases(design, tables, users, roles, covered, findings)
    return findings


def decide(design, case, tables, users, roles, covered):
    """allow | deny as the design produces it, or None when the case cannot be decided."""
    user = users.get(case.get("user"))
    table, action = case.get("on"), case.get("action")
    if user is None or table not in tables or action not in PRIVILEGES:
        return None
    if user.get("superuser"):
        return "allow"
    if action not in effective(user, roles, tables).get(table, ()):
        return "deny"
    if table not in covered:
        return "allow"
    if "row_tag" not in case:
        return None
    policy = by_name(design["abac"]["policies"])[covered[table]]
    tag = by_name(policy.get("user_tags"), "user").get(case["user"])
    return abac_decision(policy, tag, action, case["row_tag"])


def check_cases(design, tables, users, roles, covered, findings):
    cases = as_list(design.get("verification"))
    ids = [c.get("id") for c in cases]
    if len(set(ids)) != len(ids) or not all(ids):
        findings.error("verification: every case needs an id, used once")
    denied = set()
    for case in cases:
        label = "verification %s" % case.get("id")
        if case.get("expect") not in ("allow", "deny"):
            findings.error("%s: expect must be allow or deny" % label)
            continue
        outcome = decide(design, case, tables, users, roles, covered)
        if outcome is None:
            if case.get("on") in covered and "row_tag" not in case and case.get("user") in users:
                findings.error("%s: %s is under an ABAC policy, so the case names a row_tag" % (label, case.get("on")))
            else:
                findings.error("%s: user, table or action is not in the design" % label)
            continue
        if outcome != case["expect"]:
            findings.error("%s: expects %s, the design gives %s" % (label, case["expect"], outcome))
        if case["expect"] == "deny":
            denied.add(case.get("user"))
    for name, user in users.items():
        if user.get("kind") == "service" and name not in denied:
            findings.error("verification: no deny case for service account %s; a design that is "
                           "only shown to allow is not shown to be least privilege" % name)
    for table in covered:
        outcomes = {c.get("expect") for c in cases if c.get("on") == table and "row_tag" in c}
        if outcomes != {"allow", "deny"}:
            findings.error("verification: %s is under an ABAC policy and needs a row-level allow "
                           "case and a row-level deny case" % table)


# --- output -----------------------------------------------------------------------------------


def grant_sql(grant, target):
    on = str(grant["on"])
    obj = "NAMESPACE " + on[len("namespace:"):] if on.startswith("namespace:") else on
    order = ["SELECT", "INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "TRUNCATE", "ALTER"]
    privileges = ", ".join(p for p in order if p in grant["privileges"])
    option = " WITH GRANT OPTION" if grant.get("grant_option") else ""
    return "GRANT %s ON %s TO %s%s;" % (privileges, obj, target, option)


def access_clause(entry):
    clause = "WITH %s_ACCESS" % entry["access"]
    if entry.get("row"):
        clause += " AND DEFAULT AND ROW"
    return clause


def sql(design):
    auth = design.get("auth", {})
    roles = by_name(design.get("roles"))
    out = [
        "-- ScalarDB access control for ScalarDB %s, generated from work/scalardb-access-control.json"
        % design.get("scalardb_version"),
        "-- by tools/lib/scalardb_access_control.py. Apply as a superuser with ScalarDB SQL, after the",
        "-- schema exists. Each '${..._PASSWORD}' is filled from the secret store when applied;",
        "-- a password is never written into this file.",
        "",
        "-- Users",
    ]
    for user in as_list(design.get("users")):
        if user["name"] == "admin":
            out.append("-- admin exists already: %s" % auth.get("initial_admin_handling", ""))
            continue
        method = user.get("auth_method", auth.get("method"))
        if method == "OIDC":
            statement = "CREATE USER %s AUTH_METHOD OIDC" % user["name"]
        else:
            statement = "CREATE USER %s WITH PASSWORD '${%s_PASSWORD}'" % (user["name"], user["name"].upper())
        out.append(statement + (" SUPERUSER;" if user.get("superuser") else ";"))
    out += ["", "-- Roles and what each may do"]
    for role in as_list(design.get("roles")):
        out.append("CREATE ROLE %s;" % role["name"])
    for role in as_list(design.get("roles")):
        for grant in as_list(role.get("grants")):
            out.append(grant_sql(grant, "ROLE " + role["name"]))
    done, pending = set(), [r["name"] for r in as_list(design.get("roles"))]
    for role in pending:
        for parent in as_list(roles[role].get("member_of")):
            if (role, parent) not in done:
                done.add((role, parent))
                out.append("GRANT ROLE %s TO ROLE %s;" % (parent, role))
    out += ["", "-- Who holds which role, and direct grants"]
    for user in as_list(design.get("users")):
        if user.get("superuser"):
            continue
        for membership in as_list(user.get("roles")):
            option = " WITH ADMIN OPTION" if membership.get("admin_option") else ""
            out.append("GRANT ROLE %s TO %s%s;" % (membership["name"], user["name"], option))
        for grant in as_list(user.get("grants")):
            out.append(grant_sql(grant, user["name"]))
    abac = design.get("abac", {})
    if abac.get("decision") == "adopt":
        for policy in as_list(abac.get("policies")):
            name = policy["name"]
            column = policy.get("data_tag_column") or name + "_data_tag"
            out += ["", "-- Attribute-based access control: policy %s" % name,
                    "CREATE ABAC_POLICY %s WITH DATA_TAG_COLUMN %s;" % (name, column)]
            for level in sorted(as_list(policy.get("levels")), key=lambda l: l["number"]):
                out.append("CREATE ABAC_LEVEL %s WITH LONG_NAME %s AND LEVEL_NUMBER %d IN POLICY %s;"
                           % (level["short"], level.get("long", level["short"]), level["number"], name))
            for item in as_list(policy.get("compartments")):
                out.append("CREATE ABAC_COMPARTMENT %s WITH LONG_NAME %s IN POLICY %s;"
                           % (item["short"], item.get("long", item["short"]), name))
            groups = as_list(policy.get("groups"))
            known = by_name(groups, "short")
            depth = lambda g: 0 if not g.get("parent") else 1 + depth(known[g["parent"]])
            for group in sorted(groups, key=depth):
                parent = " AND PARENT_GROUP %s" % group["parent"] if group.get("parent") else ""
                out.append("CREATE ABAC_GROUP %s WITH LONG_NAME %s%s IN POLICY %s;"
                           % (group["short"], group.get("long", group["short"]), parent, name))
            for index, target in enumerate(as_list(policy.get("applies_to")), 1):
                if "table" in target:
                    out.append("CREATE ABAC_TABLE_POLICY %s_t%d USING POLICY %s AND TABLE %s;"
                               % (name, index, name, target["table"]))
                else:
                    out.append("CREATE ABAC_NAMESPACE_POLICY %s_n%d USING POLICY %s AND NAMESPACE %s;"
                               % (name, index, name, target["namespace"]))
            for tag in as_list(policy.get("user_tags")):
                clause = "SET ABAC_LEVEL %s" % tag["level"]
                if tag.get("default_level"):
                    clause += " AND DEFAULT_LEVEL %s" % tag["default_level"]
                if tag.get("row_level"):
                    clause += " AND ROW_LEVEL %s" % tag["row_level"]
                out.append("%s FOR USER %s IN POLICY %s;" % (clause, tag["user"], name))
                for entry in as_list(tag.get("compartments")):
                    out.append("ADD ABAC_COMPARTMENT %s TO USER %s %s IN POLICY %s;"
                               % (entry["name"], tag["user"], access_clause(entry), name))
                for entry in as_list(tag.get("groups")):
                    out.append("ADD ABAC_GROUP %s TO USER %s %s IN POLICY %s;"
                               % (entry["name"], tag["user"], access_clause(entry), name))
    return "\n".join(out) + "\n"


def matrix(design):
    tables = by_name(design.get("tables"))
    roles = by_name(design.get("roles"))
    order = ["SELECT", "INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "TRUNCATE", "ALTER"]
    lines = ["| Account | Kind | Table | Privileges |", "|---|---|---|---|"]
    for user in as_list(design.get("users")):
        if user.get("superuser"):
            lines.append("| %s | %s | every table | all (superuser; not subject to ABAC) |"
                         % (user["name"], user.get("kind")))
            continue
        held = effective(user, roles, tables)
        for table in sorted(held):
            lines.append("| %s | %s | %s | %s |" % (user["name"], user.get("kind"), table,
                                                 ", ".join(p for p in order if p in held[table])))
        if not held:
            lines.append("| %s | %s | none | none |" % (user["name"], user.get("kind")))
    return "\n".join(lines) + "\n"


def main(argv):
    if len(argv) < 3 or argv[2] not in ("check", "sql", "matrix"):
        sys.stderr.write(__doc__)
        return 2
    project, command = argv[1], argv[2]
    path = os.path.join(project, "work", "scalardb-access-control.json")
    for item in argv[3:]:
        key, sep, value = item.partition("=")
        if key != "file" or not sep:
            sys.stderr.write("unknown argument: %s\n" % item)
            return 2
        path = value
    try:
        with open(path, encoding="utf-8") as handle:
            design = json.load(handle)
    except (OSError, ValueError) as error:
        sys.stderr.write("cannot read %s: %s\n" % (path, error))
        return 2
    if not isinstance(design, dict):
        sys.stderr.write("%s is not a JSON object\n" % path)
        return 2
    findings = check(design)
    if command == "check":
        for text in findings.errors:
            print("ERROR  " + text)
        for text in findings.warnings:
            print("WARN   " + text)
        print("%d errors, %d warnings" % (len(findings.errors), len(findings.warnings)))
        return 1 if findings.errors else 0
    if findings.errors:
        sys.stderr.write("the design has %d errors; run check first\n" % len(findings.errors))
        return 1
    sys.stdout.write(sql(design) if command == "sql" else matrix(design))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
