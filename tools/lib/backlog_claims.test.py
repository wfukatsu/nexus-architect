#!/usr/bin/env python3
"""Contract test for tools/lib/backlog_claims.py — claims and per-Issue worktrees.

Usage: python3 tools/lib/backlog_claims.test.py     (exit 1 on failure)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backlog_claims as C  # noqa: E402
import audit_log as A  # noqa: E402

FAILURES = 0


def check(name, cond, detail=""):
    global FAILURES
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           "" if cond or not detail else " -- %r" % (detail,)))
    if not cond:
        FAILURES += 1


def git(repo, *args):
    return subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True)


def cli(project, *args):
    return subprocess.run([sys.executable, os.path.join(HERE, "backlog_claims.py"), project] + list(args),
                          capture_output=True, text=True)


def main():
    root = tempfile.mkdtemp(prefix="nx-claims-")
    try:
        repo = os.path.join(root, "proj")
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True)
        git(repo, "config", "user.name", "Alice Dev")
        git(repo, "config", "user.email", "a@example.invalid")
        with open(os.path.join(repo, "README.md"), "w") as fh:
            fh.write("x\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "init")

        print("claims")
        rec, created = C.claim(repo, "I1.2.3", branch="feat/I1.2.3")
        check("a claim records who (git user.name), when and the branch, under reports/backlog/claims.json",
              created and rec["claimed_by"] == "Alice Dev" and rec["branch"] == "feat/I1.2.3"
              and os.path.isfile(os.path.join(repo, "reports", "backlog", "claims.json")), rec)
        rec2, created = C.claim(repo, "I1.2.3", worktree="/tmp/x")
        check("the same person again refreshes the claim instead of adding one",
              not created and rec2["worktree"] == "/tmp/x" and len(C.listing(repo)) == 1)
        try:
            C.claim(repo, "I1.2.3", by="Bob Dev")
            check("another person is refused", False)
        except C.Contested as exc:
            check("another person is refused, and told who holds it", exc.holder["claimed_by"] == "Alice Dev")
        rec3, created = C.claim(repo, "I1.2.3", by="Bob Dev", steal=True)
        all_claims = C.listing(repo, only_active=False)
        check("steal=true takes it, releasing the old claim as stolen and recording the previous holder",
              created and rec3["claimed_by"] == "Bob Dev" and rec3["stolen_from"] == "Alice Dev"
              and all_claims[0]["reason"] == "stolen" and all_claims[0]["released_by"] == "Bob Dev"
              and len(C.listing(repo)) == 1, all_claims)
        C.claim(repo, "I1.2.4", by="Alice Dev", integration="integration/E1")
        released = C.release(repo, "I1.2.4", by="Alice Dev", reason="merged")
        check("release closes the active claim with a reason", released["released_at"] and released["reason"] == "merged"
              and [c["item"] for c in C.listing(repo)] == ["I1.2.3"])
        try:
            C.release(repo, "I1.2.4")
            check("releasing an item with no active claim is refused", False)
        except KeyError:
            check("releasing an item with no active claim is refused", True)
        try:
            C.claim(repo, "../etc")
            check("an item id that is not an id is refused", False)
        except ValueError:
            check("an item id that is not an id is refused", True)
        events = [(e["event"], e["phase"], e["actor"]) for e in A.read_events(repo)]
        check("claims and releases are audit events; a steal releases the holder's claim first",
              events == [("ITEM_CLAIMED", "I1.2.3", "Alice Dev"), ("ITEM_RELEASED", "I1.2.3", "Bob Dev"),
                         ("ITEM_CLAIMED", "I1.2.3", "Bob Dev"),
                         ("ITEM_CLAIMED", "I1.2.4", "Alice Dev"), ("ITEM_RELEASED", "I1.2.4", "Alice Dev")], events)
        check("the steal's release names the previous holder",
              A.read_events(repo, event="ITEM_RELEASED")[0]["detail"] == "stolen from Alice Dev")
        check("the text listing shows the integration branch and state",
              "I1.2.3" in C.render_text(C.listing(repo)) and "-> integration/E1" in C.render_text(C.listing(repo, False)))

        print("worktrees")
        try:
            C.worktree_add(repo, "I1.2.3")          # Alice (git user.name) on Bob's Issue
            check("a worktree on an Issue another person holds is refused", False)
        except C.Contested as exc:
            check("a worktree on an Issue another person holds is refused", exc.holder["claimed_by"] == "Bob Dev")
        check("the refusal exits 3 on the command line", cli(repo, "worktree", "add", "I1.2.3").returncode == 3)
        wt = C.worktree_add(repo, "I1.2.3", by="Bob Dev")
        check("a worktree is created under ../<project>-worktrees/<item> on feat/<item> from the current branch",
              os.path.realpath(wt["worktree"]) == os.path.realpath(os.path.join(root, "proj-worktrees", "I1.2.3"))
              and wt["branch"] == "feat/I1.2.3"
              and wt["base"] == "main" and os.path.isfile(os.path.join(wt["worktree"], "README.md")), wt)
        check("the claim records the worktree and branch",
              C.listing(repo)[0]["worktree"] == wt["worktree"] and C.listing(repo)[0]["branch"] == "feat/I1.2.3")
        known = [line[len("worktree "):] for line in git(repo, "worktree", "list", "--porcelain").stdout.splitlines()
                 if line.startswith("worktree ")]       # git spells a path its own way: compare the files
        check("git knows the worktree",
              any(os.path.realpath(k) == os.path.realpath(wt["worktree"]) for k in known), known)
        with open(os.path.join(wt["worktree"], "f.txt"), "w") as fh:
            fh.write("draft\n")
        try:
            C.worktree_remove(repo, "I1.2.3")
            check("a worktree with uncommitted work is refused", False)
        except C.Dirty as exc:
            check("a worktree with uncommitted work is refused, naming the files",
                  exc.changes == ["?? f.txt"] and os.path.isfile(os.path.join(wt["worktree"], "f.txt")), exc.changes)
        r = cli(repo, "worktree", "remove", "I1.2.3")
        check("the refusal exits 3 and lists the files", r.returncode == 3 and "f.txt" in r.stderr
              and os.path.isdir(wt["worktree"]), (r.returncode, r.stderr))
        with open(os.path.join(wt["worktree"], "f.txt"), "w") as fh:
            fh.write("w\n")
        git(wt["worktree"], "add", "-A")
        git(wt["worktree"], "commit", "-qm", "work")
        removed = C.worktree_remove(repo, "I1.2.3")
        check("remove deletes the worktree directory but keeps the branch and its commit",
              removed["removed"] and not os.path.exists(wt["worktree"])
              and git(repo, "show-ref", "--verify", "--quiet", "refs/heads/feat/I1.2.3").returncode == 0)
        wt2 = C.worktree_add(repo, "I1.2.3", root=os.path.join(root, "custom"), steal=True)
        check("steal=true on worktree add takes the claim first",
              C.listing(repo)[0]["claimed_by"] == "Alice Dev" and C.listing(repo)[0]["stolen_from"] == "Bob Dev"
              and C.listing(repo)[0]["worktree"] == wt2["worktree"], C.listing(repo))
        check("an existing branch is checked out rather than recreated, under a custom root",
              os.path.realpath(wt2["worktree"]) == os.path.realpath(os.path.join(root, "custom", "I1.2.3"))
              and os.path.isfile(os.path.join(wt2["worktree"], "f.txt")))
        wt3 = C.worktree_add(repo, "#42", root=os.path.join(root, "custom"), base="main")
        check("a #iid item gets a filesystem-safe directory and branch",
              wt3["worktree"].endswith("issue-42") and wt3["branch"] == "feat/issue-42")
        with open(os.path.join(wt3["worktree"], "scratch.txt"), "w") as fh:
            fh.write("x\n")
        check("a worktree on an unheld item claims it for the creator, in the same step",
              C.listing(repo)[-1]["item"] == "#42" and C.listing(repo)[-1]["claimed_by"] == "Alice Dev"
              and C.listing(repo)[-1]["worktree"] == wt3["worktree"] and wt3["claimed"] is True)
        gi = C.worktree_add(repo, "I9.9", by="Alice Dev")
        with open(os.path.join(gi["worktree"], ".gitignore"), "w") as fh:
            fh.write(".env.local\n")
        subprocess.run(["git", "-C", gi["worktree"], "add", ".gitignore"], check=True)
        subprocess.run(["git", "-C", gi["worktree"], "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "commit", "-qm", "ignore"], check=True)
        with open(os.path.join(gi["worktree"], ".env.local"), "w") as fh:
            fh.write("LOCAL=1\n")
        try:
            C.worktree_remove(repo, "I9.9")
            check("a worktree holding only git-ignored files is not removed silently", False)
        except C.Dirty as exc:
            check("a worktree holding only git-ignored files is not removed silently",
                  exc.only_ignored and any(".env.local" in c for c in exc.changes) and os.path.exists(gi["worktree"]), exc.changes)
        r = cli(repo, "worktree", "remove", "I9.9")
        check("…the command line exits 3 and names ignored=discard", r.returncode == 3 and "ignored=discard" in r.stderr, r.stderr)
        check("ignored=discard removes it once a person has looked",
              C.worktree_remove(repo, "I9.9", ignored_ok=True)["removed"] and not os.path.exists(gi["worktree"]))
        try:
            C.release(repo, "I9.9", by="Mallory", reason="aborted")
            check("only the holder gives a claim up", False)
        except C.Contested:
            check("only the holder gives a claim up", True)
        check("a colleague's merge releases it", C.release(repo, "I9.9", by="Mallory", reason="merged")["released_by"] == "Mallory")
        check("force=true discards uncommitted work on request",
              C.worktree_remove(repo, "#42", force=True)["removed"] and not os.path.exists(wt3["worktree"]))
        C.release(repo, "#42", by="Alice Dev", reason="done")
        sub = os.path.join(repo, "services", "orders")
        os.makedirs(sub)
        ws = C.worktree_add(sub, "I7.7", by="Carol Dev")
        check("a project in a subdirectory of its repository keeps the claim and audit event in its own directory",
              [c["item"] for c in C.listing(sub)] == ["I7.7"] and C.listing(sub)[0]["worktree"] == ws["worktree"]
              and "I7.7" not in [c["item"] for c in C.listing(repo, only_active=False)]
              and [e["phase"] for e in A.read_events(sub, event="ITEM_CLAIMED")] == ["I7.7"]
              and "I7.7" not in [e["phase"] for e in A.read_events(repo, event="ITEM_CLAIMED")],
              (C.listing(sub), C.listing(repo, only_active=False)))
        check("…the worktree itself is a checkout of the whole repository beside its top level",
              os.path.realpath(ws["worktree"]) == os.path.realpath(os.path.join(root, "proj-worktrees", "I7.7"))
              and os.path.isfile(os.path.join(ws["worktree"], "README.md")), ws)
        try:
            C.worktree_add(sub, "I7.7", by="Dave Dev")
            check("…so a second person is refused the Issue claim, list and release read", False)
        except C.Contested as exc:
            check("…so a second person is refused the Issue claim, list and release read",
                  exc.holder["claimed_by"] == "Carol Dev")
        check("…and the subdirectory's worktree remove finds and clears it",
              C.worktree_remove(sub, "I7.7")["removed"] and not os.path.exists(ws["worktree"])
              and C.listing(sub)[0]["worktree"] is None)
        C.release(sub, "I7.7", by="Carol Dev", reason="done")
        try:
            C.worktree_add(os.path.join(root, "notrepo"), "I1")
            check("a non-repository is an error", False)
        except OSError:
            check("a non-repository is an error", True)

        print("command line")
        r = cli(repo, "claim", "I2.1", "by=Carol", "branch=feat/I2.1", "integration=integration/E2")
        check("claim prints the holder", r.returncode == 0 and json.loads(r.stdout)["claimed_by"] == "Carol", r.stderr)
        r = cli(repo, "claim", "I2.1", "by=Dave")
        check("a contested claim exits 3 naming the holder", r.returncode == 3 and "held by Carol" in r.stderr, r.stderr)
        r = cli(repo, "list", "format=json")
        check("list json shows the active claims", r.returncode == 0
              and sorted(c["item"] for c in json.loads(r.stdout)) == ["I1.2.3", "I2.1"], r.stdout)
        r = cli(repo, "release", "I2.1", "by=Carol", "reason=done")
        check("release prints the reason", r.returncode == 0 and json.loads(r.stdout)["reason"] == "done")
        r = cli(repo, "worktree", "add", "I3.1", "root=" + os.path.join(root, "custom"))
        check("worktree add prints the path and branch", r.returncode == 0 and json.loads(r.stdout)["branch"] == "feat/I3.1", r.stderr)
        check("worktree remove on an item without one exits 2", cli(repo, "worktree", "remove", "I9").returncode == 2)
        check("usage errors exit 2", cli(repo, "claim").returncode == 2 and cli(repo, "fold").returncode == 2
              and cli(repo, "claim", "I1", "--by=x").returncode == 2 and cli(repo, "worktree", "grow", "I1").returncode == 2
              and subprocess.run([sys.executable, os.path.join(HERE, "backlog_claims.py")], capture_output=True).returncode == 2)
        check("a non-repository exits 1 on worktree add",
              cli(os.path.join(root), "worktree", "add", "I1").returncode == 1)

        print("locking and identity")
        procs = [subprocess.Popen([sys.executable, os.path.join(HERE, "backlog_claims.py"), repo, "claim",
                                   "P%d" % i, "by=Worker%d" % i], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                 for i in range(12)]
        outs = [p.communicate() for p in procs]
        held = {c["item"] for c in C.listing(repo)}
        check("twelve concurrent claims on twelve items all land",
              all(p.returncode == 0 for p in procs) and {"P%d" % i for i in range(12)} <= held, [o[1] for o in outs if o[1]])
        procs = [subprocess.Popen([sys.executable, os.path.join(HERE, "backlog_claims.py"), repo, "claim",
                                   "RACE", "by=Racer%d" % i], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                 for i in range(6)]
        codes = [p.wait() for p in procs]
        check("six concurrent claims on one item: exactly one wins, the rest exit 3",
              sorted(codes) == [0, 3, 3, 3, 3, 3] and len([c for c in C.listing(repo) if c["item"] == "RACE"]) == 1, codes)
        check("no temp file is left behind",
              not [f for f in os.listdir(os.path.join(repo, "reports", "backlog")) if ".tmp" in f])
        git(repo, "config", "user.name", "")
        try:
            C.claim(repo, "I9.9")
            check("no git user.name and no by= is refused, never recorded as unknown", False)
        except ValueError:
            check("no git user.name and no by= is refused, never recorded as unknown", True)
        r = cli(repo, "claim", "I9.9")
        check("the refusal exits 2 and names by=", r.returncode == 2 and "by=" in r.stderr, r.stderr)
        check("by= still works without a configured name", cli(repo, "claim", "I9.9", "by=Zed").returncode == 0)
        git(repo, "config", "user.name", "Alice Dev")

        print("tracker verification, release, staleness")
        r = cli(repo, "release", "NOPE", "by=Alice Dev")
        check("release with no active claim exits 4 with the reason, not the usage code 2",
              r.returncode == 4 and "nothing to release" in r.stderr, (r.returncode, r.stderr))
        check("verify on an unheld tracker issue is ok", C.verify(repo, "V1", "Alice Dev", "none")["ok"] is True)
        C.claim(repo, "V1", by="Alice Dev")
        check("verify names another tracker login as the holder: not ok",
              C.verify(repo, "V1", "Alice Dev", "Bob Dev")["ok"] is False)
        r = cli(repo, "verify", "V1", "by=Alice Dev", "tracker=Bob Dev")
        check("verify exits 3 and names the tracker holder", r.returncode == 3 and "held on the tracker by Bob Dev" in r.stderr,
              (r.returncode, r.stderr))
        r = cli(repo, "verify", "V1", "by=Alice Dev", "tracker=Alice Dev")
        check("verify exits 0 when the tracker names this login", r.returncode == 0
              and json.loads(r.stdout)["ok"] is True and json.loads(r.stdout)["local_holder"] == "Alice Dev", r.stderr)
        check("verify without tracker= is a usage error", cli(repo, "verify", "V1", "by=Alice Dev").returncode == 2)
        C.claim(repo, "S1", by="Alice Dev")
        C.claim(repo, "S2", by="Alice Dev")
        with open(C.claims_path(repo)) as fh:
            data = json.load(fh)
        old_stamp = "2000-01-01T00:00:00+00:00"
        for c in data["claims"]:
            if c["item"] == "S1":
                c["updated_at"] = old_stamp
        with open(C.claims_path(repo), "w") as fh:
            json.dump(data, fh)
        r = cli(repo, "stale", "days=7", "format=json")
        stale_items = [c["item"] for c in json.loads(r.stdout)] if r.returncode == 0 and r.stdout.strip() else None
        check("stale lists only the claims not refreshed for the window (S1, not the fresh S2)",
              r.returncode == 0 and stale_items == ["S1"], (r.returncode, r.stdout, r.stderr))
        check("nothing expires: a stale claim stays active", any(c["item"] == "S1" for c in C.listing(repo)))

        print("worktree race and shared files")
        race = os.path.join(root, "race")
        procs = [subprocess.Popen([sys.executable, os.path.join(HERE, "backlog_claims.py"), repo, "worktree", "add",
                                   "W1", "root=" + race, "by=Racer%s" % who],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                 for who in ("A", "B")]
        codes = sorted(p.wait() for p in procs)
        check("two people adding a worktree for the same unheld item: one wins, the other is refused as held (exit 3)",
              codes == [0, 3] and len([c for c in C.listing(repo) if c["item"] == "W1"]) == 1, codes)
        shared = os.path.join("reports", "backlog", "decisions.md")
        check("a shared file that does not exist hashes as absent", C.shared_hash(repo, shared) == "absent")
        content = os.path.join(root, "content.md")
        with open(content, "w") as fh:
            fh.write("first\n")
        C.shared_update(repo, shared, "first\n", "replace", expect="absent")
        check("shared-update writes when the digest it read still holds",
              C.shared_hash(repo, shared) != "absent")
        r = cli(repo, "shared-update", shared, content, "expect=absent")
        check("a stale digest is refused with exit 3, so the caller re-reads", r.returncode == 3, (r.returncode, r.stderr))
        procs = []
        for i in range(8):
            with open(os.path.join(root, "line%d.md" % i), "w") as fh:
                fh.write("line-%d\n" % i)
            procs.append(subprocess.Popen([sys.executable, os.path.join(HERE, "backlog_claims.py"), repo,
                                           "shared-update", shared, os.path.join(root, "line%d.md" % i),
                                           "mode=append"], stdout=subprocess.PIPE, stderr=subprocess.PIPE))
        codes = [p.wait() for p in procs]
        with open(os.path.join(repo, shared)) as fh:
            lines = fh.read().splitlines()
        check("eight concurrent appends to one shared file all land, none interleaved",
              codes == [0] * 8 and sorted(l for l in lines if l.startswith("line-")) == sorted("line-%d" % i for i in range(8))
              and "first" in lines, (codes, lines))
        check("the shared lock file is held for shared writes",
              os.path.exists(os.path.join(repo, "reports", "backlog", "shared-files.lock")))
        check("a shared path outside reports/backlog is refused",
              cli(repo, "shared-hash", "../escape.md").returncode == 2
              and cli(repo, "shared-hash", os.path.join("reports", "other", "x.md")).returncode == 2)
        r = cli(repo, "fold")
        check("an unknown verb is a usage error that names the verbs", r.returncode == 2
              and "shared-update" in r.stderr and "verify" in r.stderr, r.stderr)
        git(repo, "config", "user.name", "Alice Dev")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d failure(s)" % FAILURES)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
