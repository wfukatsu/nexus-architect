"""Cross-check the design decisions used for implementation."""
import re
from decimal import Decimal

import milestones
import contract_semantics
import operation_contracts
import recovery
import access_rules
import history_contracts
import release_evidence
import roadmap
import transaction_rules
import api_requirements
import evaluation_rules
import ec_contracts
import question_evidence

DATA = "reports/03_design/data-layer-design.md"
API = operation_contracts.API
SECURITY = "reports/08_infrastructure/security-design.md"
DOCUMENTS = (DATA, API, SECURITY)
PHASES = ("design-data-layer", "design-api", "design-security")
TOPICS = ("identity", "credentials", "idempotency")
MIGRATION = milestones.MIGRATION
INFRA = "reports/08_infrastructure/infrastructure-architecture.md"
PROBLEMS = "reports/03_design/api-specifications/problem-types.md"
POLICY_FILES = dict(zip(("design-microservices", *PHASES), (MIGRATION, *DOCUMENTS)))
POLICY_FILES["design-infrastructure"] = INFRA
REPLAY_CODES = {"replay-mismatch-status": "422", "replay-inflight-status": "409"}
RATE_FILES = (API, SECURITY, INFRA)
REGISTRATION = "registration-rate-key"
AUTHENTICATED = "authenticated-rate-key"
POLICIES = {
    "interim-admin": ((MIGRATION, API, SECURITY), ("deny", "allow"),
                      "access before the new administrator role can be verified"),
    "other-principal-key": (DOCUMENTS, ("independent", "reject"),
                            "a different authenticated principal using the same key text on their own resource"),
    "parallel-replay": (DOCUMENTS, ("wait", "conflict", "bounded-wait"),
                        "same principal and key in flight: wait for completion, immediate conflict, "
                        "or wait and return a conflict only on a key-specific timeout"),
    "replay-mismatch-status": (DOCUMENTS, ("422", "409"),
                               "public HTTP response to the same key with different content, "
                               "422 idempotency-key-reuse under the API error standard"),
    "replay-inflight-status": (DOCUMENTS, ("409", "422"),
                               "public HTTP response to an outstanding same-key request, "
                               "409 idempotency-key-in-flight, none if no such response"),
    "rate-limit-location": ((SECURITY, INFRA), ("gateway", "application", "both"),
                            "where the shared rate limit is enforced, including diagrams"),
    "availability-budget": ((INFRA,), (),
                            "production availability percent/window days/RTO minutes as three "
                            "numbers e.g. 99.9/30/60. Use unknown if the window is unspecified. "
                            "Compare recovery time with the allowed downtime for that window"),
    REGISTRATION: (RATE_FILES, ("source", "principal", "both"),
                   "count registration by sender, verified subject or both"),
    AUTHENTICATED: (RATE_FILES, ("source", "principal", "both", "principal-except-registration"),
                    "count authenticated requests, including registration unless explicitly exempted"),
    "counter-unavailable-status": (RATE_FILES, ("503", "429", "allow"),
                                   "response before business processing when the shared counter is unavailable"),
    "rate-exceeded-status": (RATE_FILES, ("429", "503"),
                             "response when a working counter reports quota exhaustion"),
}


def policy_prompt(phase):
    guidance = "".join(module.prompt(phase) for module in
                       (access_rules, history_contracts, transaction_rules, release_evidence, roadmap,
                        api_requirements, evaluation_rules, question_evidence, ec_contracts))
    path = POLICY_FILES.get(phase)
    if phase in ("design-security", "design-infrastructure"):
        guidance += (" For each x-nexus-listener declaration draw one simple Mermaid edge "
                     "Operator -->|operationId| Closed (substitute actual operation ID and Closed, Public or "
                     "Internal matching the approved listener). An unapproved route must stay Closed. ")
    if not path:
        return guidance
    topics = {key: (options, meaning) for key, (paths, options, meaning) in POLICIES.items() if path in paths}
    items = [f"{key} ({meaning})" + (": " + " / ".join(options) if options else "")
             for key, (options, meaning) in topics.items()]
    return (f" In {path} include a Markdown table with header | nexus-policy | topic | value |. "
            f"Only these topics are allowed in this table: {', '.join(topics)}. "
            "Write exactly one nexus-policy row for each listed topic with one literal value. "
            "Keep any other constraints in the prose, including policies from upstream reports. "
            "Use none only if inapplicable and unknown for an unresolved choice. "
            "Match the prose, test expectations and accepted answers. Until administrator access "
            "is verifiable keep privileged operations closed. Do not assert acceptance of a default. "
            "Describe approved answers within their scope. They do not confer design approval, "
            "deployment approval or permission to reopen traffic. Label the design as a proposal. "
            "Use 'Adopted conditions' or 採用した条件 in headings too, separate from outstanding checks. "
            + ". ".join(items) + ". "
            + ("Mark registration writes x-nexus-registration: true in OpenAPI, and specify their security. "
               if phase == "design-api" else "")
            + milestones.prompt(phase) + recovery.prompt(phase) + contract_semantics.prompt(phase) + guidance)


def require_plan(files, phase):
    """Require current declarations when producing new reports, not while reading old snapshots."""
    access_rules.require_plan(files, phase)
    release_evidence.require_plan(files, phase)
    roadmap.require_plan(files, phase)
    api_requirements.require_plan(files, phase)
    evaluation_rules.require_plan(files, phase)
    question_evidence.require_plan(files, phase)


def valid_budget(value):
    if not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,9})?/[0-9]{1,4}/[0-9]{1,9}(?:\.[0-9]{1,9})?", value):
        return False
    percent, days, _ = map(Decimal, value.split("/"))
    return 0 < percent <= 100 and days > 0


def downtime_budget(value):
    percent, days, minutes = map(Decimal, value.split("/"))
    return days * 1440 * (100 - percent) / 100, minutes


def budget_risk(value, locations):
    # A single recovery at its upper bound could consume the whole budget.
    # This does not establish that an outage occurred or the SLO was breached.
    budget, minutes = downtime_budget(value)
    if minutes > budget:
        return dict(finding("availability-budget", "risk", ["*"], locations, False),
                    budget_minutes=format(budget.normalize(), "f"), rto_minutes=str(minutes))
    return None


def rehearsed_limits(files, plans, value):
    rehearsals = access_rules.table(files, MIGRATION, "nexus-outage", milestones.OUTAGE)
    answers = access_rules.answered_questions(files)
    for op, record in rehearsals.items():
        scope, used, stop, recovery_time, basis = record["fields"]
        loc = dict(path=MIGRATION, line=record["line"])
        if scope not in ("ingress-only", "none"):
            yield finding("cutover-downtime", "unsafe_early_closure", [op], [loc], True)
        limit = plans.get(op, {}).get("limit", "unknown")
        if basis not in answers and limit != "unknown":
            yield finding("cutover-downtime", "unapproved_limit", [op], [loc], True)
        if not valid_budget(value) or not all(re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,9})?", v)
                                              for v in (used, stop, recovery_time, limit)):
            yield finding("cutover-downtime", "outage_unmeasured", [op], [loc], True)
        elif (Decimal(used) + Decimal(limit) > downtime_budget(value)[0]
              or Decimal(stop) + Decimal(recovery_time) > Decimal(limit)):
            yield finding("cutover-downtime", "outage_exceeds_budget", [op], [loc], True)


def cutover_limits(files, policy):
    """Compare an approved interruption bound separately from incident recovery time."""
    location = policy["availability-budget"].get(INFRA)
    value = location["value"] if location else "unknown"
    plans = milestones.cutovers(files)
    yield from rehearsed_limits(files, plans, value)
    if valid_budget(value) and milestones.GUIDE in files and not milestones.rollouts(files):
        yield finding("milestones", "unverified_rollout", ["initial", "update"],
                      [dict(path=milestones.GUIDE, line=None), location], True)
    if not plans:
        # Historical plans may expose a closure without a bound. Do not assume zero downtime.
        for line, fields in milestones.rows(files, MIGRATION, "nexus-step", milestones.HEADER):
            if fields[2] == "pass" and "legacy-closed" in milestones.names(fields[4]):
                yield finding("cutover-downtime", "unverified_limit", [fields[1]],
                              [dict(path=MIGRATION, line=line)], True)
        return
    for op, row in plans.items():
        if op == "none":
            continue
        locations = [row, location or dict(path=INFRA, line=None)]
        if row["limit"] == "unknown" or not valid_budget(value):
            yield finding("cutover-downtime", "unverified_limit", [op], locations, True)
            continue
        budget, _ = downtime_budget(value)
        if Decimal(row["limit"]) > budget:
            yield dict(finding("cutover-downtime", "risk", [op], locations, False),
                       budget_minutes=format(budget.normalize(), "f"), max_minutes=row["limit"])


def rate_answers(text):
    """Recognize the approved sample's complete statements, never fragments of alternatives."""
    suffix = "公開・内部APIとも本文は64 KiBまでをサンプルの検証値とし、超過時は処理前に413で拒否する。"
    text = text.removesuffix(suffix)
    if re.fullmatch(
            r"流量制限と確認済み仮主体・主体別の冪等キーを採用する。入口で認証後に主体別、匿名時は送信元別に計数する。"
            r"登録を主体別ルールの例外と定め、全台合計で送信元別に毎分5回とする。"
            r"OQ-\d+・\d+の登録専用条件を維持し、OQ-\d+の範囲を他の保護操作に絞る。"
            r"通常超過は429、計数不能は処理前に503として停止時間に含める。", text):
        return {REGISTRATION: "source", AUTHENTICATED: "principal-except-registration",
                "counter-unavailable-status": "503", "rate-exceeded-status": "429"}
    if text == ("全台共通カウンターが使えない場合は対象要求を業務処理前に503で止め、"
                "可用性の停止時間に含める。通常の上限超過は429と Retry-After で返す。"):
        return {"counter-unavailable-status": "503", "rate-exceeded-status": "429"}
    quota = r"毎分[1-9][0-9]*回"
    registration = rf"登録は(送信元別|主体別){quota}"
    match = re.fullmatch(registration + "。", text) or re.fullmatch(
        r"(?:OQ-\d+ の保存版を採用する。照会1秒、登録・商品登録・在庫設定2秒、注文5秒、通知0\.5秒。"
        r"HTTP は再試行可能な場合に限り追加1回、通知は0回。)?"
        rf"公開照会は送信元別{quota}、保護照会は主体別{quota}、{registration}、その他更新は主体別{quota}。", text)
    if match:
        return {REGISTRATION: "source" if match[1] == "送信元別" else "principal"}
    if re.fullmatch(r"(?:検証用の入口は Gateway API に対応する Envoy Gateway、"
                    r"全台共通の計数先は隔離した Redis を設計上の候補とする。)?"
                    r"入口で認証後に主体別、匿名時は送信元別に計数する。(?:実配備と版確定は行わない。)?", text):
        return {AUTHENTICATED: "principal"}
    return {}


def answer_policies(answers):
    """Bind explicit decisions to their question IDs. Never infer a value from options or defaults."""
    result = {}
    for key, answer in sorted(answers.items()):
        text = answer.strip()
        match = re.fullmatch(r"nexus-policy\s+([a-z-]+)\s*=\s*([a-z0-9./-]+)", text)
        if match:
            topic, value = match.groups()
            if value == "unknown":
                continue
            if topic not in POLICIES or not (value in POLICIES[topic][1] or
                                             topic == "availability-budget" and valid_budget(value)):
                raise ValueError("invalid explicit policy for " + key)
        # Accept the existing EC answer format without treating mentions or alternatives as choices.
        elif re.fullmatch(r"全レプリカ共通のカウンターで入口にて集計する。"
                          r"(?:超過時は業務処理前に429と Retry-After を返す。)?", text):
            topic, value = "rate-limit-location", "gateway"
        elif re.fullmatch(r"(?:T-\d+ 完了直後から)?管理操作を全員拒否する。"
                          r"(?:旧管理経路を廃止し、T-\d+ で外部認証と管理者限定の試験が通った後だけ開放する。"
                          r"(?:未認証は401、認証済みの権限不足は403、非公開対象は404とする。)?)?", text):
            topic, value = "interim-admin", "deny"
        else:
            for topic, value in rate_answers(text).items():
                result.setdefault(topic, {}).setdefault(value, []).append(key)
            continue
        result.setdefault(topic, {}).setdefault(value, []).append(key)
    return result


def decision_scope(decisions):
    return {topic: {name: path for name, path in POLICY_FILES.items() if path in POLICIES[topic][0]}
            for topic in decisions}


def for_phase(decisions, name, scope=None):
    if scope is None:
        scope = decision_scope(decisions)
    return {k: v for k, v in decisions.items() if name in scope[k]}


def answer_issues(files, decisions, rows=None):
    """Compare against the approved answer even when every author agrees with each other."""
    if rows is None:
        rows = policy_rows(files)
    for topic, choices in decisions.items():
        paths = POLICIES[topic][0]
        locations = [rows[topic].get(p, dict(path=p, line=None, value="unknown")) for p in paths]
        if topic == "rate-limit-location" and "both" not in choices:
            # Check the diagram even if both policy tables agree with the answer.
            locations.extend(loc for name, loc in prose_evidence(files)
                             if name == topic and loc["value"] not in choices)
        values = {loc["value"] for loc in locations}
        if len(choices) != 1:
            kind = "contradictory_answers"
        elif values - {"unknown"} - choices.keys():
            kind = "answer_conflict"
        elif "unknown" in values:
            kind = "missing_decision"
        else:
            continue
        yield dict(finding(topic, kind, ["*"], locations, True), answers=choices)


def overlapping_limits(decisions, operations, rows=None):
    """Compare two scopes only where the contract proves that they intersect."""
    rows = rows or {}
    locations, values, answers = [], {}, {}
    for topic in (REGISTRATION, AUTHENTICATED):
        declarations = list(rows.get(topic, {}).values())
        locations.extend(declarations)
        choices = decisions.get(topic)
        if choices:
            answers[topic] = choices
        options = set(choices) if choices else {row["value"] for row in declarations}
        if len(options) != 1 or options.intersection({"none", "unknown"}):
            return []
        values[topic] = options.pop()
    if values[AUTHENTICATED] in (values[REGISTRATION], "principal-except-registration"):
        return []
    return [dict(finding(REGISTRATION, "overlapping_scope", [op], [loc, *locations], True),
                 answers=answers, scopes=values)
            for op, loc in operations if loc["registration"] and loc["authenticated"]]


def policy_rows(files):
    rows = {name: {} for name in POLICIES}
    for path in POLICY_FILES.values():
        for line, raw in enumerate(files.get(path, "").splitlines(), 1):
            cells = [s.strip(" \t`") for s in raw.strip().strip("|").split("|")]
            if cells[0] != "nexus-policy" or cells[1:] == ["topic", "value"]:
                continue
            if len(cells) != 3 or cells[1] not in POLICIES:
                raise ValueError(f"invalid nexus-policy row in {path}:{line}")
            _, name, value = cells
            paths, choices, _ = POLICIES[name]
            valid = value in (*choices, "none", "unknown") or (name == "availability-budget" and valid_budget(value))
            if path not in paths or path in rows[name] or not valid:
                raise ValueError(f"invalid or duplicate nexus-policy value in {path}:{line}")
            rows[name][path] = dict(path=path, line=line, value=value)
    return rows


def policies(files, required_phase=None, rows=None):
    """Require new fields at generation. Do not invalidate older files that omit the topic."""
    if rows is None:
        rows = policy_rows(files)
    issues = []
    for name, rows_by_path in rows.items():
        paths = POLICIES[name][0]
        target = POLICY_FILES.get(required_phase)
        if target in paths and target not in rows_by_path:
            raise ValueError(f"missing nexus-policy {name} in {target}")
        if not rows_by_path:
            continue
        locations = [rows_by_path.get(p, dict(path=p, line=None, value="unknown")) for p in paths]
        values = {loc["value"] for loc in locations}
        if len(values - {"unknown"}) > 1:
            kind = "conflict"
        elif "unknown" in values:
            kind = "insufficient"
        elif name in REPLAY_CODES and values - {"none", REPLAY_CODES[name]}:
            kind = "unsafe"
        elif name == "interim-admin" and "allow" in values:
            kind = "unsafe"
        else:
            if name == "availability-budget" and "none" not in values:
                risk = budget_risk(locations[0]["value"], locations)
                if risk:
                    issues.append(risk)
            continue
        issues.append(finding(name, kind, ["*"], locations, name != "availability-budget"))
    if required_phase is None:
        issues.extend(operational_evidence(files, rows, {i["topic"] for i in issues}))
    return issues


INSTRUCTION = (
    " In data-layer-design.md, operation-contracts.md and security-design.md include a Markdown "
    "table with rows | nexus-check | operationId | identity | credentials | idempotency |. "
    "Use * for the default operation and specific operation IDs for exceptions. Replace identity "
    "with the actual subject-to-member mapping table or strategy (e.g. users or identity_links), "
    "credentials with the password owner (external, local or hybrid), idempotency with the unique "
    "key scope (e.g. principal+operation+key). Use consistent lowercase tokens, none if inapplicable "
    "and unknown if undecided. Give the rationale in prose. Report your own design, including "
    "disagreements with upstream reports. ")


def declarations(files):
    rows = {}
    for path in DOCUMENTS:
        rows[path] = {}
        for number, line in enumerate(files.get(path, "").splitlines(), 1):
            cells = [c.strip(" \t`") for c in line.strip().strip("|").split("|")]
            if cells[0] != "nexus-check" or cells[1:] == ["operationId", *TOPICS]:
                continue
            if len(cells) != 5 or not re.fullmatch(r"[\w.-]+|\*", cells[1]):
                raise ValueError("invalid nexus-check row in %s:%d" % (path, number))
            operation = cells[1]
            if operation in rows[path] or any(not re.fullmatch(r"[\w.+-]+", v) for v in cells[2:]):
                raise ValueError("ambiguous nexus-check row in %s:%d" % (path, number))
            rows[path][operation] = (number, dict(zip(TOPICS, cells[2:])))
    return rows


def finding(topic, kind, operations, locations, blocking):
    return dict(topic=topic, kind=kind, severity="critical" if blocking else "major",
                operations=operations, locations=locations)


def blocking(issues):
    return any(i["severity"] == "critical" for i in issues)


def approval_heading(line):
    """Match whole Markdown headings so scoped permissions and negations stay distinct."""
    title = re.match(r"^#{1,6}\s+(.+)", line)
    return title and re.fullmatch(
        r"(?:(?:.+で)?(?:承認された|承認済みの)(?:条件|設計(?:案|書|全体)?|配備)(?:と残る検証)?"
        r"|(?:設計(?:案|書|全体)?|配備)(?:は|の)?\s*承認済み"
        r"|approved (?:conditions|design|deployment)|(?:design|deployment) approved)",
        title[1].rstrip(" #。."), re.I)


def approval_claims(files):
    """Only flag direct assertions. A report cannot attest its own approval."""
    claim = re.compile(
        r"(?:^|[。！？]|[.!?]\s)\s*(?:(?:(?:この|本)?設計(?:書|案|全体)?|このサンプルの方針)は\s*承認済み(?:です|だ|である)?"
        r"|(?:this|the) (?:entire )?design (?:is|has been) approved|all policies are approved)\s*(?:[。.]|$)", re.I)
    for path in sorted(files):
        if not path.startswith(("reports/03_design/", "reports/08_infrastructure/")) or not path.endswith(".md"):
            continue
        fence = None
        for line, raw in enumerate(files[path].splitlines(), 1):
            text = raw.strip()
            if fence:
                if text.startswith(fence) and not text.strip(fence[0]):
                    fence = None
                continue
            marker = re.match(r"(\x60{3,}|~{3,})", text)
            if marker:
                fence = marker[1]
                continue
            if text.startswith(">"):
                continue
            plain = text.replace("**", "").replace("__", "")
            if approval_heading(plain) or claim.search(re.sub(r"^(?:[-+*]|\d+[.)]|#{1,6})\s+", "", plain)):
                yield finding("design-approval", "unverified_claim", ["*"], [dict(path=path, line=line)], True)


def registered_codes(text):
    for number, line in enumerate(text.splitlines(), 1):
        cells = [s.strip(" \t`") for s in line.strip().strip("|").split("|")]
        for index, cell in enumerate(cells[:2]):
            match = re.search(r"(?:^|/)idempotency-key-(reuse|in-flight)$", cell)
            if match:
                topic = "replay-mismatch-status" if match[1] == "reuse" else "replay-inflight-status"
                status = next((s for s in cells[index+1:index+3] if re.fullmatch(r"[45][0-9]{2}", s)), None)
                if status:
                    yield topic, dict(path=PROBLEMS, line=number, value=status)


def prose_evidence(files):
    for path in (DATA, API):
        for number, line in enumerate(files.get(path, "").splitlines(), 1):
            # Capture only the direct assertion. A later sentence may cite a rejected alternative.
            if not re.search(r"キー|\bkey\b", line, re.I):
                continue
            match = re.search(r"(?:異内容(?:なら|は)|different (?:content|body) returns )\s*"
                              r"(?:HTTP\s*)?(409|422)(?![0-9]|\s*ではなく)", line.replace("`", ""), re.I)
            if match:
                yield "replay-mismatch-status", dict(path=path, line=number, value=match[1])
    for path in (SECURITY, INFRA):
        text = files.get(path, "")
        # Only resolve diagram abbreviations explicitly defined as local to the application.
        app = {"app", "application", "アプリ"}
        app.update(s.lower() for s in re.findall(r"アプリ内の\s*`(\w+)`", text))
        for number, line in enumerate(text.splitlines(), 1):
            node = re.search(r'\["(\w+)\s+(?:流量制限|rate limit)', line, re.I)
            if re.search(r"流量制限は入口で数え|rate limit enforced at the gateway", line, re.I) or (
                    node and node[1].lower() in ("gateway", "ingress", "入口")):
                yield "rate-limit-location", dict(path=path, line=number, value="gateway")
            elif node and node[1].lower() in app:
                yield "rate-limit-location", dict(path=path, line=number, value="application")


def operational_evidence(files, rows, flagged):
    """Only direct policy-to-registry conflicts block. Leave prose to independent review."""
    evidence = {topic: {(loc["path"], loc["value"]): loc for loc in rows[topic].values()}
                for topic in (*REPLAY_CODES, "rate-limit-location")}
    for topic, loc in registered_codes(files.get(PROBLEMS, "")):
        if topic not in flagged and API in rows[topic] and loc["value"] != rows[topic][API]["value"]:
            yield finding(topic, "conflict", ["*"], [*rows[topic].values(), loc], True)
            flagged.add(topic)
        evidence[topic].setdefault((loc["path"], loc["value"]), loc)
    for topic, loc in prose_evidence(files):
        evidence[topic].setdefault((loc["path"], loc["value"]), loc)
    for topic, sources in evidence.items():
        values = {row["value"] for row in sources.values()}
        if topic not in flagged and len(values) > 1 and "both" not in values:
            yield finding(topic, "conflict", ["*"], list(sources.values()), False)
    if "availability-budget" not in flagged:
        risk = monthly_risk(files.get(INFRA, ""))
        if risk:
            yield risk


def monthly_risk(text):
    """Do not assume a 30-day month. Require the target and a matching explicit window."""
    targets, windows = {}, {}
    for number, line in enumerate(text.splitlines(), 1):
        match = re.search(r"(?:月間可用性|monthly availability)\s*([0-9.]+)%", line, re.I)
        if not match:
            continue
        window = re.search(r"(?<![0-9.])([0-9]{1,2})(?:日の月|[- ]day month)", line, re.I)
        rto = re.search(r"\bRTO\s*([0-9.]+)\s*(?:分|min\b|minutes\b)", line, re.I)
        if window and 28 <= int(window[1]) <= 31:
            windows[(match[1], window[1])] = number
        if rto:
            targets[(match[1], rto[1])] = number
    if len(targets) == len(windows) == 1:
        ((percent, rto), start), = targets.items()
        ((reference, days), end), = windows.items()
        value = f"{percent}/{days}/{rto}"
        if percent == reference and valid_budget(value):
            return budget_risk(value, [dict(path=INFRA, line=n) for n in dict.fromkeys((start, end))])
    return None


def legacy(files):
    """Only use concrete signals in pre-table designs. Silence cannot prove agreement."""
    def locate(path, pattern):
        return next((dict(path=path, line=n) for n, line in enumerate(files.get(path, "").splitlines(), 1)
                     if re.search(pattern, line, re.I)), None)

    issues = []
    operations = {m[1]: (line, dict(path=API, line=n))
                  for n, line in enumerate(files.get(API, "").splitlines(), 1)
                  if (m := re.match(r"^\|\s*([A-Za-z][\w.-]+)\s*\|", line)) and m[1] != "operationId"}

    def gap(topic, pattern, sources, blocking=False):
        affected = [op for op, (line, _) in operations.items() if re.search(pattern, line, re.I)]
        locations = sources + [operations[op][1] for op in affected]
        issues.append(finding(topic, "insufficient", affected or ["*"], locations, blocking))

    mapping = locate(SECURITY, r"\busers\.issuer\b.*\busers\.subject\b")
    members = locate(DATA, r"\busers\b")
    if mapping and not (locate(DATA, r"\busers\b.*\bissuer\b") and locate(DATA, r"\busers\b.*\bsubject\b")):
        gap("identity", r"本人|主体|users\.|customer|admin|profile|register",
            [mapping, members or dict(path=DATA, line=None)], True)
    local = locate(DATA, r"password[_ ]?hash|パスワードハッシュ")
    external = locate(SECURITY, r"(?:password|パスワード).*(?:external IdP|外部 IdP).*(?:only|完全移譲)")
    personal = locate(DATA, r"\(\s*(?:user_id|principal)\s*,\s*request_?key\s*\)")
    shared = locate(SECURITY, r"\(\s*operation\s*,\s*key\s*\).*(?:unique|一意)")
    if not mapping:
        gap("identity", r"本人|主体|users\.|customer|admin|profile|register", [dict(path=SECURITY, line=None)])
    # Prose may describe a migration period or two separate storage layers.
    # Cite the relevant statements but leave agreement to the independent audit.
    gap("credentials", r"register|password|signup|パスワード",
        [local or dict(path=DATA, line=None), external or dict(path=SECURITY, line=None)])
    gap("idempotency", r"必須|required|idempotency",
        [personal or dict(path=DATA, line=None), shared or dict(path=SECURITY, line=None)])
    return issues


COMPANIONS = {
    "load": (API, transaction_rules.LOAD),
    "batch": (DATA, history_contracts.BATCH),
    "transition": (MIGRATION, history_contracts.TRANSITION),
    "outage": (MIGRATION, milestones.OUTAGE),
    "readiness": (milestones.GUIDE, milestones.READINESS),
}


def listener_diagrams(files, parsed):
    for op, loc, _, spec in parsed:
        if "x-nexus-listener" in spec:
            for path in (SECURITY, INFRA):
                targets = [dest for _, label, dest in roadmap.edges(files.get(path, "")) if label == op]
                if path in files and (spec["x-nexus-listener"] not in ("closed", "public", "internal")
                                      or targets != [spec["x-nexus-listener"].capitalize()]):
                    yield finding("access", "listener_diagram_conflict", [op],
                                  [loc, dict(path=path, line=None)], True)


def coverage(files, parsed):
    """Require companion evidence only for the matching operation and supplied report scope."""
    yield from listener_diagrams(files, parsed)
    payments = {op for op, _, _, spec in parsed if spec.get("x-nexus-transaction") == "payment"}
    stocking = any(spec.get("x-nexus-transaction") == "stock" for _, _, _, spec in parsed)
    declared = {tag: {row[0] for _, row in milestones.rows(files, path, "nexus-" + tag, header)}
                for tag, (path, header) in COMPANIONS.items()}
    interrupted = milestones.cutovers(files)
    traces = set()
    for op, loc, _, spec in parsed:
        meta = spec.get("x-nexus-history")
        states = meta.get("states") if isinstance(meta, dict) else None
        if isinstance(states, dict) and isinstance(states.get("write"), str) and states["write"] in payments:
            traces.add(states["write"])
            if "[]" in str(states.get("field")) and DATA in files and op not in declared["batch"]:
                yield finding("history", "missing_batch", [op], [loc, dict(path=DATA, line=None)], True)
    for op, loc, _, spec in parsed:
        if op not in payments:
            continue
        if "x-nexus-rejections" not in spec:
            yield finding("transaction_rules", "missing_rejection", [op], [loc], True)
        for tag, applies in (("load", True), ("transition", op in traces), ("outage", op in interrupted),
                             ("readiness", stocking)):
            path = COMPANIONS[tag][0]
            expected = {"initial", "update"} if tag == "readiness" else {op}
            if applies and path in files and not expected <= declared[tag]:
                yield finding("milestones", "missing_" + tag, [op], [loc, dict(path=path, line=None)], True)


def check(files, decisions=None, *, profile="legacy"):
    if profile == "generic":
        parsed = list(operation_contracts.profile_operations(files, profile))
        issues = list(approval_claims(files))
        if all(p in files for p in DOCUMENTS):
            issues.extend(contract_semantics.check(files, DOCUMENTS, parsed))
        if MIGRATION in files and milestones.GUIDE in files:
            writes = list(operation_contracts.writes(files, parsed))
            issues.extend(milestones.check(files, writes))
            issues.extend(recovery.check(files, writes))
        return issues
    if profile not in ("legacy", "ec"):
        raise ValueError("unknown consistency profile")
    rows = declarations(files)
    operations = sorted({op for table in rows.values() for op in table})
    policy = policy_rows(files)
    issues = list(answer_issues(files, decisions, policy)) if decisions else []
    issues.extend(approval_claims(files))
    issues.extend(cutover_limits(files, policy))
    covered = {i["topic"] for i in issues}
    issues.extend(i for i in policies(files, rows=policy) if i["topic"] not in covered or i["kind"] == "risk")
    parsed = list(operation_contracts.operations(files))
    writes = list(operation_contracts.writes(files, parsed))
    issues.extend(coverage(files, parsed))
    issues.extend(contract_semantics.check(files, DOCUMENTS, parsed))
    issues.extend(access_rules.check(files, parsed))
    issues.extend(history_contracts.check(files, parsed))
    if profile == "ec":
        issues.extend(ec_contracts.check(files, parsed))
    issues.extend(transaction_rules.check(files, parsed))
    issues.extend(release_evidence.check(files, writes=writes))
    issues.extend(roadmap.check(files))
    issues.extend(api_requirements.check(files, parsed))
    issues.extend(evaluation_rules.check(files, parsed))
    issues.extend(question_evidence.check(files))
    issues.extend(overlapping_limits(decisions or {}, writes, policy))
    if MIGRATION in files and milestones.GUIDE in files:
        issues.extend(milestones.check(files, writes))
        issues.extend(recovery.check(files, writes))
    if not operations:
        return issues + legacy(files)
    for operation in operations:
        for topic in TOPICS:
            values, locations = set(), []
            for path, table in rows.items():
                number, row = table.get(operation, table.get("*", (None, {})))
                value = row.get(topic, "unknown")
                locations.append(dict(path=path, line=number, value=value))
                if value != "unknown":
                    # Column order affects indexes but leaves uniqueness unchanged.
                    values.add(tuple(sorted(value.split("+"))) if topic == "idempotency" else value)
            if len(values) > 1:
                issues.append(finding(topic, "conflict", [operation], locations, True))
            elif any(loc["value"] == "unknown" for loc in locations):
                missing_mapping = (topic == "identity" and locations[0]["value"] == "unknown"
                                   and locations[2]["value"] not in ("none", "unknown"))
                issues.append(finding(topic, "insufficient", [operation], locations, missing_mapping))
    return issues
