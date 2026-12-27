---
name: visual
description: Render and refine an existing UI or graphic. NOT for choosing what a screen shows (use ui), findings-only design audits (use eval design) or general code (use improve).
when_to_use: "refine the UI, fix the styling, implement design findings, before and after screenshots, SVG or CSS tweaks, polish a rendered screen"
user-invocable: true
---

# Visual — refine rendered UI

ALWAYS read `render.md` before editing. For an explanatory page or diagram,
ALWAYS read `../writing/page.md`. For a working web app, ALWAYS load
the `ui` skill for the app contracts and the removal pass, and `../eval/design/web.md`
for evidence and play tests.

## Where it runs

Screenshots fill a context fast. Invoked in the main thread, ALWAYS hand the
loop to a coding worker through `dispatch` and keep the conversation here.
An unresolved product choice goes to spec; detailed code design goes to planning.
The worker loads this skill and follows § Before and after. Give the files, the
URL or render command, and what done looks like. A subagent that loaded this
skill runs the loop itself.

## Before and after

1. ALWAYS capture and read the baseline before editing. For web pages, ALWAYS
   start from the per-page findings from `eval/design.md`. Reuse their captures
   when the build and fixture match. ALWAYS record the route, role, fixture, UI
   state, viewport, theme and scroll position needed to replay each finding.
2. ALWAYS fix one finding at a time at the source that owns the rule. For a
   shared fix, ALWAYS include a sibling that consumes the same component or
   token in the rerender. ALWAYS exercise any hover, focus, scroll and pending
   state affected by the change.
3. ALWAYS recapture the matching state and read the before and after images.
   ALWAYS repeat the finding's DOM check when it has one. If the check still
   fails, ALWAYS adjust and rerender before taking the next finding.
4. For a web UI, ALWAYS replay each affected user journey and its failure
   path from the play-test checklist. ALWAYS report the observed outcome of each
   action and assertion. ALWAYS report each finding with its evidence pair
   and verdict.

ALWAYS preserve captures and action results in the work record as each step
lands. If the report write fails, ALWAYS assemble it from the saved evidence
and re-run only missing or incomparable checks.

`refine.md` is the lens for the final review pass.
