"""Cross-check the EC sample's adopted wire, cutover and private procedure contracts."""
import json
import re

import access_rules as access
from audit_sources import STM
import contract_semantics
import milestones
import ec_projections as projections
import ec_recovery
import ec_safeguards
from ec_projections import PRODUCT, gap
from ec_profile import CLOSE_REPLAY, PAYMENT_RECORDS, independent_attempt_store
import payment_evidence
from operation_contracts import API
from release_evidence import PLAN, SEQUENCE
import roadmap

DATA, SECURITY = access.DATA, access.SECURITY
MEMBER = "reports/03_design/aggregates/aggregate-member.md"
ORDER = "reports/03_design/aggregates/aggregate-order.md"
PAYMENT = "reports/03_design/aggregates/aggregate-payment.md"
ARCHITECTURE = ec_safeguards.CATALOG
CLOSE_OWNER = ("command", "progressOwner", "progress", "owner", "approval", "terminal", "lock", "unique",
               "reader", "basis")
ATTEMPT_STORE = ("command", "lookup", "access", "payment", "lock", "separation", "write", "unknown", "basis")
TERMINAL = PAYMENT_RECORDS["MismatchClosure"]
PAUSE = ("route", "retired", "denied", "authorized", "beforeIdentity", "retry", "basis")
ADMISSION = ("operationId", "active", "capacity", "principal", "source", "attempts", "reissues",
             "limitsBasis", "priorityBasis", "reissueBasis")
MISMATCH = ("operationId", "command", "actor", "approval", "result", "record", "terminal", "recharge",
            "incomplete", "basis")
SELECTOR = ["issuer", "subject", "operationId", "generation", "key_digest"]
STAFF = ("entry", "issuer", "audience", "revocation", "unavailable", "request", "approval", "grantRevoke",
         "separation", "basis")
ACTION = access.PRIVATE_ACTION
PRIVATE = {
    "confirmSaved": ["operator", "saved-read", "assigned-case", "reauthorize-owner", "saved-only"],
    "closeMismatch": ["operator", "close-mismatch", "assigned-case", "distinct-staff-id", "once-per-attempt"],
    "approveReissue": ["approver", "approve-reissue", "assigned-case", "distinct-staff-id", "once-per-member"],
}
CONFIRMATIONS = {
    "approveMismatch": ["approver", "approve-mismatch", "assigned-case", "distinct-staff-id", "once-per-attempt"],
    "confirmNoEffect": ["approver", "confirm-no-effect", "assigned-case", "distinct-staff-id", "finished-no-effect"],
}
STAFF_HISTORY = ("entry", "days", "start", "unresolved", "reissueMarker", "cardinality", "basis")
RETENTION = ec_recovery.RETENTION
REGISTRATION_LIMIT = ("operationId", "type", "retry", "causes", "visibility", "labels", "basis")
BUSINESS_RECORDS = {
    PAYMENT_RECORDS["MismatchApproval"]: ("Payment", "attemptId", "approved", "approveMismatch", "MismatchApproval"),
    TERMINAL: ("Payment", "attemptId", "closed", "closeMismatch", "MismatchClosure"),
    "reissue_approvals": ("Member", "memberId,originalReceiptId", "approved", "approveReissue", "ReissueApproval"),
    "reissue_markers": ("Member", "memberId", "reissued", "reissueGrant", "ReissueMarker"),
}
ORDER_RETRY = ("operationId", "timeoutMs", "automatic", "after409", "minLookupMs", "unknown", "newKey", "basis")
CLOSE_RECORD = ("command", "record", "key", "additionalFields", "terminal", "cardinality", "basis")
REPLAY_IDENTITY = ec_safeguards.REPLAY_IDENTITY
ADMIN_OPENING = ("operationId", "requires", "approval", "preIdentityPause", "basis")
PREFLIGHT = ("operationId", "scope", "candidate", "timing", "approval", "budget", "basis")
CANDIDATE = ("operationId", "freezeAt", "artifact", "identity", "afterClosure", "onChange", "onMismatch", "basis")
FROZEN_STEPS = ("PRE-REG", "PRE-DRILL", "PLAN-LIMIT", "T-03", "T-03A", "T-05", "T-06", "T-07",
                "T-UP", "T-REG", "T-08", "T-09", "T-10", "T-OV2", "T-11")
PREFLIGHT_INPUTS = {
    "pre-auth-verified": set(),
    "pre-series-ready": {"pre-auth-verified", "deploy-clearance"},
    "pre-series-verified": {"pre-series-ready"},
    "stop-measured": {"pre-series-verified"},
    "recovery-measured": {"pre-series-verified"},
    "planned-window": {"stop-measured", "recovery-measured"},
    "legacy-closed": {"planned-window"},
    "application-hardened": {"legacy-closed", "deploy-clearance"},
}


def prompt(phase):
    scope = " For an EC sample with these answered policies only, follow the EC profile in docs/local-audit.md. "
    if phase == "analyze":
        return scope + ("Preserve the original route for product creation in the system overview. In the same "
                        "feature row distinguish the dedicated createProduct listener and public POST returning "
                        "404. Cite the routing decision without implying that cutover has happened.")
    if phase == "design-state-machine":
        return scope + ("Match every reissue summary to limits.reissuesPerMember. Check memberId across all "
                        "tickets, even when the original receipt changes. Keep the marker for the member lifetime. "
                        "Project the sign-in-and-renew guidance on both grant completions and atomic writes "
                        "on both sale transitions as specified in docs/local-audit.md. With an answered terminal "
                        "ticket retention decision mirror GrantTask.retention on Member's machine, including "
                        "the minimal fields and attempts-exhausted mapping to REJECTED. Mirror restart_controls "
                        "from each applicable write. Match both sale transitions to the rollback-all commands.")
    if phase not in ("design-microservices", "design-infrastructure", "design-api", "design-data-layer",
                     "design-security", "integrate-evaluations", "design-aggregate", "redesign"):
        return ""
    rules = []
    if phase == "integrate-evaluations":
        rules.append("Draw PRE-AUTH (IMP05) independently of closure, target acceptance and support clearance. "
                     "Use a separate OwnerCheck node for the implementation prerequisite. Avoid indirect "
                     "dependencies on IMP02, IMP04, IMP12, Registration, Replay or Freeze.")
    if phase == "design-aggregate":
        rules.append("Mirror each write's approved restart_controls by operation in its aggregates. "
                     "For suspendProduct and resumeProduct set atomic to products, product_ledger, audit_outbox "
                     "and replay, with onWriteFailure=rollback-all. For restockInventory use inventory, "
                     "inventory_audit, audit_outbox and replay with the same rollback policy.")
    if phase in ("design-api", "design-security"):
        rules.append("For adopted zero-retry reads mirror | nexus-read-window | "
                     + " | ".join(ec_recovery.READ_WINDOW) + " | in operations and security and match all eight "
                     "GETs to x-nexus-read-window. Use automaticRetries=0, expiredAtIngress=503 and a single "
                     "1000 ms budget. Retry-After only applies to a new independent request.")
    if phase in ("design-api", "design-data-layer", "design-security", "design-infrastructure"):
        rules.append("Mirror approved | nexus-clock-extension | " + " | ".join(ec_recovery.CLOCK_EXTENSION)
                     + " | in operations, data, security, infrastructure and deployment. Distinguish independent "
                     "outage monitoring, capacity at commit and the first audit append. Hold uncertain times.")
        rules.append("For approved owner restart procedures mirror | nexus-owner-action | "
                     + " | ".join(ec_recovery.OWNER_ACTION) + " | in operations, data, security and infrastructure. "
                     "Reauthenticate the owner separately from staff lookup. Serialize withdrawal and use.")
        rules.append("For approved clock policy mirror | nexus-clock | " + " | ".join(ec_recovery.CLOCK)
                     + " | across operations, data, security and infrastructure. Keep monotonic request "
                     "deadlines distinct from half-open UTC retention intervals and registry commit times.")
    if phase in ("design-api", "design-data-layer", "design-security"):
        rules.append("For approved reservations mirror | nexus-restart-control | "
                     + " | ".join(ec_recovery.CONTROL) + " | and x-nexus-restart-controls across all six writes. "
                     "Show scope-in-progress and reconciliation-pending separately in 409 examples and nexus-failure. "
                     "Only the reserved key with matching content consumes the restart once. For registration "
                     "alone use occupancy-first and project occupancyBeforePending=true, occupancyStatus=429 "
                     "and occupancyMetric=internal-only. Neither refusal saves a response or an outbox event.")
        rules.append("For approved new-key controls mirror | nexus-resubmission | "
                     + " | ".join(ec_recovery.RESUBMISSION) + " | across operations, data and security. "
                     "Project each write as x-nexus-resubmission with reconciliation-pending 409, no "
                     "retry hint, no business effect and read-only confirmation. Follow docs/local-audit.md.")
    if phase in ("design-aggregate", "design-data-layer", "design-security"):
        rules.append("Project the approved scope, link and intent records into data and security as "
                     "| nexus-restart-record | " + " | ".join(ec_recovery.RETENTION) + " |. Preserve unresolved records.")
        rules.append("When approved, project minimal terminal grant_tasks records separately from 90-day "
                     "audit history. Link all eight ticket actions and preserve the separate reissue marker.")
    if phase in ("design-api", "design-data-layer", "design-security"):
        rules.append("Mirror | nexus-key-window | " + " | ".join(ec_safeguards.WINDOW)
                     + " | for digest comparison through identity expiry including unresolved records.")
    if phase in ("design-security", "design-infrastructure"):
        rules.append("Mirror | nexus-private-route | " + " | ".join(ec_safeguards.ROUTE)
                     + " | for the workbox and requester confirmation. Show the separate issuer and refusal "
                     "on failed revocation checks in the network diagram and allowlist.")
    if phase == "design-aggregate":
        rules.append("Project eligibility on both reissue commands and transactionally record the common "
                     "approval_history reference on approval and mismatch closure per docs/local-audit.md.")
    if phase in ("design-api", "design-data-layer", "design-security"):
        rules.append("For confirmed-no-effect mirror | nexus-no-effect | " + " | ".join(projections.NO_EFFECT)
                     + " | for the five non-order writes in operations, data and security. Match the primary "
                     "effects to each success row. Follow the read-only evidence matrix in docs/local-audit.md. "
                     "Require a terminal uncommitted attempt. Hold missing or conflicting evidence.")
    if phase in ("design-microservices", "design-api", "design-security", "design-infrastructure",
                 "integrate-evaluations"):
        rules.append("For a fixed EC cutover candidate, mirror | nexus-candidate | " + " | ".join(CANDIDATE)
                     + " | in the improvement plan, migration, deployment guide, operations and security. "
                     "Finish the fixes before PRE-UP passes. Require candidate-frozen directly at "
                     + ", ".join(FROZEN_STEPS) + ", migration/candidate-frozen at I-SUPPLY, I-APP and every "
                     "initial opening. Require candidate-frozen and planned-window at migration openings. "
                     "Apply and reverify only after closure. Follow the digest checks in docs/local-audit.md.")
    if phase == "integrate-evaluations":
        rules.append("Preserve original_generated_at. Check generated_at against actual revision evidence in UTC "
                     "and the ledger's time zone. A date alone cannot establish the order of same-day changes.")
    if phase in ("design-api", "design-data-layer", "design-security", "design-infrastructure"):
        rules.append("When the internal registration counters are approved, mirror | nexus-registration-429 | "
                     + " | ".join(REGISTRATION_LIMIT) + " | in operations, Problem types, data, security and "
                     "infrastructure. Count rate and occupancy internally by cause alone. Keep one public type "
                     "and title. Only the rate-limit-exceeded example carries a retry delay.")
    if phase == "design-security":
        rules.append("For the staff audit event table use | nexus-staff-audit | " +
                     " | ".join(projections.STAFF_AUDIT) + " | and the exact event-to-record mapping in "
                     "docs/local-audit.md. Project each record's retention from the data layer.")
    if phase == "design-microservices":
        rules.append("In the seven-column service catalog list each retained EC table exactly once in the "
                     "fourth column alongside its owner's users, payments or request_results table. List "
                     "no-effect readers in provider exports and in the common module's dependencies.")
    if phase in ("design-microservices", "design-infrastructure"):
        rules.append("Mirror | nexus-rehearsal | " + " | ".join(ec_safeguards.REHEARSAL)
                     + " | in migration and deployment. Mirror approved resubmission, clock and terminal-ticket "
                     "cases with the same columns under nexus-rehearsal-extension. Include T-REG alongside "
                     "individual acceptance steps. Keep isolated checks separate from target evidence.")
    if phase == "design-data-layer":
        rules.append("With approved staff history, give | nexus-retention | " + " | ".join(RETENTION) +
                     " | in data. Use the EC decision checks in docs/local-audit.md. Hold unresolved records. "
                     "Review audit references after 90 days. Preserve business keys needed to prevent repeats. "
                     "When approved, distinguish the common approval history and external staff registry, "
                     "including applications closed without a grant. Give abort_marker and reconciliation-log "
                     "separate keys, clocks and review criteria.")
    if phase == "design-aggregate":
        rules.append("Identify owned records with storage and identity. Bind each writer using writes_record. "
                     "Keep reissue approval and the lifetime marker in Member. For independent mismatch "
                     "handling put records and procedures under Payment.attempt_store, outside members and "
                     "commands. No successful Payment is loaded or created.")
    if phase in ("design-microservices", "design-api", "design-security", "design-data-layer", "design-aggregate"):
        rules.append("With an independent attempt store, mirror | nexus-attempt-store | "
                     + " | ".join(ATTEMPT_STORE) + " | alongside nexus-close-owner. Use the separate "
                     "decision and procedure contract in docs/local-audit.md. Lock the original approval "
                     "by attemptId, verify distinct staff IDs and insert the closure at most once. Mirror "
                     "| nexus-close-replay | command | same | changed | terminal | followup | basis | "
                     "using Payment.attempt_store.replay. Reject changed input, keep the closure and review the discrepancy.")
        rules.append("In target architecture, operations, security, data and payment aggregate mirror "
                     "| nexus-close-owner | " + " | ".join(CLOSE_OWNER) +
                     " | for closeMismatch: common, reconciliation-log, payment, mismatch_approvals, "
                     "payment_mismatch_closures, attemptId, attemptId, payment-read-only and the ownership "
                     "decision ID. Only closeMismatch writes the terminal row. Use that table in nexus-mismatch "
                     "and nexus-close-record. Keep the original dual confirmation basis on those two rows.")
    if phase == "design-infrastructure":
        rules.append("Refresh decision references in each ELI5 from that document's own tables. Include "
                     "registration counters, private access, owner actions and clocks in infrastructure. "
                     "Cite the rehearsal and candidate freeze decision IDs in the deployment guide ELI5.")
    if phase in ("design-api", "design-aggregate"):
        rules.append("Keep decision references current in the Problem registry's work/context.md source list "
                     "and in the order aggregate. Cite adopted retry, replay and restart rules and the applicable "
                     "read or payment deadlines. Keep deferred decisions separate.")
    if phase in ("design-microservices", "design-api", "design-security", "design-infrastructure",
                 "integrate-evaluations"):
        rules.append("In migration, deployment guide, operations, security and improvement plan mirror | nexus-preflight | "
                     + " | ".join(PREFLIGHT) + " | for placeOrder: isolated, same-digest, separate-durations, "
                     "business-and-operations, remaining-budget and the decision ID. Test authentication before "
                     "clearance is needed. Require pre-auth-verified and deploy-clearance for pre-series-ready, "
                     "then pre-series-verified for stop-measured and recovery-measured. Require both for "
                     "planned-window before legacy-closed. Map IMP-05 to PRE-AUTH. Distinguish T-12 clearance, "
                     "PRE-UP candidate preparation, PRE-REG and PRE-DRILL from target acceptance at T-05, "
                     "T-06, T-UP and T-REG.")
    if phase in ("design-microservices", "design-api", "design-security", "design-infrastructure"):
        rules.append("In migration, operations, security, infrastructure and deployment give | nexus-pause-policy | "
                     + " | ".join(PAUSE) + " |. Retired routes take 404. Only old product creation checks "
                     "401,403 first. Record the individually approved ingress-only exception separately. "
                     "Use pause-first for legacy orders and omit retry hints on paused 503.")
    if phase in ("redesign", "design-api"):
        rules.append("Mirror | nexus-registration-order | " + " | ".join(projections.PRIORITY) +
                     " | in boundary redesign and operations. Explain the outcome when occupancy and duplicate overlap.")
    if phase not in ("design-microservices", "design-infrastructure", "redesign"):
        rules.append("Mirror | nexus-admission | " + " | ".join(ADMISSION) +
                     " | in the plan, member aggregate, operations, data and security. Match attempts, reissuesPerMember, activeStates and terminalFailure in the machine limits. "
                     "Show grant occupancy, "
                     "duplicate and global limit precedence. Bound reissue across the member's whole chain.")
    if phase in ("design-api", "design-data-layer", "design-security", "design-aggregate"):
        rules.append("In payment aggregate, operations, data and security give | nexus-mismatch | "
                     + " | ".join(MISMATCH) + " |. Separate dual confirmation of provider-only success from "
                     "a precharge abort. Use generation and key_digest for replay. Bound the generation prefix. "
                     "Use a planned-or-emergency-pause 503 example on each write, and occupancy 429 and grant-capacity "
                     "503 examples on registration, all without retry hints. "
                     "Show invalid intent, read-only lookup, submit and precharge cutoff in the payment sequence. "
                     "Distinguish product name collisions from missing inventory ledgers and version errors.")
    if phase in ("design-api", "design-aggregate"):
        rules.append("Give exact product names including inactive products a separate invariant with positive "
                     "and negative cases. Bind x-nexus-conflict.invariant to that invariant and the creation command. "
                     "Separate name-conflict (audit_outbox,replay) from initial stock-conflict (none) in recovery.")
    if phase == "design-api":
        rules.append("Use the registered fixed title and status for every Problem example. Keep scenario labels "
                     "in summary, outside the wire value. Omit retry hints on occupancy, capacity and pause. "
                     "Match the occupancy nexus-denial (none) and x-nexus-failure-basis to admission.priorityBasis.")
    if phase in ("design-api", "design-microservices", "design-data-layer"):
        rules.append("For exact-name uniqueness, include | nexus-legacy-check | products.name | duplicate-name "
                     "| hold | pre-cutover | with the conflict basis. Supply nexus-legacy-count in data.")
    if phase == "design-microservices":
        rules.append("Require series-verified directly at AP-ADMIN start. Distinguish common reconciliation "
                     "progress from terminal payment records linked by attempt ID. Separate the payment request, "
                     "decline and reconciliation interface from private approveMismatch and closeMismatch actions. "
                     "State what the caller sees on outbox persistence failure and on post-commit delivery failure.")
    if phase == "design-infrastructure":
        rules.append("Count manual order lookup as a protected read and submit as a write in the rate table.")
    if phase in ("design-api", "design-security", "design-data-layer"):
        rules.append("Use nine cells including the tag on the header, separator and data of nexus-grant-refusal. "
                     "For occupancy include | nexus-failure | registerMember | rate-limit-exceeded | 429 | none | none | no |.")
    if phase in ("design-api", "design-security"):
        rules.append("Keep grant transitions in nexus-operator. In operations and security add | nexus-staff | "
                     + " | ".join(STAFF) + " | and | nexus-private-action | " + " | ".join(ACTION) +
                     " | for confirmSaved, closeMismatch and approveReissue. If independently approved, add "
                     "approveMismatch and confirmNoEffect under separate privileges. Require distinct-staff-id for "
                     "closeMismatch and approveReissue. Use the approval basis for closeMismatch when approveMismatch "
                     "is defined. Keep these off HTTP.")
    if phase in ("design-api", "design-security", "design-data-layer"):
        rules.append("Mirror | nexus-order-retry | " + " | ".join(ORDER_RETRY) +
                     " | in operations, security and data. Match x-nexus-order-retry, x-timeout-ms and "
                     "x-max-retries. Count manual lookup separately from automatic retry. Exclude orders from "
                     "retry allowances for other writes in every summary. When the staff retention policy is "
                     "approved, mirror | nexus-staff-history | " + " | ".join(STAFF_HISTORY) + " |.")
    if phase in ("design-api", "design-security", "design-data-layer", "design-aggregate"):
        rules.append("Include | nexus-close-record | " + " | ".join(CLOSE_RECORD) +
                     " | alongside nexus-mismatch. Name the additional fields for dual confirmation.")
    if phase in ("design-api", "design-security", "design-data-layer", "integrate-evaluations"):
        rules.append("In operations, security, data and the plan give | nexus-replay-identity | "
                     + " | ".join(REPLAY_IDENTITY) + " |. Match x-nexus-key-expiry even on the initial claim.")
    if phase in ("design-api", "design-security", "design-aggregate", "integrate-evaluations"):
        rules.append("In operations, security, product aggregate and the plan give | nexus-admin-opening | "
                     + " | ".join(ADMIN_OPENING) + " |. Match x-nexus-admin-opening and separate the legacy pause.")
    return scope + " ".join(rules)


def mirrors(files, paths, tag, header, key, expected):
    """Return all locations on disagreement, including paths without the required row."""
    entries = [access.table(files, path, tag, header).get(key) for path in paths]
    if all(r and r["fields"] == expected for r in entries):
        return []
    return [row or dict(path=path) for path, row in zip(paths, entries)]


def isolated_from(provider, blocked, nodes, providers):
    """Follow start and pass dependencies, including aliases produced by the same step."""
    forbidden = {providers.get(("migration", output)) for output in blocked}
    pending, seen = [provider], set()
    while pending:
        key = pending.pop()
        if key is None or key in forbidden:
            return False
        if key in seen:
            continue
        seen.add(key)
        start = nodes.get(("migration", key[1], "start"))
        if not start:
            return False
        for token in start["requires"] + nodes[key]["requires"]:
            pending.append(providers.get(("migration", token)))
    return True


def candidate_checks(files, answers, nodes, providers, paths):
    """A successful rehearsal is specific to the artifact used at planned cutover."""
    paths = (*paths, PLAN)
    frozen = providers.get(("migration", "candidate-frozen"))
    if not frozen and not any("nexus-candidate" in files.get(p, "") for p in paths):
        return
    row = access.table(files, API, "nexus-candidate", CANDIDATE).get("placeOrder")
    basis = row["fields"][-1] if row else ""
    drift = mirrors(files, paths, "nexus-candidate", CANDIDATE, "placeOrder", [
        "PRE-UP", "candidate-frozen", "digest", "apply-and-verify", "repeat-regression-drill-budget", "hold", basis])
    if frozen != ("migration", "PRE-UP", "pass") or providers.get(("migration", "pre-series-ready")) != frozen:
        drift.append(nodes.get(frozen) or dict(path=milestones.MIGRATION))
    for flow, steps, artifact, path in (
            ("migration", FROZEN_STEPS, "candidate-frozen", milestones.MIGRATION),
            ("initial", ("I-SUPPLY", "I-APP"), "migration/candidate-frozen", milestones.GUIDE)):
        for step in steps:
            start = nodes.get((flow, step, "start"))
            if not start or artifact not in start["requires"]:
                drift.append(start or dict(path=path))
    for (flow, _, event), node in nodes.items():
        if event != "open":
            continue
        if flow == "initial" and "migration/candidate-frozen" not in node["requires"]:
            drift.append(node)
        if flow == "migration" and not {"candidate-frozen", "planned-window"}.issubset(node["requires"]):
            drift.append(node)
    if drift or basis not in answers:
        yield gap("candidate_digest_conflict", "placeOrder", *drift, row)


# Both comment endings resume visible text. An unfinished comment hides the remainder.
SUMMARY_COMMENT = re.compile(r"<!--.*?(?:--!?>|\Z)", re.DOTALL)


def citation_text(path, text):
    """Only the reader-facing section can support a summary, never the source table itself."""
    text = SUMMARY_COMMENT.sub("", text)
    text = re.sub(r"(?ms)^ {0,3}(\x60{3,}|~{3,})[^\n]*\n.*?(?:^ {0,3}\1[ \t]*$|\Z)", "", text)
    text = re.sub(r"(?m)^[ \t]*\|.*$", "", text)
    if path == projections.PROBLEMS:
        return "\n".join(line for line in text.splitlines() if "work/context.md" in line)
    if path == ORDER:
        return re.sub(r"(?s)\A---\n.*?\n---\n", "", text)
    summary = re.search(r"(?ms)^## ELI5\b.*?(?=^## |\Z)", text)
    return summary.group() if summary else ""


def cited_ids(text, answers):
    """Match complete IDs and bounded intervals without expanding user-supplied ranges."""
    pattern = (r"(?<![A-Za-z0-9_])OQ-(\d+)(?:\s*(?:〜|～|–|-|to)\s*(?:OQ-)?(\d+))?"
               r"((?:・\d+)*)(?![A-Za-z0-9_])")
    cited = set()
    for first, last, adjacent in re.findall(pattern, text):
        cited.update("OQ-" + n for n in adjacent.split("・") if len(n) == len(first))
        if not last:
            cited.add("OQ-" + first)
        elif len(first) == len(last):
            cited.update(q for q in answers if len(q) == len(first) + 3 and first <= q[3:] <= last)
    return cited & answers


def summary_checks(files, answers):
    shared = (("nexus-pause-policy", PAUSE), ("nexus-clock-extension", ec_recovery.CLOCK_EXTENSION))
    writes = (("nexus-order-retry", ORDER_RETRY), ("nexus-replay-identity", REPLAY_IDENTITY),
              ("nexus-resubmission", ec_recovery.RESUBMISSION), ("nexus-restart-control", ec_recovery.CONTROL))
    sources = {
        access.INFRA: ("infrastructure", access.INFRA, (*shared, ("nexus-registration-429", REGISTRATION_LIMIT),
                       ("nexus-private-route", ec_safeguards.ROUTE), ("nexus-clock", ec_recovery.CLOCK),
                       ("nexus-owner-action", ec_recovery.OWNER_ACTION))),
        milestones.GUIDE: ("deployment", milestones.GUIDE, (*shared, ("nexus-preflight", PREFLIGHT),
                           ("nexus-candidate", CANDIDATE), ("nexus-emergency", access.EMERGENCY),
                           ("nexus-rehearsal", ec_safeguards.REHEARSAL),
                           ("nexus-rehearsal-extension", ec_safeguards.REHEARSAL))),
        projections.PROBLEMS: ("problem", API, (*writes, ("nexus-read-window", ec_recovery.READ_WINDOW))),
        ORDER: ("order", API, (*writes, ("nexus-payment-resolution", payment_evidence.RESOLUTION))),
    }
    for path, (name, source, tables) in sources.items():
        if path not in files:
            continue
        cited = cited_ids(citation_text(path, files[path]), answers)
        required = {}
        for tag, header in tables:
            for key, row in access.table(files, source, tag, header).items():
                if path == ORDER and key not in ("placeOrder", "writes"):
                    continue
                column = 1 if tag == "nexus-payment-resolution" else -1
                for basis in row["fields"][column].split(","):
                    if re.fullmatch(r"OQ-\d+", basis):
                        required.setdefault(basis, row)
        for basis in sorted(required.keys() - cited):
            yield gap(name + "_basis_missing", basis, dict(path=path), required[basis])


def diagram_lines(plan):
    """Reduce labeled flowchart edges and chains to the simple form read by roadmap.edges."""
    solid, dotted = "-->", "-.->"
    for line in plan.splitlines():
        line = line.partition("%%")[0]
        if solid not in line and dotted not in line:
            yield line
            continue
        bare = re.sub(r'\["[^"]*"\]|\|[^|]*\|', "", line)
        chain = bare.rstrip().rstrip(";").replace(dotted, solid)
        nodes = [node.strip() for node in chain.split(solid)]
        for source, dest in zip(nodes, nodes[1:]):
            yield f"{source} {solid} {dest}"


def preflight_dependencies(files):
    """Follow prerequisites in the improvement diagram as well as migration milestones."""
    plan = files.get(PLAN, "")
    policy = access.table(files, PLAN, "nexus-preflight", PREFLIGHT).get("placeOrder")
    if not policy or policy["fields"][0] != "isolated":
        return
    targets = {"IMP05", "PRE-AUTH"}
    for row in access.table(files, PLAN, "nexus-auth-sequence", SEQUENCE).values():
        targets.add(row["fields"][0])
    blocked = {"IMP02", "IMP04", "IMP12", "Registration", "Replay", "Freeze", "T-03", "T-03A",
               "T-05", "T-06", "T-12", "legacy-closed", "application-hardened", "deploy-clearance"}
    reverse = {}
    for source, _, dest in roadmap.edges("\n".join(diagram_lines(plan))):
        reverse.setdefault(dest, set()).add(source)
    prerequisites = set().union(*(roadmap.reachable(reverse, target) for target in targets))
    for dependency in sorted(blocked & prerequisites):
        yield gap("preflight_dependency_conflict", dependency, policy)


def preflight_checks(files, answers):
    paths = (milestones.MIGRATION, milestones.GUIDE, API, SECURITY)
    cutover = milestones.cutovers(files).get("placeOrder", {})
    nodes, providers = milestones.parse(files)
    yield from candidate_checks(files, answers, nodes, providers, paths)
    yield from preflight_dependencies(files)
    yield from summary_checks(files, answers)
    paths = (*paths, PLAN)
    if cutover.get("closed") != "legacy-closed" and not any("nexus-preflight" in files.get(p, "") for p in paths):
        return
    policy = access.table(files, API, "nexus-preflight", PREFLIGHT).get("placeOrder")
    basis = policy["fields"][-1] if policy else ""
    drift = mirrors(files, paths, "nexus-preflight", PREFLIGHT, "placeOrder", [
        "isolated", "same-digest", "separate-durations", "business-and-operations", "remaining-budget", basis])
    if cutover.get("closed") != "legacy-closed" or cutover.get("deployed") != "application-hardened":
        drift.append(cutover or dict(path=milestones.MIGRATION))
    target_gates = {"legacy-closed", "application-hardened", "member-link-gate", "auth-cutover-gate",
                    "series-ready", "series-verified", "order-v2-gate", cutover.get("verified")}
    for output, needs in PREFLIGHT_INPUTS.items():
        provider = providers.get(("migration", output))
        start = nodes.get(("migration", provider[1], "start")) if provider else None
        if not start or not needs.issubset(start["requires"]):
            drift.append(start or dict(path=milestones.MIGRATION))
            continue
        if output in ("legacy-closed", "application-hardened"):
            continue
        blocked = target_gates.copy()
        if output == "pre-auth-verified":
            blocked.add("deploy-clearance")
        if not isolated_from(provider, blocked, nodes, providers):
            drift.append(start)
    if drift or basis not in answers:
        yield gap("preflight_conflict", "placeOrder", *drift, policy)


def pause_checks(files, answers):
    plans = (milestones.MIGRATION, SECURITY, milestones.GUIDE)
    emergency = [access.table(files, p, "nexus-emergency", access.EMERGENCY).get("placeOrder") for p in plans]
    paths = (API, *plans, access.INFRA)
    if not any(emergency) and not any("nexus-pause-policy" in files.get(p, "") for p in paths):
        return
    policy = access.table(files, API, "nexus-pause-policy", PAUSE).get("POST /api/products")
    basis = policy["fields"][-1] if policy else ""
    expected = ["404", "401,403", "503", "approved-ingress-503", "no-auto-retry", basis]
    drift = mirrors(files, paths, "nexus-pause-policy", PAUSE, "POST /api/products", expected)
    if drift or basis not in answers or any(not row or row["fields"][-2] != "pause-first" for row in emergency):
        yield gap("pause_policy_conflict", "placeOrder", *drift, *emergency)


def admission_checks(files, policy, answers, loc):
    active = ["PENDING", "IN_PROGRESS", "UNKNOWN"]
    priority = ["rate", "replay", "occupancy", "duplicate", "capacity"]
    limits = [policy.get(k) for k in ("capacity", "perPrincipal", "perSource", "attemptLimit", "reissuesPerMember")]
    bases = [policy.get(k) for k in ("basis", "priorityBasis", "reissueBasis")]
    expected = [",".join(active), *map(str, limits), *bases]
    drift = mirrors(files, (API, DATA, SECURITY, PLAN, MEMBER), "nexus-admission", ADMISSION, "registerMember", expected)
    if STM in files:
        try:
            valid = machine_matches(json.loads(files[STM]), policy)
        except (ValueError, RecursionError):
            valid = False
        if not valid:
            drift.append(dict(path=STM))
    if (drift or any(type(v) is not int for v in limits) or limits != [5, 1, 2, 3, 1]
            or policy.get("active") != active or policy.get("precedence") != priority
            or policy.get("occupancyRetry") is not False or policy.get("terminal") != "manual-review"
            or policy.get("limit") != 429 or policy.get("full") != 503
            or any(not isinstance(k, str) or k not in answers for k in bases)):
        yield gap("admission_conflict", "registerMember", loc, *drift)


def machine_matches(document, policy):
    """A per-chain cap would let an operator restart the allowance with the next ticket."""
    if not isinstance(document, dict) or not isinstance(document.get("machines"), list):
        return False
    machines = [m for m in document["machines"] if isinstance(m, dict) and isinstance(m.get("creation"), dict)
                and m["creation"].get("initial") == "registerMember"]
    if len(machines) != 1:
        return False
    limits = machines[0].get("limits")
    pairs = {"capacity": "capacity", "attempts": "attemptLimit", "perPrincipal": "perPrincipal",
             "perSource": "perSource", "reissuesPerMember": "reissuesPerMember"}
    return (isinstance(limits, dict) and "reissuesPerChain" not in limits and limits.get("unknown") == "hold"
            and limits.get("terminalFailure") == policy.get("terminal")
            and limits.get("activeStates") == policy.get("active")
            and all(type(limits.get(k)) is int and limits[k] == policy.get(field) for k, field in pairs.items()))


def no_retry_example(doc, spec, status, name, reason):
    response = contract_semantics.local(doc, spec.get("responses", {}).get(status, {}))
    for key, header in response.get("headers", {}).items():
        if key.casefold() == "retry-after" and contract_semantics.local(doc, header).get("required", False):
            return False
    examples = response.get("content", {}).get("application/problem+json", {}).get("examples", {})
    body = contract_semantics.local(doc, examples.get(name, {})).get("value")
    return (isinstance(body, dict) and body.get("status") == int(status)
            and str(body.get("type")).endswith("/" + reason) and "retry_after_ms" not in body)


def reply_checks(doc, spec, op, loc):
    if "x-replay-store" not in spec:
        return
    cases = [("503", "planned-or-emergency-pause", "service-unavailable")]
    if op == "registerMember":
        if not projections.registration_hints(doc, spec):
            yield gap("registration_hint_conflict", op, loc)
        cases.extend([("429", "occupancy", "rate-limit-exceeded"),
                      ("503", "grant-capacity", "service-unavailable")])
    if any(not no_retry_example(doc, spec, *case) for case in cases):
        yield gap("retry_hint_conflict", op, loc)


def generation_matches(doc, spec, loc, policy):
    header = payment_evidence.request_headers(doc, spec, loc).get("idempotency-key", {})
    schema = contract_semantics.local(doc, header.get("schema", {}))
    length = policy.get("generationMaxLength")
    return (type(length) is int and 1 <= length <= 64 and header.get("required") is True
            and schema.get("type") == "string" and schema.get("maxLength") == length + 129
            and schema.get("pattern") == rf"^[A-Za-z0-9_-]{{1,{length}}}\.[A-Za-z0-9_-]{{16,128}}$"
            and policy.get("generationMaxDays") == 30 and policy.get("neverReuseGeneration") is True
            and policy.get("retainUntil") == ["generation-closed", "last-response-expired"]
            and policy.get("unresolved") == "hold" and policy.get("selector") == SELECTOR
            and policy.get("expiredStatus") == 404 and policy.get("pausedRetry") is False)


def catalog_matches(op, doc, spec, policy, answers):
    basis = policy.get("basis")
    if not isinstance(basis, str) or basis not in answers:
        return False
    if op == "createProduct":
        return (policy.get("match") == "exact-name" and policy.get("includeInactive") is True
                and policy.get("storage") == "replay-and-forward")
    conflict = contract_semantics.local(doc, spec.get("responses", {}).get("409", {}))
    examples = conflict.get("content", {}).get("application/problem+json", {}).get("examples", {})
    return (policy.get("match") == "ledger-missing" and policy.get("allowInactive") is True
            and "state-conflict" not in examples
            and not payment_evidence.problem_example(doc, spec, "409", "state-conflict"))


def payment_sequence(text, limit):
    blocks = re.findall(r"(?ms)^```mermaid\s+sequenceDiagram\b(.+?)^```", text)
    matches = [b for b in blocks if re.search(r"(?m)^\s*%% nexus-replay placeOrder\s*$", b)]
    if len(matches) != 1 or type(limit) is not int:
        return False
    messages = [s.strip() for s in matches[0].splitlines() if not s.strip().startswith("%%")]
    ordered = iter(messages)
    for token in ("Idempotency-Intent: submit", "400 invalid-request", "Idempotency-Intent: lookup",
                  "read-only", f"elapsed > {limit}ms", "503 payment-not-started", "->>PAY:"):
        line = next((s for s in ordered if token in s), None)
        if not line or ("Intent: lookup" in token and "Idempotency-Lookup-Only: true" not in line):
            return False
    return sum("->>PAY:" in line and "charge" in line for line in messages) == 1


def extension(spec, key):
    value = spec.get("x-nexus-" + key)
    return value if isinstance(value, dict) else {}


def exposed_actions(parsed, actions):
    """Keep private commands out of both operation IDs and aggregate command aliases."""
    for op, loc, _, spec in parsed:
        commands = spec.get("x-nexus-commands")
        if op in actions or (isinstance(commands, list) and any(
                isinstance(c, dict) and isinstance(c.get("command"), str) and c["command"] in actions
                for c in commands)):
            yield gap("private_action_conflict", op, loc)


def staff_checks(files, parsed, answers):
    paths = (API, SECURITY)
    actions = PRIVATE | CONFIRMATIONS
    yield from exposed_actions(parsed, actions)
    history_paths = (*paths, DATA)
    extended = any("nexus-staff-history" in files.get(p, "") or
                   any(name in files.get(p, "") for name in CONFIRMATIONS) for p in history_paths)
    if not extended and not any(tag in files.get(p, "") for p in paths
                                for tag in ("nexus-operator", "nexus-staff", "nexus-private-action")):
        return
    row = access.table(files, API, "nexus-staff", STAFF).get("workbox")
    basis = row["fields"][-1] if row else ""
    policy = ["staff-issuer", "staff-audience", "open-and-execute", "deny", "operations", "security",
              "independent-admin", "distinct-staff-id", basis]
    drift = mirrors(files, paths, "nexus-staff", STAFF, "workbox", policy)
    if drift or basis not in answers:
        yield gap("staff_policy_conflict", "workbox", *drift, row)
    required = actions if extended else PRIVATE
    approval_basis = ""
    if extended:
        approval = access.table(files, API, "nexus-private-action", ACTION).get("approveMismatch")
        approval_basis = approval["fields"][-1] if approval else ""
        history = access.table(files, API, "nexus-staff-history", STAFF_HISTORY).get("workbox")
        history_basis = history["fields"][-1] if history else ""
        drift = mirrors(files, history_paths, "nexus-staff-history", STAFF_HISTORY, "workbox",
                        ["90", "closed-or-revoked", "hold", "member-lifetime", "once", history_basis])
        if drift or history_basis not in answers or history_basis in (basis, approval_basis):
            yield gap("staff_history_conflict", "workbox", *drift, history)
    # Grant transitions have their own manifest. These privileges must never become HTTP commands.
    for path in paths:
        rows = access.table(files, path, "nexus-private-action", ACTION)
        for name in sorted(set(rows) | set(required)):
            record = rows.get(name)
            approval = name in CONFIRMATIONS or name == "closeMismatch"
            decision = approval_basis if extended and approval else basis
            if (not record or name not in required or decision not in answers
                    or (name in CONFIRMATIONS and decision == basis)
                    or record["fields"] != ["private-workbox", *required[name], "audit", decision]):
                yield gap("private_action_conflict", name, record or dict(path=path))


def registration_metrics(files, answers):
    paths = (API, DATA, SECURITY, access.INFRA, projections.PROBLEMS)
    tag = "nexus-registration-429"
    if not any(tag in files.get(path, "") for path in paths):
        return
    row = access.table(files, API, tag, REGISTRATION_LIMIT).get("registerMember")
    basis = row["fields"][-1] if row else ""
    drift = mirrors(files, paths, tag, REGISTRATION_LIMIT, "registerMember",
                    ["rate-limit-exceeded", "rate-only", "rate,occupancy", "internal", "cause-only", basis])
    if drift or basis not in answers:
        yield gap("registration_metrics_conflict", "registerMember", *drift, row)


def retention_checks(files, answers):
    """Keep the staff-history, custody and progress decisions independently traceable."""
    records = access.table(files, DATA, "nexus-retention", RETENTION)
    history = access.table(files, DATA, "nexus-staff-history", STAFF_HISTORY).get("workbox")
    if not records and not (history and projections.AGG in files):
        return
    yield from projections.staff_audit_checks(files, records)
    yield from projections.catalog_owners(files, ARCHITECTURE, records)
    basis = history["fields"][-1] if history else ""
    expected = {
        "approval_history": ["workbox", "audit", "caseId,action,referenceId", "case-closed", "90-days", "hold", "review"],
        "staff_role_history": ["staff", "audit", "changeId,stage", "revoked", "90-days", "hold", "review"],
        "no_effect_confirmations": ["common", "business", "requestId,operationId", "confirmed",
                                    "dedup-required", "hold", "retain"],
    }
    for store, (owner, key, start, _, _) in BUSINESS_RECORDS.items():
        duration = "member-lifetime" if store == "reissue_markers" else "dedup-required"
        expected[store] = [owner, "business", key, start, duration, "hold", "retain"]

    def decision(record):
        return records[record]["fields"][-1] if record in records else ""

    bases = {}
    if "grant_tasks" in records:
        expected["grant_tasks"] = ec_recovery.TICKET
        bases["grant_tasks"] = decision("grant_tasks")
    # Older snapshots have only the original staff retention decision.
    if any(decision(n) != basis for n in ("approval_history", "staff_role_history")):
        custody = decision("approval_history")
        expected["approval_history"][0] = "common"
        expected["staff_role_history"] = ["staff-registry", "audit", "changeId,stage", "closed-or-revoked",
                                          "90-days", "hold", "review"]
        bases.update(approval_history=custody, staff_role_history=custody)
    if records.keys() & {"abort_marker", "reconciliation-log"} or "abort_marker" in files.get(ARCHITECTURE, ""):
        progress = decision("abort_marker")
        expected["abort_marker"] = ["common", "business", "attemptId", "aborted",
                                    "generation-closed-and-last-response-expired", "hold", "review"]
        expected["reconciliation-log"] = ["common", "audit", "attemptId,sequence", "case-closed",
                                          "90-days", "hold", "review"]
        if progress in (basis, bases.get("approval_history")):
            progress = ""
        bases.update({"abort_marker": progress, "reconciliation-log": progress})
    for store in sorted(records.keys() | expected.keys()):
        row = records.get(store)
        source = bases.get(store, basis)
        if not row or store not in expected or source not in answers or row["fields"] != [*expected[store], source]:
            yield gap("retention_conflict", store, row or dict(path=DATA), history)
    try:
        models = json.loads(files.get(projections.AGG, "{}")).get("aggregates", [])
        for store, (owner, key, _, writer, entity) in BUSINESS_RECORDS.items():
            model, = [m for m in models if m["name"] == owner]
            if owner == "Payment" and "attempt_store" in model:
                members = model["attempt_store"]["records"]
                commands = model["attempt_store"]["procedures"]
            else:
                members, commands = model["members"], model["commands"]
            member, = [m for m in members if m["name"] == entity]
            writers = [c["name"] for c in commands if c.get("writes_record") == entity]
            if (writers != [writer] or member["kind"] != "entity" or member.get("storage") != store
                    or member.get("identity") != key):
                yield gap("record_owner_conflict", writer, dict(path=projections.AGG), records.get(store))
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        yield gap("record_owner_conflict", "workbox", dict(path=projections.AGG))


def opening_dependencies(files):
    """A declaration on the operation alone cannot establish a working migration gate."""
    if "nexus-need" in files.get(API, "") or milestones.MIGRATION in files:
        needs = access.table(files, API, "nexus-need", milestones.NEED, keys=4)
        for step, event, required in (("T-08", "start", {"series-verified"}),
                                      ("OPEN-ADMIN", "open", {"series-verified", "admin-approval"})):
            row = needs.get(("createProduct", "migration", step, event))
            if not row or not required.issubset(row["fields"][0].split(",")):
                yield row or dict(path=API)
    if milestones.MIGRATION in files:
        steps = [(line, fields) for line, fields in milestones.rows(
            files, milestones.MIGRATION, "nexus-step", milestones.HEADER) if fields[0] == "migration"]
        providers = [(line, fields) for line, fields in steps if "series-verified" in fields[4].split(",")]
        if len(providers) != 1 or providers[0][1][1:3] != ["T-REG", "pass"]:
            yield dict(path=milestones.MIGRATION, line=providers[0][0] if providers else None)
        for line, fields in steps:
            if fields[1:3] == ["AP-ADMIN", "start"] and "series-verified" not in fields[5].split(","):
                yield dict(path=milestones.MIGRATION, line=line)


def closure_checks(files, order_loc, order, present, compare):
    """Compare the ownership decision independently of the dual confirmation policy."""
    settlement = extension(order, "settlement")
    contracts = (API, DATA, SECURITY, PAYMENT)
    owners = (*contracts, ARCHITECTURE)
    if present("nexus-attempt-store", owners) or '"attempt_store"' in files.get(projections.AGG, ""):
        basis, drift = compare(owners, "nexus-attempt-store", ATTEMPT_STORE, "closeMismatch", [
            "attemptId", "independent", "no-success-row", "lock-approval", "distinct-staff-id", "insert-once", "hold"])
        drift.extend(mirrors(files, owners, "nexus-close-replay", ("command", *CLOSE_REPLAY, "basis"),
                             "closeMismatch", [*CLOSE_REPLAY.values(), basis]))
        try:
            models = json.loads(files.get(projections.AGG, "{}"))["aggregates"]
            payment, = [model for model in models if model["name"] == "Payment"]
            valid = independent_attempt_store(payment, basis)
        except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
            valid = False
        if not valid:
            drift.append(dict(path=projections.AGG))
        if drift:
            yield gap("attempt_store_conflict", "closeMismatch", *drift)
    mismatch_required = present("nexus-mismatch", contracts) or "x-nexus-settlement" in order
    split = (present("nexus-close-owner", owners) or present(TERMINAL, owners) or
             (mismatch_required and "approveMismatch" in access.table(files, API, "nexus-private-action", ACTION)))
    record = TERMINAL if split else "reconciliation-log"
    if split:
        _, drift = compare(owners, "nexus-close-owner", CLOSE_OWNER, "closeMismatch", [
            "common", "reconciliation-log", "payment", PAYMENT_RECORDS["MismatchApproval"], TERMINAL, "attemptId",
            "attemptId", "payment-read-only"])
        if drift:
            yield gap("close_owner_conflict", "closeMismatch", *drift)
    if mismatch_required or split:
        _, drift = compare(contracts, "nexus-mismatch", MISMATCH, "placeOrder", [
            "closeMismatch", "operator", "independent", "provider-only", record, "CLOSED_MISMATCH",
            "forbidden", "hold"])
        if drift:
            yield gap("mismatch_closure_conflict", "placeOrder", *drift)
    if present("nexus-close-record", contracts) or mismatch_required or split:
        basis, drift = compare(contracts, "nexus-close-record", CLOSE_RECORD, "closeMismatch", [
            record, "attemptId", "operatorRef,approverRef,confirmedAt,evidenceRef,reason,state",
            "CLOSED_MISMATCH", "once"])
        mismatch = access.table(files, API, "nexus-mismatch", MISMATCH).get("placeOrder")
        if mismatch and mismatch["fields"][-1] != basis:
            drift.append(mismatch)
        if drift or (settlement and settlement.get("mismatchBasis") != basis):
            yield gap("close_record_conflict", "closeMismatch", order_loc, *drift)


def policy_checks(files, parsed, answers):
    """Check the complete mirror even if the last copy was removed but its source contract survives."""
    operations = {op: (loc, spec) for op, loc, _, spec in parsed}
    order_loc, order = operations.get("placeOrder", (None, {}))
    create_loc, create = operations.get("createProduct", (None, {}))
    common = (API, DATA, SECURITY)

    def present(tag, paths):
        return any(tag in files.get(p, "") for p in paths)

    def compare(paths, tag, header, key, values):
        row = access.table(files, API, tag, header).get(key)
        basis = row["fields"][-1] if row else ""
        drift = mirrors(files, paths, tag, header, key, [*values, basis])
        if not drift and basis not in answers:
            drift.append(row)
        return basis, drift

    yield from closure_checks(files, order_loc, order, present, compare)

    writes = [(loc, extension(s, "key-expiry")) for _, loc, _, s in parsed
              if "x-replay-store" in s or "x-nexus-key-expiry" in s]
    if writes or present("nexus-replay-identity", (*common, PLAN)):
        basis, drift = compare((*common, PLAN), "nexus-replay-identity", REPLAY_IDENTITY, "writes", [
            ",".join(SELECTOR), "no-raw-key", "24", "30", "reject-retired", "hold"])
        drift.extend(loc for loc, policy in writes if policy.get("basis") != basis
                     or policy.get("responseHours") != 24 or policy.get("selector") != SELECTOR)
        if drift:
            yield gap("replay_identity_conflict", "writes", *drift)

    if extension(order, "settlement") or "x-nexus-order-retry" in order or present("nexus-order-retry", common):
        basis, drift = compare(common, "nexus-order-retry", ORDER_RETRY, "placeOrder", [
            "5000", "0", "manual-lookup", "1000", "hold", "confirmed-abort-only"])
        retry = extension(order, "order-retry")
        requirements = order.get("x-nexus-requirements")
        if (drift or not isinstance(requirements, list) or basis not in requirements
                or type(order.get("x-timeout-ms")) is not int or order["x-timeout-ms"] != 5000
                or type(order.get("x-max-retries")) is not int or order["x-max-retries"] != 0
                or type(retry.get("minLookupMs")) is not int or retry["minLookupMs"] != 1000
                or retry.get("basis") != basis or retry.get("after409") != "manual-lookup"
                or retry.get("newKey") != "confirmed-abort-only" or retry.get("unknown") != "hold"):
            yield gap("order_retry_conflict", "placeOrder", order_loc, *drift)

    paths = (API, SECURITY, PRODUCT, PLAN)
    if "x-nexus-conflict" in create or "x-nexus-admin-opening" in create or present("nexus-admin-opening", paths):
        stages = ["T-06", "T-08", "series-verified"]
        basis, drift = compare(paths, "nexus-admin-opening", ADMIN_OPENING, "createProduct", [
            ",".join(stages), "environment-operation", "legacy-only"])
        drift.extend(opening_dependencies(files))
        opening = extension(create, "admin-opening")
        requirements = create.get("x-nexus-requirements")
        if (drift or not isinstance(requirements, list) or basis not in requirements
                or opening.get("basis") != basis or opening.get("requires") != stages
                or opening.get("approval") != "environment-operation" or opening.get("preIdentityPause") != "legacy-only"):
            yield gap("admin_opening_conflict", "createProduct", create_loc, *drift)


def check(files, parsed):
    answers = access.answered_questions(files)
    yield from ec_safeguards.check(files, answers)
    yield from ec_recovery.check(files, parsed, answers)
    entries = projections.registry(files.get(projections.PROBLEMS, ""))
    yield from projections.grant_tables(files)
    yield from projections.no_effect_checks(files, answers)
    yield from staff_checks(files, parsed, answers)
    yield from registration_metrics(files, answers)
    yield from retention_checks(files, answers)
    yield from policy_checks(files, parsed, answers)
    yield from pause_checks(files, answers)
    yield from preflight_checks(files, answers)
    for op, loc, doc, spec in parsed:
        yield from projections.examples(entries, op, loc, doc, spec)
        yield from reply_checks(doc, spec, op, loc)
        expiry = extension(spec, "key-expiry")
        if "x-replay-store" in spec or "generationMaxDays" in expiry:
            if not generation_matches(doc, spec, loc, expiry):
                yield gap("generation_conflict", op, loc)
        if op == "registerMember" and ("x-nexus-admission" in spec or "x-replay-store" in spec):
            admission = extension(spec, "admission")
            yield from admission_checks(files, admission, answers, loc)
            yield from projections.admission_order(files, admission, answers, loc)
            yield from projections.occupancy_failure(files, spec, admission.get("priorityBasis"), answers, loc)
        if op in ("createProduct", "restockInventory") and ("x-nexus-conflict" in spec or "x-replay-store" in spec):
            conflict = extension(spec, "conflict")
            if op == "createProduct":
                yield from projections.name_cutover(files, conflict, answers, loc)
                if not projections.product_name(files, spec, conflict):
                    yield gap("product_name_conflict", op, loc, dict(path=API), dict(path=projections.AGG))
            if not catalog_matches(op, doc, spec, conflict, answers):
                yield gap("catalog_conflict", op, loc)
        if op == "placeOrder" and "x-nexus-settlement" in spec:
            if not payment_sequence(files.get(SECURITY, ""), extension(spec, "settlement").get("lastStartMs")):
                yield gap("payment_sequence_conflict", op, loc, dict(path=SECURITY))
