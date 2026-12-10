---
schema: feature/v1
id: artifact
kind: feature
title: "The catalogue as one self-contained file"
headline: "dist/artifact.html - the whole catalogue in one file with no companion request, for Claude Artifacts and e-mail."
summary: "tools/build_page.py writes dist/artifact.html with window.__PAGES__ off, so the template drops every link to country pages; everything is inlined."
status: stable
weight: 40
featured: false
rules: [project.nothing-fetched-from-a-remote-host]
docs: [docs/UI-RULES.md]
related: [catalogue]
---

## What it does

It renders the catalogue offline and under a strict CSP, and offers no link to a file that is not beside it.

## What it does not do

It has no country pages and no sitemap.

## On the site

- Opens: `/artifact.html`
