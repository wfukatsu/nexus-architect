"""Check question references against the snapshot being reviewed. Never rewrite answers."""
import re

from adapters import require
from milestones import MIGRATION
from open_questions import STORE, split_cells, store_rows

QUESTION = re.compile(r"(?<![\w-])OQ-\d{3,}(?![\d-])", re.ASCII)
RISK = re.compile(r"(?:SEC|DEBT)-\d+")
LINE_REF = re.compile(r"(?:\bcontext\.md(?:#L|:\s*L?)|\bW:)\d+|\|\s*(?:回答行|answer lines?)\s*\|", re.I)
PRODUCT = re.compile(r"入口の製品|カウンターの保存先|gateway product|counter storage", re.I)
KEY = re.compile(r"nexus-policy\s+(?:authenticated|registration)-rate-key\s*=\s*[\w-]+")
# Match a narrow class of explicit statements, never a topic inferred from the issue number.
IMPACTS = [
    (r"旧(?:鍵|資格情報)(?:の)?交換|rotate old credentials", r"固定認証情報|hard[- ]coded credentials"),
    (r"パスワードハッシュ|password hash", r"無塩\s*MD5|password hash|unsalted MD5"),
    (r"管理更新の停止|管理操作ができるか|suspend admin writes", r"管理経路が匿名|anonymous admin access"),
    (r"CSRF\s*保護|CSRF protection", r"\bCSRF\b"),
]


def mismatched(question, answer):
    return PRODUCT.search(question) and KEY.fullmatch(answer.strip())


def mismatches(questions, answers):
    """Flag a misfiled key before it can become an instruction for another author."""
    return sorted({q["id"] for group in questions for q in group["occurrences"]
                   if mismatched(q["question"], answers.get(q["id"], ""))})


def prompt(phase):
    return (" Cite questions by stable ID (work/context.md OQ-001), never by ledger line number. "
            "Use only supplied question IDs. Separate product selection from rate counting policy. "
            "Check impact IDs against the current issues-and-debt register when supplied. "
            "Use the latest answer for a decision, mark superseded notes as history, and keep "
            "unresolved choices open. Do not infer approval from a related answer. ")


def require_plan(files, phase):
    for path, body in files.items():
        if path.startswith("reports/") and path.endswith(".md") and re.search(
                rf"^skill:\s*['\"]?{re.escape(phase)}['\"]?\s*$", body, re.M):
            require(not LINE_REF.search(body), "cite the question ID instead of a ledger line in " + path)


def finding(kind, key, path, number):
    return dict(topic="question-evidence", kind=kind, severity="critical", operations=[key],
                locations=[dict(path=path, line=number)])


def impact_errors(ledger, files):
    inventories = [path for path in files if path.startswith("reports/before/")
                   and path.endswith("/issues-and-debt.md")]
    if not inventories:
        return
    current = {}
    for path in inventories:
        for line in files[path].splitlines():
            cells = split_cells(line)
            key = cells[0].strip("*\x60")
            if len(cells) >= 2 and RISK.fullmatch(key):
                current.setdefault(key, []).append(" ".join(cells[1:]))
    for number, row in ledger:
        impact = row.get("impact", "")
        cited = set(RISK.findall(impact))
        if not cited:
            continue
        if cited - current.keys():
            yield finding("unknown_impact", row["id"], STORE, number)
            continue
        for effect, risk in IMPACTS:
            if re.search(effect, impact, re.I):
                relevant = {k for k, texts in current.items() if any(re.search(risk, t, re.I) for t in texts)}
                if len(relevant) == 1 and not relevant & cited:
                    yield finding("impact_mismatch", row["id"], STORE, number)
                    break


def current_lines(text):
    history = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            history = line[3:].strip().casefold() in {"decision history", "判断履歴"}
        if not history and not line.lstrip().startswith(">"):
            yield number, line


def check(files):
    if STORE not in files:
        return []
    ledger = store_rows(files[STORE])
    known = {row["id"] for _, row in ledger}
    result = list(impact_errors(ledger, files))
    answers = {}
    for number, row in ledger:
        if row["status_word"] != "answered" or not row.get("answer"):
            continue
        answers[row["id"]] = row["answer"]
        if mismatched(row.get("question", ""), row["answer"]):
            result.append(finding("answer_kind_mismatch", row["id"], STORE, number))

    stale = []
    if any(re.search(r"照会\s*\d+\s*秒|read deadline\s+\d+", a, re.I) for a in answers.values()):
        stale.append(r"応答時間の要件は入力にない|no response time requirements were supplied")
    if any("別の待ち受け口" in a or "separate listener" in a.lower() for a in answers.values()):
        stale.append(r"隔離の方式が未回答|listener isolation is undecided")
    if re.search(r"別主体.*独立|other-principal-key\s*\|\s*independent", files.get(MIGRATION, "")):
        stale.append(r"一律拒否案に反対する|reject the plan's blanket denial")
    for path, body in files.items():
        if path != STORE and not (path.startswith("reports/") and path.endswith(".md")):
            continue
        for number, line in current_lines(body):
            if path == STORE and line.lstrip().startswith("|"):
                continue  # Validate the latest rows above, excluding options and verbatim answers.
            if LINE_REF.search(line):
                result.append(finding("unstable_question_reference", "*", path, number))
            refs = set(QUESTION.findall(line))
            for key in sorted(refs - known):
                result.append(finding("unknown_question", key, path, number))
            missing = re.search(r"(OQ-\d{3,})\s*の行は\s*work/context\.md\s*にない", line)
            if (missing and missing[1] in known) or any(re.search(s, line, re.I) for s in stale):
                result.append(finding("stale_decision", "*", path, number))
    return result
