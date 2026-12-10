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

PROTOCOL = "2025-06-18"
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


def handle(cat: Catalogue, msg: dict) -> dict | None:
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:  # a notification (notifications/initialized) gets no answer
        return None
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                  "serverInfo": SERVER}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = msg.get("params") or {}
        name, args = params.get("name"), params.get("arguments") or {}
        if name not in {t["name"] for t in TOOLS}:
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32602, "message": f"unknown tool {name!r}"}}
        try:
            payload = getattr(cat, name)(**args)
            result = {"content": [{"type": "text",
                                   "text": json.dumps(payload, ensure_ascii=False)}],
                      "structuredContent": payload}
        except (TypeError, ValueError) as err:
            result = {"content": [{"type": "text", "text": str(err)}], "isError": True}
    else:
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main() -> int:
    cat = Catalogue()
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None,
                     "error": {"code": -32700, "message": "parse error"}}
        else:
            reply = handle(cat, msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
