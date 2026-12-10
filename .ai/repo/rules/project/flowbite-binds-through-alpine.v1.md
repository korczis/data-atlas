---
id: project.flowbite-binds-through-alpine
version: 1
kind: rule
title: Flowbite binds through the x-flowbite Alpine directive only
description: Flowbite instances are created by src/js/flowbite-entry.js when Alpine creates a node and destroyed when Alpine discards it; Flowbite data-* attributes and initFlowbite() do not belong here, because nothing scans for them and they would silently do nothing.
statement: Bind every Flowbite component with the `x-flowbite` directive; never use Flowbite `data-*` attributes or call `initFlowbite()`, and never replace this binding with upstream Flowbite defaults.
status: active
class: blocking
depends_on: []
tags: [ui, flowbite, alpine]

x-majordomus:
  reviewed_because: the `flowbite/binding` rule of tools/lint_ui.py, run by `just lint`, enforces it; no validator of the Majordomus doctrine dispatches it
---

# Rationale

AGENTS.md, "Traps specific to this repository", and `docs/UI-RULES.md`. A broken binding
builds cleanly, renders correct-looking markup and does nothing when clicked, with no console
error; upstream advice to scan `data-*` attributes is wrong for this project.

# Required behaviour

- Components are bound as `x-flowbite:<component>="'<target id>'"` on the node Alpine owns.
- No `data-drawer-…`, `data-dropdown-…` or other Flowbite data attributes in the templates.
- No `initFlowbite()` call.
- Only components `src/js/flowbite-entry.js` supports are used through the directive.
- Read `docs/UI-RULES.md` before touching `src/js/flowbite-entry.js`.

# Enforcement

- `tools/lint_ui.py` fails `flowbite/binding` on a Flowbite `data-*` attribute, on an
  `initFlowbite()` call outside comments, on an unsupported `x-flowbite` component, and on a
  literal target id that is not in the template.
- `tests/flowbite.mjs` and the Playwright suite in `tests/e2e/` click the bound components;
  they are the only check of `src/js/flowbite-entry.js` itself, which the linter does not read.
