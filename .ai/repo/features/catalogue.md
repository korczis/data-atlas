---
schema: feature/v1
id: catalogue
kind: feature
title: "The catalogue of EU public data sources"
headline: "Katalog - geodata, open data, registers and OSINT/due-diligence sources of the EU, searchable and filterable by country, topic, access and data mode, every row leading to the source."
summary: "tools/build_catalog.py compiles data/sources/*.json into data/catalog.csv and tools/build_page.py renders it with src/template.html into dist/index.html, a single offline page whose Alpine component filters it with the state in the URL hash."
status: stable
weight: 10
featured: true
rules: [project.generated-files-come-from-source, project.never-hard-code-a-count, project.nothing-fetched-from-a-remote-host, project.flowbite-binds-through-alpine]
docs: [docs/DATA-MODEL.md, docs/UI-RULES.md, AGENTS.md]
related: [coverage-matrix, country-pages, access-classification]
---

## What it does

Search narrows the list, a country or topic filter lives in the address (`#country=DE&topic=companies`), and the counts in the top bar, the description and the OG card are derived from the CSV.

## What it does not do

It is not a database of people and does not proxy or cache any source; it says where data is and what one may take away.

## On the site

- Opens: `/` and `/#country=DE&topic=companies`
