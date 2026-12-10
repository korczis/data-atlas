---
id: project.check-is-the-whole-gate
version: 1
kind: rule
title: just check is the whole gate, and nothing is moved out of it to pass
description: CI runs only `just check` plus the generated-file diff; every checker belongs to a recipe in check, a test-group recipe outside it is listed with its reason, and work is not declared finished on a narrower command.
statement: Run narrow checks while iterating, but declare work finished only after `just check` passes; never weaken `just check` or move a check out of it to make a change pass, and wire every new checker into a recipe that `check` runs.
status: active
class: blocking
depends_on: []
tags: [verification, ci, gate]

x-majordomus:
  reviewed_because: tools/check_gate.py, run by `just lint` inside `just check`, enforces the wiring; no validator of the Majordomus doctrine dispatches it
---

# Rationale

AGENTS.md, "Verify". A check that ran in CI but not locally once let a clean local run break
the build; a script no recipe calls is code no longer connected to anything.

# Required behaviour

- `just check` is deterministic and offline; it passes on a clean clone with no database,
  no downloaded corpus and no network.
- Iterate with `just validate`, `just lint`, `just test`, `just e2e` and the measuring checks;
  finish with `just check`.
- A new checker in `tools/` or suite in `tests/` is invoked by a recipe; a new recipe in the
  test group is a dependency of `check`, or is listed in `tools/check_gate.py` with the reason
  it stays out (as `just links` is, because it needs the network).
- CI workflows need no edit for a new check: the check goes into the `check` recipe.

# Enforcement

- `tools/check_gate.py` fails when a script in `tools/` or a suite in `tests/` is invoked by no
  recipe, when a test-group recipe is missing from `check` without a listed reason, and when
  `check` stops depending on `catalog`, `docs` or `build`.
- `.github/workflows/ci.yml` and `.github/workflows/pages.yml` run `just check`; the deploy
  runs only after it passed.
- Not enforced: that a worker ran `just check` before handing work back.
