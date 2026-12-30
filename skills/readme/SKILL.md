---
name: readme
description: Router for project-facing documentation — README/ARCHITECTURE sync, repo and doc layout, section order in one page, the public onepager, the HTML explainer. NOT for design specs (use specs) or how a doc reads (use writing).
when_to_use: "documentation lint, pre-commit doc checks; update the readme, sync README ARCHITECTURE CHANGELOG after shipping; repo layout, README vs ARCHITECTURE vs FEATURES split, how-to-read-this index, numbers ledger, per-directory CLAUDE.md or AGENTS.md, what to gitignore, do we need a CHANGELOG; docs site, VitePress, doc snippets; integration guide, API reference page layout, order sections in one document, diataxis; onepager, exec summary, public page for the project; explainer page, docs/*.html"
user-invocable: true
---

# Readme — project documentation router

Only this file preloads. ALWAYS read exactly ONE matched file below.
Paths are relative to this directory.
ALWAYS load the `writing` skill before drafting or editing prose in any mode.
In every mode, ALWAYS draw each flow a page describes — events, data, a run,
the roles — as one figure with the `diagrams` skill beside its prose; a flow
in prose alone is undocumented (`topology.md` § Files). ALWAYS end with the
`writing/page.md` § Density and the `humanize` pass: the shortest page
that stays complete and true, no limit, alternative or why cut
(`topology.md` § Keeping it).

| If you need | Read |
|---|---|
| to bring existing docs back in line with shipped code — README, ARCHITECTURE, CHANGELOG edits, the sync protocol and where it runs; the README opening order (what, link row, status line, why, how to start) and the one status wording; the cost rule (formula with every term, one figure it reproduces); doc code taken from compiled, tested files by region include, the README example copied from a guide region | `sync.md` |
| to decide which file owns a fact, lay out a repo and its docs, link a documentation hub, place instruction files, manage the numbers ledger, or enforce documentation checks through pre-commit while keeping semantic review separate | `topology.md` |
| the order of sections INSIDE one integration guide, API-reference page or example page — guide vs reference shape, examples before or after parameters, where errors go, Diátaxis on one page, an example or recipe page from Status to What has been tested, and the doc-site sidebar order (guide groups, then reference) | `shape.md` |
| one self-contained public HTML page for a stranger — what it is, who it is for, what is different, what it costs, what to do next, published to the web root; the fact list that carries a spec and its results onto the page, the three distill passes that pick what matters from it, the skeleton `onepager.html`, and `page_measure.py`, which renders a page at phone and desktop width in both themes and measures it | `onepager.md` |
| one HTML explainer page under `docs/` for someone who will use or change the code — what it holds and in what order (the answer first, how the parts fit, limits, one block per flow, the decide section last), the CEO, CTO and novice lenses, the fact pass on refine; how it reads and looks is the `writing` skill | `page.md` |
| the review lens for documentation, which `refine` step 4 reads — NEVER while drafting | `refine.md` |

Audience decides the file: `sync.md`, `topology.md`, `shape.md` and `page.md`
write for someone who will use or change the code, `onepager.md` writes for
someone deciding whether to care at all. NEVER let a onepager claim what the project's own `BUGS.md` or
the record dir's `critique-*.md` (`ship` § Work record) contradicts.
