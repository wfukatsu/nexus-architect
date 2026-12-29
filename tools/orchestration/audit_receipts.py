"""Content checks on optional typed metadata in private local evidence files."""
from datetime import date, datetime
import re


def present(record, *keys):
    absent = {"-", "unknown", "pending", "unverified", "undecided", "none", "tbd", "未確認"}
    return all(isinstance(record.get(k), str) and record[k].strip()
               and record[k].strip().casefold() not in absent for k in keys)


def numbers(record, *keys):
    return all(type(record.get(k)) is int and record[k] >= 0 for k in keys)


def typed_receipt(row, data, now):
    """Validate only metadata. No receipt contents are copied into findings."""
    if not isinstance(data, dict) or any(data.get(k) != row[k] for k in ("id", "target", "kind")):
        return False
    kind = row["kind"]
    if kind in ("notification-change", "notification-run"):
        return notification(row, data)
    if kind == "support":
        if row["layer"] != "operations" or not present(data, "version", "distributor", "contractRef",
                                                       "artifactRef", "lockRef", "reviewRef", "supportUntil"):
            return False
        return ((not row.get("requireCoverage") or present(data, "coverageRef"))
                and date.fromisoformat(data["supportUntil"]) >= now.date()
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
        return (data["active"] > 0 and 0 < total * data["perPool"] <= available
                and ("flow" not in row or row["flow"] in ("initial", "update") and row["flow"] == data.get("flow")))
    if kind == "continuity":
        criteria = {"standby": "no-loss", "restore": "point-in-time", "counter": "stop-before-write"}
        return (present(data, "reviewRef", "fault", "criterion") and data["fault"] == row.get("fault", data["fault"])
                and criteria.get(data["fault"]) == data["criterion"])
    if kind == "cutover":
        if not numbers(data, "plannedSeconds", "recoverySeconds"):
            return False
        if not row.get("requireBudget"):
            return True
        return (numbers(data, "budgetSeconds", "usedSeconds") and data["budgetSeconds"] > 0
                and present(data, "plannedRef", "recoveryRef")
                and data["plannedRef"].strip().casefold() != data["recoveryRef"].strip().casefold()
                and data["plannedSeconds"] + data["recoverySeconds"] <= data["budgetSeconds"] - data["usedSeconds"])
    if kind == "legacy":
        return legacy(row, data)
    return False


def legacy(row, data):
    if (not numbers(data, "source", "reconciled", "unresolved") or data["unresolved"]
            or data["source"] != data["reconciled"]):
        return False
    if "snapshotGroup" not in row:
        return True
    category = row.get("category")
    if not present(row, "snapshotGroup", "category") or not present(data, "snapshotRef") or data.get("category") != category:
        return False
    if category == "payments":
        return (numbers(data, "duplicates", "orphans", "amountMismatches")
                and not data["orphans"] and not data["amountMismatches"] and data["duplicates"] <= data["source"]
                and (not data["duplicates"] or present(data, "duplicateReviewRef")))
    if not numbers(data, "affected") or data["affected"] > data["source"]:
        return False
    if category in ("invalid-price", "unknown-owner"):
        return numbers(data, "isolated") and data["isolated"] == data["affected"]
    if category in ("missing-status", "unknown-status"):
        return numbers(data, "ownerReadOnly") and data["ownerReadOnly"] == data["affected"]
    return category == "duplicate-name" and (not data["affected"] or present(data, "duplicateReviewRef"))


CHANGE_REFS = ("changeRef", "requestRef", "approvalRef", "updateRef")
CHANGE_TIMES = ("requestedAt", "approvedAt", "updatedAt")
COUNTS = {"memberSent": 1, "adminSent": 1, "replaySent": 0, "declineSent": 0}


def token(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value)


def notification(row, data):
    """Only opaque identifiers, workflow timestamps and a fixed set of test outcomes are allowed."""
    common = {"id", "target", "kind", "changeRef"}
    if row["kind"] == "notification-run":
        if row.get("requireExecutionTime"):
            common.add("executedAt")
            if not present(data, "executedAt") or not present(row, "observed"):
                return False
            try:
                executed = datetime.fromisoformat(data["executedAt"].replace("Z", "+00:00"))
                observed = datetime.fromisoformat(row["observed"].replace("Z", "+00:00"))
            except ValueError:
                return False
            if not executed.tzinfo or not observed.tzinfo or executed > observed:
                return False
        return (row["layer"] == "runtime" and present(row, "changeId")
                and set(data) == common | {"runRef", *COUNTS, "memberFailure", "adminFailure"}
                and present(data, "changeRef", "runRef") and token(data["changeRef"]) and token(data["runRef"])
                and numbers(data, *COUNTS) and all(data[k] == v for k, v in COUNTS.items())
                and data["memberFailure"] == data["adminFailure"] == "keep-order-no-retry")

    refs = (*CHANGE_REFS, "requesterRef", "approverRef", "updaterRole")
    if (row["layer"] != "operations" or set(data) != common | {*refs, *CHANGE_TIMES}
            or not present(data, *refs, *CHANGE_TIMES) or not all(token(data[k]) for k in refs)
            or data["updaterRole"] != row.get("updaterRole")
            or data["requesterRef"].casefold() == data["approverRef"].casefold()
            or len({data[k].casefold() for k in CHANGE_REFS}) != len(CHANGE_REFS)):
        return False
    timestamps = [data[k] for k in CHANGE_TIMES] + [row["observed"]]
    times = [datetime.fromisoformat(value.replace("Z", "+00:00")) for value in timestamps]
    return all(t.tzinfo is not None for t in times) and times == sorted(times)


def paired(run, change, observed):
    return (change.get("kind") == "notification-change" and change["changeRef"] == run["changeRef"]
            and run["runRef"].casefold() not in {change[k].casefold() for k in CHANGE_REFS}
            and datetime.fromisoformat(change["updatedAt"].replace("Z", "+00:00"))
            <= datetime.fromisoformat(run.get("executedAt", observed).replace("Z", "+00:00")))
