#!/usr/bin/env python3
"""The existence matrix: every feature against every surface, derived, gated.

Rule fleet.capability-exists-on-every-surface. The rows are the feature records
under .ai/repo/features/*.md; the columns are the surfaces a capability must
reach. No cell is typed: each is read from the repository and the build.

  tests       a spec or suite exercises it: a web feature's route is opened by a
              Playwright spec in tests/e2e/; a command feature's script is named
              by a suite in tests/ or warehouse/tests/
  docs        every document its record names exists, and there is at least one
  rule        every rule its record names resolves under .ai/repo/rules/
  site        a web feature's route is a page the build wrote into dist/
  production  a web feature with tests is checked on production: pages.yml runs
              `just e2e-production`, which replays those specs on the live site
  api         an operation of the generated dist/api/v1/openapi.json is tagged with
              the feature's id (tools/build_api.py)
  mcp         a tool of tools/mcp_server.py names the feature in `_meta.features`

A cell that does not apply carries a reason in .ai/repo/features/existence.yaml
under `not_applicable`; a known gap carries an entry under `baseline`. The gate
fails on a gap that has neither, and on a baseline entry that is no longer a gap
(paying a gap removes its entry in the same change, so the baseline only
shrinks). Every run prints the reasons and the baseline it accepted.

    python3 tools/check_existence.py              # the gate (in `just lint`)
    python3 tools/check_existence.py --self-test  # proves it fails on a planted gap
    python3 tools/check_existence.py --json       # the matrix, for a page or an API
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FEATURES = ROOT / ".ai" / "repo" / "features"
LEDGER = FEATURES / "existence.yaml"
RULES = ROOT / ".ai" / "repo" / "rules"
DIST = ROOT / "dist"
COLUMNS = ("tests", "docs", "rule", "site", "production", "api", "mcp")
OPENS = re.compile(r"^- Opens: (.+)$", re.M)
CODE = re.compile(r"`([^`]+)`")


def features() -> list[dict]:
    out = []
    for path in sorted(FEATURES.glob("*.md")):
        if path.name == "README.md":
            continue
        text = path.read_text(encoding="utf-8")
        front = yaml.safe_load(text.split("---", 2)[1])
        m = OPENS.search(text)
        front["opens"] = CODE.findall(m.group(1)) if m else []
        out.append(front)
    if not out:
        raise SystemExit("check_existence: no feature records under .ai/repo/features/ "
                         "— an empty matrix is not a passing one")
    return out


def rule_ids() -> set[str]:
    ids = set()
    for path in RULES.rglob("*.md"):
        m = re.search(r"^id: (\S+)$", path.read_text(encoding="utf-8"), re.M)
        if m:
            ids.add(m.group(1))
    return ids


def recipe_scripts(recipe: str) -> list[str]:
    """The tools/ scripts a recipe's body runs."""
    body, inside = [], False
    for line in (ROOT / "justfile").read_text(encoding="utf-8").splitlines():
        if re.match(rf"^{re.escape(recipe)}(\s[^:]*)?:", line):
            inside = True
            continue
        if inside:
            if line.startswith((" ", "\t")):
                body.append(line)
            elif line.strip():
                break
    return re.findall(r"tools/[\w./-]+\.py|warehouse/[\w./-]+\.py", "\n".join(body))


def page_file(route: str) -> Path:
    path = route.split("#", 1)[0].split("?", 1)[0].lstrip("/")
    if path == "" or path.endswith("/"):
        path += "index.html"
    return DIST / path


def api_operations() -> dict[str, list[str]]:
    """feature id -> the operationIds of the generated OpenAPI tagged with it."""
    spec_path = DIST / "api" / "v1" / "openapi.json"
    if not spec_path.is_file():
        return {}
    ops: dict[str, list[str]] = {}
    for item in json.loads(spec_path.read_text(encoding="utf-8"))["paths"].values():
        for op in item.values():
            for tag in op.get("tags", []):
                ops.setdefault(tag, []).append(op["operationId"])
    return ops


def mcp_tools() -> dict[str, list[str]]:
    """feature id -> the MCP tools that name it."""
    sys.path.insert(0, str(ROOT / "tools"))
    import mcp_server  # the server's own declaration, not a copy of it
    tools: dict[str, list[str]] = {}
    for tool in mcp_server.TOOLS:
        for fid in tool.get("_meta", {}).get("features", []):
            tools.setdefault(fid, []).append(tool["name"])
    return tools


def evidence(f: dict, specs: str, suites: str, rules: set[str], pages_yml: str,
             api: dict[str, list[str]], mcp: dict[str, list[str]]) -> dict:
    web = [o for o in f["opens"] if o.startswith("/")]
    cmds = [o.split()[1] for o in f["opens"] if o.startswith("just ")]
    cell: dict[str, str | None] = {}

    if web:
        hit = [r for r in web if f"'{r}'" in specs]
        cell["tests"] = f"e2e opens {', '.join(hit)}" if len(hit) == len(web) else None
    else:
        scripts = [s for c in cmds for s in recipe_scripts(c)]
        hit = [s for s in scripts if s in suites]
        cell["tests"] = f"suite names {', '.join(hit)}" if hit else None

    docs = f.get("docs") or []
    cell["docs"] = ", ".join(docs) if docs and all((ROOT / d).is_file() for d in docs) else None

    named = f.get("rules") or []
    cell["rule"] = ", ".join(named) if named and all(r in rules for r in named) else None

    if web:
        missing = [r for r in web if not page_file(r).is_file()]
        cell["site"] = None if missing else f"dist serves {', '.join(web)}"
    else:
        cell["site"] = None

    cell["production"] = ("Verify production replays the e2e specs"
                          if web and cell["tests"] and "just e2e-production" in pages_yml
                          else None)
    ops = api.get(f["id"])
    cell["api"] = f"openapi {', '.join(ops)}" if ops else None
    tools = mcp.get(f["id"])
    cell["mcp"] = f"tools {', '.join(tools)}" if tools else None
    return cell


def matrix() -> list[dict]:
    if not (DIST / "index.html").is_file():
        raise SystemExit("check_existence: dist/ is not built — run `just build`")
    specs = "\n".join(p.read_text(encoding="utf-8")
                      for p in (ROOT / "tests" / "e2e").glob("*.spec.mjs"))
    suites = "\n".join(p.read_text(encoding="utf-8")
                       for d in ("tests", "warehouse/tests")
                       for p in (ROOT / d).glob("*.*") if p.suffix in (".mjs", ".py"))
    pages_yml = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    rules = rule_ids()
    api, mcp = api_operations(), mcp_tools()
    return [{"id": f["id"], "title": f["title"],
             "cells": evidence(f, specs, suites, rules, pages_yml, api, mcp)}
            for f in features()]


def judge(rows: list[dict], ledger: dict) -> tuple[list[str], list[str]]:
    na = ledger.get("not_applicable") or {}
    base = {(b["feature"], b["column"]) for b in ledger.get("baseline") or []}
    errors, notes = [], []
    gaps = set()
    for row in rows:
        for col in COLUMNS:
            if row["cells"][col]:
                continue
            reason = (na.get(row["id"]) or {}).get(col)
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
    notes.append(f"baseline: {len(base & gaps)} known gap(s) accepted")
    return errors, notes


def table(rows: list[dict]) -> str:
    width = max(len(r["id"]) for r in rows)
    head = " " * width + "  " + " ".join(f"{c[:5]:>5}" for c in COLUMNS)
    lines = [head] + [f"{r['id']:<{width}}  " + " ".join(
        f"{'yes' if r['cells'][c] else '-':>5}" for c in COLUMNS) for r in rows]
    return "\n".join(lines)


def self_test() -> int:
    """A planted gap must fail the gate, and a stale baseline entry too."""
    rows = [{"id": "planted", "title": "", "cells": {c: "x" for c in COLUMNS}}]
    rows[0]["cells"]["tests"] = None
    errs, _ = judge(rows, {})
    if not any("planted.tests" in e for e in errs):
        print("check_existence: self-test failed — a planted gap passed", file=sys.stderr)
        return 1
    errs, _ = judge(rows, {"baseline": [{"feature": "planted", "column": "tests"}]})
    if errs:
        print(f"check_existence: self-test failed — a baselined gap failed: {errs}",
              file=sys.stderr)
        return 1
    rows[0]["cells"]["tests"] = "x"
    errs, _ = judge(rows, {"baseline": [{"feature": "planted", "column": "tests"}]})
    if not any("no longer a gap" in e for e in errs):
        print("check_existence: self-test failed — a stale baseline entry passed",
              file=sys.stderr)
        return 1
    print("check_existence: self-test — a planted gap fails, a baselined one passes, "
          "a stale baseline entry fails")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    rows = matrix()
    if "--json" in argv:
        print(json.dumps({"columns": COLUMNS, "features": rows}, ensure_ascii=False, indent=2))
        return 0
    ledger = yaml.safe_load(LEDGER.read_text(encoding="utf-8")) if LEDGER.is_file() else {}
    errors, notes = judge(rows, ledger or {})
    print(table(rows))
    for n in notes:
        print(f"  {n}")
    for e in errors:
        print(f"  {e}", file=sys.stderr)
    if errors:
        print(f"check_existence: {len(errors)} problem(s)", file=sys.stderr)
        return 1
    print(f"check_existence: {len(rows)} feature(s) × {len(COLUMNS)} surface(s), "
          f"no new gap")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
