"""The link checker's judgement against recorded answers: no network.

`just links` is outside `just check` because it fetches the catalogue's URLs.
What it decides from an answer is not, and is checked here: each server reply
is recorded (code and final URL per method), `probe` is replaced by the
recording, and every classification and every exit of the command line is
asserted — including the two ways a run can verify nothing.

    just test
"""
from __future__ import annotations

import contextlib
import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import check_links  # noqa: E402

ORIGINAL_PROBE = check_links.probe
ORIGINAL_ARGV = sys.argv[:]
failures: list[str] = []
checks = 0


def recorded(answers: dict[tuple[str, bool], tuple[int, str]]):
    """probe() replaced: (method, insecure) -> (code, final URL)."""
    def probe(url, timeout, method="HEAD", insecure=False):
        if (method, insecure) not in answers:
            raise AssertionError(f"unrecorded probe {method} insecure={insecure} for {url}")
        return answers[(method, insecure)]
    return probe


def classify(name: str, state: str, answers: dict, url: str = "https://example.eu/a",
             antibot: frozenset[str] = frozenset()) -> None:
    global checks
    checks += 1
    check_links.probe = recorded(answers)
    try:
        got = check_links.classify(url, 1, antibot)["state"]
    except AssertionError as err:
        got = f"crash: {err}"
    finally:
        check_links.probe = ORIGINAL_PROBE
    if got != state:
        failures.append(f"{name}: expected {state}, got {got}")


U = "https://example.eu/a"
classify("2xx on HEAD", "ok", {("HEAD", False): (200, U)})
classify("scheme, www and trailing slash are not a move", "ok",
         {("HEAD", False): (200, "http://www.example.eu/a/")})
classify("a different path is a redirect", "redirect",
         {("HEAD", False): (200, "https://example.eu/elsewhere")})
classify("HEAD refused, GET answers", "ok",
         {("HEAD", False): (405, U), ("GET", False): (200, U)})
classify("HEAD 401, GET answers without a login", "ok",
         {("HEAD", False): (401, U), ("GET", False): (200, U)})
classify("redirect loop on HEAD settles on GET", "ok",
         {("HEAD", False): (301, U), ("GET", False): (200, U)})
classify("403 even on GET is bot protection", "blocked",
         {("HEAD", False): (403, U), ("GET", False): (403, U)})
classify("405 even on GET is bot protection", "blocked",
         {("HEAD", False): (405, U), ("GET", False): (405, U)})
classify("unreachable, reachable with -k: the certificate", "certificate",
         {("HEAD", False): (0, U), ("GET", False): (0, U), ("GET", True): (200, U)})
classify("unreachable even with -k", "error",
         {("HEAD", False): (0, U), ("GET", False): (0, U), ("GET", True): (0, U)})
classify("404 after GET is an error", "error",
         {("HEAD", False): (404, U), ("GET", False): (404, U)})
classify("5xx is an error", "error", {("HEAD", False): (503, U)})
classify("an error on a declared anti-bot URL is declared, not ok", "declared",
         {("HEAD", False): (0, U), ("GET", False): (0, U), ("GET", True): (0, U)},
         antibot=frozenset({U}))


def run(name: str, argv: list[str], code: int, says: str, states: dict[str, str]) -> None:
    """The command line with classify() answering from `states` (url -> state)."""
    global checks
    checks += 1
    original = check_links.classify
    check_links.classify = lambda url, timeout, antibot=frozenset(): {
        "url": url, "code": 200 if states[url] == "ok" else 404,
        "final": url + "/moved" if states[url] == "redirect" else url, "state": states[url]}
    sys.argv = ["check_links.py", *argv]
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = check_links.main()
    finally:
        check_links.classify = original
        sys.argv = ORIGINAL_ARGV
    text = out.getvalue() + err.getvalue()
    if got != code or says not in text:
        failures.append(f"{name}: expected exit {code} saying {says!r}, got {got}: "
                        f"{text.strip()[:160]!r}")


with tempfile.TemporaryDirectory() as tmp:
    urls = Path(tmp) / "urls.txt"
    urls.write_text("https://ok.eu/\nhttps://moved.eu/\n# a comment\n", encoding="utf-8")
    both = {"https://ok.eu/": "ok", "https://moved.eu/": "redirect"}
    run("a redirect alone does not fail", ["--url-file", str(urls)], 0, "1 redirect", both)
    run("--strict fails on a redirect", ["--url-file", str(urls), "--strict"], 1,
        "1 redirect", both)
    dead = {"https://ok.eu/": "ok", "https://moved.eu/": "error"}
    run("an error fails the run", ["--url-file", str(urls)], 1, "1 error", dead)

run("an empty filter verified nothing and fails", ["--country", "XX"], 1,
    "the selection is empty", {})

if failures:
    for f in failures:
        print(f"  {f}", file=sys.stderr)
    print(f"links_test: {len(failures)} of {checks} failed", file=sys.stderr)
    raise SystemExit(1)
print(f"links_test: {checks} checks passed")
