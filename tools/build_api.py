#!/usr/bin/env python3
"""The catalogue for programs: a static, versioned JSON API with its OpenAPI.

Rule fleet.capability-exists-on-every-surface: a static product serves its data
to programs as files its own site serves. This writes dist/api/v1/ from the same
committed inputs the page is built from — data/catalog.csv, data/countries.json,
data/topics.json, data/gaps.json — and nothing else: no network, no browser
export, no database.

  api/v1/sources.json            every catalogued source
  api/v1/countries.json          countries and scopes, each with its source count
  api/v1/countries/<CODE>.json   one country's sources
  api/v1/coverage.json           sources per country and topic, and documented gaps
  api/v1/vocabularies.json       topic groups, topics, and the access/data/type values used
  api/v1/openapi.json            OpenAPI 3.1 describing the above

The browsing columns of the CSV (visits, unique URLs, last visit, and `Zdroj`,
whether a source came from history or bookmarks) are left out: they describe the
maintainer's browsing, not the source. Each operation carries
the ids of the features it serves as tags, which tools/check_existence.py reads
for the matrix's `api` column.
"""
from __future__ import annotations

import csv
import json
import shutil
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "dist" / "api" / "v1"
VERSION = "v1"

FIELDS = {  # CSV header -> API key; anything not listed stays out
    "ID": "id", "Web": "name", "Doména": "domain", "URL": "url", "Popis": "description",
    "Kód": "country", "Země": "country_name", "Skupina": "group", "Téma": "topic_name",
    "Téma ID": "topic", "Typ": "type", "Přístup": "access", "Data": "data",
    "Ověřeno": "verified",
}


def load_catalog() -> list[dict]:
    with open(DATA / "catalog.csv", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise SystemExit("build_api: data/catalog.csv has no rows — run `just catalog`")
    missing = [h for h in FIELDS if h not in rows[0]]
    if missing:
        raise SystemExit(f"build_api: data/catalog.csv lacks columns {missing}")
    return [{FIELDS[h]: r[h] for h in FIELDS} for r in rows]


def load(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def write(rel: str, payload) -> None:
    path = OUT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def openapi(homepage: str) -> dict:
    source = {"type": "object", "required": ["id", "url", "country", "topic", "access", "data"],
              "properties": {k: {"type": "string"} for k in FIELDS.values()}}
    listing = lambda ref: {"type": "object", "properties": {  # noqa: E731
        "version": {"type": "string"}, "count": {"type": "integer"},
        "items": {"type": "array", "items": ref}}}

    def op(op_id: str, summary: str, tags: list[str], schema: dict, params=None) -> dict:
        o = {"operationId": op_id, "summary": summary, "tags": tags,
             "responses": {"200": {"description": "OK",
                                   "content": {"application/json": {"schema": schema}}}}}
        if params:
            o["parameters"] = params
        return {"get": o}

    code = [{"name": "code", "in": "path", "required": True,
             "description": "Country or scope code from countries.json (AT, EU, GLOBAL)",
             "schema": {"type": "string"}}]
    return {
        "openapi": "3.1.0",
        "info": {"title": "Data Atlas API", "version": VERSION,
                 "description": "EU public data sources as static JSON files, generated at "
                                "build time from the catalogue the site shows."},
        "servers": [{"url": f"{homepage}api/{VERSION}"}],
        "tags": [{"name": t} for t in ("catalogue", "country-pages", "coverage-matrix",
                                         "access-classification")],
        "paths": {
            "/sources.json": op("listSources", "Every catalogued source",
                                ["catalogue", "access-classification"],
                                listing({"$ref": "#/components/schemas/Source"})),
            "/countries.json": op("listCountries", "Countries and scopes with source counts",
                                  ["country-pages"], listing({"type": "object"})),
            "/countries/{code}.json": op("getCountry", "One country's sources",
                                         ["country-pages"],
                                         listing({"$ref": "#/components/schemas/Source"}), code),
            "/coverage.json": op("getCoverage", "Sources per country and topic, and gaps",
                                 ["coverage-matrix"], {"type": "object"}),
            "/vocabularies.json": op("getVocabularies",
                                     "Topic groups and the access, data and type values",
                                     ["access-classification", "catalogue"], {"type": "object"}),
        },
        "components": {"schemas": {"Source": source}},
    }


def main() -> int:
    sources = load_catalog()
    countries = load("countries.json")
    topics = load("topics.json")
    gaps = load("gaps.json")
    homepage = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["homepage"]
    homepage = homepage if homepage.endswith("/") else homepage + "/"

    per_country: dict[str, list[dict]] = defaultdict(list)
    for s in sources:
        per_country[s["country"]].append(s)

    # Only this directory: a removed country must not survive as a stale file.
    if OUT.exists():
        shutil.rmtree(OUT)

    write("sources.json", {"version": VERSION, "count": len(sources), "items": sources})

    places = []
    for kind in ("scopes", "countries"):
        for c in countries[kind]:
            places.append({"code": c["code"], "name": c["name"], "scope": kind == "scopes",
                           "count": len(per_country.get(c["code"], []))})
    write("countries.json", {"version": VERSION, "count": len(places), "items": places})
    # Every code countries.json lists gets its file, a zero-source one too: the
    # OpenAPI promises `/countries/{code}.json` for any of them.
    for code in sorted({p["code"] for p in places} | set(per_country)):
        items = per_country.get(code, [])
        write(f"countries/{code}.json", {"version": VERSION, "code": code,
                                         "count": len(items), "items": items})

    cells = Counter((s["country"], s["topic"]) for s in sources)
    coverage: dict[str, dict[str, int]] = defaultdict(dict)
    for (country, topic), n in sorted(cells.items()):
        coverage[country][topic] = n
    write("coverage.json", {"version": VERSION, "coverage": coverage,
                            "gaps": gaps.get("gaps", [])})

    write("vocabularies.json", {
        "version": VERSION,
        "groups": [{"id": g["id"], "label": g["label"],
                    "topics": [{"id": t["id"], "label": t["label"]} for t in g["topics"]]}
                   for g in topics["groups"]],
        "access": sorted({s["access"] for s in sources}),
        "data": sorted({s["data"] for s in sources}),
        "type": sorted({s["type"] for s in sources}),
    })
    write("openapi.json", openapi(homepage))
    files = len(list((OUT / "countries").glob("*.json")))
    print(f"build_api: dist/api/{VERSION}/ — {len(sources)} sources, "
          f"{files} country files, OpenAPI")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
