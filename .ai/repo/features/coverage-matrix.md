---
schema: feature/v1
id: coverage-matrix
kind: feature
title: "The coverage matrix of countries by topic"
headline: "Matice pokrytí - every country against every topic, each cell counting the sources the catalogue holds and leading to them, with documented gaps told apart from blanks nobody examined."
summary: "tools/build_page.py renders the matrix from data/catalog.csv and data/gaps.json; docs/COVERAGE.md is generated from the same CSV by tools/build_docs.py."
status: stable
weight: 20
featured: true
rules: [project.never-hard-code-a-count, project.generated-files-come-from-source]
docs: [docs/COVERAGE.md, docs/DATA-MODEL.md]
related: [catalogue, country-pages]
---

## What it does

Each cell filters the catalogue to its country and topic; a gap recorded in data/gaps.json is shown as a verified absence.

## What it does not do

It does not judge the quality of a source, only that one is catalogued.

## On the site

- Opens: `/#coverage`
