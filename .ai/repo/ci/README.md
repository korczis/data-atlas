---
schema: context/v1
id: ai.repo.ci
kind: context
title: CI model
description: The CI model Majordomus reads (gates.yaml) — which workflow job runs which gate, and the at-finish gate `majordomus finish` asks live.
status: active
scope: subtree
providers: ["*"]
audience: [human, agent]
composition: extend
order: 100
---

# CI model

`gates.yaml` tells Majordomus what this repository's CI runs, so `doctor` and `finish` judge
from the declaration instead of guessing. It describes `.github/workflows/ci.yml` (branches and
pull requests) and `.github/workflows/pages.yml` (main: check, supervision, deploy, then
Verify production). A job added to or removed from either is changed here in the same commit.

The repository's own checks are listed once, in the `check` recipe of the `justfile`; this
model names the job that runs it, not a copy of the list (rule `project.check-is-the-whole-gate`).

The `done` gate is `at-finish`: `majordomus finish --outcome completed` runs `tools/done.py`
for the task's head and is refused unless the head is on main, production's `revision.txt`
names a build containing it, and the "Verify production" job passed on that build
(rule `fleet.done-means-deployed-and-verified`). `just done` asks the same question by hand.
