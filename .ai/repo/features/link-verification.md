---
schema: feature/v1
id: link-verification
kind: feature
title: "Catalogue links checked against the network"
headline: "Ověření odkazů - every catalogue URL fetched and judged, narrowed by country, topic or the sources changed, monthly in CI and on demand."
summary: "tools/check_links.py, run by `just links` and by .github/workflows/links.yml; outside `just check` because a clean-clone gate must not depend on someone else's uptime."
status: stable
weight: 60
featured: false
rules: [project.no-silent-green-gates, project.check-is-the-whole-gate]
docs: [docs/DATA-MODEL.md]
related: [access-classification]
---

## What it does

`just links --changed` checks only what a change added; an empty selection fails rather than passing.

## What it does not do

Redirects and anti-bot 403s are not failures.

## On the site

- Opens: `just links --changed`
