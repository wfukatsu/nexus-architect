#!/bin/bash
# PreToolUse hook on Bash: a push, a PR/MR creation or a PR/MR merge does not leave a pipeline
# project whose quality gate verdict is FAIL (rules/delivery/ai-code-quality-gate.md § Verdict).
#
# "A FAIL blocks the handoff" was the wording of two skills and nothing else. This makes it a
# check: in hook mode a blocked command exits 2, so the call is refused and the reason is fed back.
#
# It acts only when all of these hold, and is silent otherwise — the plugins are enabled per user,
# and most Bash calls on most machines have nothing to do with a pipeline project:
#   - some simple command in the Bash command is a hand-off: `git push` (not `--dry-run`/`-n`),
#     `gh pr create|merge`, `glab mr create|merge`, or a `gh api` / `glab api` call that creates or
#     merges a PR/MR. Every simple command is judged, including those after `;`, `&&`, `||`, `|`,
#     a newline, inside `bash -c '…'` / `sh -c '…'` / `eval "…"`, behind `env`, `command`, `sudo`,
#     `NAME=value`, or spelled `/usr/bin/git` or `\git`; behind any other runner (`timeout 60 git
#     push`, `xargs git push`, `ssh host git push`) it is judged from the first git/gh/glab word.
#     Quoted text is one argument (`echo "git push"`, `git commit -m "…push…"`), not a command.
#   - a directory at or above the directory a hand-off acts on (`cd X && …`, `git -C X`, resolved
#     against the working directory), or at or above the working directory itself (or above the
#     main checkout, from a git worktree), holds work/pipeline-progress.json;
#   - its reports/09_verification/quality-gate.json parses and says "verdict": "FAIL".
# Issues delivered in their own worktrees share that one file, so each gate run overwrites the last
# one's verdict. When reports/backlog/claims.json has an active claim whose worktree or branch is
# the checkout a hand-off acts on, that item's own verdict, quality-gate-<item>.json beside the
# shared file, decides: FAIL there blocks, and a FAIL in the shared file is then another item's
# only when it names a different item and this item has a verdict of its own. With no claim or no
# per-item verdict the shared file decides, as it always did.
# A verdict file that is missing or unreadable blocks nothing: the gate has not said FAIL. A command
# shlex cannot split (an unbalanced quote) falls back to a plain pattern match on its text.
#
# Without python3 the verdict cannot be read: a command that looks like a hand-off gets a one-line
# warning on stderr and passes — blocking every push on such a machine would be worse.
#
# CLI mode, for a person or a runtime without hooks: `block-on-gate-fail.sh <project_dir>` exits 1
# with the same message when that project's verdict is FAIL, 0 otherwise.
export PYTHONUTF8=1  # the Python this starts reads and writes UTF-8 on every platform

HERE="$(dirname "$0")"

gate() {
  # gate exact <project>  — the refusal for that project, exit 3 when its verdict is FAIL.
  # gate hook <cwd>       — reads the command from $GATE_COMMAND; exit 3 with the refusal when a
  #                         hand-off in it acts on a project whose verdict is FAIL; 0 otherwise.
  python3 -I -X utf8 - "$@" <<'PY'
import json, os, re, shlex, subprocess, sys

mode, start = sys.argv[1], sys.argv[2]


def project_above(path, exact):
    path = os.path.abspath(path)
    while True:
        if os.path.isfile(os.path.join(path, "work", "pipeline-progress.json")):
            return path
        parent = os.path.dirname(path)
        if parent == path or exact:
            return None
        path = parent


def find_project(start, exact):
    project = project_above(start, exact)
    if project is None and not exact and os.path.isdir(start):
        # A git worktree of the project lives elsewhere; its main checkout is where work/ is.
        try:
            common = subprocess.run(["git", "-C", start, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                    capture_output=True, text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            common = ""
        if common:
            project = project_above(os.path.dirname(common), False)
    return project


def read_card(path):
    try:
        with open(path, encoding="utf-8") as handle:
            card = json.load(handle)
    except (OSError, ValueError):
        return None
    return card if isinstance(card, dict) else None


def git_line(directory, *args):
    try:
        return subprocess.run(["git", "-C", directory] + list(args), capture_output=True, text=True,
                              timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def claimed_items(project, directory):
    """The backlog items whose active claim names the checkout `directory` is in."""
    claims = read_card(os.path.join(project, "reports", "backlog", "claims.json")) or {}
    rows = [c for c in claims.get("claims") or [] if isinstance(c, dict) and not c.get("released_at")
            and isinstance(c.get("item"), str) and c["item"]]
    if not rows or not os.path.isdir(directory):
        return []
    top = git_line(directory, "rev-parse", "--show-toplevel")
    branch = git_line(directory, "rev-parse", "--abbrev-ref", "HEAD")
    top = os.path.realpath(top) if top else None
    found = []
    for row in rows:
        tree = row.get("worktree")
        same_tree = bool(top and isinstance(tree, str) and tree
                         and os.path.realpath(os.path.join(project, tree)) == top)
        same_branch = bool(branch and branch != "HEAD" and row.get("branch") == branch)
        if (same_tree or same_branch) and row["item"] not in found:
            found.append(row["item"])
    return found


def refusal(project, directory=None):
    folder = os.path.join(project, "reports", "09_verification")
    gate = os.path.join(folder, "quality-gate.json")
    card = read_card(gate)
    failing = card is not None and card.get("verdict") == "FAIL"
    own = []
    items = []
    for place in ([directory] if isinstance(directory, str) else directory or []):
        items += [i for i in claimed_items(project, place) if i not in items]
    for item in items:
        path = os.path.join(folder, "quality-gate-%s.json" % re.sub(r"[^A-Za-z0-9._-]", "-", item))
        mine = read_card(path)
        if mine is not None:
            own.append((item, path, mine))
    for item, path, mine in own:
        if mine.get("verdict") == "FAIL":
            gate, card, failing = path, dict(mine, item=mine.get("item", item)), True
            break
    else:
        # The shared file's FAIL is another item's only when it says so and this one has its own verdict.
        named = card.get("item") if failing else None
        if failing and own and isinstance(named, str) and named and named not in [o[0] for o in own]:
            failing = False
    if not failing:
        return None
    blocking = [str(b) for b in card.get("blocking") or [] if isinstance(b, (str, int))]
    lines = ["QUALITY GATE VERDICT IS FAIL — %s" % gate,
             "  item: %s, run at: %s" % (card.get("item", "not recorded"), card.get("run_at", "not recorded"))]
    if blocking:
        lines.append("  blocking: %s" % ", ".join(blocking[:20]))
    lines += ["  A failing item is not pushed, opened as a PR/MR or merged (rules/delivery/ai-code-quality-gate.md).",
              "  Fix the blocking findings and run the gate again; the verdict file is rewritten by the gate,",
              "  not edited by hand. If this verdict belongs to another item, run the gate for this one."]
    return "\n".join(lines)


# ---- Which simple commands of a Bash command are hand-offs, and where they act -----------------

SEPARATORS = {";", ";;", "&", "&&", "|", "||", "|&", "(", ")", "\n"}
KEYWORDS = {"if", "then", "elif", "else", "do", "while", "until", "!", "{", "}", "time", "fi", "done"}
WRAPPERS = {"command", "exec", "nohup", "builtin", "noglob"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
# git options before the subcommand that take the next word as their value.
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env",
                     "--exec-path", "--list-cmds"}
API_FIELD_FLAGS = {"-f", "-F", "--field", "--raw-field", "--input"}


def tokens(command):
    lexer = shlex.shlex(command.replace("\\\n", " "), posix=True, punctuation_chars=";&|()<>\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def segments(words):
    current = []
    for word in words:
        if word in SEPARATORS or (word and set(word) <= set(";&|()\n")):
            if current:
                yield current
            current = []
        else:
            current.append(word)
    if current:
        yield current


def drop_redirections(words):
    out, skip = [], False
    for word in words:
        if skip:
            skip = False
            continue
        if word and set(word) <= set("<>&") and ("<" in word or ">" in word):
            skip = True          # the operator and its target (a file descriptor number stays behind)
            if out and out[-1].isdigit():
                out.pop()
            continue
        out.append(word)
    return out


def resolve(base, path):
    if path is None:
        return None
    if path.startswith("~"):
        path = os.path.expanduser(path)
    if "$" in path or "`" in path:
        return None              # not knowable from the text; the working directory is still checked
    if os.name == "nt" and re.match(r"/[A-Za-z](/|$)", path):
        path = path[1].upper() + ":" + (path[2:] or "/")     # Git Bash spells C:\work as /c/work
    if os.path.isabs(path):
        return os.path.normpath(path)
    return os.path.normpath(os.path.join(base, path)) if base else None


def command_word(words):
    """Strip assignments, keywords and wrappers; return the remaining argv."""
    i = 0
    while i < len(words):
        word = words[i].lstrip("`")
        if ASSIGNMENT.match(word) or word in KEYWORDS or word in WRAPPERS:
            i += 1
        elif word == "sudo":
            i += 1
            while i < len(words) and words[i].startswith("-"):
                i += 2 if words[i] in ("-u", "-g", "-C", "-D", "-h", "-p", "-U", "-r", "-t") else 1
        elif word == "env":
            i += 1
            while i < len(words) and (words[i].startswith("-") or ASSIGNMENT.match(words[i])):
                i += 2 if words[i] in ("-u", "-C", "-S", "--unset", "--chdir") else 1
        else:
            break
    argv = [w.strip("`") for w in words[i:]]
    if argv:
        argv[0] = os.path.basename(argv[0])
    return argv


def api_method(args):
    method, has_field = None, False
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ("-X", "--method") and i + 1 < len(args):
            method = args[i + 1].upper()
            i += 2
            continue
        if arg.startswith("--method="):
            method = arg.split("=", 1)[1].upper()
        elif arg.startswith("-X") and len(arg) > 2:
            method = arg[2:].upper()
        elif arg in API_FIELD_FLAGS or any(arg.startswith(f + "=") for f in API_FIELD_FLAGS if f.startswith("--")) \
                or re.match(r"^-[fF].", arg):
            has_field = True
        i += 1
    return method or ("POST" if has_field else "GET")


def api_endpoint(args):
    skip = False
    for arg in args:
        if skip:
            skip = False
            continue
        if arg in ("-X", "--method", "-f", "-F", "--field", "--raw-field", "--input", "-H", "--header",
                   "-q", "--jq", "-t", "--template", "--hostname", "--cache", "-p", "--preview"):
            skip = True
            continue
        if arg.startswith("-"):
            continue
        return arg.split("?", 1)[0].rstrip("/")
    return ""


def is_api_handoff(tool, args):
    endpoint = api_endpoint(args)
    method = api_method(args)
    if tool == "gh":
        if endpoint == "graphql":
            return any(re.search(r"\b(?:createPullRequest|mergePullRequest|enablePullRequestAutoMerge)\b", a)
                       for a in args)
        if re.search(r"(?:^|/)pulls$", endpoint) and method == "POST":
            return True
        return bool(re.search(r"(?:^|/)pulls/[^/]+/merge$", endpoint)) and method in ("PUT", "POST")
    if re.search(r"(?:^|/)merge_requests$", endpoint) and method == "POST":
        return True
    return bool(re.search(r"(?:^|/)merge_requests/[^/]+/merge$", endpoint)) and method in ("PUT", "POST")


TOOLS = {"git", "gh", "glab"}


def tool_handoffs(name, args, here):
    """The directories a git / gh / glab invocation hands off from, or []."""
    if name == "git":
        target, i = here, 0
        while i < len(args) and args[i].startswith("-"):
            if args[i] == "-C" and i + 1 < len(args):
                target = resolve(target, args[i + 1])
            if args[i] in GIT_VALUE_OPTIONS:
                i += 1
            i += 1
        if i < len(args) and args[i] == "push" and not any(a in ("--dry-run", "-n") for a in args[i + 1:]):
            return [target]
        return []
    kind = "pr" if name == "gh" else "mr"
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in ("-R", "--repo") else 1
    if i < len(args) and args[i] == kind and i + 1 < len(args) and args[i + 1] in ("create", "merge"):
        return [here]
    if i < len(args) and args[i] == "api" and is_api_handoff(name, args[i + 1:]):
        return [here]
    return []


def handoffs(command, cwd, depth=0):
    """The directories the hand-offs in `command` act on (one entry per hand-off)."""
    found = []
    here = cwd
    for words in segments(tokens(command)):
        argv = command_word(drop_redirections(words))
        if not argv:
            continue
        name, args = argv[0], argv[1:]
        if name in ("cd", "pushd"):
            target = next((a for a in args if not a.startswith("-") or a == "-"), None)
            if target is None and name == "cd":
                target = os.path.expanduser("~")
            here = here if target == "-" else resolve(here, target)
        elif name in SHELLS and depth < 4:
            for i, arg in enumerate(args):
                if re.match(r"^-[A-Za-z]*c[A-Za-z]*$", arg) and i + 1 < len(args):
                    found += handoffs(args[i + 1], here, depth + 1)
                    break
        elif name == "eval" and depth < 4:
            found += handoffs(" ".join(args), here, depth + 1)
        elif name in TOOLS:
            found += tool_handoffs(name, args, here)
        else:
            # A runner in front of the tool (`timeout 60 git push`, `xargs git push`, `nice -n 5`,
            # `ssh host git push`, `find … -exec git push`): judge from the first git/gh/glab word.
            for i, arg in enumerate(args):
                tool = os.path.basename(arg)
                if tool in TOOLS:
                    found += tool_handoffs(tool, args[i + 1:], here)
                    break
    return found


def handoffs_by_pattern(command, cwd):
    # The old text match, for a command shlex cannot split.
    option = r"(?:\s+(?:-[Cc]\s+\S+|--?[\w-]+(?:=\S+)?))*"
    for push in re.finditer(r"(?:^|[\s;&|(`'\"\\/])git" + option + r"\s+push(?P<rest>[^;&|\n]*)", command):
        if not re.search(r"(?:^|\s)(?:--dry-run|-n)(?:\s|$)", push.group("rest")):
            return [cwd]
    if re.search(r"(?:^|[\s;&|(`'\"])(?:gh\s+pr|glab\s+mr)\s+(?:create|merge)(?:\s|$)", command):
        return [cwd]
    if re.search(r"(?:gh|glab)\s+api\b.*(?:pulls|merge_requests)", command):
        return [cwd]
    return []


if mode == "exact":
    project = find_project(start, True)
    message = refusal(project, os.getcwd()) if project else None
    if message:
        print(message)
        sys.exit(3)
    sys.exit(0)

command = os.environ.get("GATE_COMMAND", "")
try:
    targets = handoffs(command, start)
except ValueError:
    targets = handoffs_by_pattern(command, start)
if not targets:
    sys.exit(0)
messages, projects = [], {}
for directory in [t for t in targets if t] + [start]:
    project = find_project(directory, False)
    if project:
        projects.setdefault(project, []).append(directory)
for project, directories in projects.items():
    # The checkouts the hand-offs act on say whose verdict applies; the working directory is last.
    message = refusal(project, directories)
    if message:
        messages.append(message)
if messages:
    print("\n".join(messages))
    sys.exit(3)
sys.exit(0)
PY
}

if [ "$#" -gt 0 ]; then
  STATUS=0
  for PROJECT in "$@"; do
    gate exact "$PROJECT" >&2 || STATUS=1
  done
  exit "$STATUS"
fi

INPUT=$(cat)
# Nearly every Bash call ends here, before anything is parsed. `pulls`, `merge_requests` and
# `PullRequest` let the `gh api` / `glab api` forms through to the parser.
case "$INPUT" in *push*|*"pr "*|*"mr "*|*pulls*|*merge_requests*|*PullRequest*) ;; *) exit 0 ;; esac

if ! command -v python3 >/dev/null 2>&1; then
  # The verdict cannot be read. Say so for anything that looks like a hand-off, then let it pass.
  if printf '%s' "$INPUT" | grep -Eq '"tool_name"[[:space:]]*:[[:space:]]*"Bash"' &&
     printf '%s' "$INPUT" | grep -Eq 'git[^;&|]*push|(gh|glab)[^;&|]*(pr|mr|api)'; then
    . "$HERE/claim.sh"
    ID=$(printf '%s' "$INPUT" | grep -Eo '"tool_use_id"[[:space:]]*:[[:space:]]*"[^"]*"' | sed -E 's/.*"([^"]*)"$/\1/')
    claim_once block-on-gate-fail-nopython "$ID" &&
      echo "block-on-gate-fail: python3 is not on PATH, so the quality gate verdict was not checked for this push/PR/MR." >&2
  fi
  exit 0
fi

. "$HERE/hook_input.sh"
[ "$(hook_field "$INPUT" tool_name)" = "Bash" ] || exit 0
COMMAND=$(hook_field "$INPUT" tool_input.command)
CWD=$(hook_field "$INPUT" cwd)
[ -n "$CWD" ] || CWD="$PWD"

MESSAGE=$(GATE_COMMAND="$COMMAND" gate hook "$CWD")
[ "$?" -eq 3 ] || exit 0

. "$HERE/claim.sh"
claim_once block-on-gate-fail "$(hook_field "$INPUT" tool_use_id)" || exit 0
echo "$MESSAGE" >&2
exit 2
