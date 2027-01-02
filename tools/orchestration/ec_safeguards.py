"""EC-only proofs spanning the private channel, replay key rotation and domain records."""
import json
import re

import access_rules as access
from audit_sources import AGG, STM
from ec_projections import NO_EFFECT, WRITE_PROOFS, gap
from milestones import GUIDE, MIGRATION
from operation_contracts import API

INFRA = access.INFRA
CATALOG = "reports/03_design/target-architecture.md"
REHEARSAL = ("case", "steps", "expectation", "basis")
REHEARSALS = {
    "mismatch": ["T-09,T-REG", "no-payment-row"],
    "custody": ["T-06,T-REG", "rollback-on-history-failure"],
    "registration": ["T-05,T-REG", "single-cause"],
    "retention": ["T-RS,T-REG", "preserve-unresolved"],
}
WRITE_STAGES = "T-RS,T-05,T-06,T-08,T-09,T-OV2,T-REG"
EXTRA_REHEARSALS = {
    "resubmission": [WRITE_STAGES, "single-restart"],
    "clock": [WRITE_STAGES, "utc-half-open"],
    "terminal-ticket": ["T-05,T-06,T-REG", "member-lifetime"],
}
WINDOW = ("scope", "until", "unresolved", "oldKey", "basis")
REPLAY_IDENTITY = ("scope", "selector", "storage", "responseHours", "generationMaxDays", "expired", "unknown", "basis")
ROUTE = ("entry", "identity", "transport", "verification", "unavailable", "exposure", "basis")
ROUTES = {
    "workbox": ["staff-only", "local-ipc", "open-and-execute", "deny", "reference-only"],
    "confirmation": ["original-owner", "local-ipc", "reauthorize", "deny", "digest-only"],
}
HISTORY = dict(record="approval_history", owner="common", commit="atomic", failure="rollback")
ELIGIBILITY = dict(states=["REJECTED", "EXPIRED"], original_only=True, lock="memberId", limit=1)
SALES = ["products", "product_ledger", "audit_outbox", "replay"]
APPROVAL_REPLAY = dict(same="read-existing", changed="reject-request", terminal="keep-closed")


def readers(catalog):
    """Look for each read interface in the provider's exports and in the consumer's dependencies."""
    joint = WRITE_PROOFS["createProduct"][0]
    providers = {"inventory": {WRITE_PROOFS["restockInventory"][0], joint},
                 "users": {WRITE_PROOFS["registerMember"][0]},
                 "products": {WRITE_PROOFS["suspendProduct"][0], joint}}
    dependencies = {"request_results": {"outbox-and-receipt"}.union(*providers.values())}
    rows = []
    for line, text in enumerate(catalog.splitlines(), 1):
        cells = [set(re.findall(r"[a-zA-Z0-9_-]+", cell)) for cell in text.strip().strip("|").split("|")]
        if len(cells) == 7 and not any(t.startswith("nexus-") for t in cells[0]):
            rows.append((line, cells))
    for column, expected in ((4, providers), (5, dependencies)):
        for table, names in expected.items():
            matches = [(line, cells[column]) for line, cells in rows if table in cells[3]]
            if len(matches) != 1 or not names.issubset(matches[0][1]):
                yield gap("service_reader_conflict", table, dict(path=CATALOG, line=matches[0][0] if matches else None))


def mirrors(files, answers, paths, tag, columns, expected, conflict, required, sources=None):
    tables = {p: access.table(files, p, tag, columns) for p in paths}
    if not required and not any(tables.values()):
        return
    for key in sorted(set(expected).union(*tables.values())):
        rows = [table.get(key) or dict(path=p) for p, table in tables.items()]
        basis = rows[0].get("fields", [""])[-1]
        if (key not in expected or basis not in answers or (sources is not None and basis != sources.get(key)) or
                any(row.get("fields") != [*expected[key], basis] for row in rows)):
            yield gap(conflict, key, *rows)


def index(items, field):
    """The manifest validators check structure. Do not accept duplicate proofs."""
    entries = {}
    for item in items:
        name = item[field]
        if name in entries:
            raise ValueError("duplicate EC element")
        entries[name] = item
    return entries


def effects(files):
    if AGG not in files and STM not in files:
        return
    agg, stm = dict(path=AGG), dict(path=STM)
    try:
        roots = index(json.loads(files[AGG])["aggregates"], "root") if AGG in files else {}
        states = index(json.loads(files[STM])["machines"], "aggregate") if STM in files else {}
        yield from atomic_effects(roots, states, agg, stm)
        if AGG not in files or STM not in files:
            return
        member = index(roots.get("Member", {}).get("commands", []), "name")
        store = roots.get("Payment", {}).get("attempt_store", {})
        procedures = index(store.get("procedures", []), "name")
        if "approveReissue" in member or store:
            for name, group in (("approveReissue", member), ("approveMismatch", procedures),
                                ("closeMismatch", procedures)):
                if group.get(name, {}).get("history") != HISTORY:
                    yield gap("approval_history_conflict", name, agg)
            if procedures.get("approveMismatch", {}).get("replay") != APPROVAL_REPLAY:
                yield gap("approval_replay_conflict", "approveMismatch", agg)
            grant = states.get("Member", {})
            policies = [member.get(name, {}).get("eligibility") for name in ("approveReissue", "reissueGrant")]
            if (grant.get("reissue_from") != ELIGIBILITY["states"] or
                    any(p != ELIGIBILITY or p["original_only"] is not True or type(p["limit"]) is not int
                        for p in policies)):
                yield gap("reissue_eligibility_conflict", "approveReissue", agg, stm)
            for name in ("confirmGrant", "completeGrant"):
                rows = [t for t in grant.get("transitions", []) if t["event"] == name]
                if len(rows) != 1 or rows[0].get("guidance") != "sign-in-and-renew":
                    yield gap("grant_guidance_conflict", name, stm)
    except (ValueError, TypeError, KeyError, AttributeError):
        yield gap("effect_manifest_conflict", "manifest", agg, stm)


def atomic_effects(roots, states, agg, stm):
    # The older inventory model only states its writes in nexus-outcome. Check any command projection too.
    inventory = index(roots.get("Inventory", {}).get("commands", []), "name").get("restockInventory", {})
    if "atomic" in inventory or "onWriteFailure" in inventory:
        if not commits_all(inventory, WRITE_PROOFS["restockInventory"][1].split(",")):
            yield gap("inventory_commit_conflict", "restockInventory", agg)
    product = roots.get("Product", {})
    commands = index(product.get("commands", []), "name")
    projected = ("restart_controls" in product or any("atomic" in c or "onWriteFailure" in c
                                                     for c in commands.values()))
    if "Product" in states or projected:
        transitions = index(states.get("Product", {}).get("transitions", []), "event")
        for name in ("suspendProduct", "resumeProduct"):
            if (not commits_all(transitions.get(name, {}), SALES, transition=True)
                    or projected and not commits_all(commands.get(name, {}), SALES)):
                yield gap("sale_commit_conflict", name, agg, stm)


def commits_all(item, expected, *, transition=False):
    """Transitions project the write set. Commands also declare the failure policy."""
    writes = item.get("atomic")
    rollback = item.get("onWriteFailure", "rollback-all" if transition else None)
    return (rollback == "rollback-all" and isinstance(writes, list)
            and len(writes) == len(expected) and all(w in writes for w in expected))


def check(files, answers):
    mature = AGG in files and STM in files and "nexus-private-action" in files.get(API, "")
    if CATALOG in files and access.table(files, API, "nexus-no-effect", NO_EFFECT):
        yield from readers(files[CATALOG])
    plans = (MIGRATION, GUIDE)
    yield from mirrors(files, answers, plans, "nexus-rehearsal", REHEARSAL, REHEARSALS,
                       "rehearsal_conflict", mature and "nexus-candidate" in files[API])
    yield from mirrors(files, answers, plans, "nexus-rehearsal-extension", REHEARSAL,
                       EXTRA_REHEARSALS, "rehearsal_extension_conflict", "nexus-restart-control" in files.get(API, ""))
    identity = access.table(files, API, "nexus-replay-identity", REPLAY_IDENTITY).get("writes")
    yield from mirrors(files, answers, (API, access.DATA, access.SECURITY), "nexus-key-window", WINDOW,
                       {"writes": ["later-of-generation-and-response", "hold", "compare-only"]},
                       "key_window_conflict", mature and identity, {"writes": identity["fields"][-1]} if identity else {})
    yield from mirrors(files, answers, (access.SECURITY, INFRA), "nexus-private-route", ROUTE, ROUTES,
                       "private_route_conflict", mature)
    yield from effects(files)
