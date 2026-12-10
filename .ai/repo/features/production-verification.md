---
schema: feature/v1
id: production-verification
kind: feature
title: "Done means served and verified in production"
headline: "Ověření produkce - every landing on main is deployed, the e2e suite runs against the live site, and `just done` answers whether a commit is on main, served and verified there."
summary: "pages.yml stamps revision.txt and revision/<sha>.txt, Verify production runs `just e2e-production` through tests/e2e/production-proxy.mjs, and tools/done.py is the at-finish gate majordomus finish asks."
status: stable
weight: 80
featured: false
rules: [fleet.done-means-deployed-and-verified, project.no-silent-green-gates]
docs: [docs/UI-RULES.md]
related: [catalogue]
---

## What it does

`just done` exits 0 only when all three facts hold, 10 when one does not, 12 when it cannot tell.

## What it does not do

It reads production; it never deploys.

## On the site

- Opens: `just done`
