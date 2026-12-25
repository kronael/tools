---
name: webapp
description: "Design and build a working web app — its journeys, screens, visual elements, themes and in-app manual. NOT for a landing page or mockup (use create), a findings-only audit (use eval design) or a before-and-after fix loop (use visual)."
when_to_use: "build a web app, change a web UI, UI/UX, design the screens, what a complete app needs, user journeys, dashboard layout, list and detail page, design the menu, which visual element to use, visual language, visual taxonomy, too many colours, too many badges, minimal UI, declutter this screen, simplify the interface, status colours, icons, dashboard on a phone, responsive layout, dark mode, light mode, semantic styles, design tokens in an app, Tailwind 4, in-app manual, user guide for an app, help marks, SCREENS.md, FLOWS.md, JOURNEYS.md, VISUALS.md, app DESIGN.md"
---

# Web app — the least interface that finishes the task

This file owns the journeys, the screens and their checks. ALWAYS also read the
file that matches the work. Paths are relative to this directory.

| If you need | Read |
|---|---|
| to choose, add, restyle or remove anything a user sees: the order of decisions, the closed set of elements, colour, icons, type, motion, light and dark themes, the removal pass | `visuals.md` |
| to write or change the manual and the help beside labels | `manual.md` |
| one finished screen with every element once, to copy from when the app has no stylesheet of its own | `specimen.html` |
| the review lens, which `refine` step 4 reads — NEVER before an edit | `refine.md` |

For a working app, ALWAYS start with the task the user needs to finish.
For a change to one screen or theme, ALWAYS trace just the affected journeys.

## A complete app

ALWAYS compare the app with this list before calling it complete. A part that no
task needs stays out, and `SCREENS.md` says so in one line.

- **Shell** — the app's name, the main destinations, the manual link and the
  theme, in the same place on every page. A fact that every number depends on,
  such as the current period, also sits here.
- **List** — the records, with search, filters and a count.
- **Detail** — one record at its own URL: the answer, the numbers, the reasons
  and the main action.
- **Next step** — what the user can do about a record, on its row and its detail.
- **Help beside the label** — a short explanation with a link into the manual.
- **Manual** — a page of the app that explains every label and sign on its screens.
- **States** — loading, empty, denied, failed, stale and incomplete.
- **Test data** — a route or a seeded database that shows every state without
  the live service.

## Journeys, screens and shared design

- ALWAYS check the current routes, shared components, styles and browser tests
  against the app's documents. For a new task, ALWAYS map the steps from
  the user's starting point to the result, including handoffs and recovery.
- ALWAYS derive the views and actions from those steps. A tab or dialog can
  change what the user can do without changing the route. ALWAYS account
  for each such state on its screen.
- ALWAYS keep proposals in the project's design spec. When shipping, ALWAYS
  update the live descriptions and tests with the implementation. ALWAYS
  follow `../readme/topology.md` for placement and links. A small app can
  answer these questions in sections of an existing document.

| Where to look | What belongs there |
|---|---|
| `FLOWS.md` or the existing `JOURNEYS.md` | Role, goal, starting state, actions through named screens, branches, recovery and observable result. |
| `SCREENS.md` | View, route or entry action, visible information, controls and their destinations, data states and phone layout. For a table: each column's source, unit and sort key, the default order, and what hides a row. For a status: each threshold with its label and colour role. |
| `DESIGN.md` or the existing `VISUALS.md` | Shared shell, components, interaction states and visual roles, with a link to the stylesheet that defines them. Each entry says what the element is, the one rule for its use and the file that holds it. |
| The manual, a page of the app | What the user reads: `manual.md`. |
| `AGENTS.md` | Which change updates which of these files in the same commit, and the copy rules an editor must keep. |

ALWAYS reuse the project's names and locations, including lowercase filenames.
NEVER duplicate a journey list. ALWAYS link the steps to their screen entries.
For Google's machine-readable token format, ALWAYS use `create`.

**One journey across the three records.** In “Resolve a request”, a reviewer
opens a pending row, confirms the change and returns to the list. The detail
screen owns the retry state. The shared design defines the confirmation
control. The browser test checks that a failed save leaves the request
pending. After a successful retry and reload, the row leaves the pending list.

[Mapping a task](https://www.gov.uk/service-manual/design/map-a-users-whole-problem) ·
[Grouping journeys](https://www.gov.uk/service-manual/user-research/creating-an-experience-map)

## Screens

- ALWAYS build with the app's existing stack, shell and shared controls.
  ALWAYS put the main work and its next action first. ALWAYS keep shared tools
  in predictable places. For UI text, ALWAYS use `writing`. For accent
  stripes, ALWAYS apply `../writing/page.md` § Boxes and cards.
- ALWAYS distinguish loading, no results, denied access and a failed request
  wherever they can occur. ALWAYS explain the cause when known and offer the
  available next action. ALWAYS keep navigation available when content fails.
- ALWAYS associate each input with a label. A visible label is the default.
  On validation failure, ALWAYS keep the user's answers where safe and show
  what to correct beside the affected field.

[Shared layout](https://design-system.service.gov.uk/styles/page-template/) ·
[Loading](https://www.carbondesignsystem.com/building-blocks/core/patterns/loading) ·
[Labels](https://design-system.service.gov.uk/components/text-input/) ·
[Errors](https://design-system.service.gov.uk/components/error-message/)

## Lists and details

- ALWAYS say above the list how many records match and which unit its amounts
  share. When a limit or a filter hides records, ALWAYS say how many and how to
  reach them. ALWAYS tell "nothing matches the filter", with a reset link, from
  "nothing exists yet".
- ALWAYS sort by the measure the user decides on and mark the sorted column.
  When a threshold splits the list, ALWAYS draw it as a labelled row between
  the records.
- ALWAYS make the whole row open the detail through one real link. ALWAYS keep
  the list's filters and position on the way back.
- ALWAYS start the detail with the record's name, its main number, the
  judgement and the main action. Then come the numbers as label and value
  pairs, then the reasons. Raw data comes last, in a closed `<details>`.
- ALWAYS give each tab one question it answers, such as "what will I pay?".
  ALWAYS mark a closed tab whose content needs attention.

[List and details](https://learn.microsoft.com/en-us/windows/apps/develop/ui/controls/list-details) ·
[Empty states](https://www.carbondesignsystem.com/building-blocks/core/patterns/empty-states)

## Judgements and next steps

- When the app can tell what the user can do, ALWAYS show it as a verb with its
  figure or its consequence: "Top up 12 to avoid the fee". ALWAYS name the
  cause the user can change before its symptom.
- ALWAYS build that sentence in one function. The row, the detail and the card
  print the same words.
- ALWAYS let colour say how urgent a thing is and the icon say what it is about.
  A fact that is no problem stays neutral.
- ALWAYS keep the icon, label and meaning of each code in one table in the
  source. The screens and the manual both print from it.

[Status indicators](https://www.carbondesignsystem.com/building-blocks/core/patterns/status-indicators)

## Incomplete and trial numbers

- When an input of a total is missing, ALWAYS write "at least" and name the
  missing part. A failed source marks only the values it feeds.
- During a reload, ALWAYS keep the last content on the screen and show that the
  reload runs.
- In a what-if mode, ALWAYS label every changed value as not live, with a colour
  role that means nothing else. ALWAYS show the original value beside it and one
  control that ends the mode.

## Navigation

- For one ordered task, ALWAYS show the next step and a way to revisit earlier
  answers where possible. For independent tasks, ALWAYS give the most useful
  destinations direct links. ALWAYS keep names and relative order stable.
- In the menu, ALWAYS use links in `nav` and mark the current page with
  `aria-current="page"`. For a collapsible list, ALWAYS use a button with
  `aria-expanded`. ALWAYS keep visible links in the Tab order. Escape closes
  a dropdown and returns focus to its button. NEVER use `role="menu"` for
  ordinary navigation. ALWAYS keep the native list and link semantics.
- ALWAYS put shareable context in the URL. A direct visit and reload open the
  selected view. Back and Forward restore the expected selection and filters
  for each history entry. ALWAYS keep the same destinations reachable on a phone.

[Ordered forms](https://www.gov.uk/service-manual/design/form-structure) ·
[Return to a step](https://design-system.service.gov.uk/components/back-link/) ·
[Choosing links](https://design-system.service.gov.uk/patterns/navigate-a-service/) ·
[Disclosure navigation](https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/examples/disclosure-navigation/) ·
[History](https://developer.mozilla.org/en-US/docs/Web/API/History_API/Working_with_the_History_API)

## Dashboards and phones

- ALWAYS show the main measure once, with its unit and period. ALWAYS
  distinguish measured values from forecasts. ALWAYS flag stale data and
  show its date when known. ALWAYS mark missing values. NEVER turn them into zero.
- ALWAYS check chart labels against the data and explain unfamiliar measures
  beside the chart. ALWAYS give the chart a text alternative. When detailed
  help exists, ALWAYS link to it there for both keyboard and touch users.
- When space runs out, ALWAYS wrap controls before moving secondary details
  into a view the user can open. ALWAYS keep row names, key values and actions
  together. Text records can stack under their labels.
- When comparison needs aligned columns, ALWAYS keep the table. ALWAYS allow
  cell text to wrap and keep horizontal scrolling inside a focusable wrapper.

[Dashboard dates](https://analysisfunction.civilservice.gov.uk/policy-store/data-visualisation-building-and-managing-dashboards/) ·
[Missing values](https://analysisfunction.civilservice.gov.uk/policy-store/symbols-in-tables-definitions-and-help/) ·
[Chart text](https://service-manual.ons.gov.uk/data-visualisation/guidance/chart-text) ·
[Tables](https://designsystem.digital.gov/components/table/) ·
[Reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html)

## Verification

- For implemented journeys, ALWAYS connect each one to a browser test by name
  or link.
  ALWAYS exercise the real controls and assert the visible result, including
  recovery where specified. ALWAYS use `../software/testing.md` § Kinds for test boundaries.
- ALWAYS test the manual against the app: every help link reaches an existing
  section, every sign has its meaning there, and a feature that is off leaves no
  text.
- ALWAYS run `visuals.md` § The removal pass before calling a screen done.
- ALWAYS check the rendered route with representative data on phone and
  desktop. ALWAYS use `../eval/design/web.md` for checks and evidence in each
  supported theme. For fixes and replay, ALWAYS use `visual`.

[Playwright](https://playwright.dev/docs/best-practices) ·
[WCAG 2.2](https://www.w3.org/TR/WCAG22/)
