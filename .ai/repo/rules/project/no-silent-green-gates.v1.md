---
id: project.no-silent-green-gates
version: 1
kind: rule
title: A gate that did not look must fail, not pass
description: A check whose prerequisite is missing, whose measured population is empty, or which would measure a stale build fails with what to do; this repository has shipped that bug repeatedly and each instance is now guarded.
statement: Make every check fail, naming the remedy, when its prerequisite is missing or the population it measured is empty; never let a gate report success for work it did not do.
status: active
class: blocking
depends_on: []
tags: [verification, gate, honesty]

x-majordomus:
  reviewed_because: enforced instance by instance in the repository's recipes and checkers, not by one validator; no validator of the Majordomus doctrine dispatches it
---

# Rationale

CLAUDE.md, "Do not". Measuring gates once passed with no Chrome installed; `just links` passed
on an empty selection; a responsive probe searched for an attribute the linter forbids, so its
assertions never ran; gates measured whatever an earlier build left in `dist/`. A gate that
goes green without looking is worse than a missing gate, because someone relies on it.

# Required behaviour

- A missing prerequisite (browser, build output, dependency) is a failure with the command
  that fixes it, never a skip reported as success.
- An empty population (no pages, no selected links, no matched elements) is a failure.
- A check that reads `dist/` depends on `build`, so it never measures a previous build.
- A new gate is proven against an input it must refuse before it is trusted.

# Enforcement

- `justfile`: the private `_chrome` recipe fails when no Chrome is found, and the measuring
  recipes and `just e2e` depend on it and on `build`.
- `tests/e2e/pages.mjs` throws when `dist/sitemap.xml` is missing or names fewer pages than a
  complete build writes, so the Playwright suite cannot pass on a partial build.
- Not enforced in general: a new checker carries this property only if its author builds it in.
