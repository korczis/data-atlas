#!/usr/bin/env python3
"""The existence matrix: every feature against every surface, derived, gated.

Rule fleet.capability-exists-on-every-surface. The rows are the feature records
under .ai/repo/features/*.md; the columns are the surfaces a capability must
reach. No cell is typed: each is read from the repository and the build, and
comments never count as evidence.

  tests       web feature: every route its record opens is the literal argument
              of a `goto(...)` in a Playwright spec, outside comments.
              command feature: every script its recipe runs is imported (Python,
              read with `ast`) or named in a string literal outside comments
              (JavaScript) by a suite in tests/ or warehouse/tests/
  docs        every document the record names exists and names the feature: its
              id, a command or route it opens, or a file its summary names
  rule        every rule the record names is a `kind: rule` under .ai/repo/rules/
  site        a web feature's routes are pages the build wrote into dist/, and a
              fragment that is an anchor (no `=`) is an id in that page
  production  a web feature with tests is checked on production: a `run:` step of
              pages.yml runs `just e2e-production`, which replays those specs live
  api         an operation of the generated dist/api/v1/openapi.json is tagged with
              the feature's id (tools/build_api.py)
  mcp         a tool of tools/mcp_server.py names the feature in `_meta.features`

The ledger is .ai/repo/features/existence.yaml: `not_applicable` gives a reason
per cell, `baseline` lists known gaps, `removed` gives a reason per feature
dropped. The gate fails on a gap with neither reason nor baseline entry, on a
baseline entry that is no longer a gap, on a reason for a cell that is now
present, and — read against origin/main — on a baseline entry the trunk's ledger
does not have (the baseline only shrinks) and on a feature the trunk has that is
gone without a `removed` reason. Without a readable trunk it fails and says so.

    python3 tools/check_existence.py              # the gate (in `just lint`)
    python3 tools/check_existence.py --self-test  # proves each rule on fixtures
    python3 tools/check_existence.py --json       # the matrix, for a page or an API
"""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FEATURES = ROOT / ".ai" / "repo" / "features"
LEDGER = FEATURES / "existence.yaml"
LEDGER_REL = ".ai/repo/features/existence.yaml"
RULES = ROOT / ".ai" / "repo" / "rules"
DIST = ROOT / "dist"
TRUNK = "origin/main"
COLUMNS = ("tests", "docs", "rule", "site", "production", "api", "mcp")
HTTP = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
OPENS = re.compile(r"^- Opens: (.+)$", re.M)
CODE = re.compile(r"`([^`]+)`")
GOTO = re.compile(r"\.goto\(\s*(['\"`])([^'\"`]+)\1")
FILES = re.compile(r"\b(?:tools|src|tests|warehouse|data)/[\w./-]+\.\w+")


# ── reading ──────────────────────────────────────────────────────────────────

def features(directory: Path = FEATURES) -> list[dict]:
    out = []
    for path in sorted(directory.glob("*.md")):
        if path.name == "README.md":
            continue
        text = path.read_text(encoding="utf-8")
        front = yaml.safe_load(text.split("---", 2)[1])
        opens = []
        for m in OPENS.finditer(text):
            opens += CODE.findall(m.group(1))
        front["opens"] = opens
        out.append(front)
    if not out:
        raise SystemExit(f"check_existence: no feature records under {directory} "
                         "— an empty matrix is not a passing one")
    return out


def rule_ids() -> set[str]:
    ids = set()
    for path in RULES.rglob("*.md"):
        text = path.read_text(encoding="utf-8")
        if text.startswith("---") and re.search(r"^kind: rule$", text, re.M):
            m = re.search(r"^id: (\S+)$", text, re.M)
            if m:
                ids.add(m.group(1))
    return ids


def recipe_runs(recipe: str, justfile: str) -> list[str]:
    """What a recipe's body runs: tools/ and warehouse/ scripts, `-m` modules."""
    body, inside = [], False
    for line in justfile.splitlines():
        if re.match(rf"^{re.escape(recipe)}(\s+[^:=]*)?:(?!=)", line):
            inside = True
            continue
        if inside:
            if line.startswith((" ", "\t")):
                body.append(line)
            elif line.strip():
                break
    text = "\n".join(body)
    return (re.findall(r"(?:tools|warehouse)/[\w./-]+\.py", text)
            + [f"-m {m}" for m in re.findall(r"-m\s+([\w.]+)", text)])


def strip_js_comments(text: str) -> str:
    """Drop // and /* */ comments, leaving string literals intact."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in "'\"`":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("//", i):
            i = text.find("\n", i) if "\n" in text[i:] else n
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def spec_routes(spec_texts: list[str]) -> set[str]:
    return {m.group(2) for t in spec_texts for m in GOTO.finditer(strip_js_comments(t))}


def suite_runs(suite_files: list[tuple[str, str]], script: str) -> bool:
    """Does a suite import (Python) or name in live code (JavaScript) this script?"""
    if script.startswith("-m "):
        module = script[3:]
        stem, parent = module.rsplit(".", 1)[-1], module.rsplit(".", 1)[0]
    else:
        stem, parent = Path(script).stem, None
    for name, text in suite_files:
        if name.endswith(".py"):
            try:
                tree = ast.parse(text)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Import) and any(
                        a.name in (stem, module if parent else stem) for a in node.names):
                    return True
                if isinstance(node, ast.ImportFrom) and (
                        node.module == stem
                        or (parent and node.module == parent
                            and any(a.name == stem for a in node.names))):
                    return True
        elif name.endswith(".mjs"):
            live = strip_js_comments(text)
            literals = re.findall(r"(['\"`])([^'\"`]*)\1", live)
            if any(Path(script).name in lit or script in lit for _, lit in literals):
                return True
    return False


def page_has(route: str, dist: Path) -> bool:
    path, _, frag = route.partition("#")
    path = path.split("?", 1)[0].lstrip("/")
    if path == "" or path.endswith("/"):
        path += "index.html"
    page = dist / path
    if not page.is_file():
        return False
    if frag and "=" not in frag:
        return re.search(rf"\bid=[\"']{re.escape(frag)}[\"']",
                         page.read_text(encoding="utf-8")) is not None
    return True


def doc_names(text: str, f: dict) -> bool:
    marks = {f["id"]} | {o for o in f["opens"] if len(o) > 2}
    marks |= set(FILES.findall(f.get("summary", "")))
    return any(m in text for m in marks)


def runs_e2e_production(workflow: str) -> bool:
    return re.search(r"^\s*(-\s*)?run:\s*just e2e-production\b", workflow, re.M) is not None


def api_operations() -> dict[str, list[str]]:
    spec_path = DIST / "api" / "v1" / "openapi.json"
    if not spec_path.is_file():
        return {}
    ops: dict[str, list[str]] = {}
    for item in json.loads(spec_path.read_text(encoding="utf-8"))["paths"].values():
        for method, op in item.items():
            if method in HTTP:
                for tag in op.get("tags", []):
                    ops.setdefault(tag, []).append(op["operationId"])
    return ops


def mcp_tools() -> dict[str, list[str]]:
    sys.path.insert(0, str(ROOT / "tools"))
    import mcp_server  # the server's own declaration, not a copy of it
    tools: dict[str, list[str]] = {}
    for tool in mcp_server.TOOLS:
        for fid in tool.get("_meta", {}).get("features", []):
            tools.setdefault(fid, []).append(tool["name"])
    return tools


# ── deriving ─────────────────────────────────────────────────────────────────

def evidence(f: dict, ctx: dict) -> dict:
    web = [o for o in f["opens"] if o.startswith("/")]
    cmds = [o.split()[1] for o in f["opens"] if o.startswith("just ") and len(o.split()) > 1]
    cell: dict[str, str | None] = {}

    tested = []
    if web:
        tested.append(all(r in ctx["routes"] for r in web))
    if cmds:
        runs = [s for c in cmds for s in recipe_runs(c, ctx["justfile"])]
        tested.append(bool(runs) and all(suite_runs(ctx["suites"], s) for s in runs))
    cell["tests"] = ("e2e and suites run " + ", ".join(f["opens"])
                     if tested and all(tested) else None)

    docs = f.get("docs") or []
    ok = docs and all((ROOT / d).is_file()
                      and doc_names((ROOT / d).read_text(encoding="utf-8"), f) for d in docs)
    cell["docs"] = ", ".join(docs) if ok else None

    named = f.get("rules") or []
    cell["rule"] = ", ".join(named) if named and all(r in ctx["rules"] for r in named) else None

    cell["site"] = (f"dist serves {', '.join(web)}"
                    if web and all(page_has(r, DIST) for r in web) else None)
    cell["production"] = ("Verify production replays the e2e specs"
                          if web and cell["tests"] and ctx["e2e_production"] else None)
    ops = ctx["api"].get(f["id"])
    cell["api"] = f"openapi {', '.join(ops)}" if ops else None
    tools = ctx["mcp"].get(f["id"])
    cell["mcp"] = f"tools {', '.join(tools)}" if tools else None
    return cell


def matrix() -> list[dict]:
    if not (DIST / "index.html").is_file():
        raise SystemExit("check_existence: dist/ is not built — run `just build`")
    specs = [p.read_text(encoding="utf-8") for p in (ROOT / "tests" / "e2e").glob("*.spec.mjs")]
    if not specs:
        raise SystemExit("check_existence: no Playwright specs under tests/e2e/")
    suites = [(p.name, p.read_text(encoding="utf-8"))
              for d in ("tests", "warehouse/tests") for p in sorted((ROOT / d).glob("*.*"))
              if p.suffix in (".mjs", ".py")]
    ctx = {"routes": spec_routes(specs), "suites": suites,
           "justfile": (ROOT / "justfile").read_text(encoding="utf-8"),
           "rules": rule_ids(), "api": api_operations(), "mcp": mcp_tools(),
           "e2e_production": runs_e2e_production(
               (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8"))}
    return [{"id": f["id"], "title": f["title"], "cells": evidence(f, ctx)} for f in features()]


# ── judging ──────────────────────────────────────────────────────────────────

def trunk() -> tuple[dict | None, set[str]]:
    """The trunk's ledger (None before it existed) and the trunk's feature ids."""
    if subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{TRUNK}^{{commit}}"],
                      cwd=ROOT, capture_output=True).returncode != 0:
        raise SystemExit(f"check_existence: {TRUNK} is not readable here, so the ratchet "
                         f"cannot be judged — `git fetch origin main` (CI: fetch-depth: 0)")
    shown = subprocess.run(["git", "show", f"{TRUNK}:{LEDGER_REL}"], cwd=ROOT,
                           capture_output=True, text=True)
    ledger = yaml.safe_load(shown.stdout) or {} if shown.returncode == 0 else None
    listed = subprocess.run(["git", "ls-tree", "--name-only", f"{TRUNK}",
                             ".ai/repo/features/"], cwd=ROOT, capture_output=True, text=True)
    ids = {Path(p).stem for p in listed.stdout.split()
           if p.endswith(".md") and not p.endswith("README.md")}
    return ledger, ids


def pairs(ledger: dict | None) -> set[tuple[str, str]]:
    return {(b["feature"], b["column"]) for b in (ledger or {}).get("baseline") or []}


def judge(rows: list[dict], ledger: dict, trunk_ledger: dict | None = None,
          trunk_ids: set[str] | None = None) -> tuple[list[str], list[str]]:
    na = ledger.get("not_applicable") or {}
    removed = ledger.get("removed") or {}
    base = pairs(ledger)
    errors, notes, gaps = [], [], set()
    for row in rows:
        for col in COLUMNS:
            reason = (na.get(row["id"]) or {}).get(col)
            if row["cells"][col]:
                if reason:
                    errors.append(f"{row['id']}.{col}: present, yet {LEDGER.name} still says "
                                  f"it does not apply — remove the reason")
                continue
            if reason:
                notes.append(f"n/a  {row['id']}.{col}: {reason}")
                continue
            gaps.add((row["id"], col))
            if (row["id"], col) not in base:
                errors.append(f"{row['id']}.{col}: a gap with no reason and no baseline "
                              f"entry — close it, or record why in {LEDGER.name}")
    for fid, col in sorted(base - gaps):
        errors.append(f"{fid}.{col}: in the baseline but no longer a gap — remove the entry "
                      f"(the baseline only shrinks)")
    if trunk_ledger is not None:
        for fid, col in sorted(base - pairs(trunk_ledger)):
            errors.append(f"{fid}.{col}: a baseline entry {TRUNK} does not have — the "
                          f"baseline only shrinks; close the gap instead")
        for fid, cols in sorted(na.items()):
            for col in cols or {}:
                if col not in ((trunk_ledger.get("not_applicable") or {}).get(fid) or {}):
                    notes.append(f"new n/a  {fid}.{col} — a decision for review")
    else:
        notes.append(f"{TRUNK} has no {LEDGER.name} yet: this change introduces the baseline")
    current = {r["id"] for r in rows}
    for fid in sorted((trunk_ids or set()) - current):
        if fid in removed:
            notes.append(f"removed  {fid}: {removed[fid]}")
        else:
            errors.append(f"{fid}: a feature {TRUNK} has is gone — record why under "
                          f"`removed` in {LEDGER.name}")
    notes.append(f"baseline: {len(base & gaps)} known gap(s) accepted")
    return errors, notes


def table(rows: list[dict]) -> str:
    width = max(len(r["id"]) for r in rows)
    head = " " * width + "  " + " ".join(f"{c[:5]:>5}" for c in COLUMNS)
    return "\n".join([head] + [f"{r['id']:<{width}}  " + " ".join(
        f"{'yes' if r['cells'][c] else '-':>5}" for c in COLUMNS) for r in rows])


# ── proving ──────────────────────────────────────────────────────────────────

def self_test() -> int:
    fails: list[str] = []

    def expect(name: str, ok: bool) -> None:
        if not ok:
            fails.append(name)

    full = lambda: {c: "x" for c in COLUMNS}  # noqa: E731
    row = lambda cells: [{"id": "planted", "title": "", "cells": cells}]  # noqa: E731
    gap = full() | {"tests": None}
    entry = {"baseline": [{"feature": "planted", "column": "tests"}]}

    expect("a planted gap fails", any("planted.tests" in e for e in judge(row(gap), {})[0]))
    expect("a baselined gap passes", not judge(row(gap), entry, entry, {"planted"})[0])
    expect("a stale baseline entry fails",
           any("no longer a gap" in e for e in judge(row(full()), entry)[0]))
    expect("a baseline entry the trunk lacks fails",
           any("does not have" in e for e in judge(row(gap), entry, {}, {"planted"})[0]))
    expect("a stale n/a fails", any("still says" in e for e in judge(
        row(full()), {"not_applicable": {"planted": {"tests": "why"}}})[0]))
    expect("a feature gone from the trunk fails",
           any("is gone" in e for e in judge(row(full()), {}, {}, {"planted", "lost"})[0]))
    expect("a removed feature with a reason passes", not judge(
        row(full()), {"removed": {"lost": "dead surface"}}, {}, {"planted", "lost"})[0])

    specs = ["await page.goto('/live/')\n// await page.goto('/commented/')\n"
             "/* page.goto('/blocked/') */ const s = '// not a comment'; page.goto(`/tpl/`)"]
    routes = spec_routes(specs)
    expect("a live goto counts", {"/live/", "/tpl/"} <= routes)
    expect("a commented goto does not count", not {"/commented/", "/blocked/"} & routes)

    suites = [("a_test.py", '"""Mentions tools/x.py in prose."""\nimport os\n'),
              ("b_test.py", "import done\n"),
              ("c.mjs", "// spawn tools/y.py\nconst s = 'z.py';\n")]
    expect("a docstring mention does not count", not suite_runs(suites[:1], "tools/x.py"))
    expect("an import counts", suite_runs(suites, "tools/done.py"))
    expect("a JS comment does not count", not suite_runs(suites, "tools/y.py"))
    expect("a JS string literal counts", suite_runs(suites, "tools/z.py"))
    expect("a recipe's -m module is read", recipe_runs("r", "r:\n    python3 -m a.cli st\n")
           == ["-m a.cli"])
    expect("an assignment is not a recipe header",
           recipe_runs("r", "r := 'x'\nr:\n    python3 tools/q.py\n") == ["tools/q.py"])

    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "index.html").write_text('<div id="coverage"></div>')
        expect("an existing anchor is a page", page_has("/#coverage", d))
        expect("a missing anchor is not", not page_has("/#nowhere", d))
        expect("a state fragment needs only the page", page_has("/#country=DE", d))
        try:
            features(d)
            expect("an empty registry fails", False)
        except SystemExit:
            pass

    expect("a commented run step does not count",
           not runs_e2e_production("# run: just e2e-production\n"))
    expect("a run step counts", runs_e2e_production("      - name: x\n        run: just e2e-production\n"))

    if fails:
        for f in fails:
            print(f"  self-test failed: {f}", file=sys.stderr)
        return 1
    print("check_existence: self-test — gaps, baseline growth against the trunk, stale entries, "
          "removed features, commented evidence, anchors and an empty registry all judged")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    rows = matrix()
    if "--json" in argv:
        print(json.dumps({"columns": COLUMNS, "features": rows}, ensure_ascii=False, indent=2))
        return 0
    ledger = yaml.safe_load(LEDGER.read_text(encoding="utf-8")) if LEDGER.is_file() else {}
    trunk_ledger, trunk_ids = trunk()
    errors, notes = judge(rows, ledger or {}, trunk_ledger, trunk_ids)
    print(table(rows))
    for n in notes:
        print(f"  {n}")
    for e in errors:
        print(f"  {e}", file=sys.stderr)
    if errors:
        print(f"check_existence: {len(errors)} problem(s)", file=sys.stderr)
        return 1
    print(f"check_existence: {len(rows)} feature(s) × {len(COLUMNS)} surface(s), no new gap")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
