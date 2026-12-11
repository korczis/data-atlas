#!/usr/bin/env python3
"""The catalogue over MCP: a stdio server with no dependency beyond Python.

Rule fleet.capability-exists-on-every-surface: the data the site and the JSON
API serve is also offered to agents. It reads the same committed inputs as
tools/build_api.py (and reuses its loader, so the two cannot disagree): no
network, no browser export, no database, no build needed.

    just mcp        # speaks MCP (JSON-RPC 2.0, one message per line) on stdin/stdout

Claude Code: `claude mcp add data-atlas -- python3 /path/to/tools/mcp_server.py`.

Each tool names the features it serves in `_meta.features`, which
tools/check_existence.py reads for the matrix's `mcp` column.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_api  # noqa: E402

SUPPORTED = ("2025-06-18", "2025-03-26", "2024-11-05")  # newest first
SERVER = {"name": "data-atlas", "version": build_api.VERSION}

TOOLS = [
    {"name": "search_sources",
     "description": "Search the EU public data sources. Every filter is optional; text matches "
                    "name, domain and description, case-insensitively.",
     "inputSchema": {"type": "object", "properties": {
         "text": {"type": "string"}, "country": {"type": "string", "description": "AT, CZ, EU…"},
         "topic": {"type": "string", "description": "a topic id from vocabularies"},
         "access": {"type": "string"}, "data": {"type": "string"},
         "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 20}}},
     "_meta": {"features": ["catalogue", "access-classification"]}},
    {"name": "get_country",
     "description": "One country's or scope's sources, grouped by topic.",
     "inputSchema": {"type": "object", "required": ["code"],
                     "properties": {"code": {"type": "string"}}},
     "_meta": {"features": ["country-pages"]}},
    {"name": "coverage",
     "description": "Sources per topic for a country, or per country for every topic; and the "
                    "documented gaps (a verified absence, not a blank).",
     "inputSchema": {"type": "object", "properties": {"country": {"type": "string"}}},
     "_meta": {"features": ["coverage-matrix"]}},
    {"name": "vocabularies",
     "description": "Topic groups and topics, and the access, data and type values in use. "
                    "access says whether you can get in; data what you can take away.",
     "inputSchema": {"type": "object", "properties": {}},
     "_meta": {"features": ["access-classification"]}},
]


STRING_ARGS = ("text", "country", "topic", "access", "data", "code")


def check_arguments(name: str, args: dict) -> None:
    """Refuse a wrong type with a message, before it reaches the data."""
    schema = next(t for t in TOOLS if t["name"] == name)["inputSchema"]
    for key in schema.get("required", []):
        if key not in args:
            raise ValueError(f"{name}: '{key}' is required")
    for key, value in args.items():
        if key not in schema["properties"]:
            raise ValueError(f"{name}: unknown argument '{key}'")
        if key in STRING_ARGS and not isinstance(value, str):
            raise ValueError(f"{name}: '{key}' must be a string, got {type(value).__name__}")
        if key == "limit" and (isinstance(value, bool) or not isinstance(value, int)):
            raise ValueError(f"{name}: 'limit' must be an integer, got {type(value).__name__}")


class Catalogue:
    def __init__(self) -> None:
        self.sources = build_api.load_catalog()
        self.topics = build_api.load("topics.json")
        self.gaps = build_api.load("gaps.json").get("gaps", [])

    def search_sources(self, text="", country="", topic="", access="", data="", limit=20):
        needle = text.lower()
        hits = [s for s in self.sources
                if (not country or s["country"] == country.upper())
                and (not topic or s["topic"] == topic)
                and (not access or s["access"] == access)
                and (not data or s["data"] == data)
                and (not needle or needle in (s["name"] + " " + s["domain"] + " "
                                              + s["description"]).lower())]
        limit = max(1, min(int(limit), 200))
        return {"count": len(hits), "items": hits[:limit]}

    def get_country(self, code):
        items = [s for s in self.sources if s["country"] == code.upper()]
        if not items:
            raise ValueError(f"no sources for {code!r}; see the coverage tool for codes")
        by_topic: dict[str, list[dict]] = defaultdict(list)
        for s in items:
            by_topic[s["topic"]].append(s)
        return {"code": code.upper(), "count": len(items), "topics": by_topic}

    def coverage(self, country=""):
        cells = Counter((s["country"], s["topic"]) for s in self.sources)
        if country:
            return {"country": country.upper(),
                    "topics": {t: n for (c, t), n in sorted(cells.items())
                               if c == country.upper()},
                    "gaps": [g for g in self.gaps if g.get("country") == country.upper()]}
        per: dict[str, int] = Counter()
        for (_, t), n in cells.items():
            per[t] += n
        return {"topics": dict(sorted(per.items())), "gaps": self.gaps}

    def vocabularies(self):
        return {"groups": [{"id": g["id"], "label": g["label"],
                            "topics": [t["id"] for t in g["topics"]]}
                           for g in self.topics["groups"]],
                "access": sorted({s["access"] for s in self.sources}),
                "data": sorted({s["data"] for s in self.sources}),
                "type": sorted({s["type"] for s in self.sources})}


def error(mid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def handle(cat: Catalogue, msg) -> dict | None:
    if not isinstance(msg, dict):  # a batch array, a number, a string
        return error(None, -32600, "invalid request: one JSON object per line")
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:  # a notification (notifications/initialized) gets no answer
        return None
    params = msg.get("params")
    if params is not None and not isinstance(params, dict):
        return error(mid, -32602, "invalid params: params must be an object")
    params = params or {}
    if method == "initialize":
        asked = params.get("protocolVersion")
        result = {"protocolVersion": asked if asked in SUPPORTED else SUPPORTED[0],
                  "capabilities": {"tools": {}}, "serverInfo": SERVER}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        name, args = params.get("name"), params.get("arguments")
        if not isinstance(name, str) or name not in {t["name"] for t in TOOLS}:
            return error(mid, -32602, f"unknown tool {name!r}")
        if args is None:
            args = {}
        if not isinstance(args, dict):
            return error(mid, -32602, "invalid params: arguments must be an object")
        try:
            check_arguments(name, args)
            payload = getattr(cat, name)(**args)
            result = {"content": [{"type": "text",
                                   "text": json.dumps(payload, ensure_ascii=False)}],
                      "structuredContent": payload}
        except Exception as err:  # a tool's failure is its answer, never the server's end
            result = {"content": [{"type": "text", "text": f"{type(err).__name__}: {err}"}],
                      "isError": True}
    else:
        return error(mid, -32601, f"method not found: {method}")
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main() -> int:
    # MCP stdio is UTF-8 whatever the locale says: a Latin-1 terminal must not
    # turn 'Č' into an encode error that ends the session.
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    cat = Catalogue()
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            reply = error(None, -32700, "parse error")
        else:
            try:
                reply = handle(cat, msg)
            except Exception as err:  # the last line of defence: answer, do not die
                mid = msg.get("id") if isinstance(msg, dict) else None
                reply = error(mid, -32603, f"internal error: {type(err).__name__}: {err}")
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
