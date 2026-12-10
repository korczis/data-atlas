---
id: project.warehouse-stays-out-of-the-build-path
version: 1
kind: rule
title: The warehouse stays out of the static build's path
description: The PostgreSQL warehouse in warehouse/ is a second subsystem with its own rules and gate; just check passes with no database, no downloaded corpus and no network, wh-check stays out of check, and wh-test, which needs none of them, stays in.
statement: Never make the static build or `just check` depend on the warehouse database, its downloaded corpus or the network; keep `just wh-check` out of `just check` and `just wh-test` in it, and follow `warehouse/AGENTS.md` for work inside `warehouse/`.
status: active
class: blocking
depends_on: []
tags: [warehouse, build, clean-clone]

x-majordomus:
  reviewed_because: held by the CI environment, which runs `just check` with no database service, and by the recipe graph; no validator of the Majordomus doctrine dispatches it
---

# Rationale

AGENTS.md, "The warehouse subsystem". The clean-clone gate must not need someone else's
database or uptime. Its offline tests are inside the gate because leaving them out once let a
one-token change silence a whole generation of the parser with every gate green.

# Required behaviour

- `data/sources/*.json` stays authoritative for which sources exist; the database for
  ingested observations and their provenance; neither is generated from the other.
- No script the build runs imports the warehouse package or opens a database connection.
- Warehouse recipes are the `wh-*` group; a warehouse script is wired up by its recipe,
  because `tools/check_gate.py` does not scan `warehouse/`.

# Enforcement

- `justfile`: `check` depends on `wh-test` and not on `wh-check`.
- `.github/workflows/ci.yml` runs `just check` on a runner with no database service, so a build
  that needed one fails there.
- Not enforced: no static check refuses an import of the warehouse package from `tools/`.
