"""Bring the website (this folder) up to date with FreeShape, check it, and publish it if you say so.

    Double-click "Update website.bat", or:  python web/tools/update_website.py

FreeShape itself is the folder next to this one. Commit and push that first, then run this. It
  1. checks that nothing is left uncommitted or unpushed there, or uncommitted here,
  2. merges FreeShape's master into this copy (README.md and .github stay as they are here: they differ on purpose),
  3. builds the site and opens every feature dialog on the Qt stand-in,
  4. asks before it commits and pushes; GitHub then puts the site online.
If anything is wrong, or you say no, the merge is undone and the website stays as it was.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import webbrowser
from pathlib import Path

WEB = Path(__file__).resolve().parents[2]
APP = WEB.parent / "FreeShape"
REMOTE, SITE_BRANCH = "pages", "main"              # freeshape/freeshape.github.io
OURS = ("README.md", ".github")                    # the website's own versions are always kept
SITE = "https://freeshape.github.io/"
CHECK_LIMIT = 300                                  # seconds


class Stop(Exception):
    """Something to put right first; the message says what."""


def git(*args, at=WEB, ok=True) -> str:
    r = subprocess.run(["git", *args], cwd=at, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if ok and r.returncode:
        raise Stop(f"git {args[0]} didn't work in {at.name}:\n{(r.stderr or r.stdout).strip()}")
    return r.stdout.strip()


def yes_no(*args, at=WEB) -> bool:
    """A git command that answers by its exit code."""
    return subprocess.run(["git", *args], cwd=at, capture_output=True).returncode == 0


def merging() -> bool:
    return yes_no("rev-parse", "-q", "--verify", "MERGE_HEAD")


def ask(question) -> str:
    try:
        return input(question).strip()
    except EOFError:
        return ""


def check_freeshape() -> str:
    """FreeShape's latest commit, once it's certain that it's all committed and pushed."""
    if not (APP / ".git").exists():
        raise Stop(f"Can't find the FreeShape folder: it should be at {APP}")
    if git("branch", "--show-current", at=APP) != "master":
        raise Stop("FreeShape isn't on its master branch — switch to it first.")
    left = git("status", "--porcelain", at=APP)
    if left:
        raise Stop(f"FreeShape has changes that aren't committed yet:\n{left}\nCommit and push them, then run this again.")
    git("fetch", "origin", "master", at=APP)
    head = git("rev-parse", "HEAD", at=APP)
    if head != git("rev-parse", "FETCH_HEAD", at=APP):
        raise Stop("FreeShape here and on GitHub aren't the same — push (or pull) it first, then run this again.")
    return head


def check_website():
    if merging():
        raise Stop("A merge was left unfinished in this folder. Finish it, or undo it with: git merge --abort")
    if git("branch", "--show-current") != "web":
        raise Stop("This folder isn't on its web branch — switch to it first.")
    git("fetch", REMOTE, SITE_BRANCH)
    live = git("rev-parse", "FETCH_HEAD")
    if not yes_no("merge-base", "--is-ancestor", live, "HEAD"):
        raise Stop("The website on GitHub has changes that aren't in this folder. Bring them in first with:\n"
                   f"git pull --no-rebase {REMOTE} {SITE_BRANCH}")
    left = git("status", "--porcelain")
    if left:
        print(f"\nThis folder has changes of its own that aren't committed:\n{left}")
        words = ask("To include them all, type a few words saying what they are (or just Enter to stop): ")
        if not words:
            raise Stop("Stopped, so those changes can be looked at first.")
        git("add", "-A")
        git("commit", "-m", words)
    return live


def merge(head):
    """FreeShape's latest merged in, not committed yet."""
    git("fetch", str(APP), "master")
    if git("rev-parse", "FETCH_HEAD") != head:
        raise Stop("FreeShape changed while this was running — run it again.")
    before = git("rev-parse", "HEAD")
    git("merge", "--no-ff", "--no-commit", head, ok=False)         # (conflicts are looked at below)
    if not merging() and not yes_no("merge-base", "--is-ancestor", head, "HEAD"):
        raise Stop("The merge couldn't start. Try: git merge origin/master  in this folder, to see why.")
    if merging():
        base = git("merge-base", before, head)
        if git("diff", "--name-only", base, head, "--", "README.md"):
            print("  Note: FreeShape's README changed. The website keeps its own, so see if that needs the same change.")
        for path in OURS:                                          # back to exactly what they were here
            had = set(git("ls-tree", "-r", "--name-only", before, "--", path).splitlines())
            now = set(git("ls-files", "--", path).splitlines())
            if now - had:
                git("rm", "-q", "-f", "--", *sorted(now - had))
            if had:
                git("checkout", before, "--", path)
        clash = git("diff", "--name-only", "--diff-filter=U")
        if clash:
            raise Stop(f"These files were changed both in FreeShape and here, so they need sorting out by hand:\n{clash}")
    differs = git("diff", "--name-only", head, "--", "freeshape")
    if differs:
        raise Stop("The program's code here isn't the same as FreeShape's. Changes to it belong in the FreeShape folder:\n"
                   + differs)


def check_site():
    """Build the site, and open every feature dialog on the Qt stand-in, side by side."""
    venv = APP / ".venv" / "Scripts" / "python.exe"
    py = str(venv if venv.exists() else sys.executable)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    with tempfile.TemporaryDirectory(prefix="freeshape-site-", ignore_cleanup_errors=True) as tmp:
        jobs, results = {}, {}
        try:
            for name, args in (("build", ["web/build_web.py", os.path.join(tmp, "site")]),
                               ("dialogs", ["web/tools/smoke_desktop.py", "--exercise"])):
                log = open(os.path.join(tmp, name + ".log"), "w+", encoding="utf-8", errors="replace")
                jobs[name] = (subprocess.Popen([py, *args], cwd=WEB, env=env, stdout=log, stderr=subprocess.STDOUT), log)
            for name, (p, log) in jobs.items():
                try:
                    code = p.wait(CHECK_LIMIT)
                except subprocess.TimeoutExpired:
                    code = f"still going after {CHECK_LIMIT} s"
                log.seek(0)
                results[name] = (code, log.read())
        finally:
            for p, log in jobs.values():
                if p.poll() is None:
                    p.kill()
                    p.wait()
                log.close()
    code, out = results["build"]
    if code != 0:
        raise Stop(f"The site didn't build ({code}):\n{out[-3000:]}")
    # (the dialog check ends with exit code 0 even when dialogs fail: what it prints is what counts)
    code, out = results["dialogs"]
    done = re.search(r"exercised: (\d+) feature dialogs; problems: (\d+)", out)
    missing = re.search(r"not implemented \((\d+)\)", out)
    if code != 0 or not done or not missing or int(done[1]) == 0 or int(done[2]) or int(missing[1]):
        raise Stop(f"The dialog check found problems ({code}):\n{out[-3000:]}")
    print(f"  The site builds, and all {done[1]} feature dialogs open.")


def try_it():
    srv = subprocess.Popen([sys.executable, "web/serve.py"], cwd=WEB)
    try:
        webbrowser.open("http://localhost:8800")
        ask("  Opening http://localhost:8800 — it takes about 25 seconds to start. Press Enter here when you've finished: ")
    finally:
        srv.kill()
        srv.wait()


def main():
    started = False
    try:
        print("1. Checking both folders …", flush=True)
        head = check_freeshape()
        live = check_website()
        if yes_no("merge-base", "--is-ancestor", head, "HEAD") and git("rev-parse", "HEAD") == live:
            print("\nThe website already has the latest FreeShape. Nothing to do.")
            return 0
        print("2. Bringing in FreeShape's latest changes …", flush=True)
        started = True
        merge(head)
        print("3. Building and checking the site (a minute or so) …", flush=True)
        check_site()
        version = re.search(r'__version__\s*=\s*"([^"]+)"', (WEB / "freeshape" / "__init__.py").read_text(encoding="utf-8"))
        new = git("log", "--first-parent", "--format=  - %s", f"{live}..{head}")
        print(f"\nReady to publish FreeShape {version[1] if version else ''} ({head[:7]}). New from FreeShape:\n"
              f"{new or '  (nothing: only changes to the website itself)'}\n")
        while True:
            a = ask("Publish it?  y = yes,  t = try it in the browser first,  Enter = no: ").lower()
            if a != "t":
                break
            try_it()
        if a not in ("y", "yes"):
            raise Stop("Not published.")
        if merging():
            git("commit", "-m", f"Update to FreeShape {head[:7]}: {git('log', '-1', '--format=%s', head)}")
        started = False
        git("push", REMOTE, f"HEAD:{SITE_BRANCH}")
        print(f"\nPushed. The site is updated in a few minutes: {SITE}\n"
              "Progress: https://github.com/freeshape/freeshape.github.io/actions")
        return 0
    except (Stop, KeyboardInterrupt) as e:
        undone = ""
        if started and merging():
            git("merge", "--abort", ok=False)
            undone = ("\nThe merge couldn't be undone — run: git merge --abort" if merging()
                      else "\nThe merge was undone.")
        print(f"\n{e or 'Stopped.'}{undone}\nThe website hasn't been changed.")
        return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
