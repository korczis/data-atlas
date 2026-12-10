"""tools/done.py against recorded answers: every verdict, no network.

The at-finish gate must answer 0 only when all three facts hold, 10 when one
does not and 12 when it cannot tell — never 0 without having looked. Each case
replaces the gate's git and gh calls with a recorded answer and asserts the
verdict, so the contract is checked offline inside `just check`.

    just test
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import done  # noqa: E402

HEAD = "a" * 40
SERVED = "b" * 40
TRUNK = "c" * 40

failures: list[str] = []
checks = 0


def proc(code: int = 0, out: str = "", err: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], code, out, err)


def scenario(*, fetch=0, on_trunk=True, contains=True, held=True, deployments=None,
             statuses=None, runs=None, jobs=None, gh_missing=False):
    """Install recorded git and gh answers into the gate."""
    deployments = [f"7 {SERVED}"] if deployments is None else deployments
    statuses = {"7": ["success"]} if statuses is None else statuses
    runs = ["99"] if runs is None else runs
    jobs = {"99": ["success"]} if jobs is None else jobs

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
            older, newer = args[2], args[3]
            ok = on_trunk if newer == TRUNK else contains
            return proc(0 if ok else 1)
        if args[0] == "rev-parse":
            return proc(0, HEAD + "\n")
        raise AssertionError(f"unexpected git {args}")

    def gh(path, jq):
        if gh_missing:
            raise done.Verdict(done.CANNOT_TELL, "the GitHub CLI (gh) is not installed")
        if "/deployments?" in path:
            return deployments
        if "/statuses" in path:
            return statuses[path.split("/deployments/")[1].split("/")[0]]
        if "/runs?head_sha=" in path:
            return runs
        if path.endswith("/jobs"):
            return jobs[path.split("/runs/")[1].split("/")[0]]
        raise AssertionError(f"unexpected gh {path}")

    done.git = git
    done.gh = gh


def expect(name: str, code: int, **answers) -> None:
    global checks
    checks += 1
    scenario(**answers)
    got = done.main(["done.py", HEAD])
    if got != code:
        failures.append(f"{name}: expected exit {code}, got {got}")


expect("all three facts hold", 0)
expect("not on main", 10, on_trunk=False)
expect("served build does not contain the head", 10, contains=False)
expect("no live deployment", 10, statuses={"7": ["inactive"]})
expect("an older live deployment behind a failed one", 0,
       deployments=[f"8 {'d' * 40}", f"7 {SERVED}"],
       statuses={"8": ["failure"], "7": ["success"]})
expect("no pages run for the served commit", 10, runs=[])
expect("Verify production failed", 10, jobs={"99": ["failure"]})
expect("Verify production still running", 10, jobs={"99": ["in_progress"]})
expect("Verify production absent", 10, jobs={"99": []})
expect("a re-run passed after a failure", 0, runs=["98", "99"],
       jobs={"98": ["failure"], "99": ["success"]})
expect("fetch fails", 12, fetch=1)
expect("served commit cannot be fetched", 12, held=False)
expect("gh missing", 12, gh_missing=True)
expect("deployment names no commit", 12, deployments=["7 not-a-sha"])

# A crash inside the gate is "cannot tell", never success.
checks += 1
scenario()
done.served = lambda repo: (_ for _ in ()).throw(RuntimeError("boom"))
if done.main(["done.py", HEAD]) != 12:
    failures.append("an unexpected exception did not map to 12")

if failures:
    for f in failures:
        print(f"  {f}", file=sys.stderr)
    print(f"done_test: {len(failures)} of {checks} failed", file=sys.stderr)
    raise SystemExit(1)
print(f"done_test: {checks} checks passed")
