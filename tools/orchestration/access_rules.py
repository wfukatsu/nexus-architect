"""Cross-check post-commit grants, access tests and legacy route retirement."""
import re

from adapters import require
import milestones
from operation_contracts import API, operations as openapi_operations

OVERVIEW = "reports/01_analysis/system-overview.md"
ACTORS = "reports/01_analysis/actors-roles-permissions.md"
ADMIN_ROUTE = ("operationId", "route", "role", "listener", "approval", "denied", "response", "publicRead", "basis")
PRIVATE_ACTION = ("command", "entry", "role", "privilege", "assignment", "check", "effect", "trace", "basis")
SECURITY = "reports/08_infrastructure/security-design.md"
INFRA = "reports/08_infrastructure/infrastructure-architecture.md"
DATA = "reports/03_design/data-layer-design.md"
ACCESS = milestones.ACCESS
GRANT = ("operationId", "control", "policy", "basis")
RETIRE = ("route", "operationId", "target", "response", "users", "shutdown")
PAUSE = ("route", "response", "retry", "basis")
CLOSURE = ("operationId", "step", "planned", "emergency", "approval", "basis")
EMERGENCY = ("operationId", "ingressBasis", "trigger", "approver", "adminClosure", "precedence", "basis")
REFUSAL = ("operationId", "attemptLimit", "termination", "unknown", "release", "reissue", "downtime", "basis")
RETIRE_POLICY = ("route", "response", "basis")
FLOW = ("operationId", "new", "pending", "lookup", "receipt", "conflict", "retry")
SAFE_FLOW = ["stop-new", "continue", "linked-only", "private", "generic", "grant-only"]
NO_PROOF = {"untested", "-", "unknown"}
FLOW_TESTS = {"continue-pending", "expire", "reject", "reapply", "deliver", "notify"}
QUEUE = ("operationId", "capacity", "alertMinutes", "expiryMinutes", "uniqueness", "receipt",
         "inFlight", "release", "reapply", "saturation", "basis")
QUEUE_TESTS = {"saturation", "release-once", "hold-unknown", "receipt-replay", "concurrent-reapply"}
ROUTE = r"(?:GET|HEAD|OPTIONS|TRACE|POST|PUT|PATCH|DELETE) /[^\s?#]*"
POLICIES = {
    "identity": "verified-subject", "separation": "separate", "sequence": "link-then-grant",
    "retry": "grant-only", "clash": "generic-manual", "email": "verified-normalized",
    "reject": "release", "expire": "release",
}
CHOICES = ("reapply", "receipt", "notify")
TESTS = {
    "registration": {"full", "alert", "release", "retry-grant", "duplicate", "unverified-email", "email-clash"},
    "owner": {"foreign-denied", "stub-denied", "idp-admin-denied"},
    "admin": {"stub-denied", "idp-admin-only", "approval-denied"},
}


def queue_prompt():
    return (" For each capped grant queue include matching | nexus-grant-queue | " + " | ".join(QUEUE) +
            " |. Use positive limits with alert before expiry, pending-only/new-linked or reuse/history "
            "for uniqueness/receipt (preserve the original receipt on replay), hold, once, reverify-dual, "
            "admission/isolation/accepted-stop and an answered question ID covering the policy. Use undecided "
            "for missing decisions. Describe the actual admission control or isolation and recovery while full. "
            "Never expire or release an in-flight or uncertain grant. Serialize reapplication with terminal "
            "transitions and capacity release. Recheck identity on expiry and use dual review after rejection. "
            "Distinguish confirmed grant refusal from an unknown result. Specify receipt delivery, expiry "
            "origin, per-source occupancy and downtime accounting. For repeated refusals after identity "
            "verification add | nexus-grant-refusal | " + " | ".join(REFUSAL) +
            " |. Give a positive attempt limit, operator termination only after confirmed absence and no "
            "active work, hold for unknown, once for terminal release, review or deny for reissue, count "
            "or exclude for downtime, and an answered ID. Use undecided where pending and hold admission. "
            "Describe the operator entry, authorization, replay and audit for every grant action. ")


def prompt(phase):
    detail = phase_prompt(phase)
    if phase in ("analyze", "design-security", "design-api"):
        detail += (" For each confirmed internal admin operation use x-nexus-listener: internal in OpenAPI. "
                   "Mirror | nexus-admin-route | " + " | ".join(ADMIN_ROUTE) +
                   " | in actors-roles-permissions.md and security-design.md with METHOD /path, admin, internal, "
                   "environment-operation, forbidden public METHOD /path, 404, retained public GET operation ID "
                   "and the answered OQ ID. Use - for all three alias fields when inapplicable. Match the API5 "
                   "total and internal admin operation counts to OpenAPI. Never treat planned approval as granted. ")
    if phase in ("design-microservices", "design-security", "design-infrastructure"):
        detail += (" In the transformation plan, security design and deployment guide repeat "
                   "| nexus-closure | operationId | step | planned | emergency | approval | basis | "
                   "for each interrupted cutover. Use the closing step ID, hold while measurements or an "
                   "answer are pending, ingress-only for emergency closure, per-incident or undecided for "
                   "approval, and the outage limit question ID for the planned stop only. Add "
                   "| nexus-emergency | " + " | ".join(EMERGENCY) +
                   " | with the existing ingress decision ID, trigger and approver IDs, separate or joint "
                   "admin closure, deny-first or pause-first, and a distinct emergency decision ID. Use "
                   "undecided for open choices. Identify affected routes, authorization owner, trigger and "
                   "scope of existing-ingress closures separately from the measured migration window. "
                   "No deployment or reopening under emergency authority. ")
    if phase == "design-api":
        detail += (" For each retired route record | nexus-pause | route | response | retry | basis | "
                   "with temporary 503, no-auto-retry, and the answered question ID or undecided. "
                   "For retired operations without a replacement that have a pinned retirement policy, "
                   "keep its 404/410 and basis even during the pause. Do not infer actual shutdown. ")
    if phase in ("design-security", "design-infrastructure"):
        detail += (" Match the count in every internal management diagram and API5 row to the "
                   "internal administrator operations, including creation and reads. ")
    return detail


def phase_prompt(phase):
    if phase == "design-data-layer":
        return queue_prompt()
    if phase == "analyze":
        return (" In system-overview.md inventory each legacy HTTP operation as | nexus-legacy | route | "
                "(route = METHOD /path with placeholders, one none row when there are no old routes). "
                "When retirement decisions exist, include | nexus-retirement-policy | route | response | basis | "
                "for every route. Use approved 404/410 or unknown, and the question ID. "
                "Distinguish application link commit from subsequent "
                "operator IdP grant and token reissue. Carry confirmed role separation into the actor matrix. ")
    if phase in ("map-domains", "redesign"):
        return (" Respect confirmed operator/member separation. Include privileged reads of inactive resources "
                "in internal interfaces. Distinguish pending choices from approved answers. ")
    if phase == "design-microservices":
        return (" In transformation-plan.md give | nexus-access-test | operationId | checks | with comma lists "
                + "; ".join(f"{role}: {','.join(sorted(tests))}" for role, tests in TESTS.items()) +
                ". Use one none | none row when no checks apply. For manual grants also test "
                + ",".join(sorted(FLOW_TESTS | QUEUE_TESTS)) + ". "
                "For undecided admin listeners test public-denied and internal-denied, no public-approved. "
                "For admin add public-denied on internal routes "
                "or public-approved on public routes. Test isolated pre-cutover stubs separately from real IdP "
                "administrator calls on all owner-only operations. Test duplicate creation has one initial "
                "dependent row. Before deleting legacy credentials cite backup retention and give "
                "| nexus-auth-cleanup | opening | step | with the authentication opening ID and cleanup ID. "
                "Cleanup starts later and explicitly requires all opening prerequisites. ")
    if phase not in ("design-api", "design-security"):
        return ""
    text = (" In " + ("operation-contracts.md" if phase == "design-api" else "security-design.md") +
            " give | nexus-access | operationId | role | listener | approval | basis | per HTTP operation. "
            "Use public/registration/owner/admin/authenticated, public/internal, operation for admin else none. "
            "Use one all-none row if there are no HTTP operations. For public admin cite the decision and "
            "justify the exception. Require admin-approval in each administrator's migration open nexus-need. "
            "For post-commit membership grants "
            "give | nexus-grant | operationId | control | policy | basis | per control. Safe profile: "
            + ", ".join(k + "=" + v for k, v in POLICIES.items()) +
            ". Add reapply, receipt and notify with approved procedure IDs. Basis is an answered OQ-ID "
            "for each grant policy and public admin exception, else - where inapplicable. Use unknown and "
            "a pending question for undecided values. Never infer approval. Explain when to reject/expire "
            "tickets and release capacity, opaque receipt delivery to dedicated staff, verified email claims "
            "and normalization, non-identifying duplicate review without email-only linking, separate "
            "principals, grant-only retries after checking the committed link, and token reissue notice. "
            "For a capped grant queue add | nexus-grant-flow | operationId | new | pending | lookup | receipt | "
            "conflict | retry | with stop-new, continue, linked-only, private, generic, grant-only. "
            "For undecided admin access set listener unknown. Keep both listeners closed and mark OpenAPI "
            "x-nexus-listener: closed until an approved public or internal choice is reflected everywhere. ")
    if phase == "design-api":
        text += (" Map every nexus-legacy route with | nexus-retire | route | operationId | target | response | "
                 "users | shutdown | using exact METHOD /path on both sides or retired and - for removal, "
                 "404/410 or unknown after retirement, separate consumer switch and stopped-route evidence IDs or untested. "
                 "Do not infer either from the static mapping. ")
    return text + queue_prompt()


def table(files, path, tag, header, keys=1):
    records = {}
    for line, cells in milestones.rows(files, path, tag, header):
        key = cells[0] if keys == 1 else tuple(cells[:keys])
        require(key not in records, f"duplicate {tag} in {path}:{line}")
        records[key] = dict(path=path, line=line, fields=cells[keys:])
    return records


def inventory(files, path, tag, header, *, required=False):
    records = table(files, path, tag, header)
    require(not required or records, f"missing {tag}")
    if "none" in records:
        require(len(records) == 1 and all(x == "none" for x in records["none"]["fields"]),
                f"invalid none declaration for {tag}")
        return {}
    return records


def grant_operations(files):
    effects = table(files, API, "nexus-effect", ("operationId", "risks"))
    return {op for op, row in effects.items() if "grant" in milestones.names(row["fields"][0])}


def require_plan(files, phase):
    """Enforce presence at generation time without invalidating old report snapshots."""
    if phase == "analyze":
        for route_name in inventory(files, OVERVIEW, "nexus-legacy", ("route",), required=True):
            require(re.fullmatch(ROUTE, route_name), "invalid legacy HTTP route")
    elif phase == "design-microservices":
        inventory(files, milestones.MIGRATION, "nexus-access-test", ("operationId", "checks"), required=True)
    elif phase in ("design-api", "design-security"):
        path = API if phase == "design-api" else SECURITY
        access = inventory(files, path, "nexus-access", ACCESS, required=True)
        specs = {op for op, *_ in openapi_operations(files)}
        if specs or phase == "design-api":
            require(set(access) == specs, "nexus-access must cover all OpenAPI operations")
        grants = table(files, path, "nexus-grant", GRANT, 2)
        for op in sorted(grant_operations(files)):
            require(all((op, control) in grants for control in (*POLICIES, *CHOICES)),
                    "incomplete nexus-grant for " + op)
        if phase == "design-api" and OVERVIEW in files:
            legacy = inventory(files, OVERVIEW, "nexus-legacy", ("route",))
            require(legacy.keys() == table(files, API, "nexus-retire", RETIRE).keys(),
                    "nexus-retire must cover all legacy operations")


def gap(kind, op, *records, **extra):
    # Never expose free-form evidence, mailbox destinations or grant procedure contents.
    level = "major" if kind.startswith(("unconfirmed_", "unverified_users", "unverified_shutdown")) else "critical"
    return dict(topic="access", kind=kind, severity=level, operations=[op],
                locations=[dict(path=r["path"], line=r["line"]) for r in records if r], **extra)


def route(loc):
    return loc["method"].upper() + " " + loc["route"]


def shape(value):
    return re.sub(r"\{[^/{}]+\}", "{}", value)


def retirements(files, operations):
    legacy = inventory(files, OVERVIEW, "nexus-legacy", ("route",))
    retired = table(files, API, "nexus-retire", RETIRE)
    pauses = table(files, API, "nexus-pause", PAUSE)
    policies = table(files, OVERVIEW, "nexus-retirement-policy", RETIRE_POLICY)
    check_pauses = bool(pauses or (policies and milestones.cutovers(files).keys() - {"none"}))
    answers = answered_questions(files)
    live = {shape(route(loc)) for loc in operations.values()}
    for old in sorted(legacy.keys() | retired.keys() | policies.keys() | pauses.keys()):
        require(re.fullmatch(ROUTE, old), "invalid legacy HTTP route")
        original, row = legacy.get(old), retired.get(old)
        if shape(old) in live:
            yield gap("legacy_still_live", "*", original, row)
        if not original:
            yield gap("unknown_legacy", "*", row)
        if not row:
            yield gap("missing_retirement", "*", original)
            continue
        op, target, response, users, shutdown = row["fields"]
        policy = policies.get(old)
        if check_pauses:
            pause = pauses.get(old)
            pinned = (op == "retired" and target == "-" and policy
                      and policy["fields"][0] in ("404", "410"))
            expected = policy["fields"][0] if pinned else "503"
            if (not pause or pause["fields"][:2] != [expected, "no-auto-retry"] or response == "503"
                    or (pinned and pause["fields"][2] != policy["fields"][1])):
                yield gap("pause_conflict", op, row, pause, policy)
            elif pause["fields"][2] not in answers:
                yield gap("pause_pending", op, pause)
        if policies:
            if (not policy or policy["fields"][0] != response or
                    (response != "unknown" and policy["fields"][1] not in answers)):
                yield gap("retirement_policy_conflict", op, row, policy)
        if users == shutdown and users not in NO_PROOF:
            yield gap("reused_retirement_evidence", op, row)
        replacement = operations.get(op)
        if (op == "retired" and target != "-") or (
                op != "retired" and (not replacement or target != route(replacement))):
            yield gap("replacement_conflict", op, row, replacement)
        if response == "unknown":
            yield gap("undecided_retirement", op, row)
        elif response not in ("404", "410"):
            yield gap("unsafe_retirement", op, row)
        for name, proof in (("users", users), ("shutdown", shutdown)):
            # A document author's reference cannot prove a running environment changed.
            prefix = "unconfirmed_" if proof in NO_PROOF else "unverified_"
            yield gap(prefix + name, op, row)


def grant_rules(files, grants, operations, answers):
    controls = set(POLICIES) | set(CHOICES)
    required = grant_operations(files)
    for op, control in sorted(set().union(*grants)):
        if op not in required or control not in controls:
            yield gap("unexpected_grant", op, *(g.get((op, control)) for g in grants))
    for op in sorted(required):
        loc = operations.get(op)
        if not loc or not loc["registration"]:
            yield gap("missing_registration", op, loc or dict(path=API, line=None))
        for control in sorted(controls):
            pair = [g.get((op, control)) for g in grants]
            if not all(pair):
                yield gap("missing_grant", op, *pair, loc, control=control)
                continue
            if pair[0]["fields"] != pair[1]["fields"]:
                yield gap("grant_conflict", op, *pair, control=control)
            for row in pair:
                value, basis = row["fields"]
                if value in ("unknown", "undecided", "-"):
                    kind = "undecided_grant"
                elif (value != POLICIES.get(control, value) or not re.fullmatch(milestones.TOKEN, value)
                      or value == "none"):
                    kind = "unsafe_grant"
                elif basis not in answers:
                    kind = "unverified_grant_basis"
                else:
                    continue
                yield gap(kind, op, *pair, control=control)
                break


def policy_gaps(op, records, name):
    if not all(records):
        yield gap("missing_" + name, op, *records)
    if len({tuple(r["fields"]) for r in records if r}) > 1:
        yield gap(name + "_conflict", op, *records)


def refusal_checks(op, records, answers):
    yield from policy_gaps(op, records, "grant_refusal")
    errors = set()
    for row in records:
        if not row:
            continue
        limit, end, unknown, release, reissue, downtime, basis = row["fields"]
        if "undecided" in row["fields"]:
            errors.add("undecided_grant_refusal")
        if basis != "undecided" and basis not in answers:
            errors.add("unverified_grant_refusal")
        if ((limit != "undecided" and not re.fullmatch(r"[1-9][0-9]{0,18}", limit))
                or end not in ("operator", "undecided") or unknown != "hold" or release != "once"
                or reissue not in ("review", "deny", "undecided")
                or downtime not in ("count", "exclude", "undecided")):
            errors.add("unsafe_grant_refusal")
    for kind in sorted(errors):
        yield gap(kind, op, *records)


def queue_checks(files, flows, answers):
    queues = [table(files, path, "nexus-grant-queue", QUEUE) for path in (API, SECURITY, DATA)]
    refusals = [table(files, path, "nexus-grant-refusal", REFUSAL) for path in (API, SECURITY, DATA)]
    for op in sorted(set().union(*flows, *queues, *refusals)):
        yield from refusal_checks(op, [r.get(op) for r in refusals], answers)
        records = [q.get(op) for q in queues]
        if not all(records):
            yield gap("missing_grant_queue", op, *records, *(f.get(op) for f in flows))
        if not all(op in f for f in flows) or len({tuple(r["fields"]) for r in records if r}) > 1:
            yield gap("grant_queue_conflict", op, *records)
        errors = set()
        for row in records:
            if not row:
                continue
            capacity, alert, expiry, unique, receipt, hold, release, reapply, admission, basis = row["fields"]
            if "undecided" in row["fields"]:
                errors.add("undecided_grant_queue")
            if basis != "undecided" and basis not in answers:
                errors.add("unverified_grant_queue_basis")
            if (any(v != "undecided" and not re.fullmatch(r"[1-9][0-9]{0,18}", v)
                    for v in (capacity, alert, expiry))
                    or ("undecided" not in (alert, expiry) and int(alert) >= int(expiry))
                    or not any(unique in (u, "undecided") and receipt in (r, "undecided")
                               for u, r in (("pending-only", "new-linked"), ("reuse", "history")))
                    or hold not in ("hold", "undecided") or release not in ("once", "undecided")
                    or reapply not in ("reverify-dual", "undecided")
                    or admission not in ("isolation", "admission", "accepted-stop", "undecided")):
                errors.add("unsafe_grant_queue")
        for kind in sorted(errors):
            yield gap(kind, op, *records)


def access_checks(files, operations, access, grants, answers, roles, listeners):
    tests = inventory(files, milestones.MIGRATION, "nexus-access-test", ("operationId", "checks"))
    registrations = {op for op, _ in grants[0]}
    flows = [table(files, path, "nexus-grant-flow", FLOW) for path in (API, SECURITY)]
    yield from queue_checks(files, flows, answers)
    for op in sorted(set().union(*flows)):
        pair = [flow.get(op) for flow in flows]
        if op not in registrations or any(not row or row["fields"] != SAFE_FLOW for row in pair):
            yield gap("grant_flow_conflict", op, *pair)
    openings = {}
    confirmed = table(files, SECURITY, "nexus-admin-route", ADMIN_ROUTE)
    for op, (_, _, event), deps, loc in milestones.needs(files):
        if event == "open" and loc["path"] == API:
            openings.setdefault(op, []).append((deps, loc))
    for op in sorted(set(operations).union(*access, tests)):
        loc = operations.get(op)
        pair = [d.get(op) for d in access]
        if not loc or not all(pair):
            yield gap("missing_access", op, loc, *pair, tests.get(op))
            continue
        if pair[0]["fields"] != pair[1]["fields"]:
            yield gap("access_conflict", op, *pair)
        role, listener, approval, basis = pair[0]["fields"]
        require(role in (*TESTS, "public", "authenticated", "unknown") and
                listener in ("public", "internal", "unknown"), "invalid nexus-access scope")
        if role == "unknown" or listener == "unknown":
            yield gap("undecided_access", op, *pair)
        if (loc["authenticated"] != (role != "public") or
                loc["registration"] != (role == "registration")):
            yield gap("authentication_conflict", op, loc, *pair)
        if roles.get(op) in ("admin", "owner", "public", "registration") and roles[op] != role:
            yield gap("role_conflict", op, loc, *pair)
        required = set(TESTS.get(role, ()))
        planned = milestones.names(tests[op]["fields"][0]) if op in tests else []
        if role == "admin":
            effective = listener if listener != "unknown" and basis in answers else "closed"
            if op in listeners and listeners[op] != effective:
                yield gap("listener_conflict", op, loc, *pair)
            if effective == "closed":
                required.update(("public-denied", "internal-denied"))
                if "public-approved" in planned or "internal-approved" in planned:
                    yield gap("unsafe_listener_tests", op, *pair, tests[op])
            else:
                required.add("public-denied" if listener == "internal" else "public-approved")
            if approval != "operation":
                yield gap("missing_operation_approval", op, *pair)
            if listener != "unknown" and basis not in answers:
                yield gap("unverified_access_basis", op, *pair)
            for deps, opening in openings.get(op, []):
                if "admin-approval" not in deps:
                    yield gap("missing_admin_gate", op, opening)
            if (openings or op in confirmed) and op not in openings:
                yield gap("missing_admin_gate", op, *pair)
        if role == "registration" and op not in registrations:
            required.clear()
        if any(op in flow for flow in flows):
            required.update(FLOW_TESTS | QUEUE_TESTS)
        missing = sorted(required.difference(planned))
        if missing:
            yield gap("missing_access_tests", op, pair[0], tests.get(op), missing=missing)


def answered_questions(files):
    """Only a nonempty answer in the latest row can support a policy reference."""
    answers = set()
    for line in files.get("work/context.md", "").splitlines():
        cells = [s.strip() for s in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if len(cells) >= 4 and re.fullmatch(r"OQ-\d+", cells[0]):
            answers.discard(cells[0])
            if cells[2] == "answered" and cells[3]:
                answers.add(cells[0])
    return answers


def admin_routes(files, parsed, access, answers):
    """Bind the two permission matrices to actual methods, including a blocked public write alias."""
    mirrors = [table(files, p, "nexus-admin-route", ADMIN_ROUTE) for p in (ACTORS, SECURITY)]
    routes = {op: (loc, spec) for op, loc, _, spec in parsed}
    internal = {op for declarations in access for op, row in declarations.items()
                if row["fields"][:2] == ["admin", "internal"]}
    if not any(mirrors) and not (internal and ACTORS in files and SECURITY in files and API in files):
        return
    live = {shape(route(loc)) for loc, _ in routes.values()}
    for op in sorted(internal.union(*mirrors)):
        pair = [m.get(op) for m in mirrors]
        loc, spec = routes.get(op, (None, {}))
        if not loc or not all(pair) or pair[0]["fields"] != pair[1]["fields"]:
            yield gap("admin_route_conflict", op, loc, *pair)
            continue
        target, role, listener, approval, denied, response, read, basis = pair[0]["fields"]
        valid = (target == route(loc) and loc["authenticated"] and spec.get("x-nexus-listener") == "internal"
                 and (role, listener, approval) == ("admin", "internal", "environment-operation")
                 and basis in answers and all(op in a and a[op]["fields"] == [role, listener, "operation", basis]
                                              for a in access))
        if (denied, response, read) == ("-", "-", "-"):
            valid = valid and spec.get("x-nexus-transaction") != "creation"
        else:
            get, _ = routes.get(read, (None, {}))
            valid = (valid and get and route(get) == "GET " + denied.partition(" ")[2]
                     and not get["authenticated"] and all(read in a and a[read]["fields"][:2] == ["public", "public"]
                                                         for a in access)
                     and re.fullmatch(ROUTE, denied) and denied.partition(" ")[0] == loc["method"].upper()
                     and response == "404" and shape(denied) not in live)
        if not valid:
            yield gap("admin_route_conflict", op, loc, *pair)
    for path in (SECURITY, INFRA):
        yield from admin_totals(files, path, len(internal), len(routes))


def admin_totals(files, path, internal, total):
    """Compare explicit counts in Mermaid diagrams and the security report's API5 table."""
    def mismatched(counts, expected):
        return any((ja or en) != str(expected) for ja, en in counts)

    fence = None
    for n, line in enumerate(files.get(path, "").splitlines(), 1):
        if fence:
            if re.fullmatch(r"\s*" + re.escape(fence) + r"\s*", line):
                fence = None
                continue
            if line.lstrip().startswith("%%"):
                continue
            counts = re.findall(r"内部(?:管理)?\s*(?:HTTPS\s*[（(][^）)]*?)?([0-9]+)\s*操作"
                                r"|\b([0-9]+)\s+internal (?:admin )?operations?\b", line, re.I)
            if mismatched(counts, internal):
                yield gap("admin_diagram_count_conflict", "*", dict(path=path, line=n))
            continue
        start = re.fullmatch(r"\s*(\x60{3,}|~{3,})\s*mermaid\s*", line)
        if start:
            fence = start[1]
            continue
        if path != SECURITY or not re.match(r"^\s*\|\s*[*`]*API5\b", line, re.I):
            continue
        totals = re.findall(r"全\s*([0-9]+)\s*操作|\b([0-9]+)\s+operations?\b", line, re.I)
        private = re.findall(r"内部(?:管理)?\s*([0-9]+)\s*操作|\b([0-9]+)\s+internal (?:admin )?operations?\b", line, re.I)
        if mismatched(totals, total) or mismatched(private, internal):
            yield gap("api5_count_conflict", "*", dict(path=SECURITY, line=n))


def emergency_checks(op, records, planned_basis, approval, answers):
    conflict = next(policy_gaps(op, records, "emergency_policy"), None)
    if conflict:
        yield conflict
        return
    entry, trigger, approver, admin, priority, basis = records[0]["fields"]
    pending = "undecided" in records[0]["fields"]
    if pending or approval == "undecided":
        yield gap("undecided_emergency_policy", op, *records)
    if ((entry != "undecided" and (entry not in answers or entry == planned_basis))
            or (basis != "undecided" and (basis not in answers or basis in (entry, planned_basis)))
            or (pending and approval != "undecided")):
        yield gap("unverified_emergency_policy", op, *records)
    if (admin not in ("joint", "separate", "undecided")
            or priority not in ("deny-first", "pause-first", "undecided")
            or any(v in NO_PROOF or v == "none" or not re.fullmatch(milestones.TOKEN, v)
                   for v in (trigger, approver))):
        yield gap("unsafe_emergency_policy", op, *records)


def closures(files, answers):
    paths = (milestones.MIGRATION, SECURITY, milestones.GUIDE)
    plans = [table(files, p, "nexus-closure", CLOSURE) for p in paths]
    emergency_rows = [table(files, p, "nexus-emergency", EMERGENCY) for p in paths]
    cuts = milestones.cutovers(files)
    outages = table(files, milestones.MIGRATION, "nexus-outage", milestones.OUTAGE)
    if not any(plans + emergency_rows) and not (outages and all(p in files for p in paths)):
        return
    nodes, providers = milestones.parse(files)
    for op in sorted(set(cuts).union(*plans, *emergency_rows) - {"none"}):
        rows = [p.get(op) for p in plans]
        cut, outage = cuts.get(op), outages.get(op)
        if not cut or not outage or not all(rows) or any(r["fields"] != rows[0]["fields"] for r in rows):
            yield gap("closure_conflict", op, *rows, cut, outage)
            continue
        step, planned, emergency, approval, basis = rows[0]["fields"]
        yield from emergency_checks(op, [r.get(op) for r in emergency_rows], basis, approval, answers)
        pending = cut["limit"] == "unknown" or "unknown" in outage["fields"] or basis not in answers
        if (outage["fields"][0] != emergency or outage["fields"][-1] != basis
                or emergency != "ingress-only" or approval not in ("per-incident", "undecided")
                or planned not in ("hold", "pending-tests") or (pending and planned != "hold")
                or (nodes and providers.get(("migration", cut["closed"])) != ("migration", step, "pass"))):
            yield gap("closure_conflict", op, *rows, cut, outage)


def check(files, parsed):
    paths = (API, SECURITY)
    access = [inventory(files, p, "nexus-access", ACCESS) for p in paths]
    grants = [table(files, p, "nexus-grant", GRANT, 2) for p in paths]
    answers = answered_questions(files)
    operations = {op: loc for op, loc, _, _ in parsed}
    roles = {op: str(spec["x-authorization"].get("role", "")).lower()
             for op, _, _, spec in parsed if isinstance(spec.get("x-authorization"), dict)}
    issues = list(retirements(files, operations))
    issues.extend(admin_routes(files, parsed, access, answers))
    issues.extend(closures(files, answers))
    # Historical reports have no role, grant, or cutover declarations.
    if (any(access) or any(grants) or "nexus-access-test" in files.get(milestones.MIGRATION, "")
            or any(tag in files.get(path, "") for path in (*paths, DATA)
                   for tag in ("nexus-grant-queue", "nexus-grant-refusal"))):
        issues.extend(grant_rules(files, grants, operations, answers))
        listeners = {op: spec["x-nexus-listener"] for op, _, _, spec in parsed if "x-nexus-listener" in spec}
        issues.extend(access_checks(files, operations, access, grants, answers, roles, listeners))
    cleanups = table(files, milestones.MIGRATION, "nexus-auth-cleanup", ("opening", "step"))
    if cleanups:
        nodes, _ = milestones.parse(files)
        for opening, row in cleanups.items():
            gate = nodes.get(("migration", opening, "open"))
            start = nodes.get(("migration", row["fields"][0], "start"))
            if (not gate or not start or gate["wave"] >= start["wave"] or
                    not set(gate["requires"]).issubset(start["requires"])):
                issues.append(gap("unsafe_auth_cleanup", opening, row, gate, start))
    return issues
