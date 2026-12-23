# Page — how a document or HTML page is laid out and reads

Applies to anything with layout: an HTML explainer under `docs/`
(`readme/page.md` says what one holds, in what order), a public onepager
(`readme/onepager.md`), a README with tables and boxes, the text blocks of a
designed page (`create/web.md`), a run's report page
(`research/report.md`). Prose follows `SKILL.md` in this directory;
the finishing pass is `humanize`. The owner rejects every pattern below on
sight as "AI slop", and a page is finished only when § Before handing over
passes — every item there is one the owner otherwise prompts for.

## App pages

The remaining sections govern explanatory content. For an app's working
screens, ALWAYS apply the rules here. Use `eval/design/web.md` for the
review and `visual` for the evidence of a fix.

- ALWAYS take the shell, theme roles, type, spacing, controls and status
  treatment from the app's shared styles and working sibling pages. Preserve
  the dashboard's density in related chat and operator views. Use the existing
  short-form shell for sign-in and onboarding when it fits the task.
- ALWAYS put the task title and its primary action or work area before
  supporting detail. Use the shared list or table for repeated records and
  a summary tile only where it summarizes data or leads to a destination.
  Remove repeated badges, headings and counts with the same meaning.
- ALWAYS give nav items, page titles and actions stable names for the same
  destination or result. Use one visible label per field. Name an error's
  affected field or action and its next step. For an empty view, state what
  is absent and name the next available action when one exists.
- ALWAYS tie a border, number, label or icon to a group, sequence, action
  or state the reader needs. Use ordinal markers for steps with a real
  sequence. Keep messages, row values and controls in their reading order.

## Boxes and cards

- A box or card header states the box's most important fact as a short claim
  (`SKILL.md` heading rule) — NEVER "Overview", "Details", "Keys".
- Each program, account and role gets its own box BEFORE the prose refers to
  it, under the one name the whole page uses for it.
- ALWAYS a description list for components, paths, roles and rules — `<dl>`
  on a page, the term then its line in Markdown — the name, then what it does
  and where it lives. NEVER a run of names inside a sentence: a reader scans
  a list and loses a sentence. Settings, keys, refusals and limits stay a
  table.
- NEVER an accent stripe — a thick coloured top or left border per role or per
  state. ALWAYS separate cards with a neutral 1px border, spacing and type
  weight.
- NEVER a legend whose only job is to decode decorative colour — ALWAYS say who
  acts or what state applies in the card's own text.
- NEVER a pill or status tag on every line, and NEVER a provenance badge per
  claim — when the apparatus outweighs the content the page reads as a
  dashboard, not an explanation. NEVER stacked all-caps labels.
- NEVER a card written as one dense paragraph — ALWAYS short lines, one fact
  per line, with the actor, the effect and the failure each findable at a
  glance.
- ALWAYS make a card as wide as its text needs and no wider, so the text fills
  it: NEVER a narrow left-hugging column inside a wide card or a clipped line.
  ALWAYS align the rows of cards that sit side by side (title, body, footer on
  one subgrid), so no card ends in empty space while its neighbour runs on.
- A callout holds one point in under 40 words. Settings, keys, refusals and
  limits are a table, NEVER a callout that grows into prose.
- ALWAYS explain a number or an error name and code ONCE — beside its evidence
  or in one table; a heading, the opening claim or a figure may restate it, a
  second explanation links to the first. NEVER the same metric card twice on
  a page, and NEVER a code chained through a caption, callout and diagram box.

## Layout

- ALWAYS give the page a real layout — parallel items (programs, keys, steps)
  sit side by side in a grid; NEVER one narrow column of stacked cards. Prose
  measure stays ≤70ch per block; a wide screen is filled by parallel content
  side by side, NEVER by columns added to fill it and NEVER left as one
  centred column between wide margins.
- ALWAYS let the content set a section's shape. NEVER one skeleton — intro,
  figure, caption, callout, evidence — stamped on every section.
- ALWAYS give a page one name everywhere a doc set lists it — the sidebar
  entry, the index row and the page title match word for word. A rule lives
  on one page (`readme/sync.md` § Rules).
- ALWAYS put in-page navigation in ONE inline block of short links, "[Roles]
  [Flows] [Limits]", each one or two words taken from its heading — NEVER a
  vertical list and NEVER a word the heading does not use; the heading keeps
  the full claim. ALWAYS link sibling pages from the top.
- NEVER strand the reader: ALWAYS a way back to the top from every section,
  and the first screen says what the thing is and its state.
- ALWAYS give a heading that another page or the README links to an explicit
  short anchor — `## What it costs {#cost}` in VitePress, `id="cost"` in
  HTML. NEVER let inbound links ride the generated slug, which changes
  whenever the heading is reworded.
- Craft, for a standalone document or explainer page: one self-contained file
  that renders from `file://` and under any path prefix: inline CSS, inline
  SVG, relative links between the set's own files, no CDN, no external fonts,
  no build step. One font family, at most five font sizes, body at 16px or
  larger, generous line height. One accent colour: links plus at most one
  divider; actor colours live in figures only. Dark-mode-safe via
  `prefers-color-scheme` with an explicit background on `body`. A diagram is
  inline SVG or `<pre>`, never an image file. One stylesheet with no unused
  rule: cutting CSS is what cleans a layout. An existing app's UI keeps its
  own stack and build. NEVER design past this: a taste-driven page is
  `create/web.md`'s job.
- ALWAYS carry what the sibling pages carry — the brand block in the header
  (project name, mark, section label), the same tokens, components, page
  width and names — so the set reads as one. NEVER add a visual element no
  sibling has (a new box kind, badge or colour) without asking, and a change
  to a shared element lands on every page in one pass.
- At phone width ALWAYS reflow a figure or show its narrow variant and wrap a
  full address; NEVER sideways scrolling. A long unbreakable string (hash,
  address, URL) overflows without any box being wide: ALWAYS
  `overflow-wrap:anywhere`, and test the page as
  `document.documentElement.scrollWidth` against `clientWidth`.
- ALWAYS make a table fit the phone width without a scroll container: the sum of
  its column widths decides, so cut columns to the CSV until it fits, and keep a
  long list under the row label, not in a wide column of its own. NEVER an inner
  horizontal scroller: a header sticks to the viewport only on a table with no
  `overflow-x` wrapper. ALWAYS `white-space:nowrap` on a numeric value header;
  a category-count header on a table with many columns may wrap. The column
  budget is the sum of the nowrap header widths: at 358 px four columns fit only
  at 13px text and 12px headers. ALWAYS set the breakpoint at the widest
  viewport where the full table still overflows, measured, NEVER a guess: a
  760px breakpoint left 768 to 1000px overflowing. ALWAYS test which columns a
  phone variant hides: CSS-only hiding is invisible to table-parsing tests.

## Density

- ALWAYS budget the words: a study page at most 5,500 visible words, 5,000
  the target — text a reader can see at either width, `<details>` content
  and phone-only labels counted once, scripts, styles and SVG excluded. A
  onepager's budget is `readme/onepager.md`'s. Past the budget the owner
  cuts, so cut first: the obvious, the second statement of a fact, the
  mechanics. NEVER cut a feature or a limit to make the budget.
- ALWAYS prune section by section before handing a page over, even under
  budget: for each section, then each sentence, ask what the reader loses if
  it goes. Keep what answers a reader's question and each non-obvious detail,
  stated once where the reader needs it. NEVER keep a sentence the heading, a
  figure or another section already says — link to that place instead.
  NEVER state the obvious: status words for what exists ("built", "works"),
  a role restated in every flow, a refusal followed by "the run fails". The
  test: would the page's reader be surprised or need it? If not, cut it.
- ALWAYS show counts by category as one column per category with a dim dot
  for zero, NEVER a sentence of counts. ALWAYS one number per cell: a cell
  holding a delta, its wins and a t-value is three columns or one plot. A
  description column is text: NEVER on a page the owner asked to be free of
  text.
- NEVER mechanics that decide nothing — rent and who pays it, call depth, byte
  layouts, how a tool works inside. A wire format the page is about is no
  mechanic: draw it as § Diagrams says. The page shows who signs, what moves,
  what is refused, and the proof. A cost stays only as the one figure
  `readme/sync.md` § Rules requires.
- NEVER an identifier that carries no claim — a list of variant names, bare
  field or function names. One that stays gets a plain gloss. A term is
  defined at first use (`SKILL.md`) or cut, and a list of terms is headed
  "Glossary".
- NEVER re-explain an upstream system: ALWAYS name it, say what the page
  relies on, link its own docs.
- ALWAYS the name the code and the sibling pages use, NEVER a coined one; a
  rename sweeps every page and doc at once.
- After every cut, ALWAYS read each paragraph whole: a sentence without its
  verb or a clause pointing nowhere is a defect the cut left behind.

## Sources and links

- Citations do not crowd the explanation: each section gets ONE short sources
  note — a single line, or one closed `<details>` when it lists several —
  NEVER an always-open ledger in every section and NEVER an evidence link
  inside the prose.
- Every link shows short visible text in square brackets, "[queue test]", so
  adjacent links read as separate items; the full test path goes in the href
  or the title.
- ALWAYS cite code to exact lines: the host's blob URL pinned to a commit,
  `#L12-L20`, when the page is served anywhere the repo is not; inside the
  repo a relative path with the line range in the link title, because a local
  file has no line anchors. NEVER a code viewer of your own.
- ALWAYS resolve every identifier on the page — a step id, bug id, test or
  symbol — through its section's sources note to code, a test or a live
  `BUGS.md` entry, or cut it. A bare step id, plan number or retired bug id is
  noise.
- ALWAYS mark only what is NOT proven, in words ("not yet run on the copy"); a
  proven claim is listed in the sources note and carries nothing else. A legend
  of status kinds means the marking has outgrown the content — cut the kinds,
  keep the words. Planned but not built is deferred, NEVER deleted: its stub
  stays, marked in words; a permanent exclusion is one line among the limits.

## Diagrams

- For technical documentation, ALWAYS draw all actors in one architecture
  figure first, then one figure per flow and per tested scenario the page
  claims — who signs, what moves, what is refused. A table, not a figure,
  for settings, keys and limits.
- ALWAYS draw a flow faithful to the code and the test it cites: one actor per
  lifeline, the real sequence end to end, which-is-which labelled on the
  picture, not in the prose, a rollback or compensation labelled as one.
  NEVER two scenarios merged into one figure, a reversal the code does not
  make, or a generic illustration where a real worked case exists.
- ALWAYS show in a refusal figure what was tried and the check that stops it;
  a bare refusal proves nothing.
- One colour means one actor, or one origin (built here, already deployed by
  a third party), across the whole page (`eval/design/rubric.md` #8), NEVER
  both keys on one page; a legend sits at the diagram that needs it, NEVER a
  legend wall before the first content, and a swatch's label covers every use
  of that colour.
- ALWAYS label a box by what it is for, NEVER by its language or tool ("the
  scheduler", not "Rust CLI").
- A figure title and an SVG `<title>` state the claim, as headers do; one
  short caption at most.
- NEVER draw an edge label over an arrowhead — ALWAYS beside the edge.
- NEVER a lone box in a row built for three — fill the row or give the box its
  own; a box is sized to its text, NEVER a large empty bottom.
- ALWAYS draw a wire format the page is about (an event record, an
  instruction's data) as a packet diagram: a byte-offset ruler on top, rows
  of a fixed byte count with the start offset at the left, each field boxed
  at a width set by its byte count, wrapping onto the next row, with its name
  and size inside. NEVER a table or a row of equal boxes for a byte layout.
- A wide and a narrow variant of one diagram carry the same edge labels.
- ALWAYS give a chart one stated comparison, only the series that comparison
  uses, and its reading beside it. On a report page, its library and colours: `research/report.md`.

## Small explanatory graphics

For a public onepager's money flow or a test with pass/fail outcomes:

- ALWAYS show a clear start and reading direction. ALWAYS draw a test's pass
  and fail outcomes as branches of one figure, label each path with its
  condition and show each outcome at its destination. [1]
- ALWAYS put short labels beside what they explain. [2] Removing marks
  follows `eval/design/rubric.md` #9.
- ALWAYS show the main explanation without interaction, a house rule
  stricter than [3]. ALWAYS add a control only for a need a static figure
  cannot meet [3], and ALWAYS make it keyboard-operable [6, SC 2.1.1].
- ALWAYS link an informative inline SVG's `<title>` with `aria-labelledby`,
  holding a simple flow's full information. [4] ALWAYS give a complex flow a
  complete text equivalent, branches and amounts included, reachable from its
  accessible name or caption. [5] ALWAYS preserve this text during § Density
  pruning.
- Contrast follows § Contrast, non-colour cues `eval/design/rubric.md` #4,
  phone layout and render checks § Layout and § Before handing over.

Sources: [1] ONS,
[Diagram design](https://service-manual.ons.gov.uk/brand-guidelines/application/diagram-design);
accessed 2026-11-11; ASQ, [Flowchart](https://asq.org/quality-resources/flowchart),
reviewed June 2025. [2] Mayer,
[Using multimedia for e-learning](https://doi.org/10.1111/jcal.12197),
2017-06-13; CDC,
[Clear Communication Index User Guide](https://www.cdc.gov/ccindex/pdf/clear-communication-user-guide.pdf),
August 2019, item 4. [3] ONS,
[Interactive charts and animations](https://service-manual.ons.gov.uk/data-visualisation/guidance/interactive-charts-and-animations),
undated, accessed 2026-11-11. [4] W3C WAI,
[Tips and Tricks](https://www.w3.org/WAI/tutorials/images/tips/), updated
2024-07-16. [5] W3C WAI,
[Complex Images](https://www.w3.org/WAI/tutorials/images/complex/), updated
2026-04-08. [6] W3C, [WCAG 2.2](https://www.w3.org/TR/2024/REC-WCAG22-20241212/),
2024-12-12.

## Contrast

- ALWAYS measure every text colour on every background it sits on, in BOTH
  themes, against WCAG AA 4.5:1 (`eval/design/rubric.md` #3) — a status colour that
  reads on dark fails on white, and a heading colour on its own tinted callout
  is a pair too. Prose is the primary ink, NEVER the muted token.

## Before handing over

ALWAYS run every item on a standalone explainer or onepager in this order.
ALWAYS apply the relevant document checks to a README. App pages follow
§ App pages. `readme/topology.md` § Documentation checks owns lint and its
limits. ALWAYS read the rendered pixels (`visual` skill).
`readme/page_measure.py` takes the item 2 captures and measures items 2, 4
and 5; `--budget 5500` sets a study page's word budget.

1. Facts first, on every later refine pass (`readme/refine.md` § Facts drift
   from the repo): a style pass alone polishes a page that is wrong.
2. Rendered at 1440 and 375, light and dark, read as viewport screenshots —
   a full-page capture is too tall to judge. ALWAYS check overflow and contrast.
3. Text fills its box: no clipped line, no empty bottom beside a full
   neighbour, no card wider than its measure.
4. One font family, five sizes at most, body ≥16px.
5. Word budget met, counted as § Density defines.
6. Every term glossed at first use or cut; the term list is "Glossary".
7. No mechanics that decide nothing (§ Density): no rent, payer, depth or
   layout talk outside the one cost figure and a wire format the page is
   about. ALWAYS judge each term in its context.
8. When sibling pages or a project brand exist, the brand block, tokens and
   names match them.
9. First screen is one claim answering the question the page was asked;
   every heading, box header and figure title follows the `SKILL.md`
   heading rule — a claim, or a reader's question its first sentence
   answers; "Glossary" is the one label allowed.
10. Each figure checked against the code and test it cites by a reader who
    did not draw it.
11. Every claim and identifier resolves through its section's sources note,
    and every link resolves.
12. No work-record prose: step ids, phase names, planned tests, what the
    session did.
13. A number or error code is explained once.
14. Sections in the order the owning skill sets (`readme/page.md`,
    `readme/onepager.md`); each limit one plain claim.
15. A maintained page is edited in place, one writer at a time — NEVER a
    draft copy beside it; variants of a designed artifact follow
    `create/web.md`.
