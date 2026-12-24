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
    end = entry.get("finished_at") or current
    return round(max(0, (datetime.datetime.fromisoformat(end) -
                        datetime.datetime.fromisoformat(entry["started_at"])).total_seconds()), 3)


def overview(run):
    current = now()
    tasks, groups = [], {}
    entries = list(metrics.tasks(run))
    if run.get("mode") == "analysis" and not run.get("reviews"):
        entries.extend(("review-0", agent, {"status": "pending"}) for agent in run.get("reviewers", []))
    for label, agent, record in entries:
        tasks.append(dict(name=label, agent=agent, status=record["status"],
                          attempts=record.get("attempts", 0), seconds=seconds(record, current),
                          error=record.get("error"), usage=record.get("usage", {}),
                          diagnostics=[dict(attempt=i, agent=t.get("agent", agent), **t["diagnostics"])
                                       for i, t in enumerate(record.get("history", []) + [record], 1)
                                       if t.get("diagnostics")],
                          failed_attempts=sum(t["status"] in ("failed", "unconfirmed")
                                              for t in record.get("history", []) + [record])))
        for attempt in record.get("history", []) + [record]:
            # Attribute each attempt to the agent that ran it, including a replaced primary.
            groups.setdefault(attempt.get("agent", agent), []).append(dict(attempt, history=[]))
    agents = {}
    for agent, records in groups.items():
        rows = [t for t in tasks if t["agent"] == agent]
        agents[agent] = dict(total=len(rows), completed=sum(t["status"] == "completed" for t in rows),
                             running=sum(t["status"] == "running" for t in rows),
                             failed_attempts=sum(t["status"] in ("failed", "unconfirmed") for t in records),
                             metrics=metrics.usage_totals(records))
    rounds = run.get("reviews", [])
    findings = rounds[-1].get("findings", []) if rounds else run.get("findings", [])
    return dict(id=run["id"], status=run["status"], language=run.get("language"),
                profile=run.get("profile"), scope=run.get("scope", run.get("mode", "review")),
                seconds=seconds(run, current), agents=agents, tasks=tasks, metrics=metrics.summary(run),
                review_status=run.get("review_status", "pending" if run.get("scope") == "review" else None),
                review_rounds=len(rounds),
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

    lines = [f'{data["id"]}  {data["scope"]}  {data["profile"] or ""}  {data["status"]}  '
             + duration(data["seconds"]),
             "担当             完了   実行中  失敗回数   入力 / 出力トークン   USD" if ja else
             "Agent            Done   Active  Failures   Input / output tokens   USD"]
    for agent, entry in data["agents"].items():
        usage = entry["metrics"]
        lines.append(f'{agent:<16} {entry["completed"]}/{entry["total"]}    {entry["running"]:<7} '
                     f'{entry["failed_attempts"]:<10} ' + measurement(usage, "input_tokens") + " / "
                     + measurement(usage, "output_tokens") + "    " + measurement(usage, "cost_usd"))
    lines.append(("合計 USD " if ja else "Total USD ") + measurement(data["metrics"], "cost_usd") +
                 ("    ? 未取得、括弧内は取得件数/試行数" if ja else
                  "    ? unknown, parentheses show measured attempts / attempts"))
    if data["metrics"].get("known_estimated_cost_usd") is not None:
        lines.append(("参考見積 USD " if ja else "Estimated USD ") +
                     measurement(data["metrics"], "estimated_cost_usd"))
    lines.append("")
    for row in data["tasks"]:
        lines.append(f'{row["name"]:<23} {row["agent"]:<14} {row["status"]:<13} '
                     f'{duration(row["seconds"]):>9}  x{row["attempts"]}')
        if row["error"]:
            lines.append("  " + row["error"][:240])
    if data["review_status"] or data["scope"] == "review":
        lines.append(("レビュー " if ja else "Review ") + str(data["review_status"] or data["status"])
                     + ("  指摘 " if ja else "  findings ") + str(data["findings"])
                     + "  " + (data["stop_reason"] or ""))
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
