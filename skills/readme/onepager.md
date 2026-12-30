# Onepager — one public page

One page. A stranger decides in 60 seconds whether this matters to them.
Everything else is a link. ALWAYS read the project's record first — README,
plan/specs, BUGS.md, the record dir's `critique-*.md` (`ship` § Work record); NEVER let the page assert
what a critique on file already refuted. ALWAYS name the page's reader and the
decision they face before drafting; the project README records them.

## Fact list — what the page may state

A onepager carries a spec and its results to a reader who saw neither. The
fact list is the one step between them and the page.

- ALWAYS write the fact list before the page: the reader, the decision the
  reader faces, the one sentence of section 1, then one row per fact. A row
  holds the claim in plain words, its value and unit, and its source: a spec
  line, a result file, a ledger section (`topology.md` § Numbers), a
  `BUGS.md` entry.
- ALWAYS take a spec row for what the thing is and how it works, and a
  result row for each number and each limit. ALWAYS mark a spec row with no
  shipped code as design.
- ALWAYS write every sentence and number of the page from a row. NEVER put a
  fact on the page that has no row. A row with no source is cut, or it stays
  as an estimate that says so.
- ALWAYS show the fact list to the owner before the page when the owner did
  not name the reader: a wrong reader costs the whole page, a wrong row costs
  one line.
- ALWAYS keep the fact list in the record dir (`ship` § Work record), NEVER
  in the repo. A second page for a second reader takes its rows from the
  same fact list, NEVER from a second set of facts.

## Distill — three passes from the fact list to the page

The fact list holds every true row. A page that states them all is an
inventory: the reader cannot tell which row decides.

ALWAYS run three passes over the fact list before the skeleton, each one
against a wider context. In each pass read the named sources and rewrite the
page's point in one sentence.

1. The project. Read the README, the spec and plan titles and the latest
   release notes. The sentence says what the project exists for.
2. The owner. Read the request and, where they exist, the conversation, the
   diary and the memory. The sentence says the point in the owner's words.
   With no owner text beyond the request, keep sentence 1.
3. The reader. Read the section 4 rows and their sources: what the reader
   uses today. The sentence says what changes for the reader. With no
   alternative on record, compare with the reader's cost today.

- ALWAYS write the three sentences at the head of the fact list. The third
  fills the change slot of section 2.
- ALWAYS take off the page, after pass 3, each row that leaves the reader's
  decision the same, and mark it in the fact list. A count of parts — tools,
  files, rules, releases — is such a row.
- NEVER take off the status line, the cost formula and its figure (`sync.md`
  § Rules), a § Money offers fact or a critique verdict on file. NEVER empty
  a section that holds a row. NEVER let a pass add a section, a number or a
  limit.

## Skeleton and measurement

- ALWAYS start from `onepager.html` in this directory: copy it, keep its
  stylesheet, fill each `{{ slot }}` from a row, delete a section with nothing
  true to say. NEVER write the page's CSS from nothing: the skeleton holds
  one font, four sizes, both themes and the phone layout, each one measured.
  With sibling pages or a project brand, their tokens replace the skeleton's
  (`writing/page.md` § Layout) and the skeleton gives the order only.
- ALWAYS run `python3 ~/.claude/skills/readme/page_measure.py <page>` after
  each edit and before handing over. It renders the page at 375 and 1440 px,
  light and dark, and reports sideways scroll, content cut at the right
  edge, contrast below 4.5:1, font families and sizes, the word count, a
  missing phone viewport, files the page loads, dead in-page links,
  unlabelled figures and unfilled slots. It needs `agent-browser` (`browse`
  skill). Exit 0 means no finding.
- ALWAYS fix the page on a finding, NEVER the limit, and NEVER hand over a
  page that has one.
- ALWAYS read the four screenshots it saves and the first-screen text it
  prints. The tool measures; whether the page explains is still read by eye.
  It does not measure text inside an SVG, generated text, text that its own
  box clips, opacity, a background that a positioned sibling draws, or
  external links.

## Sections — this order; cut any with nothing true to say

1. **Name + one sentence.** What it does, plain words, no metaphor. A reader
   who stops here still knows what the thing is. The status line sits
   directly under it, worded as `sync.md` step 3 requires.
2. **The problem** — two or three sentences, stated as the reader's problem,
   never as the project's motivation, each one a problem the record shows is
   real. ALWAYS lead with the reader's cost today and the change the project
   makes; NEVER write it as engineers talking to engineers.
3. **How it works** — 3–5 numbered steps or one diagram. The only section
   allowed domain vocabulary, and it defines each term inline.
   Money-flow and pass/fail graphics follow `writing/page.md`
   § Small explanatory graphics.
4. **What is different** — comparison against real alternatives, named. A
   comparison against nobody reads as marketing.
5. **Limits** — what the reader cannot do today, or must accept or trust,
   that changes their decision; one line each. From the bug queue and open
   questions, not imagination. NEVER a bug count, a severity tally or a
   defect of a part the next step does not give the reader. A limit left
   off stays in a public file, `BUGS.md` or the README's limits, one link in
   this section's sources note (`topology.md` § Keeping it); a limit no
   public file holds stays on the page. A page with no limits is not
   believed.
6. **Numbers** — cost, effort, scale, latency, with cost stated by
   `sync.md` § Rules. Only numbers a run, file, or recorded estimate
   produced; NEVER invent one.
7. **Next step** — the one action a convinced reader takes, with the link. A
   negative critique verdict on file is named here, not hidden.

## Money offers — a page that asks the reader to spend money

- ALWAYS put what the reader pays and can lose in the same block as what they
  get, the first block included; NEVER only in a footer or disclosures
  section (FCA COBS 4.5.2R(2), FINRA 2210(d)(1)). These offer facts are
  exempt from `writing/page.md`'s say-it-once and one-cost-figure rules.
- ALWAYS name a figure as payout, cost or net profit, and give the net
  profit after every cost the reader bears beside any gross payout; NEVER a
  gross payout alone as what the reader earns (FTC earnings-claim guidance
  Q13, SEC Marketing Rule on gross and net).
- ALWAYS show every recorded result with its count, or the typical one; NEVER
  the best result or a chosen period as the example (FTC Q13, Q16).
- ALWAYS state a loss as an amount and its condition in the offer's own
  terms; NEVER a generic warning line. House rule: the FCA's risk-warning
  testing covers generic full-loss warnings only.
- ALWAYS write a past result in the past tense with its dates, and mark an
  estimate as an estimate with its main condition beside it; NEVER word
  either as what the reader will get (FINRA 2210(d)(1)(B), (F)).
- ALWAYS give a chance of an event as a count over a named group, "3 of 7
  accounts" (Gigerenzer et al. 2007). House rule: money in and money out
  come before a percentage.
- ALWAYS state a reward to the person who shares the link in the body when
  the record shows one (FTC Endorsement Guides).
- These rules govern where facts sit and how they are qualified. The owner's
  headline and pitch stay verbatim (WISDOM § Documentation).

## Rules

- ALWAYS cap body prose near 500 words — longer material links out. NEVER
  add a sentence to reach the cap.
- ALWAYS lead each section with its conclusion, then support it.
- NEVER present planned behavior as shipped — a project with no code says so
  in its first sentence, and "How it works" is labeled as the design.
- Craft and presentation — one self-contained dark-mode-safe file, one font,
  one accent, measure ≤70ch, prose over bullet soup, boxes, sources and links —
  are the `writing` skill: ALWAYS read `writing/page.md` before writing.
- ALWAYS reread the rendered page as a stranger before handing over: the
  first sentence says what it is, every claim is backed in its section's
  sources note (`writing/page.md` § Sources and links), a skeptic survives it.
- NEVER publish through Claude Artifacts — ALWAYS write into the web root
  the owner's local setup names (`~/.claude/LOCAL.md`) and hand back the
  public URL, unless the request names a different destination; then write
  exactly there.
