"""Resolve an immutable full-design run and explicit answers for its downstream work."""
import json
from pathlib import Path
import re
import sys
from collections import Counter

import adapters
from adapters import require
import analysis
from execution import load, save_text, state_path
import handoff
from inputs import digest, safe_path, security_masking
import profiles
import question_links


def downstream(run, direct):
    affected = set(direct)
    while True:
        added = {name for name, deps in run.get("dependencies", {}).items()
                 if affected.intersection(deps + run.get("inputs", {}).get(name, {}).get("reports", []))}
        if added <= affected:
            return [name for name in run["phases"] if name in affected - set(direct)]
        affected.update(added)


TOPICS = {"identity": r"\b(?:issuer|subject|idp|oidc|identity)\b|認証|主体|会員識別|本人確認",
          "credentials": r"password|パスワード|credential",
          "idempotency": r"idempoten|冪等|べき等|再送記録"}
PRIORITY_TOPICS = dict(TOPICS, **{
    "interim-admin": r"管理(?:者|権限|操作)|\badmin(?:istrator)?s?\b",
    "other-principal-key": TOPICS["idempotency"],
    "parallel-replay": TOPICS["idempotency"],
    "replay-mismatch-status": TOPICS["idempotency"] + r"|同一キー|key reuse",
    "replay-inflight-status": TOPICS["idempotency"] + r"|キー待機|in[- ]flight",
    "rate-limit-location": r"流量制限|レート制限|rate[- ]limit",
    "registration-rate-key": r"登録|registration",
    "authenticated-rate-key": r"認証後|authenticated",
    "counter-unavailable-status": r"カウンター|counter",
    "rate-exceeded-status": r"上限超過|quota|rate[- ]limit",
    "availability-budget": r"可用性|停止予算|復旧|availability|\brto\b"})


def prioritize(run, groups):
    for group in groups:
        items = group["occurrences"]
        phases = {q["phase"] for q in items}
        text = " ".join([group["question"]] + [q["impact"] for q in items])
        critical = bool(re.search(r"\bcritical\b|重大|致命", text, re.I)) or any(
            i["severity"] == "critical" and i["topic"] in PRIORITY_TOPICS
            and re.search(PRIORITY_TOPICS[i["topic"]], text, re.I)
            for i in run.get("consistency", []))
        group["priority"] = dict(fork=any(q["impact"].startswith("design-forking:") for q in items),
                                 critical=critical, downstream=downstream(run, phases))

    def rank(group):
        priority = group["priority"]
        return (not priority["fork"], not priority["critical"], -len(priority["downstream"]),
                int(group["ids"][0][3:]))
    groups.sort(key=rank)


def question_progress(before, after):
    """Compare stable question groups. A worker cannot resolve a question by omitting it."""
    def state(run, groups):
        answers = run.get("applied_answers", {})
        return {g["ids"][0]: question_links.answered(g, answers) for g in groups}

    def repeats(groups):
        return Counter(q["id"] for g in groups for q in g["occurrences"][1:])

    previous_ids, next_ids = question_links.identities(before), question_links.identities(after)
    for key, identity in previous_ids.items():
        require(key in next_ids and identity == next_ids[key], "lost or reassigned question ID: " + key)
    earlier, later = question_links.groups(before), question_links.groups(after)
    original, current = state(before, earlier), state(after, later)
    duplicates = sorted((repeats(later) - repeats(earlier)).elements())
    require(original.keys() <= current.keys(), "lost a prior question on rerun")
    pending = {k for k, answered in current.items() if not answered}
    previous = {k for k, answered in original.items() if not answered}
    return dict(answered=sorted(previous - pending), new=sorted(pending - original.keys()), duplicates=duplicates,
                carried=sorted(previous & pending), reopened=sorted((pending & original.keys()) - previous),
                pending=len(pending), stalled=bool(pending) and len(pending) >= len(previous))


def choices(group):
    result = []
    for q in group["occurrences"]:
        if group.get("basis") == "equivalent_wording" and q["id"] != group["ids"][0]:
            continue  # The canonical choices already cover the aliases' wording.
        # Only a spaced slash outside parentheses separates alternatives.
        tokens = re.split(r"(\s+/\s+|[（()）])", q["options"])
        option, depth = "", 0
        for token in tokens:
            if token.strip() == "/" and depth == 0:
                result.append(option.strip())
                option = ""
            else:
                option += token
                depth += int(token in ("(", "（")) - int(token in (")", "）"))
        result.append(option.strip())
    options = {}
    for value in result:
        if value:
            options.setdefault(question_links.option_key(value), value)
    return list(options.values())


def valid_answer(value):
    return (isinstance(value, str) and value.strip() and value.replace("\u3000", " ").isprintable()
            and not value.endswith("\\") and not security_masking.scan_text(value))


def prompt(group, stream):
    print("\n" + ", ".join(group["ids"]), group["question"], file=sys.stderr)
    priority = group["priority"]
    print("Design fork: %s / Critical: %s / Downstream: %s" %
          (priority["fork"], priority["critical"], ", ".join(priority["downstream"])), file=sys.stderr)
    for q in group["occurrences"]:
        print(q["phase"], q["role"], q["owner"], q["impact"], file=sys.stderr)
    if "conflicting_answers" in group:
        print("Prior answers disagree. Confirm a common answer or defer.", file=sys.stderr)
        for key, answer in group["conflicting_answers"].items():
            print(key, answer, file=sys.stderr)
        comparison = group["answer_comparison"]
        print("Answer sources:", ", ".join(comparison["sources"]), file=sys.stderr)
        for text in comparison["common"]:
            print("Shared wording:", text, file=sys.stderr)
        for item in comparison["specific"]:
            print("Only in", ", ".join(item["ids"]), "(source:", ", ".join(item["sources"]) + ")",
                  item["text"], file=sys.stderr)
    options = choices(group)
    for number, option in enumerate(options, 1):
        print("%d. %s" % (number, option), file=sys.stderr)
    while True:
        print("番号または自由記述 / number or text (Enter: defer, :quit: save and exit) > ",
              end="", file=sys.stderr, flush=True)
        line = stream.readline()
        if not line or line.strip() == ":quit":
            return None
        value = line.rstrip("\r\n")
        if not value.strip():
            return ""
        if value.strip().isdecimal():
            if len(value.strip()) > 5 or not 1 <= int(value) <= len(options):
                print("Invalid choice.", file=sys.stderr)
                continue
            value = options[int(value) - 1]
        elif value.startswith(":text "):
            value = value[6:]
        if valid_answer(value):
            return value
        print("Use one line without secrets.", file=sys.stderr)


def interview(run, filename, stream):
    path = Path(filename)
    require(not path.is_symlink(), "unsafe answers file")
    listing, _ = questions(run, path if path.exists() else None, preserve_ids=True)
    template = listing["template"]

    def checkpoint():
        text = json.dumps(template, indent=2, ensure_ascii=False) + "\n"
        require(len(text.encode("utf-8")) <= 65536, "answers file too large")
        save_text(path, text)

    if not path.exists():
        checkpoint()
    for group in listing["questions"]:
        if "answer" in group:
            continue
        value = prompt(group, stream)
        if value is None:
            break
        if value:
            template["answers"][group["ids"][0]] = value
            checkpoint()
    return questions(run, path)[0]


def source(project, key):
    run = load(state_path(project, key))
    output = safe_path(project, "work/orchestration/" + key + "/output")
    expected = set(profiles.DEFAULT) | set(profiles.DESIGN) | {"redesign", "analyze-data-model"}
    if "design-aggregate" in run["routes"]:
        expected.update(profiles.LIFECYCLE)
    require(run["id"] == key and run["mode"] == "analysis" and run["scope"] == "full-design"
            and run["status"] == "completed" and run["project"] == str(project)
            and run["output"] == str(output) and set(run["phases"]) == expected
            and set(run["routes"]) == expected and set(run["outputs"]) == expected
            and all(p["status"] == "completed" and p["agent"] in adapters.PROGRAMS
                    and analysis.valid_route(run, name, p) for name, p in run["phases"].items()),
            "a completed full-design run for this project is required")
    files = analysis.previous(run, output)
    require(all(p.startswith("reports/") for p in files), "unexpected design path")
    return run, files


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate answer key")
        result[key] = value
    return result


def group_answer(ids, applied, submitted, saved, *, from_file):
    """Return one confirmed value, its sources and any unresolved historical disagreement."""
    prior = {k: applied[k] for k in ids if applied.get(k)}
    sources = [k for k in ids if k in submitted and submitted[k] != ""]
    values = [submitted[k] for k in sources]
    require(all(valid_answer(v) for v in values) and all(valid_answer(v) for v in prior.values()),
            "use single-line, non-sensitive answers")
    # A blank exported form still needs confirmation. A legacy alias in
    # that form cannot silently settle a disagreement between prior answers.
    disputed = len(set(prior.values())) > 1
    if from_file and values:
        require(len(set(values)) == 1 and (not disputed or ids[0] in sources),
                "conflicting answers for repeated question IDs: " + ", ".join(ids)
                + ". Confirm the decision under " + ids[0] + " before proceeding.")
    if disputed and (not from_file or not values):
        return "", [], prior
    if not values:
        return "", [], {}
    # Preserve each contributing group's original sources when two old groups
    # acquire one canonical ID. A propagated copy is not a new answer.
    if prior and all(v == values[0] for v in prior.values()):
        origins = set(prior)
        for key in ids:
            link = saved.get(key)
            if link and link["sources"] and set(link["sources"]) <= prior.keys():
                origins.difference_update(link["ids"])
                origins.update(link["sources"])
        sources = [k for k in ids if k in origins]
    return values[0], sources, {}


def questions(run, filename=None, *, preserve_ids=False):
    groups = question_links.groups(run)
    template = dict(run=run["id"], questions_digest=digest(handoff.question_groups(run)),
                    answers={g["ids"][0]: "" for g in groups})
    # Keep v1.5.0 answer digests independent of presentation order and ranking.
    prioritize(run, groups)
    applied = run.get("applied_answers", {})
    submitted = applied
    if filename:
        path = Path(filename)
        require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 65536,
                "expected a small local answers file")
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
        require(isinstance(data, dict) and set(data) == set(template)
                and data["run"] == template["run"] and data["questions_digest"] == template["questions_digest"]
                and isinstance(data["answers"], dict), "answers do not match this run and its questions")
        submitted = data["answers"]
    known = {k for g in groups for k in g["ids"]}
    require(set(submitted) <= known, "unknown question ID")
    question_links.check_answers(run, submitted)
    answers, unanswered, links, conflicts = {}, [], [], []
    previous = {r["canonical"]: r for r in run.get("impact", {}).get("question_links", [])}
    for group in groups:
        ids = group["ids"]
        value, sources, disputed = group_answer(ids, applied, submitted, previous,
                                                from_file=bool(filename))
        if disputed:
            conflicts.append(ids)
            group["conflicting_sources"] = list(disputed)
            group["conflicting_answers"] = disputed
            group["answer_comparison"] = question_links.compare_answers(disputed, previous)
        if len(ids) > 1 or group["related"]:
            links.append(question_links.describe(group, sources))
        if value:
            answers.update(dict.fromkeys(ids, value))
            template["answers"][ids[0]] = value
            group["answer"] = value
        else:
            unanswered.append(ids[0])
    if filename and preserve_ids:
        # Checkpoint the original entries. Only a new response fills a canonical slot.
        template["answers"] = {**dict.fromkeys(template["answers"], ""), **submitted}
    links.sort(key=lambda link: int(link["canonical"][3:]))
    return dict(run=run["id"], questions=groups, question_links=links, answer_conflicts=conflicts,
                unanswered=unanswered, template=template), answers
