"""EC-specific command names, state names and membership constraints."""

REGISTRATION_OPERATIONS = {"registerMember", "registerUser"}

GRANT_TRANSITIONS = {
    ("PENDING", "startGrant", "IN_PROGRESS"),
    ("IN_PROGRESS", "markUnknown", "UNKNOWN"),
    ("IN_PROGRESS", "completeGrant", "COMPLETED"),
    ("IN_PROGRESS", "confirmAbsent", "PENDING"),
    ("UNKNOWN", "confirmGrant", "COMPLETED"),
    ("UNKNOWN", "confirmAbsent", "PENDING"),
    ("PENDING", "rejectGrant", "REJECTED"),
    ("PENDING", "expireGrant", "EXPIRED"),
}
GRANT_COMMANDS = {event for _, event, _ in GRANT_TRANSITIONS} | {"reissueGrant"}
PAYMENT_RECORDS = {"MismatchApproval": "mismatch_approvals", "MismatchClosure": "payment_mismatch_closures"}
ATTEMPT_WRITERS = {"approveMismatch": ("approver", "MismatchApproval"),
                   "closeMismatch": ("operator", "MismatchClosure")}


def payment_records_match(members, commands):
    """Only the two payment-owned records can use attemptId as their identity."""
    records = [m for m in members if m["name"] in PAYMENT_RECORDS or m.get("identity") == "attemptId"]
    if not records:
        return not {"approveMismatch", "closeMismatch"} <= commands
    return (len(records) == len(PAYMENT_RECORDS)
            and {m["name"] for m in records} == PAYMENT_RECORDS.keys()
            and all(m["kind"] == "entity" and m.get("identity") == "attemptId"
                    and m.get("storage") == PAYMENT_RECORDS[m["name"]] for m in records))


CLOSE_REPLAY = {"same": "read-existing", "changed": "reject-request", "terminal": "keep-closed", "followup": "review"}


def independent_attempt_store(payment, basis):
    """The provider can succeed without creating the Payment aggregate in the primary DB."""
    store = payment["attempt_store"]
    if (store["basis"] != basis or store["lookup"] != "attemptId" or store["requires_payment"] is not False
            or store["creates_payment"] is not False or store["lock"] != PAYMENT_RECORDS["MismatchApproval"]
            or store["unknown"] != "hold" or store["separation"] != "distinct-staff-id"
            or store.get("replay") != CLOSE_REPLAY):
        return False
    members = payment["members"]
    if (any(m["name"] in PAYMENT_RECORDS or m.get("storage") in PAYMENT_RECORDS.values() for m in members)
            or any(c["name"] in ATTEMPT_WRITERS or c.get("writes_record") in PAYMENT_RECORDS
                   for c in payment["commands"])):
        return False
    records, procedures = store["records"], store["procedures"]
    return (len(records) == len(PAYMENT_RECORDS) and payment_records_match(records, ATTEMPT_WRITERS.keys())
            and len(procedures) == len(ATTEMPT_WRITERS)
            and {p["name"]: (p["actor"], p["writes_record"]) for p in procedures} == ATTEMPT_WRITERS
            and all(p["mode"] == "insert-once" for p in procedures))


def grant_lifecycle(machine, commands):
    terminal = {"COMPLETED", "REJECTED", "EXPIRED"}
    creation = machine.get("creation")
    return (machine.get("initial_state") == "PENDING" and set(machine["terminal_states"]) == terminal
            and isinstance(creation, dict) and "registerMember" in commands
            and creation.get("initial") == "registerMember" and creation.get("reissue") == "reissueGrant"
            and creation.get("to") == "PENDING" and creation.get("capacity") == "acquire-once"
            and machine.get("duplicate_attempt") == {"same": "replay", "different": "reject"}
            and machine.get("reissue") == "new-linked" and "reissueGrant" in commands
            and machine.get("reissue_from") == ["REJECTED", "EXPIRED"]
            and len(machine["transitions"]) == len(GRANT_TRANSITIONS)
            and {(t["from"], t["event"], t["to"]) for t in machine["transitions"]} == GRANT_TRANSITIONS
            and all(t["event"] in commands and t.get("release") == ("once" if t["to"] in terminal else "hold")
                    for t in machine["transitions"]))


def historical_order(machine, rules):
    """Legacy records have a separate, exhaustive deny matrix, never an entry to the live workflow."""
    from history_contracts import labels
    legacy = labels(machine.get("legacy_read_only"))
    current = {s["name"] for s in machine["states"]}
    events = {e["name"] for e in machine["events"]}
    matrix = machine.get("legacy_matrix", [])
    if (not rules or not legacy or not events or not isinstance(matrix, list)
            or machine.get("origin") == "legacy-read-only" or legacy & current
            or machine["initial_state"] not in current or machine.get("transient") != [machine["initial_state"]]
            or any(t["from"] in legacy or t["to"] in legacy for t in machine["transitions"])):
        return False
    return (all(labels(r.get("legacy")) == legacy for r in rules)
            and len(matrix) == len(legacy) * len(events)
            and {(c["state"], c["event"], c["verdict"]) for c in matrix}
            == {(s, e, "reject") for s in legacy for e in events})


def role_matches(role, model, machine, reads):
    fields = {m["name"] for m in model["members"] if m["kind"] == "value"}
    commands = {c["name"] for c in model["commands"]}
    if role == "inventory":
        covered = {c for rule in model.get("specifications", []) for c in rule["used_by"]}
        return ({"quantity", "reserved", "version"} <= fields
                and {"reserveAndConfirm", "initializeStock", "restockInventory"} <= covered & commands)
    if role == "payment":
        return ("attemptId" in fields and payment_records_match(model["members"], commands)
                and {"recordSuccess", "recordDecline", "reconcile"} <= commands)
    if (not machine or machine["aggregate"] != model["name"]
            or machine["bounded_context"] != model["bounded_context"]
            or machine.get("duplicate_attempt") != {"same": "replay", "different": "reject"}
            or any(t["idempotency"] != "ignore" or t["consistency"] != "local" for t in machine["transitions"])):
        return False
    if role == "product":
        return (bool({"version", "ProductVersion"} & fields)
                and {"suspendProduct", "resumeProduct"} <= commands
                and {(t["from"], t["to"], t["event"], t.get("conflict")) for t in machine["transitions"]}
                == {("ACTIVE", "SUSPENDED", "suspendProduct", 409), ("SUSPENDED", "ACTIVE", "resumeProduct", 409)})
    if role == "member":
        return (any(m.get("identity") == "receiptId" and m["kind"] == "entity" for m in model["members"])
                and grant_lifecycle(machine, commands))
    if role == "order":
        rules = [r for group in reads.values() for r in group if r.get("aggregate") == model["name"]]
        return historical_order(machine, rules)
    return False
