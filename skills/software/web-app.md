# Web apps

For a working app, ALWAYS start with the task the user needs to finish.
For a change to one screen or theme, ALWAYS trace just the affected journeys.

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
| `SCREENS.md` | View, route or entry action, visible information, controls and their destinations, data states and phone layout. |
| `DESIGN.md` | Shared shell, components, interaction states and visual roles, with a link to the stylesheet that defines them. |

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
[Empty states](https://www.carbondesignsystem.com/building-blocks/core/patterns/empty-states) ·
[Labels](https://design-system.service.gov.uk/components/text-input/) ·
[Errors](https://design-system.service.gov.uk/components/error-message/)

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

## Semantic themes

- ALWAYS map the project's existing colours to shared roles by use.
  ALWAYS preserve the palette unless the task changes it.
  ALWAYS pair surfaces with foregrounds and name border, focus and status
  roles. ALWAYS use the shared type, spacing and radius scales.
- ALWAYS use the roles in components, templates, scoped CSS and charts.
  NEVER patch a colour with a literal, a palette utility or a second set of
  `dark:` colours. ALWAYS fix the shared role or select the correct one.
- For light and dark modes, ALWAYS rebind the same CSS variables on the root.
  For a new app, ALWAYS support both unless the brief fixes one mode.
  For an existing app, ALWAYS keep its modes unless asked to change them.
  ALWAYS match `color-scheme` to the active mode for native controls.
  In a dual-mode app, ALWAYS follow `prefers-color-scheme` by default.
- When users can choose, ALWAYS apply the saved choice before first paint.
  ALWAYS use one root selector and one preference store. An explicit choice
  overrides device changes. Selecting System clears that override.
- In Tailwind 4, ALWAYS declare utility tokens in a top-level `@theme`.
  ALWAYS use `@theme inline` for aliases such as `--color-card: var(--card)`.
  This exposes `bg-card` while the root supplies `--card`. If the app uses
  manual selection and `dark:`, ALWAYS align `@custom-variant dark` with
  the same selector.

[Design tokens](https://designsystem.digital.gov/design-tokens/) ·
[Surface pairs](https://ui.shadcn.com/docs/theming) ·
[Tailwind theme](https://tailwindcss.com/docs/theme) ·
[Dark mode](https://tailwindcss.com/docs/dark-mode) ·
[Device preference](https://web.dev/articles/prefers-color-scheme) ·
[Native controls](https://tailwindcss.com/docs/color-scheme)

## Verification

- For implemented journeys, ALWAYS connect each one to a browser test by name
  or link.
  ALWAYS exercise the real controls and assert the visible result, including
  recovery where specified. ALWAYS use `testing.md` § Kinds for test boundaries.
- ALWAYS check the rendered route with representative data on phone and
  desktop. ALWAYS use `../eval/design/web.md` for checks and evidence in each
  supported theme. For fixes and replay, ALWAYS use `visual`.

[Playwright](https://playwright.dev/docs/best-practices) ·
[WCAG 2.2](https://www.w3.org/TR/WCAG22/)
