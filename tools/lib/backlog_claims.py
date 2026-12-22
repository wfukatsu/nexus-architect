#!/usr/bin/env python3
"""Claims, worktrees and shared-file writes for backlog delivery by more than one person at a time.

`reports/backlog/claims.json` records who is working on which Issue, in which worktree and on
which branch, and toward which integration branch. `/architect:deliver-backlog` skips Issues someone
else holds; `/architect:implement-backlog` claims the Issue after its plan is confirmed and works in
the Issue's own worktree; `/architect:merge-issue` releases the claim after the merge
(skills/common/backlog-claims.md).

    python3 tools/lib/backlog_claims.py <project_dir> claim <item> [by=…] [branch=…] [worktree=…] [integration=…] [steal=true]
    python3 tools/lib/backlog_claims.py <project_dir> release <item> [by=…] [reason=…] [force=true]
    python3 tools/lib/backlog_claims.py <project_dir> list [active=true|false] [format=text|json]
    python3 tools/lib/backlog_claims.py <project_dir> verify <item> by=<login> tracker=<login|none>
    python3 tools/lib/backlog_claims.py <project_dir> stale [days=7] [format=text|json]
    python3 tools/lib/backlog_claims.py <project_dir> worktree add <item> [root=…] [branch=…] [base=…] [by=…] [steal=true]
    python3 tools/lib/backlog_claims.py <project_dir> worktree remove <item> [force=true] [ignored=discard]
    python3 tools/lib/backlog_claims.py <project_dir> shared-hash <reports/backlog/…>
    python3 tools/lib/backlog_claims.py <project_dir> shared-update <reports/backlog/…> <content-file> [mode=replace|append] [expect=<sha256|absent>]

`claim` exits 3 when another person holds the item (the holder is printed) unless `steal=true`,
which releases the holder's claim as `stolen` (an ITEM_RELEASED event naming the taker) and
records the previous holder in the new claim's `stolen_from`. The default `by` is
`git config user.name`; with none set, `by=` is required (exit 2) — a claim by "unknown" would
make every unnamed person one holder. Skills pass `by=<tracker login>`, the same identity the
tracker's assignee and `claim::<login>` label use.

`verify` is the tracker check a skill runs right before it writes an Issue's claim label and again
right after: `tracker=` is the login the tracker names on the Issue (`none` when unheld). It exits 3
when another login holds the Issue on the tracker — the file never overrules the tracker.

`worktree add` takes the claim inside the same lock as the worktree creation: an unheld item is
claimed for `by` (exit 3 when someone else holds it, unless `steal=true`), so a worktree never exists
for an Issue nobody holds. It creates `<root>/<item>` (`root` defaults to `../<repository>-worktrees`
beside the repository's top level, and a relative `root` is taken from there; a
`#42` item becomes `issue-42`) on `branch` (default `feat/<item>`), from `base` (default the current
branch) — a new branch, or the existing one — and records the path and branch on the claim in the
claims file of `<project_dir>` (a project in a subdirectory of its repository keeps its own).
`worktree remove` refuses a checkout with modified or untracked files (they are listed; `force=true`
discards them) and keeps the branch. Git-ignored files are work too — a `.env.local`, a local
database — and `git worktree remove` deletes them without a word, so a checkout holding only
ignored files is refused the same way, the entries marked `!!`; `ignored=discard` removes it once
a person has looked at the list (build output is the usual content).

`release` on an item with no active claim exits 4 (nothing to release; not a usage error). A
release by someone other than the holder exits 3 unless `reason=merged` or `reason=tracker`, or
`force=true`.

`stale` lists active claims not refreshed for `days` (default 7). It reports only; nothing expires.

`shared-update` writes one of the shared delivery files (manifest, decisions, review knowledge base,
follow-up queue) under `reports/backlog/shared-files.lock`. With `expect=<sha>` (from `shared-hash`
read before the edit) it refuses (exit 3) when the file changed since it was read, so the caller
re-reads and re-applies. `mode=append` adds the content at the end.

Every claims write holds `claims.json.lock` around read-modify-write and goes through a per-process
temp file, so two claimers of one item never both win. Every claim, release and worktree is an audit
event (ITEM_CLAIMED / ITEM_RELEASED). Exit 0; 1 when the project is not a git repository or git
fails; 2 on a usage error; 3 on a contested claim, a dirty worktree, a changed shared file or a
tracker holder that is not this login; 4 on a release with no active claim.

The file is this checkout's record; the tracker (assignee + `claim::<login>` label) is the fact
other machines see — skills/common/backlog-claims.md says which skill writes which.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atomic_replace  # noqa: E402
import file_lock  # noqa: E402
try:
    import audit_log as AUDIT  # noqa: E402
except Exception:  # pragma: no cover
    AUDIT = None

CLAIMS = "reports/backlog/claims.json"
SHARED_ROOT = "reports/backlog"
SHARED_LOCK = "reports/backlog/shared-files.lock"
ITEM_RE = re.compile(r"^[A-Za-z0-9#][A-Za-z0-9._#-]*$")


class Dirty(Exception):
    """The worktree has uncommitted work; `changes` are the `git status --porcelain` lines."""

    def __init__(self, worktree, changes, only_ignored=False):
        super().__init__(worktree)
        self.worktree, self.changes, self.only_ignored = worktree, changes, only_ignored


class Contested(Exception):
    def __init__(self, holder):
        super().__init__("held by %s" % holder["claimed_by"])
        self.holder = holder


class NoClaim(KeyError):
    """release on an item with no active claim here (exit 4)."""


class Changed(Exception):
    """A shared file changed since the caller read it (exit 3)."""

    def __init__(self, path, current):
        super().__init__("%s changed since it was read (now %s)" % (path, current))
        self.path, self.current = path, current


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def claims_path(project_dir):
    return os.path.join(project_dir, CLAIMS)


def load(project_dir):
    path = claims_path(project_dir)
    if not os.path.exists(path):
        return {"schema_version": 1, "claims": []}
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or not isinstance(data.get("claims"), list):
        raise ValueError("%s is not a claims file" % path)
    return data


def locked(project_dir):
    """Hold `claims.json.lock` for a read-modify-write of the claims file."""
    return file_lock.locked(file_lock.beside(claims_path(project_dir)))


def shared_locked(project_dir):
    """Hold `shared-files.lock` for a check-and-write of a shared delivery file."""
    return file_lock.locked(os.path.join(project_dir, SHARED_LOCK))


def save(project_dir, data):
    path = claims_path(project_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    atomic_replace.replace(tmp, path)


def actor(project_dir, by=None):
    """`by`, else `git config user.name`; never a placeholder — one "unknown" holding every
    unnamed person's Issues would defeat the claim."""
    if by:
        return by
    name = AUDIT.actor_name(project_dir) if AUDIT else None
    if not name:
        raise ValueError("git config user.name is not set here; pass by=<name>")
    return name


def active(data, item):
    return next((c for c in data["claims"] if c["item"] == item and not c.get("released_at")), None)


def _audit(project_dir, event, item, who, detail):
    if AUDIT is None:
        return
    try:
        AUDIT.append_event(project_dir, event, phase=item, actor=who, detail=detail)
    except Exception:
        pass


def _take(data, item, who, branch, worktree, integration, steal):
    """Claim `item` for `who` inside `data` (the caller holds the lock and saves).

    Returns (record, created, stolen_from). Raises Contested before any change when another
    person holds the item and `steal` is not set."""
    current = active(data, item)
    stolen_from = None
    if current and current["claimed_by"] != who:
        if not steal:
            raise Contested(current)
        current["released_at"] = now_iso()
        current["released_by"] = who
        current["reason"] = "stolen"
        stolen_from = current["claimed_by"]
    elif current:
        # The same person again: refresh what they told us, keep the claim.
        for key, value in (("branch", branch), ("worktree", worktree), ("integration_branch", integration)):
            if value:
                current[key] = value
        current["updated_at"] = now_iso()
        return current, False, None
    record = {"item": item, "claimed_by": who, "claimed_at": now_iso(), "updated_at": now_iso(),
              "branch": branch or None, "worktree": worktree or None,
              "integration_branch": integration or None, "stolen_from": stolen_from,
              "released_at": None, "released_by": None, "reason": None}
    data["claims"].append(record)
    return record, True, stolen_from


def _events(project_dir, item, who, created, stolen_from, detail):
    if stolen_from:
        _audit(project_dir, "ITEM_RELEASED", item, who, "stolen from %s" % stolen_from)
    if created:
        _audit(project_dir, "ITEM_CLAIMED", item, who,
               "stolen from %s" % stolen_from if stolen_from else (detail or "claimed"))


def claim(project_dir, item, by=None, branch=None, worktree=None, integration=None, steal=False):
    if not ITEM_RE.match(item or ""):
        raise ValueError("item must be a backlog id such as I1.2.3 or #42")
    who = actor(project_dir, by)
    with locked(project_dir):
        data = load(project_dir)
        record, created, stolen_from = _take(data, item, who, branch, worktree, integration, steal)
        save(project_dir, data)
    _events(project_dir, item, who, created, stolen_from, branch)
    return record, created


# Reasons anyone may release with: the Issue is finished, or the tracker says the claim is gone.
RELEASE_BY_ANYONE = ("merged", "tracker")


def release(project_dir, item, by=None, reason=None, force=False):
    """Close the active claim. Only its holder may give a claim up — another person's release is
    Contested (exit 3) unless the reason is one of RELEASE_BY_ANYONE (a colleague may merge the
    Issue, the tracker may already have released it) or `force` (a person said so)."""
    who = actor(project_dir, by)
    with locked(project_dir):
        data = load(project_dir)
        current = active(data, item)
        if current is None:
            raise NoClaim(item)
        if (current["claimed_by"] != who and not force
                and (reason or "").strip() not in RELEASE_BY_ANYONE):
            raise Contested(current)
        current["released_at"] = now_iso()
        current["released_by"] = who
        current["reason"] = (reason or "").strip() or "released"
        save(project_dir, data)
    _audit(project_dir, "ITEM_RELEASED", item, who, current["reason"])
    return current


def listing(project_dir, only_active=True):
    data = load(project_dir)
    return [c for c in data["claims"] if not only_active or not c.get("released_at")]


def verify(project_dir, item, by, tracker):
    """Compare the tracker's holder with `by`. `tracker` is the login the tracker names on the
    Issue, or '' / 'none' when it is unheld. Run it right before the claim label is written and
    again right after (a read-back): another login there means the Issue is contested."""
    if not ITEM_RE.match(item or ""):
        raise ValueError("item must be a backlog id such as I1.2.3 or #42")
    if not by:
        raise ValueError("verify needs by=<login>")
    tracker = (tracker or "").strip()
    unheld = tracker.lower() in ("", "none")
    local = None
    if os.path.isfile(claims_path(project_dir)):
        local = active(load(project_dir), item)
    return {"item": item, "by": by, "tracker": None if unheld else tracker,
            "ok": unheld or tracker == by,
            "local_holder": local["claimed_by"] if local else None}


def stale(project_dir, days=7):
    """Active claims not refreshed for `days`. Reporting only: nothing expires on its own."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    out = []
    for c in listing(project_dir, True):
        stamp = datetime.fromisoformat(c.get("updated_at") or c["claimed_at"])
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        if stamp < cutoff:
            out.append(c)
    return out


def render_text(claims):
    if not claims:
        return "no claims"
    out = []
    for c in claims:
        state = "released %s (%s)" % (c["released_at"], c.get("reason")) if c.get("released_at") else "active"
        out.append("%-10s %-20s %s  branch=%s  worktree=%s%s  [%s]" % (
            c["item"], c["claimed_by"], c["claimed_at"], c.get("branch") or "-", c.get("worktree") or "-",
            ("  -> %s" % c["integration_branch"]) if c.get("integration_branch") else "", state))
    return "\n".join(out)


# ---------------------------------------------------------------------------- shared files
def _shared_path(project_dir, rel):
    norm = os.path.normpath(rel or "").replace(os.sep, "/")     # either separator names the same file
    if os.path.isabs(rel or "") or not norm.startswith(SHARED_ROOT + "/") or ".." in norm.split("/"):
        raise ValueError("shared file must be under %s/: %r" % (SHARED_ROOT, rel))
    return os.path.join(project_dir, norm)


def _digest(path):
    if not os.path.exists(path):
        return "absent"
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def shared_hash(project_dir, rel):
    path = _shared_path(project_dir, rel)
    with shared_locked(project_dir):
        return _digest(path)


def shared_update(project_dir, rel, text, mode="replace", expect=None):
    """Write a shared delivery file under the shared lock. `expect` is the digest the caller read;
    a different digest now means someone else wrote it first (Changed)."""
    if mode not in ("replace", "append"):
        raise ValueError("mode must be replace or append")
    path = _shared_path(project_dir, rel)
    with shared_locked(project_dir):
        current = _digest(path)
        if expect is not None and expect != current:
            raise Changed(rel, current)
        old = ""
        if os.path.exists(path):
            with open(path, encoding="utf-8", newline="") as fh:
                old = fh.read()
        new = text if mode == "replace" else old + text
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = "%s.%d.tmp" % (path, os.getpid())
        # No newline translation either way: the digest returned below is of the bytes on disk, and
        # the next writer's `expect` is compared with them.
        with open(tmp, "w", encoding="utf-8", newline="") as fh:
            fh.write(new)
        atomic_replace.replace(tmp, path)
    return {"path": rel, "sha256": hashlib.sha256(new.encode("utf-8")).hexdigest(), "mode": mode}


# ---------------------------------------------------------------------------- worktrees
def _git(project_dir, *args):
    return subprocess.run(["git", "-C", project_dir] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")


def _branch_exists(project_dir, branch):
    return _git(project_dir, "show-ref", "--verify", "--quiet", "refs/heads/%s" % branch).returncode == 0


def worktree_add(project_dir, item, root=None, branch=None, base=None, by=None, steal=False):
    """Create the item's worktree and record it on the item's claim, in one locked step.

    An item another person holds is refused (`Contested`) unless `steal`, which takes the claim
    first. An unheld item is claimed for `by` here, so no worktree exists for an unclaimed Issue."""
    top = _git(project_dir, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise OSError("not a git repository: %s" % project_dir)
    # The claims file and the audit log stay under the caller's project directory, as claim,
    # release and list read them; the repository's top level only places the worktree root.
    repo = top.stdout.strip()
    if not ITEM_RE.match(item or ""):
        raise ValueError("item must be a backlog id such as I1.2.3 or #42")
    who = actor(project_dir, by)
    root = root or os.path.join(os.path.dirname(repo), os.path.basename(repo) + "-worktrees")
    root = root if os.path.isabs(root) else os.path.normpath(os.path.join(repo, root))
    safe = item.replace("#", "issue-")
    path = os.path.join(root, safe)
    branch = branch or "feat/%s" % safe
    if base is None:
        head = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
        base = head.stdout.strip() if head.returncode == 0 else "HEAD"
    with locked(project_dir):
        data = load(project_dir)
        record, created, stolen_from = _take(data, item, who, None, None, None, steal)
        os.makedirs(root, exist_ok=True)
        if _branch_exists(repo, branch):
            result = _git(repo, "worktree", "add", path, branch)
        else:
            result = _git(repo, "worktree", "add", "-b", branch, path, base)
        if result.returncode != 0:
            raise OSError((result.stderr or result.stdout).strip())
        record["worktree"], record["branch"], record["updated_at"] = path, branch, now_iso()
        save(project_dir, data)
    _events(project_dir, item, who, created, stolen_from, branch)
    return {"item": item, "worktree": path, "branch": branch, "base": base, "claimed": created}


def worktree_remove(project_dir, item, force=False, ignored_ok=False):
    """Remove the item's worktree, keeping its branch. Uncommitted work is never discarded
    silently: a checkout with modified or untracked files raises `Dirty` unless `force`, and one
    with git-ignored files (which git itself would delete silently) unless `ignored_ok` or `force`."""
    data = load(project_dir)
    current = active(data, item) or next(
        (c for c in reversed(data["claims"]) if c["item"] == item and c.get("worktree")), None)
    if not current or not current.get("worktree"):
        raise KeyError(item)
    if not force and os.path.isdir(current["worktree"]):
        status = _git(current["worktree"], "status", "--porcelain", "--untracked-files=all", "--ignored")
        if status.returncode != 0:
            raise OSError((status.stderr or status.stdout).strip())
        lines = [line for line in status.stdout.splitlines() if line.strip()]
        changes = [line for line in lines if not line.startswith("!!")]
        if changes or (lines and not ignored_ok):
            raise Dirty(current["worktree"], lines if changes else lines[:50], only_ignored=not changes)
    result = _git(project_dir, "worktree", "remove", *(["--force"] if force else []), current["worktree"])
    if result.returncode != 0:
        raise OSError((result.stderr or result.stdout).strip())
    with locked(project_dir):
        data = load(project_dir)
        current = active(data, item) or next(
            (c for c in reversed(data["claims"]) if c["item"] == item and c.get("worktree")), None)
        if current:
            current["worktree"] = None
            current["updated_at"] = now_iso()
            save(project_dir, data)
    return {"item": item, "removed": True}


def _kv(args, allowed):
    out = {}
    for arg in args:
        key, sep, value = arg.partition("=")
        if not sep or key not in allowed:
            raise ValueError("expected one of %s as key=value, got %r" % (", ".join(allowed), arg))
        out[key] = value
    return out


def _tf(value):
    return (value or "").lower() == "true"


def main(argv):
    if len(argv) < 2:
        sys.stderr.write(__doc__)
        return 2
    project, verb = argv[0], argv[1]
    if not os.path.isdir(project):
        sys.stderr.write("backlog_claims: not a directory: %s\n" % project)
        return 2
    try:
        if verb == "claim":
            if len(argv) < 3:
                raise ValueError("claim needs <item>")
            kv = _kv(argv[3:], ("by", "branch", "worktree", "integration", "steal"))
            record, created = claim(project, argv[2], kv.get("by"), kv.get("branch"), kv.get("worktree"),
                                    kv.get("integration"), _tf(kv.get("steal")))
            sys.stdout.write(json.dumps({"item": record["item"], "claimed_by": record["claimed_by"],
                                         "created": created, "stolen_from": record.get("stolen_from")}) + "\n")
            return 0
        if verb == "release":
            if len(argv) < 3:
                raise ValueError("release needs <item>")
            kv = _kv(argv[3:], ("by", "reason", "force"))
            record = release(project, argv[2], kv.get("by"), kv.get("reason"), _tf(kv.get("force")))
            sys.stdout.write(json.dumps({"item": record["item"], "released_by": record["released_by"],
                                         "reason": record["reason"]}) + "\n")
            return 0
        if verb == "list":
            kv = _kv(argv[2:], ("active", "format"))
            claims = listing(project, kv.get("active", "true").lower() != "false")
            if kv.get("format", "text") == "json":
                sys.stdout.write(json.dumps(claims, ensure_ascii=False, indent=2) + "\n")
            else:
                sys.stdout.write(render_text(claims) + "\n")
            return 0
        if verb == "verify":
            if len(argv) < 3:
                raise ValueError("verify needs <item> by=<login> tracker=<login|none>")
            kv = _kv(argv[3:], ("by", "tracker"))
            if "tracker" not in kv:
                raise ValueError("verify needs tracker=<login|none>, the holder the tracker names now")
            result = verify(project, argv[2], kv.get("by"), kv["tracker"])
            sys.stdout.write(json.dumps(result) + "\n")
            if not result["ok"]:
                sys.stderr.write("backlog_claims: %s is held on the tracker by %s, not %s\n" % (
                    argv[2], result["tracker"], result["by"]))
                return 3
            return 0
        if verb == "stale":
            kv = _kv(argv[2:], ("days", "format"))
            try:
                days = int(kv.get("days", "7"))
            except ValueError:
                raise ValueError("days must be a whole number")
            found = stale(project, days)
            if kv.get("format", "text") == "json":
                sys.stdout.write(json.dumps(found, ensure_ascii=False, indent=2) + "\n")
            else:
                sys.stdout.write((render_text(found) if found else "no stale claims (>%d days)" % days) + "\n")
            return 0
        if verb == "shared-hash":
            if len(argv) < 3:
                raise ValueError("shared-hash needs <reports/backlog/...>")
            sys.stdout.write(shared_hash(project, argv[2]) + "\n")
            return 0
        if verb == "shared-update":
            if len(argv) < 4:
                raise ValueError("shared-update needs <reports/backlog/...> <content-file>")
            kv = _kv(argv[4:], ("mode", "expect"))
            with open(argv[3], encoding="utf-8") as fh:
                text = fh.read()
            result = shared_update(project, argv[2], text, kv.get("mode", "replace"), kv.get("expect"))
            sys.stdout.write(json.dumps(result) + "\n")
            return 0
        if verb == "worktree":
            if len(argv) < 4 or argv[2] not in ("add", "remove"):
                raise ValueError("worktree needs add|remove <item>")
            if argv[2] == "add":
                kv = _kv(argv[4:], ("root", "branch", "base", "by", "steal"))
                sys.stdout.write(json.dumps(worktree_add(project, argv[3], kv.get("root"), kv.get("branch"),
                                                         kv.get("base"), kv.get("by"),
                                                         _tf(kv.get("steal")))) + "\n")
            else:
                kv = _kv(argv[4:], ("force", "ignored"))
                if kv.get("ignored") not in (None, "discard"):
                    raise ValueError("ignored takes only `discard`")
                sys.stdout.write(json.dumps(worktree_remove(project, argv[3], _tf(kv.get("force")),
                                                            kv.get("ignored") == "discard")) + "\n")
            return 0
        raise ValueError("verb must be claim, release, list, verify, stale, worktree, shared-hash or shared-update")
    except NoClaim as exc:
        sys.stderr.write("backlog_claims: no active claim on %s (nothing to release)\n" % exc.args[0])
        return 4
    except Dirty as exc:
        hint = ("holds only git-ignored files, which removing the worktree deletes "
                "(ignored=discard once you have looked at them)" if exc.only_ignored
                else "has uncommitted work (force=true to discard it)")
        sys.stderr.write("backlog_claims: %s %s:\n  %s\n" % (exc.worktree, hint, "\n  ".join(exc.changes)))
        return 3
    except Contested as exc:
        sys.stderr.write("backlog_claims: %s is held by %s since %s (steal=true to take it)\n" % (
            exc.holder["item"], exc.holder["claimed_by"], exc.holder["claimed_at"]))
        return 3
    except Changed as exc:
        sys.stderr.write("backlog_claims: %s — re-read it and apply the change again\n" % exc)
        return 3
    except KeyError as exc:
        sys.stderr.write("backlog_claims: no active claim on %s\n" % exc.args[0])
        return 2
    except ValueError as exc:
        sys.stderr.write("backlog_claims: %s\n" % exc)
        return 2
    except OSError as exc:
        sys.stderr.write("backlog_claims: %s\n" % exc)
        return 1


if __name__ == "__main__":
    for _stream in (sys.stdin, sys.stdout, sys.stderr):  # UTF-8 on every platform (tools/utf8_stdio.test.py)
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
