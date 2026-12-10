"""tools/done.py against recorded answers: every verdict, no network.

The at-finish gate must answer 0 only when all three facts hold, 10 when one
does not and 12 when it cannot tell — never 0 without having looked. Each case
replaces the gate's git calls (and its gh calls, or the gh process itself) with
a recorded answer and asserts both the exit code and the reason the gate gives,
so a fake that blows up cannot pass for a "cannot tell". Every patched
attribute is restored after each case, so no case depends on another.

    just test
"""
from __future__ import annotations

import contextlib
import io
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import done  # noqa: E402

HEAD = "a" * 40
SERVED = "b" * 40
TRUNK = "c" * 40

ORIGINAL = {"git": done.git, "gh": done.gh, "served": done.served}
ORIGINAL_RUN = done.subprocess.run

failures: list[str] = []
checks = 0


def proc(code: int = 0, out: str = "", err: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], code, out, err)


def fake_git(*, fetch=0, on_trunk=True, contains=True, held=True):
    def git(*args):
        if args[0] == "fetch":
            return proc(fetch)
        if args[:2] == ("rev-parse", "FETCH_HEAD"):
            return proc(0, TRUNK + "\n")
        if args[0] == "remote":
            return proc(0, "git@github.com:korczis/data-atlas.git\n")
        if args[0] == "cat-file":
            return proc(0 if held else 1)
        if args[0] == "merge-base":
            newer = args[3]
            return proc(0 if (on_trunk if newer == TRUNK else contains) else 1)
        if args[0] == "rev-parse":
            return proc(0, HEAD + "\n")
        raise AssertionError(f"unexpected git {args}")
    return git


def fake_gh(*, deployments=None, statuses=None, runs=None, jobs=None):
    deployments = [f"7 {SERVED}"] if deployments is None else deployments
    statuses = {"7": ["success"]} if statuses is None else statuses
    runs = ["99"] if runs is None else runs
    jobs = {"99": ["success"]} if jobs is None else jobs

    def gh(path, jq):
        if "/deployments?" in path:
            return deployments
        if "/statuses" in path:
            return statuses[path.split("/deployments/")[1].split("/")[0]]
        if "/runs?head_sha=" in path:
            return runs
        if path.endswith("/jobs"):
            return jobs[path.split("/runs/")[1].split("/")[0]]
        raise AssertionError(f"unexpected gh {path}")
    return gh


def gh_process(behaviour):
    """Replace only the `gh` process; any other command is a test defect."""
    def run(argv, *args, **kwargs):
        if argv and argv[0] == "gh":
            return behaviour(argv)
        raise AssertionError(f"unexpected process {argv}")
    return run


def expect(name: str, code: int, reason: str, *, git=None, gh=None, run=None,
           served=None) -> None:
    global checks
    checks += 1
    out, err = io.StringIO(), io.StringIO()
    try:
        done.git = git or fake_git()
        if gh is not None:
            done.gh = gh
        if run is not None:
            done.subprocess.run = run
        if served is not None:
            done.served = served
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = done.main(["done.py", HEAD])
    finally:
        done.git, done.gh, done.served = (ORIGINAL["git"], ORIGINAL["gh"],
                                          ORIGINAL["served"])
        done.subprocess.run = ORIGINAL_RUN
    said = out.getvalue() + err.getvalue()
    if got != code:
        failures.append(f"{name}: expected exit {code}, got {got} ({said.strip()})")
    elif reason not in said:
        failures.append(f"{name}: exit {code} for the wrong reason — expected "
                        f"{reason!r}, the gate said {said.strip()!r}")


DONE = '"Verify production" passed there'

expect("all three facts hold", 0, DONE, gh=fake_gh())
expect("not on main", 10, "is not on origin/main",
       git=fake_git(on_trunk=False), gh=fake_gh())
expect("served build does not contain the head", 10, "does not contain",
       git=fake_git(contains=False), gh=fake_gh())
expect("no live deployment", 10, "no live GitHub Pages deployment",
       gh=fake_gh(statuses={"7": ["inactive"]}))
expect("an older live deployment behind a failed one", 0, DONE,
       gh=fake_gh(deployments=[f"8 {'d' * 40}", f"7 {SERVED}"],
                  statuses={"8": ["failure"], "7": ["success"]}))
expect("no pages run for the served commit", 10, "no pages.yml run",
       gh=fake_gh(runs=[]))
expect("Verify production failed", 10, '"Verify production" did not pass',
       gh=fake_gh(jobs={"99": ["failure"]}))
expect("Verify production still running", 10, '"Verify production" did not pass',
       gh=fake_gh(jobs={"99": ["in_progress"]}))
expect("Verify production absent", 10, "(no such job)",
       gh=fake_gh(jobs={"99": []}))
expect("a re-run passed after a failure", 0, DONE,
       gh=fake_gh(runs=["98", "99"], jobs={"98": ["failure"], "99": ["success"]}))
expect("fetch fails", 12, "git fetch origin main failed",
       git=fake_git(fetch=1), gh=fake_gh())
expect("served commit cannot be fetched", 12, "cannot fetch",
       git=fake_git(held=False), gh=fake_gh())
expect("deployment names no commit", 12, "names no commit",
       gh=fake_gh(deployments=["7 not-a-sha"]))


def missing(argv):
    raise FileNotFoundError(2, "No such file or directory", "gh")


expect("gh missing (the real gh helper)", 12, "not installed", run=gh_process(missing))
expect("gh answers an error (the real gh helper)", 12, "gh api",
       run=gh_process(lambda argv: proc(1, "", "HTTP 502")))


def boom(repo):
    raise RuntimeError("boom")


# A crash inside the gate is "cannot tell", never success.
expect("an unexpected exception", 12, "RuntimeError: boom", gh=fake_gh(), served=boom)

if failures:
    for f in failures:
        print(f"  {f}", file=sys.stderr)
    print(f"done_test: {len(failures)} of {checks} failed", file=sys.stderr)
    raise SystemExit(1)
print(f"done_test: {checks} checks passed")
