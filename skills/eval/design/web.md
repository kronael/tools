# Interactive web review

## Evidence

1. ALWAYS read the app's screen, journey and design contracts as defined in
   `../../software/web-app.md`. Inventory the pages, roles and entry paths
   in scope. Compare the contracts with the shared theme and rendered actions.
   ALWAYS report a part of its § A complete app that a task needs and the app lacks.
2. ALWAYS use `browse` to exercise a local or test instance with representative
   data and authorized test accounts. Include long realistic strings and full
   rows. ALWAYS use disposable data for actions that change state.
3. ALWAYS capture and read viewport screenshots for each page at desktop and
   phone widths. Default to 1440 × 900 and 375 × 812 CSS px. Cover the supported
   themes and the states relevant to the task, including empty, pending and
   failure where the page exposes them. ALWAYS record the viewport, theme,
   route, role, fixture, state and screenshot path for replay. ALWAYS retain
   a scoped DOM observation at each tested width. Use additional captures for
   scrolled or focused controls.

## Checks

- **Reflow.** ALWAYS test just below and above the breakpoints that affect the
  task. Choose them where content stops fitting. At 320 CSS px, measure
  root scroll width against client width and check that all necessary values
  and controls remain reachable. Allow local two-dimensional scrolling where
  the content requires it, such as a comparison table. Check access to row
  labels and actions in that region. [WCAG 2.2, 1.4.10][wcag] · [web.dev][queries]
- **Controls.** ALWAYS inspect rendered names, roles and states. Tab through
  the actual interaction order and activate the primary controls by keyboard.
  Verify a visible focus indicator and check that authored content such as
  sticky rails, banners or the composer cannot entirely cover the focused
  control. Measure pointer hit regions, 24 × 24 CSS px minimum with the
  criterion's exceptions, including spacing. [WCAG 2.2, 2.1.1, 2.4.3,
  2.4.7, 2.4.11, 2.5.8, 4.1.2][wcag]
- **Contrast.** ALWAYS use `rubric.md` § Contrast on effective foreground
  and background pairs in each supported theme, including component states.
  Check visible labels and non-colour cues with the screenshot. [WCAG 2.2,
  1.4.1, 1.4.3, 1.4.11][wcag]
- **Operator data.** ALWAYS inspect header associations, numeric alignment,
  units and access to essential values without hover. Replay an update where
  the view refreshes. Compare scales, row identity and the status text with
  the data fixture. The viewer can distinguish empty, stale and failed data
  from a current zero. [WCAG 2.2, 1.3.1][wcag] · [NN/g heuristics][nng]

## Play-test checklist

ALWAYS turn the applicable rows into named controls and expected results
for the page under test. Exercise the primary path at both widths. Replay
each responsive variation where it occurs. ALWAYS record pass, fail or
blocked with the observed result. Use N/A only for an absent feature.

| Page or behavior | Act | Assert |
|---|---|---|
| Primary navigation | Reach the same destination by keyboard and touch. If links collapse, open and dismiss the list. Open a shared URL directly, reload, then navigate Back and Forward after a selection. | Check the destination, focus, current page and restored context against `../../software/web-app.md` § Navigation. A failed view still offers a way out. |
| Theme | For each explicit choice, reload against the opposite device mode and capture the first visible frame. Return to System if offered. Change the device preference in each supported mode. | Check for a flash of the wrong theme. Compare text, surfaces, focus, charts and native controls with `../../software/web-app.md` § Semantic themes. |
| List and detail | Filter to no result, then reset. Open a row by keyboard and by touch, then go Back. | The count, the unit and the reset link are visible. The detail shows the same judgement and words as the row. Back restores the filters and the position. |
| Manual and help | Open the help of each label by keyboard and by touch, then follow its link. Look up every sign on the screen. | The help stays open while it is read. The link lands on the section with that label. Each sign, constant and threshold matches the running app. |
| What-if mode | Change a value, reload the data, then end the mode. | Changed values are marked as not live and show the original. Ending the mode restores every live value. |
| Dashboard | Filter or sort, open an item and inspect its measures and help on a phone. | Rows, counts, units and periods match the fixture. The action and help work without hover. |
| Dashboard refresh or write | Refresh with populated, empty and failed responses. On disposable data, induce a failed save, retry when safe and reload. | Status and freshness match each response. The updated row is correct and the write occurs once. A failed write offers a next action and preserves relevant input. |
| Chat sessions and threads | Open a session and reply in a thread. Hold the pending reply in the fixture, switch sessions, release the reply, then return and reload. | The active session and reply target are visible. History and drafts follow the documented scope. The unrelated session shows no reply and the originating thread shows it exactly once. |
| Chat send or stream | Send a message. Read older messages during the reply. Try stop if offered. Induce a failure in the test fixture, then use the offered retry or reconnect. | Pending, streaming and terminal states are distinguishable. Reading older messages keeps its position and offers a way to jump to the latest. The final, stopped or failed result is explicit. Recovery creates no duplicate message or reply. New status is available to assistive technology without stealing focus. |
| Sign-in and onboarding | Follow the supported entry path. Submit invalid input, follow the error to the field, correct it and submit valid input. Try paste or autofill on applicable sign-in fields. Navigate back within a multi-step flow. | The error names the field and the correction. The page retains valid data as allowed and keeps secrets out of the replay record. Success lands on the expected page. The next step uses information already supplied where WCAG 3.3.7 applies. |
| Partial updates | Submit or navigate by keyboard. Inspect focus and status in the swapped DOM. Open the resulting URL directly, then exercise the full-page path where supported. | Focus stays in a useful location or moves to the result or error as appropriate. The status has an accessible announcement where required. State represented in the URL matches on direct load. |

Sources: [NN/g heuristics][nng], [GOV.UK error summary][errors], [Slack
threads][threads], [Teams streaming][stream], [Fluent interaction behavior][fluent],
[W3C status message technique][log], [WCAG 2.2, 3.3.7, 3.3.8, 4.1.3][wcag].
These checks use the product's supported journeys and documented state.

## Page record

ALWAYS include a record for each route or distinct page reached by a flow,
even when it has zero findings. Keep the rubric's subject verdict once.

```text
Page <route or step> · task <goal> · build <revision> · role and fixture <names>
Evidence <state, viewport, theme, screenshot path, DOM observation>
Finding <ID> [system|screen] <rule and source> · <evidence, reproduction, observed
  vs required result> · <user impact> · <fix and owning template/style>
Play-test <setup> · <control and action> · <expected result> · <observed result>
  · <pass|fail|blocked|N/A>
```

ALWAYS rank findings by impact and link every failed play-test to a finding.
ALWAYS mark missing states or widths as blocked and say what prevented capture.
ALWAYS label excerpted or fixture evidence with its scope.

[wcag]: https://www.w3.org/TR/WCAG22/
[queries]: https://web.dev/learn/design/media-queries
[nng]: https://www.nngroup.com/articles/ten-usability-heuristics/
[errors]: https://design-system.service.gov.uk/components/error-summary/
[threads]: https://slack.com/help/articles/115000769927-Use-threads-to-organize-discussions
[stream]: https://github.com/MicrosoftDocs/msteams-docs/blob/main/msteams-platform/bots/streaming-ux.md
[fluent]: https://fluent2.microsoft.design/content-engineering/design-interaction-behavior/
[log]: https://www.w3.org/WAI/WCAG22/Techniques/aria/ARIA23
