---
id: project.public-build-never-reads-the-browser-export
version: 1
kind: rule
title: The public build never reads the personal browser export
description: The data chain reads real browser history into .cache/; the catalogue must regenerate on a clean clone with no Chrome profile, only the sanitizer's output and the provenance CSV leave .cache/, and private hostnames stay in an ignored file.
statement: Never let a build or check script read the browser export, never widen what leaves `.cache/`, never weaken the sanitizer, and never commit anything derived from a browser profile other than `data/longlist.csv` and `data/provenance.csv`.
status: active
class: blocking
depends_on: []
tags: [privacy, data, build]

x-majordomus:
  reviewed_because: tools/validate_sources.py, run by `just validate` inside `just check`, enforces the read boundary; no validator of the Majordomus doctrine dispatches it
---

# Rationale

AGENTS.md, "Privacy", and the trap "The public build must never read the personal browser
export". The boundary is structural rather than a matter of care: raw output stays in
`.cache/`, which is gitignored, and the sanitizer is allowlist-first.

# Required behaviour

- Only the scripts that produce or consume the export may name it: extract, scan, the long
  list builder and the provenance builder.
- `data/longlist.csv` receives only what `tools/sanitize.py` passed.
- Private hostnames go into the ignored `config/private-hosts.txt` (template:
  `config/private-hosts.example.txt`); the sanitizer keeps only generic patterns.
- A client under an NDA is never named in any tracked file, in any form. The sanitizer drops
  every row naming one (domain, title or URL, whole word) using the owner's list from
  `NDA_DENYLIST` or `~/.config/korczis-hub/nda-denylist.txt`, prints only the count, and
  refuses without the list unless given `--no-nda-denylist`; its allowlist never names one.
- `.cache/` is otherwise ordinary build scratch; the rule is about the export, not the folder.

# Enforcement

- `tools/validate_sources.py` denies every script in `tools/` a string literal naming the
  export files unless the script is on its named allowlist, so a new reader fails
  `just validate`.
- Not enforced: the check reads string literals only, so comments and composed paths slip
  past it; and nothing checks the sanitizer's own allowlist for widening.
- `tests/sanitize_test.py`, run by `just test`, checks the NDA filter with invented names:
  domain, title and URL matches dropped, a name inside a longer word kept, nothing printed,
  a missing list refused.
- Not enforced: no gate scans the tracked tree, the built site or commit messages against
  the owner's list; the sanitizer guards only what reaches `data/longlist.csv`.
