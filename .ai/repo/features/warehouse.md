---
schema: feature/v1
id: warehouse
kind: feature
title: "A warehouse of what sources said, edition by edition"
headline: "Sklad - a PostgreSQL platform holding what catalogued sources actually published, edition by edition with provenance, its first corpus the CIA World Factbook."
summary: "warehouse/atlasdata parses each edition losslessly into staging and loads typed canonical observations; the static build reads only its committed manifests and reports and never opens a connection."
status: stable
weight: 70
featured: false
rules: [project.warehouse-stays-out-of-the-build-path]
docs: [docs/database/README.md]
related: [catalogue]
---

## What it does

`just wh-test` runs the parser tests offline inside `just check`; `just wh-check` needs a database and stays out of it.

## What it does not do

It is not in the site's build path and holds no personal data.

## On the site

- Opens: `just wh-status`
