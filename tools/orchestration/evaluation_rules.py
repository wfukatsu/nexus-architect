"""Cross-check read inventories, decision summaries and independent rescoring evidence."""
import re

from access_rules import ACCESS, answered_questions, inventory, table
from adapters import require
from milestones import HEADER, MIGRATION, TOKEN, names, rows
from operation_contracts import API, SPECS

DATA = "reports/03_design/data-layer-design.md"
MAPPING = "reports/01_analysis/domain-code-mapping.md"
READS = ("count", "public", "owner", "admin", "authenticated", "internal")
SCORES = ("metric", "step", "baseline", "scorer", "reviewer", "result", "evidence")
METRICS = ("MMI", "DDD")
UNAVAILABLE = {"-", "none", "pending", "unknown", "unverified", "tbd", "self"}
OPEN = ("判断が必要な点", "ご判断いただくこと", "未決事項", "open questions", "decisions needed",
        "what you are asked to decide")
ADOPTED = ("採用した条件", "採用済みの条件", "adopted conditions", "accepted conditions")
DECISION_ID = re.compile(r"\b(?:OQ|ADR|RSK)-\d+\b", re.ASCII)
NO_DECISION = re.compile(r"^(?:なし|ありません|該当なし|(?:none|nothing)\b)", re.I)


def prompt(phase):
    if phase == "analyze":
        return (" In domain-code-mapping.md explicitly distinguish current code behavior from adopted "
                "target rules in the ELI5 summary. Under 'Adopted conditions' or 採用した条件 cite the "
                "answered OQ IDs and repeat each in its technical rule. When repeated items are relevant, "
                "describe whether grouping is required before reservation, which limits apply to input "
                "lines and grouped quantities, and whether replay compares the original input sequence. "
                "Do not infer target behavior from an undefined legacy rule. ")
    if phase == "design-data-layer":
        return (" In data-layer-design.md summarize the proposed HTTP GET/HEAD inventory in exactly "
                "one | nexus-reads | count | public | owner | admin | authenticated | internal | data "
                "row. Give a decimal count and comma-separated operation IDs or - in each list. "
                "The four role lists partition all reads; internal also lists all internal reads. "
                "Give each read an explicit nexus-check row. Omit duplicate prose counts or write "
                "'The following N rows' immediately above the read table naming all internal read IDs "
                "and explaining the role checks. ")
    if phase == "design-microservices":
        return (" Tie final verification in transformation-plan.md to independent MMI and DDD rescoring. "
                "Give one | nexus-rescore | metric | step | baseline | scorer | reviewer | result | evidence | "
                "row each for MMI and DDD. Use the same migration pass step ID for both. Baseline "
                "self, independent or unknown describes the original assessment. Use non-sensitive IDs "
                "for original scorer, independent reviewer and evidence, - when missing. Set result pending "
                "unless supplied a passed or failed result. Never count self-assessment as a rescore. ")
    if phase == "design-api":
        return (" In operation-contracts.md and problem-types.md separate 'Adopted conditions' "
                "(answered OQ IDs only) from 'Open questions' (unanswered OQ IDs only). Use these "
                "headings or 採用した条件 and 判断が必要な点. Give each outstanding question its own ID. ")
    return ""


def read_summary(files):
    found = list(rows(files, DATA, "nexus-reads", READS))
    if not found:
        return None
    line, (total, *values) = found[0]
    require(len(found) == 1 and re.fullmatch(r"[0-9]{1,9}", total), "invalid or duplicate nexus-reads")
    groups = {key: names(value) for key, value in zip(READS[1:], values)}
    internal = set(groups.pop("internal"))
    roles = {op: role for role, ops in groups.items() for op in ops}
    require(len(roles) == sum(map(len, groups.values())), "overlapping nexus-reads roles")
    return line, int(total), roles, internal


def scores(files):
    result = table(files, MIGRATION, "nexus-rescore", SCORES)
    require(result.keys() <= set(METRICS), "unknown nexus-rescore metric")
    return result


def require_plan(files, phase):
    if phase == "design-data-layer":
        require(read_summary(files), "missing nexus-reads")
    if phase == "design-microservices":
        require(len(scores(files)) == len(METRICS), "MMI and DDD nexus-rescore rows required")


def finding(kind, subject, path, line, *, blocking=True):
    return dict(topic="evaluation", kind=kind, severity="critical" if blocking else "major",
                operations=[subject], locations=[dict(path=path, line=line)])


def reads(files, parsed, summary):
    if not summary:
        return
    line, count, roles, internal = summary
    actual = {op for op, loc, _, _ in parsed if loc["method"] in ("get", "head")}
    access = inventory(files, API, "nexus-access", ACCESS)
    checks = table(files, DATA, "nexus-check", ("operationId", "identity", "credentials", "idempotency"))
    if count != len(roles) or count != len(actual):
        yield finding("read_count_conflict", "*", DATA, line)
    for op in sorted(actual | roles.keys() | internal):
        if op not in actual:
            yield finding("unknown_read", op, DATA, line)
        elif op not in roles:
            yield finding("missing_read", op, DATA, line)
        else:
            if op not in checks:
                yield finding("missing_read_check", op, DATA, line)
            if op not in access or roles[op] != access[op]["fields"][0]:
                yield finding("read_role_conflict", op, DATA, line)
            if op in access and (op in internal) != (access[op]["fields"][1] == "internal"):
                yield finding("read_listener_conflict", op, DATA, line)
    yield from read_prose(files[DATA], count, internal)


def read_prose(report, count, internal):
    """Check only a count immediately introducing an operation table."""
    preceding = None
    for number, text in enumerate(report.splitlines(), 1):
        if not text.strip():
            continue
        if preceding and re.match(r"\s*\|?\s*nexus-check\s*\|\s*operationId\s*\|", text):
            n, prose, value = preceding
            if value != count:
                yield finding("read_count_conflict", "*", DATA, n)
            for op in sorted(internal.difference(re.findall(TOKEN, prose))):
                yield finding("internal_read_omitted", op, DATA, n)
        match = re.search(r"次の\s*(\d{1,9})\s*行|(?:following|next)\s+(\d{1,9})\s+rows\b", text, re.I)
        preceding = (number, text, int(match[1] or match[2])) if match else None


def rescoring(files):
    claims = scores(files)
    if not claims:
        return
    passes = {fields[1]: names(fields[4]) for _, fields in rows(files, MIGRATION, "nexus-step", HEADER)
              if fields[0] == "migration" and fields[2] == "pass"}
    final = {step for step, outputs in passes.items() if "final-verification" in outputs}
    steps = {claim["fields"][0] for claim in claims.values()}
    for metric in METRICS:
        if metric not in claims:
            yield finding("missing_rescore", metric, MIGRATION, None)
            continue
        claim = claims[metric]
        step, baseline, scorer, reviewer, result, evidence = claim["fields"]
        if step not in (final or passes) or (not final and len(steps) != 1):
            kind = "rescore_step_conflict"
        elif result == "pending":
            kind = "rescore_pending"
        elif result == "failed":
            kind = "rescore_failed"
        elif (result != "passed" or baseline not in ("self", "independent")
              or scorer.casefold() == reviewer.casefold()
              or any(not re.fullmatch(TOKEN, v) or v.casefold() in UNAVAILABLE for v in (scorer, reviewer, evidence))):
            kind = "invalid_rescore"
        else:
            # A document can reference a result. Independent review still verifies the reference.
            kind = "rescore_unverified"
        yield finding(kind, metric, MIGRATION, claim["line"], blocking=kind != "rescore_unverified")


def decision_report(path, report, known, answered, current):
    """Trace adopted mapping decisions into the body without guessing rules from free text."""
    adopted, summary = None, False
    references = {}
    for line, text in enumerate(report.splitlines(), 1):
        if path == MAPPING and text.startswith("## "):
            summary = text.startswith("## ELI5")
        if not summary and references:
            for qid in DECISION_ID.findall(text):
                references.pop(qid, None)
        if text.startswith(("#", "**")):
            heading = text.strip("#* ：:").casefold()
            adopted = True if heading.endswith(ADOPTED) else False if heading in OPEN else None
        elif adopted is not None and (bullet := re.match(r"^\s*[-*]\s+(.+)", text)):
            ids = DECISION_ID.findall(bullet[1])
            if current and not ids and not NO_DECISION.match(bullet[1]):
                yield finding("missing_decision_id", "*", path, line)
            for qid in ids:
                if qid in known and (qid in answered) != adopted:
                    yield finding("decision_heading_conflict", qid, path, line)
                elif summary and adopted and qid in answered:
                    references[qid] = line
    for qid, line in references.items():
        yield finding("mapping_decision_missing", qid, path, line, blocking=False)


def decisions(files, *, current):
    ledger = files.get("work/context.md", "")
    known = set(re.findall(r"^\s*\|\s*(OQ-\d+)\s*\|", ledger, re.M))
    if not known:
        return
    answered = answered_questions(files)
    for path in (API, SPECS + "problem-types.md", MAPPING):
        yield from decision_report(path, files.get(path, ""), known, answered, current)


def check(files, parsed):
    summary = read_summary(files)
    return [*reads(files, parsed, summary), *rescoring(files), *decisions(files, current=summary is not None)]
