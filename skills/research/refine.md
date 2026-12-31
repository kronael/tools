# Refine lenses — research

What a refine pass over a research run goes looking for — the run record
(`summary.yml`), its run-log row, the report page and the experiment code
behind them. Each lens names the section in this directory that owns its
rule: ALWAYS read that section before judging a hit, NEVER this file instead
of it. `<run>` is the run's tag directory, `<code>` the experiment's code,
`<page>` a report page.

## The record cannot repeat the run `correctness`

- ALWAYS tick `<run>/summary.yml` against each item `layout.md` § The run
  record requires of a record, and read its top-level keys in order (`rg -n
  '^\w+:' <run>/summary.yml`): an absent item, a plan below a result, or a
  second record file holding the plan or the results (`ls <run>`; a page's
  CSV export is not one) is a finding.
- ALWAYS load the run's config through `<code>`'s own loader with one key
  misspelled: a load that succeeds is a finding (§ The run record). ALWAYS
  list the defaults the parameter classes carry (`rg -n '^\s+\w+: [^=]+= '
  <code>`): one on a model parameter is a finding (`traps.md` § Models).
- ALWAYS grep `<code>` for a tag or an output path written as a literal —
  `rg -n "20[0-9]{6}_|(to_csv|to_parquet|savefig)\(['\"][^/{]" <code>`,
  then each `open(` in write mode on a path not built from the run
  directory — each hit is a finding (§ The run record).
- ALWAYS rebuild the page from the run's saved outputs with the command its
  About line states, at the commit it names, and compare its text and
  numbers with `<page>` (an SVG's date and ids change on every render): a
  difference is a hand edit or a stale page (`report.md` § Build).
- ALWAYS check the commit the record names: after a fetch (WISDOM § Git),
  `git branch -r --contains <sha>` prints the project branch. No commit, no
  branch printed (the command still exits 0) or a branch named for the study
  is a finding. ALWAYS list the paths the run's config names (`rg -n '/'
  <code>/config.*`): one outside the data root, the run's own tag and the tag
  of an experiment on the same branch is a finding, and so is an input no
  committed command makes (`layout.md` § Experiments).

## The run sits in the wrong place `correctness`

- ALWAYS find report pages and records outside the report root (`find
  <spool>/<tag> \( -name index.html -o -name summary.yml \)`; `ls -d report`
  in the repo) and data under it (`find <report root>/<tag> -name
  '*.pqt'`): each one is a finding (`layout.md` § Report root and spool).
- ALWAYS find the run's row in the run log (`rg -n '<tag>' <run log>`): no
  row, no status word, or a prose results file the range adds beside the log
  is a finding (`layout.md` § The run log). ALWAYS read the tag and the
  experiment directory's name against § Names.
- ALWAYS check each entry the range adds to the registered-results file against
  `layout.md` § Registered results, item by item — the page (`ls <report
  root>/<tag>/index.html`) and the commit (`git branch -r --contains <sha>`)
  by command. A missing item is a finding.
- ALWAYS grep what the run wrote under the report root for a credential shape
  (`report.md` § Build).

## A score missing what it must carry `correctness`

- ALWAYS read every results table in the record and on the page row by row:
  each score needs its baseline on the same window in the same table
  (`method.md` § Baselines), its n beside it (§ Samples), and its named loss
  (§ Scoring rules) and scope (§ Runs) on the page. A score missing one is a
  finding.
- ALWAYS compare the sampling step with the horizon in the run's config: a
  step shorter than the horizon under the headline statistic is a finding
  (`method.md` § Samples).
- ALWAYS diff the run's config against its baseline row's: more than one
  changed key is a finding (`method.md` § Runs).
- ALWAYS grep the range's configs and code for the locked window (`rg -n -i
  'holdout|out.of.sample|\boos\b|test_(start|end|window)'`): a run that reads
  it without the sign-off `method.md` § Holdout requires is a finding that
  blocks the result, NEVER one a rerun settles.
- ALWAYS name the null beside each gate or signal the page credits and the
  second computation behind each headline count: none is a finding
  (`method.md` § Controls). ALWAYS read a tuned knob's pick and plot against
  `search.md` § Shared rules.

## Numbers that are wrong and look right `correctness`

- ALWAYS compare each model row with its baseline row at full precision, and
  read a selector's selected fraction before its score: an exact zero, a
  bit-identical score, or a fraction near 0% or 100% is a finding (`traps.md`
  § Data, § Models).
- ALWAYS run `traps.md` § Data's row count on one raw input file, then grep
  the added lines for the reader and resampling shapes — `git diff <range>
  | rg '^\+' | rg -n 'read_csv\(|resample\(|astype\(|cache'` — and read
  each hit against `traps.md` § Data.
- ALWAYS name the function that scores the benchmark and the one that scores
  the strategy: two functions or two bucketings is a finding. ALWAYS recompute
  the ranking from the record's unrounded values and trace each PnL the page
  names to what it includes (`traps.md` § Scoring).
- ALWAYS find, beside each result a replay or a simulator produced, the list
  of what its fixture disables; and when the range fixes a reader or an
  engine, list the recorded runs that depend on it (`rg -l` over the run
  log): one neither re-run nor marked is a finding (`traps.md` § Reports,
  `layout.md` § Two simulators).

## Prose the record does not hold `correctness`

- ALWAYS take every number that states a result in the page's headings and
  prose (its visible text without `<style>`, `<script>`, `<svg>`
  and `<table>`, a measure's definition aside) and find it in `summary.yml`
  at the scope its sentence gives it: one absent, or scoped wider than its
  measurement, is a finding (`traps.md` § Reports).
- ALWAYS grep the page script for a number typed into text (`rg -n
  "['\"][^'\"]*[0-9]+\.[0-9]+[^'\"]*['\"]" <page script>`): each hit that
  is a result, not a style value, is a finding (`traps.md` § Reports;
  `report.md` § Figures inside a table, the heading rule).

## The page departs from its order `correctness`

- ALWAYS list the page's headings in order (`rg -o '<h[1-3][^>]*>[^<]+'
  <page>`) and compare them with `report.md` § Order — the run page's order,
  or the component page's for a periodic or selection report. A section
  missing, out of order or, on a component page, added is a finding; so is a
  run-page section `report.md` § Order bans.
- ALWAYS resolve what the About line names — `git ls-remote origin
  'refs/heads/<project branch>'`, `git branch -r --contains <sha>`; the
  command is the rebuild above: one that does not resolve is a finding
  (`report.md` § Order).
- ALWAYS open the `index.html` beside `<page>` and the first line of each
  page it links against `report.md` § Build.
- ALWAYS run the check that `llms.txt` states, on the files under `data/` alone:
  a missing guide, a link that leads to no file, or a number that differs from
  the page is a finding (`report.md` § Build).

## Coupling and page weight `simplify`

- ALWAYS grep the imports across the seam (`rg -n '^(from|import) .*strateg'
  <model dirs>`, then the model modules each strategy imports): a hit outside
  what `layout.md` § The seam allows is a finding.
- ALWAYS read `rg -n 'report' Makefile` and `rg -n 'read_|open\(|<t[dr]'
  <math module>` against `report.md` § Build.
- ALWAYS list the files beside `<page>` and every address it loads (`rg -o
  '(src="|<link[^>]*href=")https?://[^"]+' <page> | sort -u`): a loose
  figure that is not itself the product, or an address outside § Build's
  one exception, is a finding.
- ALWAYS grep the figure code for a copied colour, an unset surface and a
  dense scatter (`rg -n "#[0-9a-fA-F]{6}|transparent|facecolor|\.scatter\(|
  mode=.markers" <code>`) and read each hit against `report.md` § Figure
  colours and § Binned plot.
- How a page reads — headers, boxes, layout, prose — is `writing/page.md` and
  the `humanize` catalogue, NEVER a finding of this lens.
