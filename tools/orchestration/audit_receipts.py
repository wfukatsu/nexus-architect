"""Content checks on optional typed metadata in private local evidence files."""
from datetime import date


def present(record, *keys):
    absent = {"-", "unknown", "pending", "unverified", "none", "tbd", "未確認"}
    return all(isinstance(record.get(k), str) and record[k].strip()
               and record[k].strip().casefold() not in absent for k in keys)


def numbers(record, *keys):
    return all(type(record.get(k)) is int and record[k] >= 0 for k in keys)


def typed_receipt(row, data, now):
    """Validate only metadata. No receipt contents are copied into findings."""
    if not isinstance(data, dict) or any(data.get(k) != row[k] for k in ("id", "target", "kind")):
        return False
    kind = row["kind"]
    if kind == "support":
        if row["layer"] != "operations" or not present(data, "version", "distributor", "contractRef",
                                                       "artifactRef", "lockRef", "reviewRef", "supportUntil"):
            return False
        return (date.fromisoformat(data["supportUntil"]) >= now.date()
                and data["version"] == row.get("version", data["version"])
                and data["distributor"] == row.get("distributor", data["distributor"]))
    if row["layer"] != "runtime" or not present(data, "runRef"):
        return False
    if kind == "pool":
        if not numbers(data, "quota", "migration", "operations", "monitoring", "active",
                       "updating", "terminating", "perPool"):
            return False
        total = data["active"] + data["updating"] + data["terminating"]
        available = data["quota"] - data["migration"] - data["operations"] - data["monitoring"]
        return data["active"] > 0 and 0 < total * data["perPool"] <= available
    if kind == "continuity":
        criteria = {"standby": "no-loss", "restore": "point-in-time", "counter": "stop-before-write"}
        return (present(data, "reviewRef", "fault", "criterion") and data["fault"] == row.get("fault", data["fault"])
                and criteria.get(data["fault"]) == data["criterion"])
    if kind == "cutover":
        return numbers(data, "plannedSeconds", "recoverySeconds")
    if kind == "legacy":
        return (numbers(data, "source", "reconciled", "unresolved") and not data["unresolved"]
                and data["source"] == data["reconciled"])
    return False
