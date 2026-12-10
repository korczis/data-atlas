---
id: project.access-is-not-data
version: 1
kind: rule
title: Public search is not open data; classify a source by what it really yields
description: A source's access says whether anyone can get in and its data mode says what can be taken away; a register anyone can query but nobody can download is access open, data search, never api or bulk. Classification follows a verified URL, never the source's own description, and an unknown licence stays unknown.
statement: Verify a source's URL before describing it, set `access` and `data` from what the source actually yields (a browsable register is `search`, not `api` or `bulk`), and write `unknown` rather than guessing a licence.
status: active
class: blocking
depends_on: []
tags: [data, catalogue, classification]

x-majordomus:
  reviewed_because: tools/build_catalog.py checks only that the values belong to the vocabulary; whether they are true is a human judgement held by review and `just links`; no validator of the Majordomus doctrine dispatches it
---

# Rationale

AGENTS.md, "Traps specific to this repository", first two items, and `docs/DATA-MODEL.md`.
Telling a queryable register apart from a downloadable dataset is the reason the catalogue
exists; getting it wrong is its most damaging error.

# Required behaviour

- Open the URL first, then write the entry; never derive the classification from the
  website's own marketing.
- `access` and `data` take values from the vocabularies in `docs/DATA-MODEL.md`.
- A licence that cannot be established is `unknown`.
- Changed catalogue URLs are checked with `just links --changed` before the work is done.

# Enforcement

- `tools/build_catalog.py`, run by `just catalog` inside `just check`, refuses an entry whose
  `access`, `data`, `kind`, topic or country is outside the vocabulary.
- `tools/validate_sources.py`, run by `just validate`, checks schema, duplicates and
  description quality.
- Not enforced: that the chosen value is true of the source. No check can tell `search` from
  `bulk` without a person reading the site.
