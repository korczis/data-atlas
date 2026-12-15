# AGENTS.md — operating rules for coding agents

Data Atlas is a static catalogue of EU public data sources: geodata, open data,
registers, and OSINT/due-diligence sources. Curated JSON in `data/sources/` is
compiled into a CSV, and the CSV is compiled into a site, a set of per-country
pages, and two Markdown documents. Nothing here is a database of people.

Everything you need is reachable from this file. The deep documents it links to
are written in Czech; this file and [`CLAUDE.md`](CLAUDE.md) are not.

## Read before you edit

| Before you touch | Read first | Enforced by |
|---|---|---|
| `src/template.html`, `src/country.html`, `src/js/place.js` | [`docs/UI-RULES.md`](docs/UI-RULES.md) | `tools/lint_ui.py`, `tools/check_runtime_classes.py` |
| `src/js/flowbite-entry.js`, `src/js/badges.js` | [`docs/UI-RULES.md`](docs/UI-RULES.md) | `tests/e2e/` only — the linter does not read these |
| `data/sources/*.json` | [`docs/DATA-MODEL.md`](docs/DATA-MODEL.md) | `tools/build_catalog.py` (schema) + `tools/validate_sources.py` (quality) |
| `data/topics.json`, `data/countries.json`, `data/gaps.json` | [`docs/DATA-MODEL.md`](docs/DATA-MODEL.md) | `tools/validate_sources.py` |
| anything at all | this file | partly `just check` — see below |

The UI rules are architecture, not style advice. Every rule in them exists
because the failure it prevents happened, was silent, and cost a debugging
session. The document says which.

Of this file, `just check` mechanically enforces only that the recipes, paths,
links and heading anchors named in it resolve. Nothing checks that you obeyed
the rest — a green run is not evidence that you complied with this document.

## Source of truth

```
data/sources/<CODE>.json  ─┐
data/topics.json           ├─→ tools/build_catalog.py ─→ data/catalog.csv ─┐
data/countries.json        │                                               ├─→ site + docs
data/provenance.csv       ─┘                                               │
data/gaps.json      ───────────────────────────────────────────────────────┤
data/longlist.csv   ───────────────────────────────────────────────────────┘
                             tools/build_provenance.py ←─ .cache/raw.json  (local only)
```

`data/gaps.json` and `data/longlist.csv` reach the page directly — `build_page.py`
reads them itself, so editing either means rebuilding, not regenerating the CSV.

One file per country or scope; `EU` and `GLOBAL` are scopes, not countries, and
pan-European sources live there once rather than being copied into every
country file.

## Never edit by hand — these are generated

| Generated | From | Regenerate with |
|---|---|---|
| `data/catalog.csv` | `data/sources/*.json` + the taxonomies | `just catalog` |
| `docs/CATALOG.md`, `docs/COVERAGE.md` | `data/catalog.csv` | `just docs` |
| `data/longlist.csv` | `.cache/longlist.raw.csv` via `tools/sanitize.py` | `just sanitize` |
| `data/provenance.csv` | a local Chrome profile | `just provenance` |
| `dist/**` | `data/catalog.csv` + `src/` | `just build` |
| `static/*.png`, `static/favicon.*` | `src/assets/icon.svg`, `src/assets/og.html`, `src/assets/social.html` | `just assets` |
| `src/assets/flags.png`, `src/assets/flags.json` | upstream flag repository | `just flags` |

Editing `data/catalog.csv` or `docs/*.md` changes nothing durable: `just check`
overwrites them and CI compares the result against what you committed. **The
other rows have no such guard** — nothing in `check` runs `sanitize`,
`provenance`, `assets` or `flags`, and CI compares none of their outputs, so a
hand edit there survives silently until someone reruns the recipe. Change the
input in every case. `src/assets/` is mixed — `icon.svg`, `og.html` and `social.html`
are hand-written sources, the two `flags.*` files next to them are not.

`dist/` and `.cache/` are gitignored. Never commit them.

## Never hard-code a count

Item counts, country counts and coverage numbers are derived from
`data/catalog.csv` — in the page description, on the OG card, in the top bar, in
the country pages and in the tests. A number typed into prose is wrong the first
time anyone adds a source. This applies to Markdown too.

## Verify

```bash
just              # every public recipe (private `_`-prefixed ones are hidden)
just help         # the workflows, and what `just check` actually runs
just check        # everything CI runs; deterministic and offline
```

`just check` is the gate. Do not weaken it, and do not declare work finished on
a narrower command. Run the narrow checks while iterating — `just lint`,
`just test`, `just validate`, `just responsive`, `just typography`, `just a11y`,
`just e2e` — then `just check` before you hand anything back.

`just build` alone proves nothing. A broken Flowbite binding builds cleanly,
renders correct-looking markup, and does nothing when clicked, with no console
error. That is what `just e2e` and `tests/flowbite.mjs` are for.

CI runs `just check` plus one step the justfile cannot do for itself:
`git diff --exit-code` over `data/catalog.csv` and `docs/*.md`, asserting that
what `check` regenerated is what you committed. Every other check belongs in the
`check` recipe, and `.github/workflows/` then needs no edit.

`tools/check_gate.py` fails the build if a checker exists but no recipe runs it,
if a recipe in the test group is missing from `check`, or if `check` stops
depending on `catalog`, `docs` or `build` — that last one because CI's diff would
otherwise pass by finding nothing, the files never having been regenerated.

`tools/check_docs.py` fails the build if Markdown names a recipe, a path or a
link that does not exist, so documentation cannot quietly outlive what it
describes.

`just links` is **not** in `just check` — it goes out to the network, and a
deterministic clean-clone check must not depend on someone else's uptime.
It runs monthly in [its own workflow](.github/workflows/links.yml).

## Traps specific to this repository

- **Public search is not open data.** `access` says whether you can get in;
  `data` says what you can take away. A register anyone can query but nobody can
  download is `access: open, data: search`, never `api` or `bulk`. Getting this
  wrong is the single most damaging error in the catalogue, because telling
  those two apart is the reason it exists. Vocabularies:
  [`docs/DATA-MODEL.md`](docs/DATA-MODEL.md).
- **Do not infer classification from a website's own description.** Verify the
  URL, then write the description — never the other way round. Licence unknown
  means `unknown`, not a guess.
- **The site is not one page.** `tools/build_places.py` builds `dist/<code>/`
  for every country that has at least one source, plus the `dist/zeme/` index, and it is what writes the final
  `sitemap.xml` — `build_page.py` leaves a sitemap with a single URL. Country
  pages load the shared runtime from `dist/assets/`, so anything you change in
  the shared JS or CSS reaches them too.
- **Flowbite binds through the `x-flowbite` Alpine directive.** Instances are
  created by `src/js/flowbite-entry.js` when Alpine creates the node and
  destroyed when it discards it. Flowbite `data-*` attributes and
  `initFlowbite()` do not belong in this project — nothing scans for them, so
  they would silently do nothing. Enforced by the `flowbite/binding` rule; the
  reasoning is in [`docs/UI-RULES.md`](docs/UI-RULES.md). Do not replace this
  with generic upstream Flowbite advice.
- **Nothing is fetched from a remote host.** `dist/index.html` and
  `dist/artifact.html` inline everything — Tailwind, Flowbite, Alpine, the data —
  so they work from disk, offline and under a strict CSP; country pages load the
  shared runtime from `dist/assets/` and nothing else. That rules out the
  ordinary way of adding a library: no `<script src="https://…">`, no Google
  Fonts `<link>`, no `@import`, no `url(//…)`, no `fetch()`, `XMLHttpRequest`,
  `WebSocket` or `EventSource`. Add a dependency through `package.json` and the
  bundling in `tools/build_page.py`.
  **Know the gap:** `remoteResources()` in `tests/helpers.mjs` is applied by
  `tests/smoke.mjs` to `index.html` and `artifact.html` only, and
  `tests/e2e/artifact.spec.mjs` watches real requests only on the artifact. A
  remote resource added to `src/country.html` is currently caught by nothing.
- **`dist/artifact.html` is a third output, not a copy of the page.** It is one
  self-contained file for Claude Artifacts and for e-mail: it carries no `href`
  or `src` to any companion file, and it must not offer links to country pages,
  which do not exist beside it. The switch is `window.__PAGES__`, written by
  `tools/build_page.py` and read once in the template as `hasPlacePages`. A new
  link to `/<code>/` in the shared markup has to go through it.
- **jsdom does not do layout.** `tests/` catch structure and behaviour, not
  geometry. Horizontal overflow, line length and font sizes are only visible to
  `just responsive` and `just typography`, which measure in headless Chrome.
- **The public build must never read the personal browser export.** The
  catalogue has to regenerate on a clean clone with no Chrome profile present.
  `tools/validate_sources.py` enforces it by denying every script in `tools/` a
  string literal naming `raw.json` or `candidates.json`, permitting five by name:
  the four that produce or consume the export (`extract`, `scan`,
  `build_longlist`, `build_provenance`) and the validator itself, which has to
  name the tokens it searches for.
  Two limits worth knowing: the check reads string literals only, so comments and
  composed paths slip past it, and `.cache/` is otherwise **ordinary build
  scratch** — `build_page.py` writes `page.src.html`, `out.css` and
  `flowbite-min.js` there on every build. The rule is about the export, not the
  directory.
- **Verify catalogue URLs, do not invent them.** `just links --changed` checks
  only what you added; `just links` checks everything. Redirects and anti-bot
  403s are not failures — see the table in [`README.md`](README.md).

## Privacy

The data chain reads real browser history, so the boundary is structural rather
than a matter of care:

- all raw output stays in `.cache/`, which is gitignored;
- `data/longlist.csv` only ever receives what `tools/sanitize.py` passed, and
  the sanitizer is allowlist-first;
- hostnames from a private network belong in `config/private-hosts.txt`, which
  is gitignored — a committed pattern leaks as much as a committed hostname, so
  `tools/sanitize.py` keeps only generic patterns. Template:
  [`config/private-hosts.example.txt`](config/private-hosts.example.txt).
- a client under an NDA is never named in this public repository in any form,
  not as a source, a domain, a title, a URL or an allowlist pattern.
  `tools/sanitize.py` drops every long-list row that names one as a whole word
  (any case, diacritics ignored) and prints only how many it dropped. The names
  come from `NDA_DENYLIST` (one per line) or the owner's
  `~/.config/korczis-hub/nda-denylist.txt`, never from the repository; without
  either the sanitizer refuses unless given `--no-nda-denylist`.
  `tests/sanitize_test.py` checks it with invented names.

Never weaken the sanitizer, never widen what leaves `.cache/`, and never commit
anything derived from a browser profile other than the two files listed above.

## The warehouse subsystem

`warehouse/` is a **second subsystem**: a PostgreSQL data platform whose first
corpus is the CIA World Factbook. It is not in this build's path and must not
become so.

- It has its own rules: [`warehouse/AGENTS.md`](warehouse/AGENTS.md).
- It has its own gate, `just wh-check`, which is **deliberately not** part of
  `just check` — it needs a database, and a clean-clone gate must not.
- Its offline half, `just wh-test`, **is** in `just check`. Those tests need no
  database, no network and no downloaded corpus, so the clean-clone rule does
  not exclude them, and leaving them out meant a one-token change could silence
  an entire generation of the HTML parser with every gate still green.
- `just check` must keep passing with no database, no downloaded corpus and no
  network. Nothing in `warehouse/` may change that.
- Its recipes are the `wh-*` group; `tools/check_gate.py` does not scan
  `warehouse/`, so a script there is wired up by its recipe rather than by that
  checker.

Two meanings of "source of truth" now coexist, and conflating them makes both
incoherent: `data/sources/*.json` remains authoritative for **which sources
exist**; the database is authoritative for **ingested observations and their
provenance**. They are joined by one plain text pointer and neither is generated
from the other. See [`docs/database/README.md`](docs/database/README.md).

## Layout

| Path | What is in it |
|---|---|
| `data/sources/*.json` | **Source of truth.** One file per country or scope. |
| `data/topics.json`, `data/countries.json` | Topic and country vocabularies; array order is UI order. Schemas and the invariants the validator enforces: [`docs/DATA-MODEL.md`](docs/DATA-MODEL.md). |
| `data/gaps.json` | Documented absences — a verified "there is nothing here", as opposed to an unexamined blank. |
| `data/provenance.csv` | Browser-backed evidence, keyed by `id`. |
| `src/template.html` | Markup and Alpine component of the main page. |
| `src/country.html`, `src/js/place.js` | Second template: one country's page. Same UI rules apply. |
| `src/js/flowbite-entry.js` | The Flowbite ↔ Alpine binding. Read the UI rules before touching it. |
| `src/input.css` | Base shared by both templates — background, `x-cloak`, focus, reduced motion. |
| `tools/` | The data chain, the build, and every checker. |
| `tests/` | jsdom suites: `smoke` · `interact` · `meta` · `flowbite` · `places`. |
| `tests/e2e/` | Playwright, real Chrome; page list read from `dist/sitemap.xml`. |
| `static/` | Generated icons and social cards, committed so CI renders nothing. |

## Definition of done

1. The change is in the source, not in a generated artefact.
2. `just check` passes.
3. `git status --short` shows only files you meant to change — including any
   generated file your change legitimately regenerated, which must be committed
   with it.
4. Documentation that described the old behaviour now describes the new one, and
   no count was typed in by hand.
5. If catalogue URLs changed, `just links --changed` passes.
6. After the landing, `just done` exits 0: the commit is on main, the live Pages
   deployment is of a commit containing it, and the "Verify production" job of
   `.github/workflows/pages.yml` (`just e2e-production`) passed on that build.
   A green pull request is not done.

## Supervision (Majordomus)

The repository is supervised by [Majordomus](https://majordomus.dev); the region at
the end of this file is generated from `.ai/repo/policy.yaml` by `majordomus update`
and is never edited by hand. The invariants above are also project rules under
`.ai/repo/rules/project/`, one file each, citing the section they come from; this
file stays the long-form explanation, and a change to one changes the other.

- **Hooks.** `.githooks/pre-commit` runs `git diff --cached --check`,
  `majordomus worktree guard` and `majordomus doctor`; `.githooks/pre-push` runs
  `majordomus finish --check`. `just install` wires them: the npm `prepare` script
  sets `core.hooksPath`. `majordomus doctor` fails when a declared hook is not wired.
- **CI.** The `supervision` job of both workflows runs `majordomus doctor` on a pinned
  release, and the Pages deploy needs it next to `just check`. The jobs are declared in
  `.ai/repo/ci/gates.yaml`; a job added to a workflow is added there too.
- **Finish.** `publication_current` is in the policy's `finish_requires`, so
  `majordomus finish --outcome completed` runs the at-finish gate `tools/done.py`
  live and is refused until production serves and has verified the head.
- **Production.** Every push to main deploys (no path filter, or a docs-only commit
  would never be served). The build stamps `revision.txt` and a per-commit
  `revision/<sha>.txt`; Verify production waits on the latter, because the Pages CDN
  ignores query strings and only a path nobody asked for before the deploy cannot answer
  from its cache. `tools/done.py` reads the served commit from the deployments API instead. `just e2e-production` runs the same Playwright specs against
  the deployed site through `tests/e2e/production-proxy.mjs`, which answers on the
  local port with the bytes production serves, so the specs' absolute paths work under
  the `/data-atlas/` prefix. Both read the site URL from `homepage` in `package.json`.
- **JSON API.** `tools/build_api.py`, run by `just build`, writes `dist/api/v1/` (sources,
  countries, per-country files, coverage, vocabularies) and its OpenAPI document from the
  same committed data the page uses, leaving out the browsing columns; `tests/api.mjs`
  re-derives it from the CSV. Each operation is tagged with the features it serves.
- **MCP.** `tools/mcp_server.py` (`just mcp`) serves the same catalogue over stdio MCP
  with no dependency beyond Python, reusing `tools/build_api.py`'s loader;
  `tests/mcp.mjs` starts it as a client does and calls every tool it lists.
- **Existence matrix.** The product's features are records under `.ai/repo/features/`
  (`feature/v1`). `tools/check_existence.py`, run by `just lint`, derives every feature
  against tests, docs, rule, site, production, API and MCP from live code (comments never
  count), the documents, the rule tree, the build and `pages.yml`. It fails on a gap that
  `.ai/repo/features/existence.yaml` neither excuses nor baselines, on a stale baseline
  entry or reason, and — read against `origin/main`, so CI checks out with full history —
  on a baseline entry the trunk lacks or a feature dropped without a `removed` reason: the
  baseline only shrinks (rule `fleet.capability-exists-on-every-surface`).
- **Worktrees.** Feature branches live at `../gis-catalog-wt/<branch>`;
  `majordomus worktree create <branch>` makes one.

## Flowbite reference

Flowbite 2.5, open source (MIT), on Tailwind 3.4 (Flowbite 3+ needs Tailwind 4). The shell follows the
Flowbite Pro admin dashboard (the owner's licence; Pro sources are never committed
here). Copy open-source component markup from
[`llms.txt`](https://raw.githubusercontent.com/themesberg/flowbite/refs/heads/main/llms.txt)
or [`llms-full.txt`](https://raw.githubusercontent.com/themesberg/flowbite/refs/heads/main/llms-full.txt),
not from memory — the class names move between versions.

<!-- majordomus:begin 01b09cf34834 294efe4fb028e737 -->
# AGENTS.md

This file is a bootstrap, not the rulebook. Read `README.md` for what this
repository is. The provider-neutral AI context and governance layer lives under
[`.ai/`](.ai/), and everything normative is there.

Before substantive planning, implementation, review or repository mutation:

1. read [`.ai/README.md`](.ai/README.md) and follow its discovery protocol,
2. load the effective rules under `.ai/repo/rules/` and resolve their dependencies,
3. load only the skills, workflows and knowledge the task is about,
4. never load `.ai/local/` implicitly; it is this checkout's own state and not context.

This repository is supervised by Majordomus. Run `majordomus context` before working,
take the task lifecycle from `.ai/repo/workflows/task-lifecycle.md`, and expect `check`
and `finish` to refuse work outside the task's scope. The default profile is
`implementation`; the checkpoint interval it sets is `15m`.

Before working under a path, run `majordomus context resolve <path>` (or read the
`README.md` chain from `.ai/` down to that directory): each document adds to its
ancestors and the nearest one does not replace them. A provider's own nested-file
loading is an optimisation; the Majordomus resolution is what applies.

A capability you add or change has use cases: run `majordomus usecase impact` and the
scenarios it names, and close a coverage gap (`majordomus usecase coverage`) with a use
case that executes, per `.ai/repo/workflows/use-cases.md`; `finish` refuses a required
gap.

Linked git worktrees of this repository live at `<repository>-wt/<branch>` — the primary
checkout's sibling named with `-wt`, then the branch name with its hierarchy kept — derived
from git and never chosen or registered; the primary checkout hosts the trunk. Before
implementing, run `majordomus worktree` to see which branch and worktree you are in and
whether that is where the branch belongs; start new work with `majordomus worktree create
<branch>` and continue in the path it prints; bring a misplaced worktree home with
`majordomus worktree migrate` rather than continuing where you are. `majordomus worktree
guard` refuses a feature branch committed elsewhere wherever the pre-commit hook asks it;
the policy's `enforcement` says whether it does, and `majordomus doctor` proves the wiring.

A `.majordomus/` directory, if one exists, is an optional installation of the tool and not
repository context. Do not duplicate shared rules into this file: it is generated, and a
rule that exists here and nowhere else is a bug.
<!-- majordomus:end -->
