"""Cross-check the design decisions used for implementation."""
import re

DATA = "reports/03_design/data-layer-design.md"
API = "reports/03_design/api-specifications/operation-contracts.md"
SECURITY = "reports/08_infrastructure/security-design.md"
DOCUMENTS = (DATA, API, SECURITY)
PHASES = ("design-data-layer", "design-api", "design-security")
TOPICS = ("identity", "credentials", "idempotency")
MIGRATION = "reports/03_design/transformation-plan.md"
POLICY_FILES = dict(zip(("design-microservices", *PHASES), (MIGRATION, *DOCUMENTS)))
POLICIES = {
    "interim-admin": ((MIGRATION, API, SECURITY), ("deny", "allow"),
                      "access before the new administrator role can be verified"),
    "other-principal-key": (DOCUMENTS, ("independent", "reject"),
                            "a different authenticated principal using the same key text on their own resource"),
    "parallel-replay": (DOCUMENTS, ("wait", "conflict", "bounded-wait"),
                        "same principal and key in flight: wait for completion, immediate conflict, "
                        "or wait and return a conflict only on a key-specific timeout"),
}


def policy_prompt(phase):
    path = POLICY_FILES.get(phase)
    if not path:
        return ""
    items = [f"{key} ({meaning}): {' / '.join(options)}"
             for key, (paths, options, meaning) in POLICIES.items() if path in paths]
    return (f" In {path} include a Markdown table with header | nexus-policy | topic | value |. "
            "Use one row per topic, starting with nexus-policy. Choose one literal token per row. "
            "Use none only if inapplicable and unknown for an unresolved choice. "
            "Match the prose, test expectations and accepted answers. Until administrator access "
            "is verifiable keep privileged operations closed. Do not assert acceptance of a default. "
            + ". ".join(items) + ". ")


def policies(files, required_phase=None):
    """Parse explicit decisions only. Unrelated prose and historical contracts stay untouched."""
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
            if path not in paths or path in rows[name] or value not in (*choices, "none", "unknown"):
                raise ValueError(f"invalid or duplicate nexus-policy value in {path}:{line}")
            rows[name][path] = dict(path=path, line=line, value=value)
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
        elif name == "interim-admin" and "allow" in values:
            kind = "unsafe"
        else:
            continue
        issues.append(finding(name, kind, ["*"], locations, True))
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


def check(files):
    rows = declarations(files)
    operations = sorted({op for table in rows.values() for op in table})
    issues = policies(files)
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
