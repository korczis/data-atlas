---
id: project.never-hard-code-a-count
version: 1
kind: rule
title: Counts are derived from the data, never typed
description: Item, country and coverage numbers on the page, the OG card, the country pages, in the tests and in Markdown are derived from data/catalog.csv at build or test time; a typed number is wrong the first time a source is added.
statement: Never type an item count, country count or coverage number into a template, a test or Markdown; derive it from `data/catalog.csv` (or, for warehouse figures, from the committed warehouse files) where it is shown.
status: active
class: blocking
depends_on: []
tags: [derived, data, docs]

x-majordomus:
  reviewed_because: the jsdom suites compare the rendered figures with the CSV, and no checker reads prose for numbers; no validator of the Majordomus doctrine dispatches it
---

# Rationale

AGENTS.md, "Never hard-code a count". A number typed into prose or markup goes stale silently
at the next data change, and nothing downstream notices.

# Required behaviour

- The page description, the OG card, the top bar and the country pages compute their numbers
  from the catalogue the build embeds.
- Tests read the committed CSV and compare the page against it rather than against a literal.
- Markdown that needs a figure points at the generated `docs/COVERAGE.md` or at the command
  that measures it instead of copying the number.

# Enforcement

- `tests/smoke.mjs`, `tests/interact.mjs` and `tests/meta.mjs` load the committed CSV through
  `loadData()` in `tests/helpers.mjs`, and `tests/places.mjs` reads `data/catalog.csv` itself;
  each checks the built pages against the data, so a page that disagrees fails `just test`.
- Not enforced: no check scans templates or Markdown prose for typed numbers; that part of the
  rule is held by review.
