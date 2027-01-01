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
4. **States and sizes.** List the states of each group, its smallest width and its
   path by keyboard. The element must carry all of them.
5. **Element.** Pick the element from § The closed set by its job. Search the code
   first: the app may already have a component for that job.
6. **Emphasis.** Climb § The ladder only as far as the user needs.
7. **Removal.** Run § The removal pass on the rendered screen.
8. **Record.** Update the app's `DESIGN.md` when its set of elements changes.

A change to one existing element starts at step 5 and still ends with 7 and 8.

## Four orders

"Answer, action, explanation" fits a screen of records. Three kinds of screen have
their own order, and a terminal keeps the order of its kind:

- **Gallery** — the picture first and largest, then its name, then its actions.
  Selecting several shows one bar with the count and the shared actions.
- **Chat** — the messages, with the newest at the end, then the composer. A way to
  jump to the newest message appears only when the user reads older ones.
- **Form** — the fields in the order the user knows the answers, then the button.
  A list of the errors comes first after a failed attempt.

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
| 7 | Colour | a state that needs action, one kind among a few |
| 8 | Filled surface | the primary button, a banner, an overlay |
| 9 | Motion | work in progress |

- NEVER stack rungs on one thing: a fill, a border, a colour and an icon together
  say it four times. The second cue that § Colour asks for is the exception.
- When two things compete, ALWAYS lower one. NEVER raise the other.
- A terminal has the same ladder with other means: order, a blank line, dim text,
  bold, a line of `─`, a sign, a colour, reverse video, a spinner. It marks the
  focused pane, shows its keys in one line and still reads without colour. A native
  app takes each element from its platform's own controls.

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
| | popover | help or a few choices beside a control | the user must answer: a dialog |
| | disclosure | detail that few users open | most users need it: show it |
| | card, a bordered box | an object the user compares, moves or opens as a whole | it groups values: heading and space |
| Data | main value, without a box | the answer, once per view; on a dashboard a row of at most four | the values explain the answer: a list |
| | label and value list, at most 40 characters wide or in columns | the facts of one record | several records: a table |
| | table | records compared by column | a record is mostly text: stacked rows |
| | stacked rows, no bubble or box | messages, news, notes: author, time, text | the fields compare: a table |
| | image tile with its caption | records that are pictures | the picture only decorates: nothing |
| | bar | a share of a limit, compared across rows | one share: "19 of 40" |
| | sparkline | a direction, in a row | the user reads values: a chart |
| | chart | a change or a shape: in the detail, or on an overview when it is the answer | two numbers say it |
| | "show more" with the count left | a list that is longer than one load | all records fit: nothing |
| State | word, with a sign when waiting costs the user something | the state of one record | the state is normal: muted, or nothing |
| | message beside the control | the result of an action | the page is gone by then: a banner |
| | banner | one state of the whole view | it concerns one record: its row |
| | count or dot on a destination | something waits there | nothing waits: nothing |
| Action | navigation, text links with the current one underlined | the main destinations | a choice inside a page: tabs |
| | primary button | the main action, once per view | a second action: quiet button |
| | danger button, a word in the bad colour | an action that destroys something | the app can undo it: quiet button |
| | quiet button | other actions | it only opens a page: link |
| | link | going somewhere | it changes data: button |
| | choice, all options visible | two to five options | more options: select |
| | checkbox or switch | one thing on or off, or several records selected | the two options have names: choice |
| | tabs | views of one record, one question each | the content fits one page |
| | field with its label | input | never |
| | composer, a growing field with send or stop | writing a message | one short answer: a field |
| Help | the label itself as a link, or a small muted mark where the label is a control | a term the user cannot know | the label can be made clear |
| Progress | thin line or a spinner | a wait the user notices | the length is known: "3 of 12" |
| | step count, "2 of 4" | an ordered task over several pages | one page: nothing |

- ALWAYS try three things before a new kind: another element of the set, a
  clearer word, a better order. When all fail, ALWAYS ask the owner and add the
  kind to `DESIGN.md` with its job and its one rule.
- ALWAYS keep one component in the code for each element of the set.
- ALWAYS make a state and a control look different. A state has no border, fill or hover
  effect that a button has, and a thing the user cannot press has no hover effect.
- NEVER a card inside a card, a shadow to show depth on a flat page, a coloured
  side stripe, a gradient, or an icon that only decorates.

[Common region](https://www.nngroup.com/articles/common-region/) ·
[Tags are not buttons](https://design-system.service.gov.uk/components/tag/) ·
[Progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/)

## Charts: the form first, then the tool

| The reader asks | Form |
|---|---|
| how a price that holds until it changes has moved | step line, with each threshold as a labelled line |
| how a measure moved over days | line, broken at a day without data, with a zero line when the sign matters |
| which rows can make money, given a low and a high | in the table: dot and bar on one axis, with zero and the threshold marked |
| how each group stands against a threshold | in the table: bar on a track with a tick at the threshold |
| how two parts of a count moved, such as sold and unsold | stacked bars |

- ALWAYS pick the tool by what the page may run, and NEVER add a second one for
  the same job:
  - an app chart over time that the reader points at: uPlot, served by the app
    (MIT, about 50 KB minified; stepped lines, time axis, live legend, gaps).
    It draws on a canvas, so ALWAYS give its numbers in a table too and pass it
    the colour roles from CSS.
  - a page without script, or a figure inside a table: SVG or CSS drawn on the
    server. A report page follows `research/report.md`.
  - a page that must filter or zoom many traces: `research/report.md` § Build.

[uPlot](https://github.com/leeoniya/uPlot)

## A normal state is quiet

- ALWAYS render nothing, or muted text, for a healthy state. A sign appears when
  something breaks, and says what broke and what still works.
- When every row has the same value or sign, ALWAYS say it once above the list.
- ALWAYS show a message once per view. A banner that repeats the header goes.
- ALWAYS show a value once per view. A tile that repeats a table goes, and so does
  an icon that repeats its title or a caption that repeats the ends of a chart.
- When the marked tab already names the page, ALWAYS keep the `h1` for screen
  readers only.
- ALWAYS give help only to labels that a new user cannot explain. NEVER a mark on
  every row: link the section heading to the manual instead.

## Colour

- ALWAYS give one colour one meaning in the whole app. NEVER let colour carry the
  meaning alone: a word, a sign or a shape beside it says the same.
- **Ink and accent.** Main ink, muted ink and one accent. The accent marks the
  primary action, links, focus and the current place, NEVER a state.
- **Status.** Up to three roles: good, warning and bad. Warning and bad go only to
  what needs the user's action. The colour says how urgent the thing is, and the
  icon says what it is about. A fact that is no problem stays neutral. When most
  rows carry a status colour, none of them stands out. Good marks a direction,
  such as a gain beside its plus sign, or an action that just succeeded, NEVER a
  routine "OK".
- **Category.** Colour may tell apart the kinds of record that the user chooses
  between, such as two metals in one list. ALWAYS give each kind one role, on its
  word or letter, in a hue that the user cannot take for a status.
- **Chart.** A chart takes its series colours from its own roles, NEVER from the
  status roles.
- At most 12 roles beside the chart series, so a category of many kinds stays text.

[Colour is not the only sign](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html) ·
[Status indicators](https://www.carbondesignsystem.com/building-blocks/core/patterns/status-indicators)

## Signs, text, shape and motion

- **Signs.** A word is the default. An icon stands without its word only in a dense
  list where it repeats, and then it has an accessible name, the word on the
  detail and an entry in the manual. ALWAYS one icon set, one size, one stroke.
- **Text.** At most six named sizes, such as small, body, title and main value.
  NEVER an arbitrary size at one place. Weight marks the main value and the headings.
  Digits have equal width, numbers align right, and a unit that a column shares
  stands once.
- **Names.** ALWAYS cut a label to the shortest name the user would say, without an
  aside in parentheses. `writing` § Rules allows a unit or a count in them.
- **Shape.** One radius beside the full circle, one spacing scale, one line width,
  and one shadow, for overlays only. Lines have three roles: the edge of a pane,
  the rule between rows and the edge of a field.
- **Motion.** Only for progress, for new data and for showing where a thing went. It
  ends by itself and moves nothing the user reads. ALWAYS follow
  `prefers-reduced-motion`. NEVER a pulse on a state that stays.

The counts here and in § Colour are house limits for a new app. In an app past
them, ALWAYS lower the count with each change and NEVER raise it.

[Icons need labels](https://www.nngroup.com/articles/icon-usability/)

## The removal pass

ALWAYS run it on the rendered screen, at its smallest and largest size. A mark is a
thing the eye can count: an icon, a box, a fill, a line, a coloured or bold text, a
control. Repeated rows count once.

1. List every kind of mark on the screen, with its number and its job. Count the
   distinct text sizes, radii, shadows and colours that the screen renders.
2. For each one, ask what the user loses without it. Nothing: remove it.
3. For each one left, try the next lower rung. Keep the change when a
   glance at the new screenshot still finds the thing.
4. Merge kinds that share a job, such as a tag and a status capsule, into the lower
   rung.
5. Compare with the start: every value, picture and action is still reachable at
   each size, every state still shows, and contrast and accessible names still pass.
6. In a browser app, run the search in `web.md` § Pin the set in a check.
7. Report the kinds and the marks before and after. A higher count needs a reason
   that names a decision the user could not make before.

On a screen that already runs, steps 2 to 4 propose what the task does not name:
`SKILL.md` § A change keeps the approved screens.
