# Layout — how research is organised

The shape shared by every research tree, whatever the domain. A project
`AGENTS.md` names its own directories and commands and points here.

## Names

A strategy directory is named for what it does — `mean_reversion`,
`long_only` — never for a serial number and never for a date. A number says
nothing about the idea and collides with whatever else the run log numbers; a
date on the directory breaks the import and lies once the strategy is rerun.
The date belongs on the run's tag, which names the report
(`20260922_mean_reversion`): a strategy is rerun, a report is one run.
The tag is a dated name in WISDOM § Git's format, `YYYYMMDD_<tag>`; the report
directory and the run's scratch directory carry the same tag.

## The seam

A model answers how much; a strategy answers whether and which way. The
import runs one way: a strategy MAY import a model's forecast classes and
NEVER its data reader, report writer or CLI; a model imports nothing from
strategies and never sees a position, an order or an equity curve. A score is
not the decision — the same split holds between evaluation and admission, and
between calibration and serving. A model is a state-bearing, replaceable unit
that is evaluated offline on its own; the strategy consumes it only once it is
warmed up.

## The run record

A run takes one config file and writes into its study's record, which holds
the setup AND the metrics, so the record alone repeats the run. ALWAYS write
that record as `summary.yml` in the report directory and print the same YAML
to stdout at the end of the run; the HTML page (`report.md`) is a view of it,
never the record. ALWAYS write the study's `plan` section — question, arms,
windows, seeds, keep rule — at the top of `summary.yml` before the first run,
then append each plan change with its time and the results and verdict below
it, never rewriting what is there; NEVER a separate acceptance or
pre-registration file. An unknown key in the config
raises — a typo'd knob otherwise runs with the default and reports under the
knob's name. NEVER write to a bare relative path and NEVER hardcode a tag: two
runs then overwrite each other. In an experiment or calibration run, NEVER
reuse a tag directory that holds more than its plan — refuse it; a dated
record is append-only,
and new state ALWAYS gets a new tag however small the change. The one tag
that IS re-run is the smoke target, and it writes under scratch. A report
component that a person reruns to refresh it (a periodic report) is the
exception: a rerun ALWAYS replaces its tag's files atomically and updates
that tag's run-log row; a frozen report ALWAYS gets a new tag.

Beside the metrics the record carries what is needed to repeat and to doubt
it: the exact config (verbatim or hashed), the window actually covered beside
the one requested, universe, seed, cost assumptions, and the caveats copied in
at write time — a caveat joined live rewrites what every archived record was
said to mean.

ALWAYS save a run's data tables as `.pqt` files beside `summary.yml`
(`software` → `data.md` § Pipeline); `.pqt` holds data only. ALWAYS keep
`summary.yml` YAML — NEVER write it as Parquet or convert it to Parquet. A
page's CSV link is an export written from the `.pqt` data tables, NEVER a
saved output.

## The run log

One log, one row per run, keyed by tag: its report directory, a status word
(benchmark, refine, discard, keeper, archive) and a one-line note. ALWAYS give
every run a tag directory, iterations included. A tainted row is renamed,
never deleted. NEVER keep a prose results log beside it — ALWAYS keep the
question, result, verdict and next step in the study's `summary.yml`.

Each experiment directory carries a leaflet: the idea in one line, the signal,
how to run, and the tags of its reports. Derive it from the code's own
docstring, never from memory. An index README is one row per experiment plus a
section for what is NOT a research line — recoveries and archaeology, marked
"do not tune".

## Registered results

A project's registered-results file holds findings, NEVER studies. ALWAYS
register a finding only on the owner's request and only when its study has a
report page under the report root and its experiment code committed on a
branch named like the run tag, pushed without a PR. ALWAYS have an independent
adversarial reviewer cross-check each finding against its report and code
before it is added. ALWAYS write each finding as ONE minimal row: the claim,
one number with its interval, the run tag. NEVER copy tables or caveats into
the row — they stay in the report.

## Report root and spool

ALWAYS write a study's report directory — `index.html`, `summary.yml` and the
tables the page reads — to the report root, at `<tag>/` under the directory
the project `AGENTS.md` names, and link the page from the PR that carries its
result. NEVER write a report page under the spool. ALWAYS set `status: draft`
in `summary.yml` until the owner signs the result off, then `status: signed`;
the page shows that status in its first line. ALWAYS move a superseded report,
or one whose PR closed unmerged, to `<report root>/retired/<tag>/`. ALWAYS
write everything else — run directories, comparisons, model files, logs,
rehearsal output — under `<spool>/<tag>/`. When the report root is missing or
not writable, ALWAYS stop before the run and tell the owner which mount is
missing; NEVER fall back to the spool.
ALWAYS delete a study's `<spool>/<tag>/` once its result is settled: its PR
merged, or, for a study without a PR, its numbers in the diary. NEVER delete
a tag that holds a report page (move the page to the report root first), or
one that a process, a live PID file or a write in the last day still
touches. This rule is the owner's standing delete order for WISDOM § Shell:
`find <spool>/<tag> -depth -delete`, one named dir at a time. ALWAYS sweep
every tag in the spool, not only this session's, when a study ends or the disk
is short: a tag no PR carries and no write touched for 3 days is settled by
copying its `summary.yml` numbers into the diary, then deleted. The spool is
scratch: a later question reruns the study. A
handover or work record follows `ship` § Work record. One-off drivers, caches
and generated configs stay under the repo's gitignored `tmp/` until they
become runtime code; a repo-local `report/` is moved out.

## Rounds

Iteration runs as numbered rounds: one question per round, its own script,
one row per round in the log, and a loop-state file that pins the locked
window and the stable knobs up front. A sweep table puts the baseline row
first and moves one column.

## The graveyard

A deleted model keeps its killing number as history, never as a baseline.
Before proposing one again, read the number that killed it AND check whether
the argument transfers to the current target — a null proved on one target is
a theorem about that target. Adding a model means deleting one and adding the
test that would have caught its predecessor's failure. Rejected config
patterns fail to parse rather than run silently; keep the outcome, not the
experiment code.

## Two simulators

A fast approximate simulator answers which family is worth researching; the
real-path replay answers what actually happens. NEVER validate a candidate on
the fast one alone, and NEVER present synthetic-price output as standalone
evidence — real data for any return or payout claim, with the command, config,
seed, window and output directory recorded.
