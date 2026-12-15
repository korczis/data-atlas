"""The sanitizer's NDA filter against a made-up long list: no browser export.

`just sanitize` is outside `just check` because it reads `.cache/`, which only
exists where a Chrome profile was exported. What it decides for a row is not,
and is checked here with invented names, never the owner's: a row that names a
client under an NDA in its domain, title or URL never reaches the output, a
shorter name inside a longer word does not drop a row, the dropped domains are
never printed, and a missing denylist refuses rather than publishing.

    just test
"""
from __future__ import annotations

import contextlib
import csv
import io
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import sanitize  # noqa: E402

ORIGINAL_ARGV = sys.argv[:]
ORIGINAL = {k: getattr(sanitize, k) for k in ("ROOT", "RAW", "OUT", "PRIVATE_HOSTS", "NDA_FILE")}
ORIGINAL_ENV = os.environ.get("NDA_DENYLIST")
NAME = "Acmeklient"
failures: list[str] = []
checks = 0


def expect(name: str, got, want) -> None:
    global checks
    checks += 1
    if got != want:
        failures.append(f"{name}: expected {want!r}, got {got!r}")


def set_env(value: str | None) -> None:
    if value is None:
        os.environ.pop("NDA_DENYLIST", None)
    else:
        os.environ["NDA_DENYLIST"] = value


# ── the list: comments, blanks, one-letter lines, longest first ──────────────
with tempfile.TemporaryDirectory() as tmp:
    sanitize.NDA_FILE = Path(tmp) / "nda-denylist.txt"
    set_env(f"# owner's list\n{NAME}\n  Zeta  # trailing comment\nx\n\n")
    expect("names from NDA_DENYLIST", sanitize.nda_names(), [NAME, "Zeta"])
    set_env(None)
    expect("no variable and no file is no list", sanitize.nda_names(), None)
    sanitize.NDA_FILE.write_text(f"# comment\n{NAME}\n", encoding="utf-8")
    expect("names from NDA_FILE", sanitize.nda_names(), [NAME])
sanitize.NDA_FILE = ORIGINAL["NDA_FILE"]

# ── the matcher: whole word, any case, blind to diacritics ───────────────────
expect("an empty list compiles to nothing", sanitize.nda_pattern([]), None)
pat = sanitize.nda_pattern([NAME, "Řeka"])
for text, want in [
    (f"osint.cloud.{NAME.lower()}.cz", True),
    (f"{NAME.upper()} OSINT", True),
    (f"cz-{NAME.lower()}-osint", True),
    (f"x_{NAME.lower()}", True),             # an underscore is a boundary
    (f"{NAME.lower()}ovi", False),            # inside a longer word: not the name
    (f"pre{NAME.lower()}", False),
    ("reka.cz", True),                        # the name's diacritics stripped
    ("Řeka | O nás", True),
    ("Řekami", False),
]:
    expect(f"names_any({text!r})", sanitize.names_any(pat, text), want)


# ── the command: rows in, rows out, nothing named on the way ─────────────────
HEADER = ["Doména", "Návštěvy", "Unikátních URL", "V záložkách", "Z historie",
          "Poslední návštěva", "Ukázkový titulek", "Ukázková URL"]
ROWS = [
    # passes the allowlist through `osint`, names the client in the domain
    [f"osint.cloud.{NAME.lower()}.cz", "9", "3", "0", "3", "2026-08-01",
     "Laboratoř", f"https://osint.cloud.{NAME.lower()}.cz/"],
    # an allowlisted domain whose title names the client
    ["investigace.cz", "4", "1", "0", "1", "2026-08-02", f"{NAME} | O nás",
     "https://investigace.cz/"],
    # an allowlisted domain whose URL names the client
    ["geoportal.example.eu", "3", "1", "0", "1", "2026-08-03", "Mapa",
     f"https://geoportal.example.eu/{NAME.lower()}/"],
    # the name inside a longer word does not drop the row
    [f"{NAME.lower()}ovi-geo.cz", "2", "1", "0", "1", "2026-08-04", "Mapa",
     f"https://{NAME.lower()}ovi-geo.cz/"],
    ["geoportal.cuzk.cz", "1", "1", "0", "1", "2026-08-05", "Geoportál",
     "https://geoportal.cuzk.cz/"],
    # dropped for other reasons, and the sensitive one is still listed by name
    ["www.drmax-geo.cz", "1", "1", "0", "1", "2026-08-06", "Lékárna", "https://www.drmax-geo.cz/"],
    ["eshop.example.cz", "1", "1", "0", "1", "2026-08-07", "Doprava zdarma",
     "https://eshop.example.cz/"],
]
KEPT_WITHOUT_LIST = [r[0] for r in ROWS[:5]]


def run(label: str, argv: list[str], env: str | None, code: int, says: str,
        kept: list[str] | None) -> None:
    """sanitize.main() over ROWS in a scratch root; kept=None: no output written."""
    global checks
    checks += 1
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / ".cache").mkdir()
        (root / "data").mkdir()
        sanitize.ROOT = root
        sanitize.RAW = root / ".cache" / "longlist.raw.csv"
        sanitize.OUT = root / "data" / "longlist.csv"
        sanitize.PRIVATE_HOSTS = root / "config" / "private-hosts.txt"
        sanitize.NDA_FILE = root / "nda-denylist.txt"
        with sanitize.RAW.open("w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(HEADER)
            w.writerows(ROWS)
        set_env(env)
        sys.argv = ["sanitize.py", "--no-private-hosts", *argv]
        out, err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                got = sanitize.main()
        finally:
            sys.argv = ORIGINAL_ARGV
            for k, v in ORIGINAL.items():
                setattr(sanitize, k, v)
        text = out.getvalue() + err.getvalue()
        written = None
        if (root / "data" / "longlist.csv").exists():
            with (root / "data" / "longlist.csv").open(encoding="utf-8-sig") as fh:
                written = [r["Doména"] for r in csv.DictReader(fh)]
    problems = []
    if got != code:
        problems.append(f"exit {got}, expected {code}")
    if says not in text:
        problems.append(f"does not say {says!r}")
    if env and NAME.lower() in text.lower():
        problems.append("printed a denylisted name")
    if written != kept:
        problems.append(f"kept {written!r}, expected {kept!r}")
    if problems:
        failures.append(f"{label}: {'; '.join(problems)}: {text.strip()[:200]!r}")


run("a client named in domain, title or URL is dropped and not printed", [], NAME, 0,
    "vyřazeno (NDA): 3", [f"{NAME.lower()}ovi-geo.cz", "geoportal.cuzk.cz"])
run("no denylist refuses and writes nothing", [], None, 1, "--no-nda-denylist", None)
run("--no-nda-denylist runs without it and says so", ["--no-nda-denylist"], None, 0,
    "běží bez seznamu jmen pod NDA", KEPT_WITHOUT_LIST)
run("other reasons still list their domains", [], NAME, 0, "      www.drmax-geo.cz",
    [f"{NAME.lower()}ovi-geo.cz", "geoportal.cuzk.cz"])

set_env(ORIGINAL_ENV)

if failures:
    for f in failures:
        print(f"  {f}", file=sys.stderr)
    print(f"sanitize_test: {len(failures)} of {checks} failed", file=sys.stderr)
    raise SystemExit(1)
print(f"sanitize_test: {checks} checks passed")
