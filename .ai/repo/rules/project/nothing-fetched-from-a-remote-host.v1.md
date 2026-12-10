---
id: project.nothing-fetched-from-a-remote-host
version: 1
kind: rule
title: The built pages fetch nothing from a remote host
description: The main page and the artifact inline everything and work offline under a strict CSP; country pages load only the shared runtime beside them. No remote script, stylesheet, font, import, url(//), fetch, XMLHttpRequest, WebSocket or EventSource; a dependency comes through package.json and the bundling in tools/build_page.py.
statement: Never add a reference the browser would fetch from another host to any built page; add a library through `package.json` and the bundling in `tools/build_page.py` instead.
status: active
class: blocking
depends_on: []
tags: [ui, offline, csp, privacy]

x-majordomus:
  reviewed_because: the jsdom suites and a Playwright spec enforce it; no validator of the Majordomus doctrine dispatches it
---

# Rationale

AGENTS.md, "Traps specific to this repository": "Nothing is fetched from a remote host", and
"`dist/artifact.html` is a third output". The pages must work from disk, offline, in Claude
Artifacts and in e-mail, which rules out the ordinary way of adding a library.

# Required behaviour

- `dist/index.html` and `dist/artifact.html` inline Tailwind, Flowbite, Alpine and the data.
- Country pages load the shared runtime from `dist/assets/` and nothing else.
- No `<script src="https://…">`, no remote font `<link>`, no `@import`, no `url(//…)`, no
  network API call in page code.
- The artifact carries no `href` or `src` to a companion file; links to country pages go
  through `hasPlacePages` (set from `window.__PAGES__` by `tools/build_page.py`).

# Enforcement

- `remoteResources()` in `tests/helpers.mjs` matches remote scripts, stylesheets, media,
  `@import`, `url(//…)`, `fetch()` and the network constructors; `tests/smoke.mjs` applies it
  to the main page and the artifact, and `tests/places.mjs` to every country page.
- `tests/e2e/artifact.spec.mjs` records the real requests the artifact makes in Chrome and
  fails on any that leaves the local server.
