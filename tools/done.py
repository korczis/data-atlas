#!/usr/bin/env python3
"""Is a commit done: on main, served by production, and verified there?

The at-finish gate of `.ai/repo/ci/gates.yaml` (rule
fleet.done-means-deployed-and-verified). `majordomus finish --outcome completed`
runs it live and refuses while it says no. Three facts, each read, none assumed:

  1. merged    the commit is an ancestor of origin/main, after a fetch;
  2. served    the live GitHub Pages deployment (the newest whose latest status
               is `success`) is of a commit that contains it — containment, not
               equality: a later landing serves it too. Read from the deployments
               API, not from `revision.txt`: the Pages CDN ignores query strings,
               so a stamp read through it can be minutes stale (a reader-side read
               is what Verify production does, after waiting on a per-commit file);
  3. verified  the Pages run that deployed that served commit has a
               "Verify production" job that succeeded.

Exit 0 done · 10 not yet (one fact does not hold) · 12 could not tell (network,
`gh`, git, a bad argument, anything unexpected — never 0). The site URL is
`homepage` in package.json and the repository is read from the `origin` remote,
so nothing here is typed twice.

    just done            # HEAD
    just done <commit>
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRUNK = "main"
WORKFLOW = "pages.yml"
VERIFY_JOB = "Verify production"
SHA = re.compile(r"^[0-9a-f]{40}$")

NOT_YET, CANNOT_TELL = 10, 12


class Verdict(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def is_ancestor(older: str, newer: str) -> bool:
    out = git("merge-base", "--is-ancestor", older, newer)
    if out.returncode not in (0, 1):
        raise Verdict(CANNOT_TELL, f"git merge-base failed: {out.stderr.strip()}")
    return out.returncode == 0


def repository() -> str:
    url = git("remote", "get-url", "origin").stdout.strip()
    m = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", url)
    if not m:
        raise Verdict(CANNOT_TELL, f"origin is not a GitHub remote: {url!r}")
    return m.group(1)


def site() -> str:
    home = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["homepage"]
    return home if home.endswith("/") else home + "/"


def gh(path: str, jq: str) -> list[str]:
    try:
        out = subprocess.run(["gh", "api", path, "--jq", jq],
                             capture_output=True, text=True)
    except FileNotFoundError:
        raise Verdict(CANNOT_TELL, "the GitHub CLI (gh) is not installed")
    if out.returncode != 0:
        raise Verdict(CANNOT_TELL, f"gh api {path}: {out.stderr.strip()}")
    return [line for line in out.stdout.splitlines() if line]


def served(repo: str) -> str:
    """The commit of the live Pages deployment: the newest whose latest status is
    `success` (GitHub marks the ones it replaced `inactive`)."""
    ids = gh(f"repos/{repo}/deployments?environment=github-pages&per_page=20",
             ".[] | (.id|tostring) + \" \" + .sha")
    for line in ids:
        dep, sha = line.split()
        state = gh(f"repos/{repo}/deployments/{dep}/statuses?per_page=1", ".[0].state")
        if state == ["success"]:
            if not SHA.match(sha):
                raise Verdict(CANNOT_TELL, f"deployment {dep} names no commit: {sha!r}")
            return sha
    raise Verdict(NOT_YET, "no live GitHub Pages deployment among the newest 20")


def verified(repo: str, sha: str) -> None:
    runs = gh(f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?head_sha={sha}",
              ".workflow_runs[].id")
    if not runs:
        raise Verdict(NOT_YET, f"no {WORKFLOW} run for the served commit {sha[:12]}")
    states = []
    for run in runs:
        states += gh(f"repos/{repo}/actions/runs/{run}/jobs",
                     f'.jobs[] | select(.name == "{VERIFY_JOB}") | .conclusion // .status')
    if "success" not in states:
        seen = ", ".join(states) or "no such job"
        raise Verdict(NOT_YET, f'"{VERIFY_JOB}" did not pass on {sha[:12]} ({seen})')


def fetch_trunk() -> str:
    """Fetch main and return its commit. FETCH_HEAD, not origin/main: a narrowed
    refspec leaves the tracking ref stale. Done before the argument is resolved,
    so a commit that landed after this clone's last fetch is found, not refused."""
    if git("fetch", "--quiet", "origin", TRUNK).returncode != 0:
        raise Verdict(CANNOT_TELL, f"git fetch origin {TRUNK} failed")
    trunk = git("rev-parse", "FETCH_HEAD").stdout.strip()
    if not SHA.match(trunk):
        raise Verdict(CANNOT_TELL, "git fetch left no FETCH_HEAD")
    return trunk


def judge(head: str, trunk: str) -> str:
    if not is_ancestor(head, trunk):
        raise Verdict(NOT_YET, f"{head[:12]} is not on origin/{TRUNK} ({trunk[:12]})")
    repo = repository()
    sha = served(repo)
    if git("cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
        git("fetch", "--quiet", "origin", sha)
        if git("cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
            raise Verdict(CANNOT_TELL, f"production serves {sha[:12]}, which this "
                                       f"clone cannot fetch")
    if not is_ancestor(head, sha):
        raise Verdict(NOT_YET, f"production serves {sha[:12]}, which does not contain "
                               f"{head[:12]} yet")
    verified(repo, sha)
    return sha


def main(argv: list[str]) -> int:
    ref = argv[1] if len(argv) > 1 else "HEAD"
    try:
        trunk = fetch_trunk()
        out = git("rev-parse", "--verify", f"{ref}^{{commit}}")
        if out.returncode != 0:
            raise Verdict(CANNOT_TELL, f"{ref!r} is not a commit, even after a fetch")
        head = out.stdout.strip()
        sha = judge(head, trunk)
    except Verdict as v:
        word = "not yet" if v.code == NOT_YET else "cannot tell"
        print(f"done: {word}: {v}", file=sys.stderr)
        return v.code
    except Exception as err:  # the contract is 0 · 10 · 12; a crash is "cannot tell"
        print(f"done: cannot tell: {type(err).__name__}: {err}", file=sys.stderr)
        return CANNOT_TELL
    print(f"done: {head[:12]} is on {TRUNK}, served by {site()} (deployment of "
          f'{sha[:12]}), and "{VERIFY_JOB}" passed there')
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
