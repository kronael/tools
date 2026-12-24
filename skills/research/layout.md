# Layout — how research is organised

The shape shared by every research tree, whatever the domain. A project
`AGENTS.md` names its own directories and commands and points here.

## Names

A strategy or model directory is named for what it does — `mean_reversion`,
`long_only` — never for a serial number and never for a date. A number says
nothing about the idea and collides with whatever else the run log numbers; a
date on the directory breaks the import and lies once the strategy is rerun.
An experiment directory is one study, run once and imported by nothing, so
its name IS the run's tag (`20260922_mean_reversion`), a dated name in WISDOM
§ Git's format, `YYYYMMDD_<tag>`. The study's report directory and spool
directory carry the same tag.

## Experiments

A research project is one question, followed through one or more studies to
a resulting model or report. Scores follow `method.md`, pages `report.md`.

- ALWAYS keep each study as one experiment directory, `YYYYMMDD_<name>/`
  under the experiments directory the project `AGENTS.md` names: its code, one
  config, its tests and its leaflet, NEVER its output. A new question ALWAYS
  gets a new dated directory.
- ALWAYS commit every experiment of a project on ONE branch, the project
  branch: a dated head named for the project, `YYYYMMDD_<project>`. It needs
  no PR and no merge. NEVER push a branch per study.
- ALWAYS run from a committed tree and push that commit to the project
  branch, by SHA, before reporting the run's result. This rule is the owner's
  standing order for that one push (WISDOM § Git); it covers no other head.
- ALWAYS make a study repeat from its commit by the commands its leaflet
  states. A run reads only the data root, its own commit, its own spool
  directory and that of another experiment on the same branch, each path
  named in its config. NEVER read a file made by hand or fetched outside a
  committed command — ALWAYS have a committed command fetch it: commit a
  small file, and keep a large one under `<spool>/<tag>/`, which then stays
  (§ Report root and spool).
- Only the result lands on the default head, by PR: a model or a report as
  its own component (`report.md` § Build). ALWAYS make it stand without the
  experiments: what it needs is copied into it, and it reads the data root,
  NEVER an experiment's spool directory. ALWAYS state in its README the model
  — what it forecasts, what it reads, the formula, how it is fitted, the file
  it saves, the call — and its report: the one command, what it writes and
  where, the checks that say the model is still good, and when it is refitted.
  The PR links the report pages that justify it.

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
it: the commit the run used and its command, the exact config (verbatim or
hashed), the window actually covered beside the one requested, universe, seed,
cost assumptions, and the caveats copied in at write time — a caveat joined
live rewrites what every archived record was said to mean.

ALWAYS save a run's data tables as `.pqt` files under `<spool>/<tag>/`
(`software` → `data.md` § Pipeline); `.pqt` holds data only. ALWAYS keep
`summary.yml` YAML — NEVER write it as Parquet or convert it to Parquet. A
page's CSV link is an export written beside the page from the `.pqt` data
tables, NEVER a saved output.

## The run log

One log, one row per run, keyed by tag: its report directory, a status word
(benchmark, refine, discard, keeper, archive) and a one-line note. ALWAYS give
every run a tag directory, iterations included. A tainted row is renamed,
never deleted. NEVER keep a prose results log beside it — ALWAYS keep the
question, result, verdict and next step in the study's `summary.yml`.

Each experiment directory carries a leaflet: the idea in one line, the signal
and the commands that repeat the study, in order. Derive it from the code's
own docstring, never from memory. An index README is one row per experiment plus a
section for what is NOT a research line — recoveries and archaeology, marked
"do not tune".

## Registered results

A project's registered-results file holds findings, NEVER studies. ALWAYS
register a finding only on the owner's request and only when its study has a
report page under the report root and the commit its record names on the
pushed project branch (§ Experiments). ALWAYS have an independent
adversarial reviewer cross-check each finding against its report and code
before it is added. ALWAYS write each finding as one short entry that a reader
understands from that file alone (`writing` § A text read alone carries its own
context), in this order: the claim, the question, the test with its data and
dates, one main number with its interval, what it measures and what it is
compared with, the reason for the outcome, what to do or not do now, the run
tag. ALWAYS state a limit that could change the outcome; every other table and
caveat stays in the report.

## Report root and spool

The report root holds results and the spool holds data; the project
`AGENTS.md` names both. ALWAYS write a study's report directory —
`index.html`, `summary.yml` and the files the page links — to `<report
root>/<tag>/`. NEVER write a report page or a `summary.yml` under the spool.
ALWAYS write everything else — data tables, the tables and forecasts a page
is built from, model files, logs, rehearsal output — under `<spool>/<tag>/`.
When the report root is missing or not writable, ALWAYS stop before the run
and tell the owner which mount is missing; NEVER fall back to the spool.
ALWAYS move a superseded report to `<report root>/retired/<tag>/`.

The spool is scratch: a later question reruns the study. ALWAYS delete only
what a command can make again. A study's `<spool>/<tag>/` is safe to delete
when ALL of these hold. A check that cannot run fails, and with the report
root missing no tag is deleted.

- The tag holds no page and no record (`find
  <spool>/<tag> -name index.html` and `find <spool>/<tag> -maxdepth 2 -name
  summary.yml` print nothing; ALWAYS move one found there to the report root
  first), and its report directory exists (`ls <report
  root>/<tag>/summary.yml`, or `<report root>/retired/<tag>/summary.yml` for
  a superseded report).
- The commit that record names is on the remote project branch: after a fetch
  (WISDOM § Git), `git branch -r --contains <sha>` prints that branch. For a
  commit on no remote branch the command prints nothing and still exits 0.
- At that commit the config names only paths § Experiments allows (`git show
  <sha>:<experiment dir>/<config>`), and the study's commands make every file
  in the tag: a tag that holds a fetched or hand-made file stays.
- Nothing uses it: `pgrep -af '<tag>'`, with the tag's first character in
  brackets (`'[2]0260922_name'`) so that the shell does not match itself, and `find <spool>/<tag> -mmin -1440
  -print -quit` print nothing, no PID file in it is live, and each other
  experiment that names it (`git grep -l '<tag>' origin/<project branch> --
  <experiments dir>`) has its final results
  in its own record.
- When a registered finding or a merged component cites the study, a rebuild
  from that commit into another tag has matched its record.

A tag with no report directory, no page or record inside it and no experiment
directory in any commit (`git log --all --oneline -1 -- <experiments
dir>/<tag>` prints nothing) is a development run's output, which `ship`
§ Work record keeps out of the spool: ALWAYS delete it once no write touched
it for 3 days (`find <spool>/<tag> -mtime -3 -print -quit` prints nothing)
and every file in it is output a command in the repo writes again. NEVER
delete a tag holding a file no command makes — a download, a hand-placed
input, an export: it fails this check and stays.
Every other tag that fails a check stays. This rule is the owner's
standing delete order for WISDOM § Shell: `find <spool>/<tag> -depth
-delete`, one named dir at a time. ALWAYS sweep every tag in the spool, not
only this session's, when a study ends or the disk is short: delete each tag
that passes, and name each tag that fails, with the check it fails, in the
reply. A handover or work record follows `ship` § Work record. One-off
drivers, caches and generated configs stay under the repo's gitignored `tmp/`
until they become runtime code; a repo-local `report/` is moved out.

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
patterns fail to parse rather than run silently; the model's tree keeps the
outcome, NEVER the experiment code.

## Two simulators

A fast approximate simulator answers which family is worth researching; the
real-path replay answers what actually happens. NEVER validate a candidate on
the fast one alone, and NEVER present synthetic-price output as standalone
evidence — real data for any return or payout claim, with the command, config,
seed, window and output directory recorded.
