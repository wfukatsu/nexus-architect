#!/usr/bin/env python3
"""Read one orchestration run without contacting a provider or showing its prompts."""
import argparse
import datetime
import json
from pathlib import Path
import re
import sys
import time

from execution import load, now, state_path
from inputs import safe_path
from adapters import require
import metrics


def select(project, key):
    if key:
        return state_path(project, key)
    root = safe_path(project, "work/orchestration")
    choices = [state_path(project, d.name) for d in root.iterdir()
               if re.fullmatch("[0-9a-f]{32}", d.name) and not d.is_symlink()]
    newest = max((p for p in choices if p.is_file()), key=lambda p: p.stat().st_mtime_ns, default=None)
    require(newest, "no orchestration runs")
    return newest


def seconds(entry, current):
    if entry.get("duration_s") is not None:
        return entry["duration_s"]
    if not entry.get("started_at"):
        return None
    end = entry.get("finished_at") or (current if entry.get("status") == "running" else None)
    if not end:
        return None
    return round(max(0, (datetime.datetime.fromisoformat(end) -
                        datetime.datetime.fromisoformat(entry["started_at"])).total_seconds()), 3)


def quality(run, latest, findings):
    """Expose counts and next human steps, without review text or answers."""
    unanswered = len(run["unanswered"]) if isinstance(run.get("unanswered"), list) else None
    full = run.get("scope") == "full-design"
    if (full and run.get("mode") == "analysis" and run.get("phases")
            and all(p.get("handoff") and p["status"] == "completed" for p in run["phases"].values())):
        import question_links
        answers = run.get("applied_answers", {})
        unanswered = sum(not question_links.answered(g, answers) for g in question_links.groups(run))
    severity = {s: sum(f.get("severity") == s for f in findings) for s in ("critical", "major", "minor")}
    conflicts = sum(i["severity"] == "critical" for i in latest.get("consistency", run.get("consistency", [])))
    groups = latest.get("grouped_findings", [])
    scopes = latest.get("cross_review", {})
    unverified = [name for name, scope in scopes.items() if not scope.get("verified")]
    if run.get("mode") == "audit" and not scopes:
        unverified.append("coverage_unknown")
    review = run.get("review_status")
    if run["status"] != "completed":
        action = "monitor" if run["status"] == "running" else "check_workers"
    elif findings or conflicts or review in ("findings", "limited", "incomplete"):
        action = "human_review"
    elif unanswered:
        action = "answer_questions"
    elif full and (review != "clear" or unverified):
        action = "approve_audit"
    elif full and run.get("mode") == "audit" and unanswered == 0:
        action = "approve_delivery"
    else:
        action = "inspect_results"
    questions = run.get("question_progress", {})
    delta = ({key: len(questions.get(key, [])) for key in ("new", "carried", "answered", "reopened", "duplicates")}
             if questions else {})
    return dict(unanswered=unanswered, severity=severity, design_conflicts=conflicts,
                question_counts=delta, stalled=bool(questions.get("stalled")),
                groups=len(groups) if "grouped_findings" in latest else None,
                disagreements=sum(bool(g["disagreement"]) for g in groups),
                unverified=unverified, reasons={k: s.get("reasons", []) for k, s in scopes.items()
                                                if not s.get("verified")},
                change=latest.get("change", run.get("comparison", {})).get("counts"),
                actions=[dict(skill=a.get("skill"), action=a["action"]) for a in latest.get("actions", [])],
                next=action)


def attempt_detail(agent, entry):
    usage = entry.get("usage", {})
    missing = [k for k in ("model", "input_tokens", "output_tokens", "cost_usd", "estimated_cost_usd")
               if usage.get(k) is None]
    return dict(agent=agent, model=usage.get("model"), missing=missing,
                reason=entry.get("usage_reason") or ("not_reported" if missing else None))


def overview(run):
    current = now()
    tasks, groups = [], {}
    entries = list(metrics.tasks(run))
    if run.get("mode") == "analysis" and not run.get("reviews"):
        entries.extend(("review-0", agent, {"status": "pending"}) for agent in run.get("reviewers", []))
    for label, agent, record in entries:
        attempts = list(metrics.attempts([(agent, record)]))
        primary = run.get("routes", {}).get(label, agent)
        tasks.append(dict(name=label, agent=agent, status=record["status"],
                          attempts=record.get("attempts", 0), seconds=seconds(record, current),
                          retries=max(0, record.get("attempts", 0) - 1), reused_from=record.get("reused_from"),
                          fallback=primary != agent or any(a != agent for a, _ in attempts),
                          attempt_details=[attempt_detail(a, t) for a, t in attempts],
                          error=record.get("error"), usage=record.get("usage", {}),
                          diagnostics=[dict(attempt=i, agent=t.get("agent", agent), **t["diagnostics"])
                                       for i, t in enumerate(record.get("history", []) + [record], 1)
                                       if t.get("diagnostics")],
                          failed_attempts=sum(t["status"] in ("failed", "unconfirmed")
                                              for t in record.get("history", []) + [record])))
        for index, attempt in enumerate(record.get("history", []) + [record]):
            # Attribute each attempt to the agent that ran it, including a replaced primary.
            groups.setdefault(attempt.get("agent", agent), []).append(dict(attempt, history=[], retry=index > 0))
    agents = {}
    for agent, records in groups.items():
        rows = [t for t in tasks if t["agent"] == agent]
        durations = [seconds(r, current) for _, r in metrics.attempts((agent, r) for r in records)]
        agents[agent] = dict(total=len(rows), completed=sum(t["status"] == "completed" for t in rows),
                             seconds=round(sum(durations), 3) if durations and None not in durations else None,
                             retries=sum(t["retry"] for t in records), fallback=sum(t["fallback"] for t in rows),
                             reused=sum(bool(t["reused_from"]) for t in rows),
                             running=sum(t["status"] == "running" for t in rows),
                             failed_attempts=sum(t["status"] in ("failed", "unconfirmed") for t in records),
                             metrics=metrics.usage_totals(records))
    rounds = run.get("reviews", [])
    findings = rounds[-1].get("findings", []) if rounds else run.get("findings", [])
    progress = dict(total=len(tasks), completed=sum(t["status"] == "completed" for t in tasks),
                    retries=sum(t["retries"] for t in tasks), fallback=sum(t["fallback"] for t in tasks),
                    reused=sum(bool(t["reused_from"]) for t in tasks))
    return dict(id=run["id"], status=run["status"], language=run.get("language"), progress=progress,
                profile=run.get("profile"), scope=run.get("scope", run.get("mode", "review")),
                seconds=seconds(run, current), agents=agents, tasks=tasks, metrics=metrics.summary(run),
                review_status=run.get("review_status", "pending" if run.get("scope") == "review" else None),
                review_rounds=len(rounds), quality=quality(run, rounds[-1] if rounds else {}, findings),
                latest_output=run.get("latest_output", run.get("output")), findings=len(findings),
                stop_reason=run.get("stop_reason"))


def measurement(data, name):
    known = data.get("known_" + name)
    if known is None:
        return "?"
    value = str(known) if not name.endswith("cost_usd") else f'{known:.9f}'.rstrip("0").rstrip(".")
    if data[name] is None:
        value += f' ({data[name + "_samples"]}/{data["attempts"]})'
    return value


def render(data, lang):
    ja = lang == "ja"
    def duration(value):
        return "?" if value is None else f"{value:.1f}s"

    progress = data["progress"]
    lines = [f'{data["id"]}  {data["scope"]}  {data["profile"] or ""}  {data["status"]}  '
             + duration(data["seconds"]),
             ("完了 " if ja else "Completed ") + f'{progress["completed"]}/{progress["total"]}'
             + ("  再試行 " if ja else "  retries ") + str(progress["retries"])
             + ("  代替 " if ja else "  fallback ") + str(progress["fallback"])
             + ("  再利用 " if ja else "  reused ") + str(progress["reused"]),
             "担当             完了   実行中  失敗  再試行  代替  再利用  累計時間   入力 / 出力   USD" if ja else
             "Agent            Done   Active  Fail  Retry  Fallback Reused  Time      Input / output   USD"]
    for agent, entry in data["agents"].items():
        usage = entry["metrics"]
        lines.append(f'{agent:<16} {entry["completed"]}/{entry["total"]}    {entry["running"]:<7} '
                     f'{entry["failed_attempts"]:<5} {entry["retries"]:<6} {entry["fallback"]:<7} '
                     f'{entry["reused"]:<6} {duration(entry["seconds"]):>8}  '
                     + measurement(usage, "input_tokens") + " / "
                     + measurement(usage, "output_tokens") + "    " + measurement(usage, "cost_usd"))
    lines.append(("合計 USD " if ja else "Total USD ") + measurement(data["metrics"], "cost_usd") +
                 ("    ? 未取得、括弧内は取得件数/試行数" if ja else
                  "    ? unknown, parentheses show measured attempts / attempts"))
    if data["metrics"].get("known_estimated_cost_usd") is not None:
        lines.append(("参考見積 USD " if ja else "Estimated USD ") +
                     measurement(data["metrics"], "estimated_cost_usd"))
    if data["metrics"]["models"]:
        lines.append("")
        lines.append("モデル  取得率  入力 / 出力  報告額 USD  推計 USD" if ja else
                     "Model  Coverage  Input / output  Reported USD  Estimated USD")
        for model, usage in data["metrics"]["models"].items():
            lines.append(f'{model}  {usage["measured"]}/{usage["attempts"]}  '
                         + measurement(usage, "input_tokens") + " / " + measurement(usage, "output_tokens")
                         + "  " + measurement(usage, "cost_usd") + "  " + measurement(usage, "estimated_cost_usd"))
    lines.append("")
    for row in data["tasks"]:
        flags = []
        if row["reused_from"]:
            flags.append(("再利用 " if ja else "reused ") + row["reused_from"])
        if row["fallback"]:
            flags.append("代替" if ja else "fallback")
        if row["retries"]:
            flags.append(("再試行 " if ja else "retries ") + str(row["retries"]))
        lines.append(f'{row["name"]:<23} {row["agent"]:<14} {row["status"]:<13} '
                     f'{duration(row["seconds"]):>9}  x{row["attempts"]} ' + " ".join(flags))
        for attempt in row["attempt_details"]:
            if set(attempt["missing"]) - {"cost_usd", "estimated_cost_usd"}:
                lines.append(f'  {attempt["agent"]}  {attempt["reason"]}  ' + ", ".join(attempt["missing"]))
        if row["error"]:
            lines.append("  " + row["error"][:240])
    q = data["quality"]
    pending = "?" if q["unanswered"] is None else str(q["unanswered"])
    lines.append("")
    lines.append(("レビュー " if ja else "Review ") + (data["review_status"] or "?")
                 + ("  未回答 " if ja else "  unanswered ") + pending
                 + ("  指摘 " if ja else "  findings ") + str(data["findings"]) + "  "
                 + "  ".join(f"{s} {n}" for s, n in q["severity"].items()))
    if q["question_counts"]:
        counts = q["question_counts"]
        labels = (("新規", "継続", "回答済みへ移行", "再確認", "重複") if ja else
                  ("new", "carried", "answered", "reopened", "duplicates"))
        lines.append("  ".join(f"{label} {n}" for label, n in zip(labels, counts.values())))
        if q["stalled"]:
            lines.append("未回答が減っていません。再実行前に質問と担当を確認してください。" if ja else
                         "Open questions did not decrease. Check the decisions and owners before another run.")
    if q["groups"] is not None:
        lines.append(("引用箇所 " if ja else "Citations ") + str(q["groups"])
                     + ("  意見の相違 " if ja else "  disagreements ") + str(q["disagreements"]))
    if q["design_conflicts"]:
        lines.append(("重大な設計矛盾 " if ja else "Critical design conflicts ") + str(q["design_conflicts"]))
    for name in q["unverified"]:
        lines.append(("未確認 " if ja else "unverified ") + name + "  " + ", ".join(q["reasons"].get(name, [])))
    for level, counts in (q["change"] or {}).items():
        lines.append(("差分 " if ja else "Change ") + level + "  "
                     + "  ".join(f"{s} {n}" for s, n in counts.items()))
    for skill, action in dict.fromkeys((a["skill"] or "?", a["action"]) for a in q["actions"]):
        lines.append(f"  {skill}  {action}")
    if data["stop_reason"]:
        lines.append(("停止理由 " if ja else "Stop reason ") + data["stop_reason"])
    steps = dict(monitor="実行状況を確認", check_workers="未完了の担当を確認", human_review="指摘と未確認範囲を人が確認",
                 answer_questions="未回答の質問に回答", approve_audit="独立監査の実行を承認",
                 approve_delivery="引き渡しの条件と承認を確認", inspect_results="結果を確認")
    lines.append("次の対応 " + steps[q["next"]] if ja else "Next " + q["next"])
    if data["latest_output"]:
        lines.append(data["latest_output"])
    return "\n".join("".join(c if c.isprintable() else " " for c in line) for line in lines)


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("project", type=Path)
    parser.add_argument("--run")
    parser.add_argument("--local-usage", type=Path)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--watch", type=int)
    parser.add_argument("--lang", choices=["en", "ja"])
    args = parser.parse_args(argv)
    if args.watch is not None and args.watch < 1:
        parser.error("refresh interval must be positive")
    try:
        path = select(args.project.resolve(strict=True), args.run)
        while True:
            run = load(path)
            if args.local_usage:
                import local_usage
                local_usage.supplement(run, args.local_usage)
            data = overview(run)
            require(data["id"] == path.parent.name, "unexpected run id")
            if args.json:
                print(json.dumps(data, ensure_ascii=False))
                return 0
            if args.watch and sys.stdout.isatty():
                print("\033[H\033[2J", end="")
            print(render(data, args.lang or data["language"]), flush=True)
            if not args.watch or data["status"] != "running":
                return 0
            time.sleep(args.watch)
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        print("nexus-status: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
