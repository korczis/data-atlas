#!/usr/bin/env python3
"""Is a commit done: on main, served by production, and verified there?

The at-finish gate of `.ai/repo/ci/gates.yaml` (rule
fleet.done-means-deployed-and-verified). `majordomus finish --outcome completed`
runs it live and refuses while it says no. Three facts, each read, none assumed:

  1. merged    the commit is an ancestor of origin/main, after a fetch;
  2. served    production's `revision.txt` names a commit that contains it
               (containment, not equality: a later landing serves it too);
  3. verified  the Pages run that deployed that served commit has a
               "Verify production" job that succeeded.

Exit 0 done · 10 not yet (one fact does not hold) · 12 could not tell (network,
`gh`, git). The site URL is `homepage` in package.json and the repository is
read from the `origin` remote, so nothing here is typed twice.

    just done            # HEAD
    just done <commit>
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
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


def served(head: str) -> str:
    url = f"{site()}revision.txt?nocache={head}"
    try:
        with urllib.request.urlopen(url, timeout=30) as res:
            body = res.read().decode("utf-8", "replace").strip()
    except urllib.error.HTTPError as err:
        if err.code == 404:
            raise Verdict(NOT_YET, f"production serves no revision.txt ({url}): the "
                                   f"deployed build predates the stamp or none landed")
        raise Verdict(CANNOT_TELL, f"{url}: HTTP {err.code}")
    except (urllib.error.URLError, TimeoutError) as err:
        raise Verdict(CANNOT_TELL, f"{url}: {err}")
    if not SHA.match(body):
        raise Verdict(CANNOT_TELL, f"{url} is not a commit id: {body[:60]!r}")
    return body


def verified(repo: str, sha: str) -> None:
    def gh(path: str, jq: str) -> list[str]:
        out = subprocess.run(["gh", "api", path, "--jq", jq],
                             capture_output=True, text=True)
        if out.returncode != 0:
            raise Verdict(CANNOT_TELL, f"gh api {path}: {out.stderr.strip()}")
        return [line for line in out.stdout.splitlines() if line]

    try:
        runs = gh(f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?head_sha={sha}",
                  ".workflow_runs[].id")
    except FileNotFoundError:
        raise Verdict(CANNOT_TELL, "the GitHub CLI (gh) is not installed")
    if not runs:
        raise Verdict(NOT_YET, f"no {WORKFLOW} run for the served commit {sha[:12]}")
    states = []
    for run in runs:
        states += gh(f"repos/{repo}/actions/runs/{run}/jobs",
                     f'.jobs[] | select(.name == "{VERIFY_JOB}") | .conclusion // .status')
    if "success" not in states:
        seen = ", ".join(states) or "no such job"
        raise Verdict(NOT_YET, f'"{VERIFY_JOB}" did not pass on {sha[:12]} ({seen})')


def judge(head: str) -> str:
    if git("fetch", "--quiet", "origin", TRUNK).returncode != 0:
        raise Verdict(CANNOT_TELL, f"git fetch origin {TRUNK} failed")
    if not is_ancestor(head, f"origin/{TRUNK}"):
        raise Verdict(NOT_YET, f"{head[:12]} is not on origin/{TRUNK}")
    sha = served(head)
    if git("cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
        raise Verdict(CANNOT_TELL, f"production serves {sha[:12]}, which this clone "
                                   f"does not hold even after the fetch")
    if not is_ancestor(head, sha):
        raise Verdict(NOT_YET, f"production serves {sha[:12]}, which does not contain "
                               f"{head[:12]} yet")
    verified(repository(), sha)
    return sha


def main(argv: list[str]) -> int:
    ref = argv[1] if len(argv) > 1 else "HEAD"
    out = git("rev-parse", "--verify", f"{ref}^{{commit}}")
    if out.returncode != 0:
        print(f"done: {ref!r} is not a commit", file=sys.stderr)
        return 2
    head = out.stdout.strip()
    try:
        sha = judge(head)
    except Verdict as v:
        word = "not yet" if v.code == NOT_YET else "cannot tell"
        print(f"done: {word}: {v}", file=sys.stderr)
        return v.code
    print(f"done: {head[:12]} is on {TRUNK}, served by {site()} (at {sha[:12]}), "
          f'and "{VERIFY_JOB}" passed there')
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
