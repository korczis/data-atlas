---
schema: feature/v1
id: access-classification
kind: feature
title: "What a source lets you take away"
headline: "Přístup a data - every source classified by access (can you get in) and data mode (what you can take away: bulk, api, search), so a register anyone can query but nobody can download is never mistaken for open data."
summary: "data/sources/*.json carry access, data and licence from the vocabularies of docs/DATA-MODEL.md; tools/build_catalog.py checks the vocabulary and tools/validate_sources.py the quality; the page renders them as badges of fixed meaning."
status: stable
weight: 50
featured: true
rules: [project.access-is-not-data]
docs: [docs/DATA-MODEL.md]
related: [catalogue, link-verification]
---

## What it does

Each badge colour has one meaning across the site; an unknown licence is shown as unknown.

## What it does not do

It does not verify that a source's own claims are true; a human verifies the URL first.

## On the site

- Opens: `/#country=DE`
