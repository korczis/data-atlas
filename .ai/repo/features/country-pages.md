---
schema: feature/v1
id: country-pages
kind: feature
title: "One page per country"
headline: "Stránky zemí - a page for every country with at least one source, its sources grouped by topic, plus the index of countries, all listed in the sitemap."
summary: "tools/build_places.py builds dist/<code>/ from src/country.html and src/js/place.js for every country present in data/catalog.csv, the dist/zeme/ index, and the final sitemap.xml."
status: stable
weight: 30
featured: true
rules: [project.never-hard-code-a-count, project.nothing-fetched-from-a-remote-host, project.flowbite-binds-through-alpine]
docs: [docs/UI-RULES.md]
related: [catalogue, coverage-matrix]
---

## What it does

Adding data/sources/<CODE>.json and an entry in data/countries.json produces the page, its sitemap entry and its coverage row with no code.

## What it does not do

The single-file artifact carries no links to these pages, because they do not exist beside it.

## On the site

- Opens: `/zeme/` and `/cz/`
