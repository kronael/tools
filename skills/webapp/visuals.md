# Visual elements — the fewest that do the job

ALWAYS treat each mark on a screen as a cost that the user pays on every visit.
A mark stays only when the user decides worse without it. Minimal means fewer
marks, NEVER less information: a cut moves a value or an action to the detail,
and deletes one only when the owner agrees.

## Decide in this order

1. **Question.** Write the one question the screen answers. For each value and
   control, name the decision it serves. With no decision it moves to the detail.
2. **Order.** Put the answer first, then the action, then what explains them.
3. **Group.** Put related things close together and leave space around the group.
4. **Element.** Pick the element from § The closed set by its job. Search the code
   first: the app may already have a component for that job.
5. **Emphasis.** Climb § The ladder only as far as the user needs.
6. **Removal.** Run § The removal pass on the rendered screen.
7. **Record.** Update the app's `DESIGN.md` when its set of elements changes.

A change to one existing element starts at step 4 and still ends with 6 and 7.

## The ladder

Each rung takes more attention than the one before it. ALWAYS stop at the first
rung where the user finds the thing or tells it apart.

| Rung | Means | Typical use |
|---|---|---|
| 1 | Position and order | the most urgent record first |
| 2 | Space | one group apart from the next |
| 3 | Main or muted ink | a value and its label |
| 4 | Weight and size | the one main value |
| 5 | Hairline rule | rows that the eye must follow |
| 6 | Sign: an icon or a dot | one kind of thing in a dense row |
| 7 | Status colour | a state that needs action |
| 8 | Filled surface | the primary button, a banner, an overlay |
| 9 | Motion | work in progress |

- NEVER stack rungs on one thing: a fill, a border, a colour and an icon together
  say it four times. A status is the exception: its colour ALWAYS has a word or a
  sign beside it.
- When two things compete, ALWAYS lower one. NEVER raise the other.

[Minimalist design](https://www.nngroup.com/articles/aesthetic-minimalist-design/) ·
[Visual hierarchy](https://www.nngroup.com/articles/visual-hierarchy-ux-definition/) ·
[Proximity](https://www.nngroup.com/articles/gestalt-proximity/)

## The closed set

ALWAYS build a screen from these elements. One job has one element in the whole
app. An app needs only some of them, and its `DESIGN.md` lists which.

| Job | Element | Use it for | Use another when |
|---|---|---|---|
| Structure | heading and space | every group | never |
| | hairline rule | rows, the edge of a pane | space already separates |
| | panel, one step off the page colour | a sidebar, a tool area | the group is only a section |
| | dialog | one short task that must end first | the task is long: a page |
| | disclosure | detail that few users open | most users need it: show it |
| | card, a bordered box | an object the user compares, moves or opens as a whole | it groups values: heading and space |
| Data | main value, without a box | the answer, once per view; on a dashboard a row of at most four | the values explain the answer: a list |
| | label and value list | the facts of one record | several records: a table |
| | table | records compared by column | a record is mostly text: stacked rows |
| | stacked rows, no bubble or box | messages, news, notes: author, time, text | the fields compare: a table |
| | image tile with its caption | records that are pictures | the picture only decorates: nothing |
| | bar | a share of a limit, compared across rows | one share: "19 of 40" |
| | sparkline | a direction, in a row | the user reads values: a chart |
| | chart | a change or a shape, in the detail | two numbers say it |
| State | word, with a sign when it is urgent | the state of one record | the state is normal: muted, or nothing |
| | message beside the control | the result of an action | the page is gone by then: a banner |
| | banner | one state of the whole view | it concerns one record: its row |
| | count or dot on a destination | something waits there | nothing waits: nothing |
| Action | navigation, text links with the current one underlined | the main destinations | a choice inside a page: tabs |
| | primary button | the main action, once per view | a second action: quiet button |
| | quiet button | other actions | it only opens a page: link |
| | link | going somewhere | it changes data: button |
| | choice, all options visible | two to five options | more options: select |
| | tabs | views of one record, one question each | the content fits one page |
| | field with its label | input | never |
| Help | help mark or a linked label | a term the user cannot know | the label can be made clear |
| Progress | thin line or a spinner | a wait the user notices | the old content can stay |

- ALWAYS try three things before a new kind: another element of the set, a
  clearer word, a better order. When all fail, ALWAYS ask the owner and add the
  kind to `DESIGN.md` with its job and its one rule.
- ALWAYS keep one component in the code for each element of the set. When two do
  one job, such as a tag and a status capsule, ALWAYS merge them into the lower rung.
- NEVER let a state look like a control. A state has no border, fill or hover
  effect that a button has, and a thing the user cannot press has no hover effect.
- NEVER a card inside a card, a shadow to show depth on a flat page, a coloured
  side stripe, a gradient, or an icon that only decorates.

`specimen.html` shows the common ones on real screens.

[Common region](https://www.nngroup.com/articles/common-region/) ·
[Tags are not buttons](https://design-system.service.gov.uk/components/tag/) ·
[Progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/)

## A normal state is quiet

- ALWAYS render nothing, or muted text, for a healthy state. A sign appears when
  something breaks, and says what broke and what still works.
- ALWAYS give colour only to what needs the user's action. When most rows carry
  a colour, none of them stands out.
- When every row has the same value or sign, ALWAYS say it once above the list.
- ALWAYS show a message once per view. A banner that repeats the header goes.
- ALWAYS show a value once per view. A tile that repeats a table goes, and so does
  an icon that repeats its title.
- When the marked tab already names the page, ALWAYS keep the `h1` for screen
  readers only.
- ALWAYS give help only to labels that a new user cannot explain. NEVER a mark on
  every row: link the section heading to the manual instead.

## Colour, signs, text and motion

- **Colour.** Main ink, muted ink, one accent and up to three status roles: good,
  warning, bad. The accent marks the primary action, links, focus and the current
  place. NEVER use it for a state. One colour has one meaning in the whole app.
  A what-if mode may add one role of its own.
  A chart takes its series colours from its own roles, NEVER from the status roles.
- **Signs.** A word is the default. An icon stands without its word only in a dense
  list where it repeats, and then it has an accessible name, the word on the
  detail and an entry in the manual. ALWAYS one icon set, one size, one stroke.
- **Text.** A few named sizes, such as small, body, title and main value. NEVER an
  arbitrary size at one place. Weight marks the main value and the headings.
  Digits have equal width, numbers align right, and a unit that a column shares
  stands once.
- **Names.** ALWAYS cut a label to the shortest name the user would say. NEVER a
  parenthesis in a label.
- **Shape.** One radius, one spacing scale and one line width. Lines have three
  roles: the edge of a pane, the rule between rows and the edge of a field.
- **Motion.** Only for progress, for new data and for showing where a thing went. It
  ends by itself and moves nothing the user reads. ALWAYS follow
  `prefers-reduced-motion`. NEVER a pulse on a state that stays.

A new app starts within these limits: 6 text sizes, 1 radius and the full circle,
1 shadow for overlays, 12 colour roles, 1 icon set. They are house limits.
In an app past them, ALWAYS lower the count with each change and NEVER raise it.

[Icons need labels](https://www.nngroup.com/articles/icon-usability/) ·
[Colour is not the only sign](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html) ·
[Status indicators](https://www.carbondesignsystem.com/building-blocks/core/patterns/status-indicators)

## Pin the set in a check

A written limit drifts without a check. ALWAYS add one search to the app's lint
target that fails on a colour, text size, radius or shadow written outside the
file that defines the roles. For Tailwind classes:

```bash
! grep -rnE '#[0-9a-fA-F]{3,8}\b|\b(bg|text|border)-(red|green|blue|yellow|amber|gray|slate|zinc|white|black)\b|-\[[0-9.]+(px|rem)\]' src --include='*.tsx'
```

In an app that already breaks the limits, ALWAYS compare the number of matches
with a stored maximum, and lower the maximum with each cleanup.

## The removal pass

ALWAYS run it on the rendered screen, at phone and desktop width, before a screen
is called done:

1. List every kind of mark on the screen, with how many there are and its job.
   Count the distinct text sizes, radii, shadows and colours in the styles.
2. For each one, ask what the user loses without it. Nothing: remove it.
3. For each one left, try the next lower rung. Keep the change when the user
   still finds the thing.
4. Merge kinds that share a job.
5. Compare with the start: every value and action is still reachable, every state
   still shows, and contrast and accessible names still pass.
6. Report the kinds and the marks before and after. A higher count needs a reason
   that names a decision the user could not make before.

ALWAYS keep the elements that the app's `DESIGN.md` or its owner approved, and
propose their removal instead.

## Semantic themes

- ALWAYS map the project's existing colours to shared roles by use.
  ALWAYS preserve the palette unless the task changes it.
  ALWAYS pair surfaces with foregrounds and name border, focus and status
  roles. ALWAYS use the shared type, spacing and radius scales.
- ALWAYS load one set of roles on every page, the sign-in, error and
  server-rendered pages included. NEVER copy the values into a second stylesheet.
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

