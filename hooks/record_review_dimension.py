#!/usr/bin/env python3
"""Save what a design-review sub-agent returned, so that nobody has to write it out again.

A Claude Code SubagentStop hook for the read-only agent `architect:design-reviewer`. The review
skill that spawned it used to copy the returned findings into its report by hand (#457); this
writes them to `work/review-dimensions/<agent id>.json`, and `tools/lib/review_assemble.py` builds
the report from there.

Saved only inside a pipeline project (`work/pipeline-progress.json` at or above the working
directory) and only when the final message is the JSON object of one dimension: a `name` and a list
of `findings`. Anything else is left alone, and the assembler names the dimension as missing. Never
fails the session and prints nothing: every path exits 0.

Each enabled plugin loads a copy of this hook, and all of them act. The guard of hooks/claim.sh goes
by `tool_use_id`, which a SubagentStop does not carry, and claiming by agent id would lose the later
answer of a reviewer that was resumed. The copies need no guard: they write the same bytes to the
same file, each through its own temporary file, and print nothing.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "lib"))
import atomic_replace  # noqa: E402

FOLDER = "work/review-dimensions"


def dimension(text):
    """The dimension object in a reviewer's message, or None. A Markdown fence or a sentence
    around the object is tolerated."""
    if not isinstance(text, str):
        return None
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    if isinstance(data, dict) and isinstance(data.get("name"), str) and isinstance(data.get("findings"), list):
        return data
    return None


def handed_back(path):
    """The last message given to the SubagentHandback tool: in auto mode the report is there and
    the final message is only a note."""
    found = None
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if "SubagentHandback" not in line:
                    continue
                for block in (json.loads(line).get("message") or {}).get("content") or []:
                    if isinstance(block, dict) and block.get("name") == "SubagentHandback":
                        found = (block.get("input") or {}).get("message")
    except (OSError, ValueError, AttributeError, TypeError):
        return None
    return found


def main():
    from record_token_usage import project_root
    event = json.loads(sys.stdin.read() or "{}")
    project = project_root(event.get("cwd") or os.getcwd())
    agent = re.sub(r"[^A-Za-z0-9_-]", "", str(event.get("agent_id") or ""))
    if project is None or not agent:
        return
    data = dimension(event.get("last_assistant_message"))
    if data is None and event.get("agent_transcript_path"):
        data = dimension(handed_back(event["agent_transcript_path"]))
    if data is None:
        return
    folder = os.path.join(project, FOLDER)
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, ".%s.%d.tmp" % (agent, os.getpid()))
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    atomic_replace.replace(tmp, os.path.join(folder, agent + ".json"))


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
