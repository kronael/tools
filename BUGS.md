# BUGS

## Bundle

- **MERGE-SQUASH-BOUNDARY-MISSES-UPSTREAM-CHANGES** (MEDIUM, correctness) —
  proposal, found 2026-12-20, release audit. `skills/merge/SKILL.md` § 0b finds
  the rebase boundary by comparing each first-parent tree with the tree of
  `origin/<default head>`. When upstream changed other files before the squash
  landed, no local tree equals the head tree and the loop prints nothing. A
  fallback restricted to the paths the line touched is ambiguous, because a
  later local commit can match those paths too. **Fix:** needs an unambiguous
  boundary rule, such as a recorded squashed head or a patch-id comparison;
  not chosen. Test: a fixture repo where upstream edits another file first.

- **DISPATCH-FABLE-ROUTE-PRECEDENCE** (MEDIUM, docs) — owner decision, no
  test — skill text. `skills/dispatch/SKILL.md` § Task routing sends security
  and red-team audits to Fable at high, while § Second opinion requires a model
  family other than the author's and runs a non-code, non-security audit at
  xhigh. A security second opinion on a Fable-written artifact, and a red-team
  review of a plan, have two answers. **Options:** (a) the security route wins
  except for a Fable-written artifact, which goes to Astra; (b) the second-opinion
  rule wins. **Default if nothing is decided:** (a).

- **PY-LOG-NAME-RULE-OMITS-THE-NAME** (LOW, docs) — found 2026-12-17,
  subtraction pass. `skills/py/SKILL.md` § Logging says the binding name is
  "enforced by `py-log-name`" and never states it; the lint
  (`skills/py/lints/rules.yml`) accepts only `log`. A model with no
  instructions writes `logger = logging.getLogger(__name__)`, so the skill
  alone leads to a lint failure. **Fix:** write the rule as
  `log = logging.getLogger(__name__)`. No test — docs.

- **RECALL-AGY-DIGEST-PARSES-ALL** (LOW, performance) — found 2026-12-14,
  release audit. `recall.py` `print_agents` parses every agy transcript to
  find one parent's children, though `agy_meta` already holds the parent ids.
  **Fix:** filter paths by parent id before parsing.

- **HOOK-TESTS-DEPEND-ON-CWD** (LOW, tests) — found 2026-12-14, release audit.
  `hooks/test_stop.py` and the skill-lint test open their scripts relative to
  the working directory, and `skill_frontmatter_lint.py` resolves the
  historical `CHANGELOG.md` the same way, so a run from another directory
  fails or flags old entries. **Fix:** resolve from `pytestconfig.rootpath`
  and the linted checkout.

- **RECALL-NO-PI-SESSIONS** (LOW, coverage) — found 2026-12-13, release
  audit. `skills/recall-memories/recall.py` reads Claude, Codex and agy stores,
  not pi's JSONL sessions, so recall under pi cannot find a prior pi session.
  **Fix:** add a pi reader beside the agy one.

- **STRICT-TYPING-STATES-A-DEFAULT** (LOW, docs) — CONFIRMED 2026-11-10.
  `skills/software/strict-typing.md` § basedpyright lists
  `enableTypeIgnoreComments = false` among "only the non-default lines" with
  the comment "default true". That default is stock pyright's: basedpyright
  1.40.2 with no config already reports the error behind a `# type: ignore`,
  so the line states a default, against `py` § Build. **Fix:** drop the line,
  or mark it as needed under stock pyright only. Reproduce with
  `printf 'x: int = "wrong"  # type: ignore\n' > t.py && uvx basedpyright t.py`;
  no test — docs.

- **CODE-DATA-CHECK-RULE-READS-AS-A-STREAM-BAN** (LOW, docs) — owner decision.
  `skills/software/code.md` § Design bans a completeness or correctness check
  "inside the running loop" and wants it once, "where the data is loaded". A
  collector receives its data inside the loop, and `skills/software/data.md`
  requires a field and type check before every insert. The rule's reason
  ("re-tests what loading already knew") holds for input loaded before the
  run; the rule does not state that scope. **Options:** (a) scope the rule to
  input loaded before the run; (b) keep. **Default if nothing is decided:**
  (b). No test — docs.

- **TOOLS-PYTHON-LINT-DEBT** (LOW, config) — the bundled structural
  checks report existing violations outside lint fixtures: five predicate
  names (`hooks/agy_hook.py`, `hooks/pretool_nudge.py`, three in
  `skills/recall-memories/recall.py`), one exception name
  (`skills/create/diagram/excalidraw/scripts/upload.py`), six conditional
  `None` returns (`hooks/agy_hook.py`, `hooks/pretool_nudge.py`,
  `hooks/skill_frontmatter_lint.py` and three hook tests) and nine tuple
  assignments (`hooks/caveman.py`, `skills/recall-memories/test_recall.py`,
  seven in `skills/create/video/render/examples/`). **Fix:** rename the
  bindings and split independent assignments when those files are touched.
  Reproduce with `python3 skills/astgrep/check.py --scan hooks/
  skills/recall-memories/ skills/create/`; no test — config, the structural
  checks expose the debt.

- **MK-REPO-MAKEFILES-KEEP-HELP-TARGETS** (LOW, docs) — owner decision.
  `skills/mk/SKILL.md` § No help target bans a `help` target,
  `.DEFAULT_GOAL := help` and `##` descriptions, and this repo's own
  `Makefile:52` and `hooks/Makefile:11` keep `help` targets with `@echo`
  descriptions. **Fix:** drop both targets and let `README.md` § Commands carry
  the one-line descriptions, or exempt the toolkit in the skill; no test — the
  skill text and the Makefiles.

- **FORM-SIZE-GUIDANCE-DIVERGES** (LOW, design) — needs sign-off.
  `skills/writing/page.md` asks reviewers for five font sizes at most;
  `skills/create/form.md` evaluates distinct rendered sizes against a limit
  of sixteen. The criteria are manual and use different thresholds.
  **Options:** (a) one shared threshold; (b) document different scopes.
  **Default if nothing is decided:** retain each page's review criteria.
  No test — design.

- **SYNC-SETTINGS-DECLINE-NOT-DURABLE** (MEDIUM, design, needs sign-off) —
  found 2026-12-19, bug hunt. Declining the Settings group holds only for a
  first sync as `kronael/sync/SKILL.md` § Plan & consent defines it; every
  later sync applies the always-apply set (`defaultMode`
  `bypassPermissions`, the bundle's hook events replacing the user's), and a
  user with their own `CLAUDE.md` or skills never sees the question.
  **Option:** store the answer, shared with SYNC-CDPATH-NO-OPT-OUT.

- **SYNC-CODEX-HOOKS-OVERWRITTEN** (LOW, data loss) — found 2026-12-19, bug
  hunt. The Codex bridge copies `codex-hooks.json` over `~/.codex/hooks.json`
  (`kronael/sync/reference.md` § Codex bridge), dropping hooks the user
  wired; the Claude and agy merges keep other entries. The only backup is in
  `RUN` under `/tmp` and the report never names it. **Fix:** merge by event
  as the agy step does, or name the backup in the report.

- **SYNC-CDPATH-NO-OPT-OUT** (LOW, design) — proposed. `kronael/sync`
  step 8 writes the CDPATH block on every sync (`SKILL.md` step 8,
  `reference.md` CLI tools table "always"), so a block the owner deleted
  comes back without a question. **Proposal:** skip the write when the
  first-sync answer declined CLI tools, recorded in the manifest. No test —
  design.

- **REFINE-PUBLIC-REPLIES-EXCEED-LOCAL-SCOPE** (MED, design) — proposed,
  needs sign-off. Step 5 of `skills/refine/SKILL.md:73-82` skips unless an
  open PR whose head is an ancestor of HEAD exists, and step 11
  (`:138-145`) already posts each reply through `gh-comment`'s sign-off gate.
  The gap: while such a PR is open, step 11's completion line (`:159-161`)
  needs every unfixed triaged thread replied to, so refine cannot complete
  for a local-only delivery unless the owner approves or declines the
  replies. **Proposal:** let a reply the owner declined, or a delivery the
  owner kept local, close step 11 as an outstanding thread action listed in
  the report. Keep approval gates in `gh-comment`. No new review mode,
  skill, saved plan or hook. No test — design.

- **REFINE-STEP11-REMOVES-OTHER-TASKS-WORKTREE** (MED, design) — owner
  decision. `skills/refine/SKILL.md:146-155` removes every worktree after the
  first whose HEAD is on a remote-tracking ref and whose status is clean,
  whoever made it; `skills/worktree/SKILL.md:57` says "NEVER remove another
  task's worktree". A clean checkout at a pushed commit that another session
  is about to use goes under the first rule and is protected by the second.
  **Options:** (a) step 11 removes only worktrees this run created, listing
  the rest; (b) `worktree` allows removing an integrated, clean worktree.
  **Default if nothing is decided:** step 11 as written. No test — design.

- **CODE-RUN-WRAPPER-VS-PREDICATE-PREFIX** (LOW, docs) — owner decision.
  `skills/software/code.md:14-17` names a function wrapping one external
  command `run_<command>`; `:10-13` names a predicate `is_`/`has_`/`can_`/
  `should_`. A bool-returning wrapper (one around `git diff --quiet`) is
  claimed by both and neither states precedence. The bundle's own wrappers
  follow neither: `hooks/stop.py:33` `git_run()`, `hooks/pretool_nudge.py:202`
  `format_markdown()`, `skills/astgrep/check.py` `matches()`,
  `skills/recall-memories/recall.py:899` `git()`. **Options:** (a) the
  predicate prefix wins and the body says which command runs; (b)
  `run_<command>` wins and returns the result, a predicate wraps it.
  **Default if nothing is decided:** (a). No test — docs.

- **RELEASE-FULL-DETAIL-VS-100-CHAR-BULLET** (LOW, docs) — owner decision.
  `skills/release/SKILL.md:110-111` makes every Pass B bullet one sentence of
  at most 100 characters; `:116-118` says to preserve security fixes, breaking
  changes, env renames and schema migrations "at full detail (never trim)". A
  breaking change whose migration needs two sentences cannot satisfy both.
  **Options:** (a) the preserve list is exempt from the cap; (b) the cap holds
  and the detail goes to a `### Operator note`. **Default if nothing is
  decided:** (b). No test — docs.

- **TS-BANS-MJS-BROWSE-WRITES-MJS** (LOW, duplication) — CONFIRMED at HEAD
  2026-10-10. `skills/ts/SKILL.md:23-24` bans plain JavaScript tooling
  (`.mjs`); `skills/browse/debug.md:19` has the agent write `tmp/debug.mjs`
  and run it with `node`. **Fix:** a `tmp/debug.ts` run by `bun`, or scope the
  ts rule to committed tooling. No test — duplication.

- **SOCIAL-REFS-NARRATE-HISTORY** (LOW, docs) — CONFIRMED at HEAD
  2026-10-06. `skills/create/social/references/codex-critique.md:3` frames the
  file as a "Raw adversarial pass by codex-cli 0.144.4" over an earlier draft
  of `research-social-meme.md`, whose § Where the SKILL departs from this
  research (`research-social-meme.md:196-223`) states the outcome as it stands.
  The critique is the prior-version record the wisdom file bans in permanent
  content, kept as a cold provenance file nothing reads by accident. **Fix:**
  the maintainer's call — keep it as attribution, or move it to the diary;
  no test — docs.

- **DIAGRAMS-NO-SEQUENCE-SWIMLANE-STATE** (LOW, design) — open (record only).
  `skills/diagrams/SKILL.md` (52 lines) teaches only box-and-arrow component
  layout. It carries no pattern for the three other shapes that come up
  constantly: sequence (message order and who waits), swimlane (step ownership
  and the handoffs between actors), and state (the legal transitions of one
  entity). Each needs its own ASCII template plus a one-line rule for when to
  reach for it, in the same shape as the existing layout pattern. Reproduce:
  `grep -i 'sequence\|swimlane\|state' skills/diagrams/SKILL.md` → no hits.

- **BUGS-SIGN-OFF-ENTRIES-PREDATE-OPTIONS** (LOW, docs) — owner decision, no
  test — docs. `skills/bugs/SKILL.md` § Entry format requires `**Options:**`
  and `**Default if nothing is decided:**` on every entry whose status is
  `needs sign-off`; several entries lack those fields, including
  `FORM-KEEPER-SIZE-THRESHOLD-UNENFORCEABLE`. **Options:** (a) fill the fields when its subject is
  next touched; (b) backfill them all in one pass; (c) grandfather them.
  **Default if nothing is decided:** (a).

- **SYNC-OLD-MANIFEST-KEYS** (LOW, correctness) — CONFIRMED 2026-10-05. A
  manifest the install step wrote keys `files` by bare path (`CLAUDE.md`,
  `skills/commit/SKILL.md`); § Classify and § Merge look up
  `.claude/<path>` (`kronael/sync/reference.md` § Classify). On the first
  sync over such a manifest every live-edited file reads `no-base` (43 on
  this host) instead of `edited`/`both`, and step 2 asks about each. Swap
  rewrites the manifest with prefixed keys, so it bites once per host.
  **Fix:** read both key forms in § Classify and § Merge, or rewrite the keys
  in step 0.
- **SYNC-JUNK-NAMED-KEPT-SYMLINK** (LOW, correctness) — CONFIRMED 2026-10-05.
  `keep.expand` keeps a symlink named like junk (`hooks/__pycache__`,
  `skills/.claude`); § Classify counts it `junk` and prints no `shadow`, but
  § Swap runs its shadow check on it and refuses (`kept ['hooks/__pycache__']
  shadow the source`) whenever the source tree holds that cache dir. Classify
  exits 0 and step 3 has nothing to settle. Reproduce: scratch HOME,
  `ln -s <dir> ~/.claude/hooks/__pycache__` with `hooks/__pycache__` in `SRC`.
  **Fix:** have `expand` skip junk names, so both readers agree.
- **SYNC-MANIFEST-SYMLINK-UNREPORTED** (LOW, correctness) — CONFIRMED
  2026-10-05. A symlinked `~/.claude/kronael-install-manifest.json` passes
  § Classify (it reads through the link and prints no `SYMLINK`), while § Swap
  refuses with `live ['kronael-install-manifest.json'] are symlinks (Classify:
  SYMLINK)` — citing a line Classify never printed. **Fix:** add the manifest
  to the roots § Classify checks with `os.path.islink`.

- **LANG-SKILLS-RESTATE-COLD-RUNBOOKS** (LOW, duplication) — owner decision,
  no test — duplication. Hot `SKILL.md` bodies restate rules a cold
  `software/` runbook owns: `skills/py/SKILL.md:121-123,130,132-137`
  (`strict-typing.md` one mode, `ci.md` `python -m pytest`, `testing.md`
  fixtures and doubles), `skills/go/SKILL.md:38-39,42,155,159-160`
  (`strict-typing.md` linters, `dynamic-analysis.md` `-race`, goleak,
  govulncheck), `skills/rs/SKILL.md:74-76,85,137` (`testing.md`, `cli`,
  `dynamic-analysis.md` miri). `skills/software/SKILL.md:29` says NEVER
  duplicate the runbooks into language skills; the copies are what a session
  sees without a dispatch. **Options:** (a) cut each to a pointer; (b) keep
  the hot summaries and let `software/SKILL.md:29` allow a one-line summary.
  **Default if nothing is decided:** (b).

- **SKILLS-DISAGREE-ON-MAKE-TARGETS-AND-FORMATS** (LOW, docs) — owner
  decision, no test — docs. Four canonical Make target sets:
  `skills/software/ci.md:47-48` (prepare, build, test, right, image, clean),
  `skills/mk/SKILL.md:71-78` (prepare, check, right, test, integration,
  clean), `skills/ts/SKILL.md:126-127` (prepare, check, right, test), WISDOM
  § House conventions (test, test-all, smoke); `ci.md:44` "NEVER add a
  `lint` target" vs `ops:47`, `mk:76,86`, `py:142`, `ts:126`; `ci.md:50`
  sets `PYTHONPATH` per target, `py:148` once. Log line:
  `software/observe.md:5` (`[LEVEL] key=value`) vs `software/code.md:186`
  (`INFO subsystem: message`); health: `service:12` (`/health`, `/ready`)
  vs `observe.md:12` (`/.well-known/live`); Python: `py:19` 3.13+ vs
  `strict-typing.md:43` 3.12; aliasing: `py:93-94` allows `heapq_merge` on
  a collision vs `code.md:26-28` NEVER rename; prose wrap:
  `skills/create/web/code-presentation.md:110` 90 chars vs `code.md:170` 100,
  which `rumdl` reflows. **Options:** one owner per
  fact, the rest point. **Default if nothing is decided:** `code.md` and
  WISDOM win where they speak; the rest stays until picked.

- **SKILLS-RETRY-LOOPS-VS-FAIL-LOUD** (LOW, design) — owner decision, no
  test — design. `skills/rs/SKILL.md:101-122` prescribes a `main()` loop
  that sleeps and restarts on any `Err`; `skills/software/service.md` says
  "use last available data when current unavailable"; `skills/software/data.md`
  "Retry with exponential backoff" — `software/code.md` § System changes
  retries ONLY the transient. **Options:** (a) scope each to transient
  errors; (b) state the supervised-binary exception in `rs`. **Default if
  nothing is decided:** (b).

- **SOLANA-DEPS-VERSIONS-STALE** (LOW, docs) — CONFIRMED 2026-10-10, no test
  — docs. `skills/solana/deps.md:12` calls anchor-lang 1.1.2 the newest
  release and `:22` solana-pubkey 4.3.0; the crates index lists 1.2.1
  (depending on `solana-pubkey` v3 and v4) and 4.4.0, and `:118-121` rests
  on the 1.1.2 claim. `skills/solana/layout.md:113` is "verified at cargo
  1.97.1". **Fix:** re-verify each pin against the index and the toolchain.

- **README-ROUTER-CONTRADICTS-ITSELF** (LOW, docs) — owner decision, no test
  — docs. `skills/readme/sync.md:56` puts an "Architectural Decisions"
  section in ARCHITECTURE; `skills/readme/topology.md:86` says NEVER
  record a decision there. `sync.md:24-48` and `topology.md:44-58` give two
  README section orders. `skills/release/library.md:115` wants README line 2
  "technical"; `sync.md:26-28` "a 13-year-old understands". **Options:**
  (a) topology owns layout and order, sync points; (b) sync owns. **Default
  if nothing is decided:** (a).

- **RELEASE-TAG-COLLISION-RULES-CONFLICT** (LOW, docs) — owner decision, no
  test — docs. `skills/release/SKILL.md:151-153` bumps past an existing tag,
  `:154-157` deletes and re-tags it, and `skills/merge/SKILL.md:22-24` never
  re-points a colliding tag. **Default if nothing is decided:** bump past —
  re-pointing a pushed tag is the failure.

- **SCAVENGE-OUTPUTS-CONTRADICT-BUNDLE-RULES** (LOW, design) — owner
  decision, no test — design. `skills/wisdom/scavenge.md`
  writes new skills and agents into `~/.claude/` (an install of this repo,
  WISDOM § Environment); `:66,79,178` put research and critiques under
  `<cwd>/docs/<topic>/` (`skills/readme/shape.md:161-162` bans work records
  in `docs/`); `skills/wisdom/scavenge/shapes.md` is a content-bearing agent
  skeleton (`skills/AGENTS.md` § Agent definitions forbids one). **Default if nothing is
  decided:** as written.

- **EVAL-DOGFOOD-REPORTS-ARE-WORK-RECORDS** (LOW, docs) — owner decision, no
  test — docs. `skills/eval/design/dogfood-glass.md:16,110-114` and
  `dogfood-term.md:113-116` carry dated outcomes and shortened hashes
  (`cfecd8c`, `0c16126`; WISDOM § Documentation wants them full);
  `skills/eval/novice.md` names `oracle-critique.md` files that
  `wisdom/scavenge.md` writes as
  `audit-critique.md`. **Options:** (a) move the reports to the diary; (b)
  genericise; (c) keep. **Default if nothing is decided:** (c).

- **REFINE-PY-LENS-ALLOWS-WHY-COMMENT** (LOW, docs) — owner decision, no
  test — docs. `skills/py/refine.md:52-53` keeps "one short clause only for a
  non-obvious why" — a general why comment that none of the three in-body
  exceptions in `skills/software/code.md:81-86` covers, while
  `skills/software/refine.md:42-46` hunts every comment outside them, so the
  Python lens licenses what the baseline refuses. **Options:** (a) cut
  the clause, leaving `software/refine.md` the one comment lens; (b) keep it
  as a Python allowance and say so in `code.md`. **Default if nothing is
  decided:** as written.

- **CREATE-PORTED-HERMES-TOOL-NAMES** (LOW, docs) — CONFIRMED at HEAD
  2026-10-11, no test — docs. Ported files under `skills/create/` name Hermes
  tools this harness lacks — `write_file`, `read_file`, `patch`, `terminal`,
  `browser_navigate`, `browser_vision` (`web.md:685-692,804-808`,
  `web/popular-web-designs.md:44-47,85-86`, line 13 of all 54
  `web/popular-web-designs/templates/*.md`, `diagram/excalidraw.md:31-32,36`,
  `diagram/architecture-diagram.md:47`, `web/design-md.md:133`,
  `art/pretext.md:156`, `art.md:226` (`terminal`); also
  `skills/humanize/SKILL.md:38,94,108`) — and a
  `generative-widgets` skill (`popular-web-designs.md:42,85` and the
  templates) the bundle does not ship. **Options:** (a) one line in
  `create/SKILL.md` § Rules mapping the Hermes names to Read, Write, Edit,
  Bash and the `browse` skill; (b) rewrite each ported file. **Default if
  nothing is decided:** as written.

- **CREATE-DEAD-POINTERS** (LOW, docs) — CONFIRMED at HEAD 2026-10-11, no
  test — docs. House file: `skills/create/divergence.md:54` names `tmp/inspiration.py`,
  which exists neither in the repo (`find` over the tree) nor in an install. Ported
  files: `art/ascii-video/README.md:278` → `design-patterns.md` (absent; the
  patterns are in `references/scenes.md`); `art/p5js/README.md:40`,
  `art/p5js/scripts/setup.sh:3`, `video/manim/README.md:22` →
  `skills/creative/...` (the upstream layout); `art/ascii-video.md:69` →
  `composition.md § Adaptive Tonemap` (the heading is "The `tonemap()`
  Function"); `art/pretext.md:39-40` names `ascii-art`, `ascii-video` and
  `p5js` as skills (now `art.md`, `art/ascii-video.md`, `art/p5js.md`);
  `video/render/examples/README.md:25` cites a Lottie row `video/render.md`
  lacks. **Fix:** the house file names the project that holds the implementation
  or drops the pointer; the ported files are the owner's call per
  `software/credits.md`.

- **CREATE-PORTED-TREES-RESTATE-THEMSELVES** (LOW, duplication) — owner
  decision, no test — duplication. Each ported mode file restates rules its
  own `references/` and `README.md` carry. manim: monospace-only font in 4
  files, opacity layering 1.0/0.4/0.15 in 4, `buff >= 0.5` in 5, raw-string
  LaTeX in 4, `self.wait()` in 6, the timing table, palette, quality presets
  and stitch command in 2-3 each. ascii-video: the ffmpeg `stderr=PIPE`
  deadlock in 5, font cell height in 4, `tonemap()` in 6, and `README.md`
  repeating the mode table, pipeline and catalogs. p5js: seeded randomness,
  FES off, HSB, `fbm`, `createGraphics`, WebGL gotchas, key bindings,
  `noLoop()` capture and fxhash each in the mode file and 1-3 references,
  plus two SVG Export sections in `references/export-pipeline.md:330-361,491-519`
  pinning `p5.js-svg` 1.5.1 and 1.6.0. pretext: real-prose, prepare-once and
  pin-the-version each 2-3 times inside `art/pretext.md`. excalidraw: the
  `label` warning in 4 places. design-md: the anatomy example against
  `templates/starter.md`. popular-web-designs: the Hermes block at line 13 of
  all 54 templates, and the three-mode decision table in `web.md:22-36`,
  `popular-web-designs.md:27-35` and `design-md.md:34-37`. `web.md` against
  itself: self-contained HTML 4 times, verification 3, "2-3 variants" at
  `:646` against "at least three options" at `:326-346`. **Options:** (a)
  keep — a reference file loads alone, so a restatement there is what its
  reader sees; (b) cut the mode files to pointers. **Default if nothing is
  decided:** (a).

- **SQUASH-MAPPING-SHORT-SHAS-AND-WIDTH** (LOW, docs) — open (record only),
  no test — docs. The mapping example in `skills/squash/SKILL.md:59-76`
  shows 6-character SHAs (`abc111`) against WISDOM's full-hash rule and the
  skill's own "A full SHA goes on a line of its own" (`:56-57`); and `:54`
  promises a 40-column read while a block line is `1. ` plus a subject of up
  to 72 characters, 75 columns. **Fix:** full SHAs on their own lines in the
  example; state that the subject line may wrap, or drop the 40-column claim.

- **REFACTOR-MANIFEST-UNCHECKED** (LOW, docs) — open (record only), no test
  — docs. `skills/software/refactor-stack.md:324-327` requires a port's
  manifest to account for every source file, but nothing diffs its rows
  against `git ls-tree -r --name-only <source SHA>`, so a file missing from
  both the manifest and the port passes. The `software/SKILL.md:26` row for
  `refactor-stack.md` does not name the manifest, and the port row (`:27`)
  routes to `credits.md`, so a port request does not reach it. **Fix:** add
  the `ls-tree` diff to the manifest bullet and "port manifest" to a row.

- **TESTING-VS-REFACTOR-COMMIT-CADENCE** (LOW, docs) — open (record only), no
  test — docs. `skills/software/testing.md:34-36` runs the full `make test`
  tier "once before the commit"; `skills/software/refactor-stack.md:113-114`
  commits after every edit, which makes that a full run per edit. **Fix:**
  scope one of the two — e.g. refactor-stack commits on the focused run and
  runs the full tier per pushed layer.

- **SYNC-SETTINGS-NEEDS-JQ** (MED, bug) — CONFIRMED 2026-10-22, reconfirmed
  2026-12-04, no test — docs. `kronael/sync/reference.md` § Settings merges the
  always-apply set and lists the differing keys with `jq`, and § External tool
  commands never installs `jq`. On a host without it the merge exits 127
  (`jq: command not found`) and its redirect leaves an empty
  `~/.claude/settings.json.new`; `settings.json` stays unchanged, or ends as `{}`
  when it was absent. § Settings runs in step 5 and the Core tools install in
  step 7, so adding `jq` to Core still fails on a first sync. **Fix:** write the
  merge, the differing-key list and the `~/.claude.json` pin in `python3`, which
  the sync already needs.

- **PY-RECORD-ROW-KEEPS-SMALLINT-INT** (MED, docs) — owner decision. Three
  rules are jointly unsatisfiable: `skills/py/SKILL.md:91` builds a record from
  its own SQL row as `Record(**row)`; `skills/sql/SKILL.md:43` stores a closed
  set as `SMALLINT` behind an `IntEnum` and passes the enum;
  `skills/py/SKILL.md:32` compares enum members with `is`. A dataclass does not
  coerce, so the field holds the row's `int`: for `Record(**{'status': 1})`,
  `r.status is Status.DONE` is `False` while `== Status.DONE` is `True`
  (`python3 -c` over a two-line `IntEnum` and a frozen dataclass). No rule names
  the place where the int becomes the enum. **Options:** (a) the db function
  that runs the SELECT converts each enum column before the record:
  `Record(**row | {'status': Status(row['status'])})`; (b) the record converts
  in `__post_init__` (`object.__setattr__` on a frozen dataclass); (c) the
  project's one codec (`from_dict`) takes own rows too and the `Record(**row)`
  rule goes. **Default if nothing is decided:** as written; a reader compares an
  enum column from a row with `==` until the owner picks. No test — docs.

- **RELEASE-COLLISION-CHECK-READS-LOCAL-TAGS** (MED, docs) — CONFIRMED at HEAD
  2026-10-16. `skills/release/SKILL.md` step 6 calls a version taken when
  `git rev-parse -q --verify vX.Y.Z` succeeds, which reads local tags only, and
  no step fetches `origin` first (WISDOM § Git: read the remote through its
  tracking refs after `git fetch origin`). A release cut on a line that has not
  fetched mints a version another host already published: a session tagged
  `v0.4.42` locally while `origin` carried `v0.4.42` through `v0.4.48` on 56
  commits past the shared `v0.4.41`. The AGENTS.md § Release leak scan runs
  over `<last tag>..HEAD`, which the same stale view misreads.
  **Fix:** step 1 fetches `origin` (SSH, else `rif -g
  '+refs/heads/*:refs/remotes/origin/*'`, whose default tag auto-follow also
  brings the remote's tags) and checks `git ls-remote --tags` for the version
  before step 6; a line behind `origin/<default head>` stops for `merge`
  before the version bump. No test — docs.

- **HOOKS-UPSTREAM-REDESIGN-HELD-BACK** (MED, design) — owner decision. Upstream
  v0.4.42–v0.4.48 rebuilt the hook layer: `hooks/lib/reminder.py` emits one XML
  pointer shape, `hooks/lib/kvs.py` and the `kvs` tool hold session memory,
  `hooks/style_nudge.py` measures each reply against the caveman budget and
  escalates, `local.py`, `reclaude.py` and `post_tool_nudge.sh` are gone, and
  `gh_text_lint.command_decision` asks before a review submit with a PR cap of
  1800 (`skills/pr-draft`, `skills/gh-comment` follow). This line keeps the
  v0.4.41 hooks, wiring, gate and skills on the owner's word that the caveman
  style and its hooks stay as refined here; the merge commit names every path.
  The redesign lives at `origin/master` 3f4c9be77383943d79eaea51c3bff4858a431807.
  This line has no reply-budget hook for a plain reply
  (CAVEMAN-BUDGET-HAS-NO-HOOK). Of the redesign, this line has kvs for
  `stop.py` alone, through its own `hooks/lib/kvs.py`; every other hook keeps
  its `lib/state.py` stamps in `~/.claude/state`, so the hooks hold state in
  two places.
  **Options:** (a) adopt the rest of the redesign (kvs for the other hooks,
  `lib/reminder.py`, the escalation levels); (b) stay on the v0.4.41 hooks.
  **Default if nothing is decided:** (b). No test — design.

- **WRITING-STE-RULES-DUPLICATE-CAVEMAN** (LOW, docs) — owner decision.
  `skills/writing/SKILL.md` § Language (upstream) and
  `skills/caveman/SKILL.md` § Language both carry ASD-STE100 rules: writing
  the full set, caveman a six-line chat form that points at writing for
  documents. Two copies drift. The owner keeps the rules in the `caveman`
  skill. **Options:** (a) `writing` points at
  caveman again; (b) caveman points at `writing`. **Default if nothing is
  decided:** both stand. No test — docs.

- **SYNC-COMMANDS-DIR-SHIPS-EMPTY** (LOW, design) — owner decision. The bundle
  ships no slash command, and `kronael/sync` owns `~/.claude/commands/` all the
  same: § Swap builds an empty `commands/` and copies the keep-list entries
  into it. **Options:** (a) drop `commands` from `keep.DIRS` and the swap
  `PATHS`. `~/.claude/commands/` is then the user's own and sync never
  reads it. Cost: a `.keep` line under `commands/` turns into `BADKEEP`, and an
  install that still has `commands/caveman.md` keeps that file (the `caveman`
  skill wins the `/caveman` name). (b) stay. **Default if nothing is
  decided:** (b). No test — design.

- **GH-COMMENT-GIST-DELETER-CANNOT-DELETE** (LOW, docs) — owner decision.
  `skills/gh-comment/share.md:10-11` suggests "whoever merges #499 deletes this
  gist" as the deletion owner, but only the account that created a gist can
  delete it, so a merger who is not that account cannot run the
  `gh gist delete <id>` the same line requires. **Options:** (a) name the gist's
  creator as the one who deletes it once the PR merges; (b) keep. The owner
  decides the wording. **Default if nothing is decided:** (b). No test — docs.

- **WORKTREE-CHERRY-PICK-BAN-VS-SQUASH-STEP-5** (HIGH, duplication) — needs
  sign-off. `skills/worktree/SKILL.md:27` bans `git cherry-pick` of a worktree
  sub's commits ("on linked worktrees it silently empties the commit and slips
  HEAD"); `skills/squash/SKILL.md:107-116` § 5 prescribes cherry-picking onto
  a fresh linked worktree, and `:117` runs `git worktree remove --force
  .squash` without the checks `worktree` § Removing a worktree requires. The
  git behaviour behind the ban is untested. **Options:** (a) the ban holds:
  cut `squash` § 5; (b) it does not: cut `worktree:27-28`; either way
  `squash:117` points at `worktree` § Removing a worktree. **Default if
  nothing is decided:** both stand; `worktree` wins for a sub's commits. No
  test — docs.

- **WORKTREE-SKILL-VS-ENTERWORKTREE** (HIGH, duplication) — needs sign-off.
  `skills/worktree/SKILL.md:13-14,51,54` says NEVER `isolation: "worktree"`
  (it creates a local branch) and ALWAYS a hand-made detached
  `<repo-root>/.<name>`; WISDOM (`skills/global/SKILL.md:89-92`) sanctions the
  branch the harness's `EnterWorktree` attaches in `.claude/worktrees/<name>`.
  The owning skill never names `EnterWorktree`. **Options:** (a) `worktree`
  states the one accepted mechanism and location, `EnterWorktree` included,
  and WISDOM keeps the detached-HEAD rule plus a pointer; (b) keep both.
  **Default if nothing is decided:** (b). No test — docs.

- **FABLE-AUDIT-ONLY-VS-SAFEGUARD-RELAUNCH** (MEDIUM, drift) — needs sign-off.
  `skills/dispatch/SKILL.md` § Task routing says Fable runs ONLY Audit on
  Claude; `skills/claude/SKILL.md` § 4 says a worker stopped by safeguards
  ALWAYS relaunches on Fable, whatever its task. **Options:** (a) dispatch
  names the safeguard relaunch as the one exception; (b) the relaunch keeps
  the task's model. **Default if nothing is decided:** (a). No test — docs.

- **BUGS-COMPONENT-PLACEMENT-VS-ROOT-FILE** (HIGH, docs) — needs sign-off.
  `skills/bugs/SKILL.md:26-29` and WISDOM (`skills/global/SKILL.md:65`) put an
  entry in the owning component's `BUGS.md`, NEVER the root; this repo has one
  (`git ls-files '*BUGS.md'` → `BUGS.md`) with component sections, and root
  `AGENTS.md` states no override. **Options:** (a) split this file by
  component; (b) one override line in root `AGENTS.md`. **Default if nothing
  is decided:** this file keeps its sections. No test — docs.

- **WISDOM-RECURSIVE-RM-BAN-VS-SH-TRAP** (MED, duplication) — needs sign-off.
  WISDOM § Shell (`skills/global/SKILL.md:152-154`) bans recursive removal "or
  a wrapper"; `skills/sh/SKILL.md:14` mandates `trap 'rm -rf -- "$tmp"' EXIT`,
  and `skills/software/ci.md:27-29` and `skills/software/docker.md:20` teach
  `rm -rf` in clean targets and image layers. **Options:** (a) WISDOM scopes
  the ban to commands the agent runs, as the hook and the `deny` rules do;
  (b) keep. **Default if nothing is decided:** (b). No test — docs.

- **SKILL-LISTING-OVER-WHOLE-BUDGET** (MED, config) — needs sign-off.
  `skills/AGENTS.md` § Flat skills vs router skills gives the whole listing 1%
  of the window, 8,000 chars at 200k; `description` + `when_to_use` summed
  over `skills/*/SKILL.md` is about 21,800 chars, and the lint checks only the
  1,536 per entry. The 1% figure is the file's, not measured. **Options:**
  (a) the lint reports the sum against a stated window; (b) the paragraph
  names the window the bundle targets (40,000 at 1M). **Default if nothing is
  decided:** neither. No test — config.

- **SOLVE-SCAN-MISSES-PLUGIN-SKILLS** (MED, docs) — needs sign-off.
  `skills/solve/SKILL.md:3` promises "every skill's frontmatter"; the loop at
  `:42` reads `~/.claude/skills/*/` and `$PWD/.claude/skills/*/` only, while
  org overlays and `kronael:sync` install as plugins under
  `~/.claude/plugins/cache/` (`ARCHITECTURE.md` § Org overlays). **Options:**
  (a) add the plugin cache glob to the loop; (b) the description says
  "installed and project skills". **Default if nothing is decided:** as is.
  No test — docs.

- **RELEASE-GH-RELEASE-CREATE-ASK-VS-BAN** (LOW, config) — needs sign-off.
  `skills/release/SKILL.md:130-131` bans a GitHub release object (`gh release
  create`); WISDOM (`skills/global/SKILL.md:119-121`) lists `gh release
  create` among the operations a permission prompt approves, and
  `settings-recommended.json:32` keeps its `ask` rule. **Options:** (a) WISDOM
  drops it from the list and the `ask` entry goes; (b) keep both. **Default
  if nothing is decided:** (b). No test — config.

- **AGENTS-SONNET-PINS-FULL-MODEL-ID** (LOW, config) — needs sign-off.
  `agents/sonnet.md:3` has `model: claude-sonnet-5-6`; `fable.md`, `opus.md`,
  `haiku.md` and `spec.md` use aliases, and no instruction file says why.
  **Options:** (a) `model: sonnet`; (b) one line in `skills/AGENTS.md` §
  Agent definitions saying why it is pinned. **Default if nothing is
  decided:** as is. No test — config.

- **TWEET-ROBOT-VS-WISDOM-NOWHERE-ELSE** (LOW, docs) — needs sign-off.
  `skills/tweet/SKILL.md:88-89` opens the first tweet with `🤖 ` citing WISDOM
  § Git; WISDOM (`skills/global/SKILL.md:80-81`) puts the robot on GitHub text
  "and the robot nowhere else". **Options:** (a) WISDOM scopes "nowhere else"
  to GitHub in its own sentence; (b) `tweet` drops the citation and owns the
  rule. **Default if nothing is decided:** as is. No test — docs.

- **COMPACT-MEMORIES-ONE-VALUE-ARGUMENT** (LOW, design) — proposed, needs
  sign-off. `skills/compact-memories/SKILL.md:6` requires a first argument
  whose only value here is `diary` (`:16-17`). Dropping it changes a
  contract: the Stop hook emits `/compact-memories diary <level> <period>`
  (`hooks/stop.py:190`, pinned by `hooks/test_stop.py:483,501`,
  `hooks/ARCHITECTURE.md` § stop.py), and the arizuko build adds an
  `episodes` lens. **Options:** (a) drop `diary` from the hint, the sentence,
  the hook message, its tests and docs together; (b) keep. **Default if
  nothing is decided:** (b). No test — design.

- **SKILLS-CANDIDATE-CUTS-AWAIT-SUBTRACTION** (LOW, duplication) — needs
  sign-off; each waits for `wisdom` § The subtraction test.
  `skills/commit/SKILL.md:70-72`: "NEVER commit if unrelated dirty files
  exist" guards nothing under `-- file1 file2` (`:68`) and meets "Ignore other
  agents' uncommitted changes"; `:72` (worktree ownership) is not a commit
  rule. `skills/ops/SKILL.md:37-39`: one EWMA rule about metric code under its
  own `## Anti-Patterns` in the deploy skill (move to `software/observe.md`,
  unread, or cut). `skills/recall-memories/SKILL.md:103,111` and `layout.md:20`
  read `<repo root>/.diary/`, which `skills/diary/SKILL.md:31` and root
  `AGENTS.md` ban; whether any repo still tracks one is not checkable here.
  "Read the sub's diff, not its report" sits in WISDOM § Agents, `worktree`
  § Trust the diff, not the report, `claude` § 4, `codex`, `dispatch` and
  `refine`; candidates are the `worktree` section and refine's bullet.
  `skills/improve/SKILL.md` § Minimality restates `software/code.md` and
  harness defaults. **Options:** (a) measure and cut what the test clears;
  (b) keep. **Default if nothing is decided:** (b). No test — duplication.

- **SYNC-RETIRED-NEEDS-GIT-HISTORY** (LOW, sync) — CONFIRMED 2026-12-04.
  `kronael/sync/reference.md` § Classify `retired()` counts a path the source
  lacks as retired only when `git log --find-object` finds its live bytes, so
  a source without `.git` (a `CLAUDE_PLUGIN_ROOT` snapshot) classifies every
  unedited dropped file `only-live` and step 3 asks about each. The manifest
  already holds each file's install sha. **Fix:** also count such a path
  whose live sha equals its manifest `source_sha256`. Reproduce by running
  § Classify with `SRC` set to a copy of the tree without `.git`; no test.

- **SYNC-SWAP-INSTALLS-UNTRACKED-FILES** (LOW, correctness) — owner decision,
  CONFIRMED 2026-12-13. `kronael/sync/reference.md` § Swap builds the bundle
  with `tar` over the source working tree, and § Classify reads the same
  files as source, so an untracked file under `skills/`, `agents/`, `hooks/`
  or `output-styles/` is installed and listed in the manifest unless its name
  is one of the four excludes. A mutation run leaves `hooks/mutants/`
  (`skills/software/dynamic-analysis.md`); a sync from that tree installs it,
  and a later sync from a clean tree prints `only-live hooks/mutants`.
  **Options:** (a) add `mutants` to `JUNK` and to the `tar` excludes; (b)
  have § Swap copy and § Classify read only the paths of `git -C "$SRC"
  ls-files -co --exclude-standard` when `SRC` is a git tree, and ignore
  `mutants/` in `.gitignore`. **Default if nothing is decided:** as written.
  Reproduce: `mkdir hooks/mutants && touch hooks/mutants/x` in a clone, run
  § Swap with a scratch `HOME`, read the manifest; no test.

- **RESEARCH-REFINE-LENS-OVERFLAGS** (LOW, docs) — CONFIRMED 2026-12-04,
  left open by refine's three-round cap. `skills/research/refine.md` flags
  compliant work: a counted heading (`report.md` § Figures inside a table
  asks for one) whose count is computed, not stored in `summary.yml`; a
  strategy's Sharpe for lacking a forecast loss (`method.md` § Scoring rules
  covers forecasts); a generated config written under the repo's `tmp/`
  (`layout.md` § Report root and spool allows it). Its PR search returns
  states without the PR that links the report, its heading regex drops a
  heading whose text sits in a child element, and its score bullet restates
  `method.md` wording. **Fix:** scope each hunt to the rule it cites and
  recompute counts at the stated scope. No test — docs.

- **WISDOM-SYNONYMS-VS-ROUTER-NO-SYNONYMS** (LOW, docs) — owner decision.
  `skills/wisdom/SKILL.md` § SKILL.md frontmatter packs `when_to_use` with
  "error messages, symptom words, tool/library names, synonyms";
  `skills/AGENTS.md` § Router anatomy wants a router's field "trimmed … no
  synonyms", and § Flat skills vs router skills says the field "is NOT free —
  trim it too". **Options:** (a) `wisdom` drops "synonyms" and points at
  § Router anatomy; (b) `AGENTS.md` says "no synonyms" holds for routers only.
  **Default if nothing is decided:** as written. No test — docs.

## Codex bridge

- **CODEX-STATUSLINE-PARITY-LIMITS** (LOW, config) — deliberate limit,
  no test — config. `codex/config.toml:19` selects the closest native fields
  to `hooks/statusline.py:27-38`: model, context used and weekly quota.
  Codex CLI 0.162.1 shows quota remaining, without reset times or Claude's compact
  model names, labels and separators. Its status line accepts built-in identifiers,
  with no command renderer for the shared Python logic. Codex CLI 0.174.0's
  schema adds `tui.status_line_provider`, which names an MCP server and tool as
  the provider; `codex features list` shows `tui_extensions_statusline` as
  `experimental` and off. Owner decision, no test. **Options:** (a) keep the
  native items and use `/status` for reset times; (b) render the bundle's
  format through an MCP status-line provider once the feature is stable, which
  needs a registered MCP server. **Default if nothing is decided:** (a).
  Sources: [config reference](https://developers.openai.com/codex/config-reference#tui-status_line),
  [schema](https://developers.openai.com/codex/config-schema.json),
  [built-in items](https://developers.openai.com/codex/cli/slash-commands#configure-footer-items-with-statusline).

- **CODEX-SKILL-SIGIL-AT-VS-DOLLAR** (LOW, docs) — owner decision, no test —
  docs. Codex's own skill instructions say a user names a skill "with
  `$SkillName` or plain text" (the `codex` 0.162.0 binary's prompt text),
  and `plugins/kronael/.codex-plugin/plugin.json` `defaultPrompt` uses
  `$kronael-sync`; the bundle writes `@skill-name` everywhere else
  (`README.md`, `AGENTS.md`, `ARCHITECTURE.md`, `kronael/sync/reference.md`
  § Codex bridge, `hooks/README.md`, `hooks/ARCHITECTURE.md`) and
  `hooks/codex_hook.py:124` rewrites `/skill` to `@skill`. Both forms loaded
  the `refine` skill in an ephemeral Codex session on 2026-10-10, so `@` works
  through the plain-text path. **Options:** (a) switch the docs, the rewrite
  and `hooks/test_codex_hook.py:91` to `$`; (b) keep `@`. **Default if nothing
  is decided:** (b).

## Hooks

- **STOP-AWAY-READS-A-CLAUDE-TASK-LIST-IN-ANY-HARNESS** (LOW, design) —
  found 2026-12-23, release audit. `hooks/stop.py` `open_tasks` reads the
  `~/.claude/tasks/` directory `CLAUDE_CODE_TASK_LIST_ID` names whatever the
  harness. A Codex, agy or pi session started with that variable exported, an
  aged prompt and a pending task in that list gets the away block naming
  Claude's tasks. **Options:** (a) honor the variable only on a Claude Code
  payload; (b) keep. **Default if nothing is decided:** (b). No test — design.

- **STOP-AWAY-NOTIFICATION-TEST-PASSES-ON-A-RESET** (LOW, tests) — found
  2026-12-23, release audit. `hooks/test_stop.py`
  `test_a_turn_nobody_typed_does_not_reset_the_away_blocks` ends on silence,
  which an exhausted counter and a freshly reset prompt time both produce: a
  `prompt_nudge.py` that resets on every prompt still passes all four cases.
  **Fix:** assert the stored `<prompt time> <blocks>` is unchanged after the
  untyped prompt.

- **HOOK-TEST-MATCHER-DIFFERS-FROM-HOOK** (MEDIUM, tests) — proposal, found
  2026-12-20, release audit. `hooks/test_pretool_nudge.py` `rule_matches` models
  Claude Code's permission matcher, where a trailing ` *` also matches the bare
  command, for every rule. `pretool_nudge.py` `rule_matches` (`:432`) applies
  that only to a rule with exactly one `*`; `show * page *` needs the trailing
  word. A green test does not pin the hook's ask/deny decision. **Fix:** have
  the tests call the hook's `rule_matches` on the shipped settings; not chosen.
  Test: a rule with two wildcards and a command without the trailing part.

- **PI-COMPACT-TEXT-MISSES-OVERFLOW-RETRY** (LOW, timing) — found 2026-12-19,
  release audit. `hooks/pi-claude-hooks/extensions/claude-hooks.ts` queues the
  compact `SessionStart` text for `before_agent_start`; pi's automatic
  compaction retries inside the running turn, so that retry runs without the
  text and the next prompt gets it. **Fix:** deliver the text on the retry.

- **HOOKS-CI-SKIPS-PI-TEST** (LOW, tests) — found 2026-12-19. CI runs
  `make -C hooks test`, which runs pytest only, so
  `hooks/pi-claude-hooks/test/*.test.ts` run only by hand
  (`node --test 'test/**/*.test.ts'`). **Fix:** add the node run to the target
  once CI has node.

- **AGY-HOOK-USES-EVENT-CWD** (LOW, correctness) — found 2026-12-13, release
  audit. `hooks/agy_hook.py` `normalize` takes the event's directory, and
  `skills/recall-memories/recall.py` gives every agy call the first workspace
  URI. agy sends `run_command.args.Cwd`, so a command in a second checkout gets
  the first checkout's project context and is recalled under it. **Fix:** use
  the command's `Cwd` in both. Test: two checkouts, one command in each.

- **AGY-NO-COMPACTION-HOOK** (LOW, design) — open (record only), no test —
  design. The Antigravity CLI 1.5.25 hook event list has no compaction
  event. `hooks/agy_hook.py:143-155` calls `local.py` on the prompt path,
  where the session stamp allows one injection. The bridge cannot refresh
  `LOCAL.md` or inject `RECLAUDE.md` at compaction. **Fix:** wire a compaction
  event if Antigravity exposes one.

- **AGY-STARTUP-AGENTS-DUPLICATION** (LOW, duplication) — open (record only),
  no test — duplication. `hooks/pretool_nudge.py:588-629` scans the starting
  repository for agy so a `CLAUDE.md`-only repository gets its rules.
  When agy loads a repository's `AGENTS.md` itself, the hook can inject
  the same file once more. **Fix:** skip the startup file only if agy
  already loaded it. The duplicate at runtime is unverified.

- **RULES-LOADER-SHELL-PARSE-LIMITS** (LOW, deliberate limit) — `hooks/pretool_nudge.py`
  `shell_dirs` reads `cd` and `git -C` targets with a small tokenizer, not a shell parser. It
  misses `if cd /repo; then`, `{ cd /repo; }`, `sudo -n git -C /repo`, keeps a `cd` inside a
  pipeline or background job for later relative targets, and can read a comment or a second
  heredoc body as a command. The worst outcome is a missed or an extra rules injection; the call
  itself is never blocked. No test — deliberate limit.
- **RULES-LOADER-CACHE-RACE** (LOW, deliberate limit) — `load_repo_rules` checks and appends the
  session cache in two steps, so concurrent tool calls can inject the same rules twice. No test —
  deliberate limit.
- **CAVEMAN-HOOK-NOT-RUN-IN-A-LIVE-SESSION** (MED, hooks) — needs the owner's
  trial. `hooks/caveman.py` denies a brief-mode `SendUserMessage` over
  the caveman ceiling, and `test_caveman.py` covers the script. No
  brief-mode session has run it. Measured on Claude Code 2.1.330 from the
  `init` tool list of `claude -p --output-format stream-json`: 33 tools and no
  `SendUserMessage` with nothing set and with `--brief`; 34 tools with
  `SendUserMessage` under `CLAUDE_CODE_BRIEF=1`, in the process environment
  or in the settings `env`. The bundle reads the entitlement, for `--brief`
  and for `"defaultView": "chat"` alike, as that variable or the
  `tengu_kairos_brief` gate, so this account has no gate and the variable is
  the switch; `settings-recommended.json` sets it. The run was headless: an
  interactive start is read from the bundle, where the same variable sets the
  chat view. Three facts are read from the bundle
  and not observed: PreToolUse hooks run for `SendUserMessage`; the chat
  view hides a denied message; an `updatedInput` answer replaces the delivered
  message, so the user does not read the `override with <key>` line. Two more are
  the model's to show: its next message fits or resends under the key, and it
  copies the `override with <key>` line exactly.
  **Check:** start a session with the variable set, ask for a long
  explanation, and read the transcript: the over-long `SendUserMessage` call carries the denial and its
  key, and the next call fits or opens with the key line. Then ask for a reply that needs the length: the
  resend opens with `override with <key>` and the chat view shows the message
  without that line. **Options:** (a) keep the wiring after a passed trial; (b)
  remove `caveman.py`, its test and its `settings-recommended.json`
  entry.
  **Default if nothing is decided:** the wiring stays; a session without the
  `SendUserMessage` tool never runs it.

- **BRIEF-MODE-EMPTIES-A-HEADLESS-RESULT** (MED, config) — not measured: the
  run needs a login the agent shell does not have. `settings-recommended.json`
  sets `CLAUDE_CODE_BRIEF` for every run that reads the user settings, a
  headless one included: the `init` tool list of `claude -p` under such a
  settings file holds `SendUserMessage`. By a reading of the Claude Code
  2.1.330 bundle, a brief-mode reply goes through that tool and `-p` builds
  `result` from assistant text, so a script that reads `result` can get an
  empty string.
  `--settings '{"env":{"CLAUDE_CODE_BRIEF":"0"}}'` removes the tool for one
  run (measured the same way), and `skills/claude/SKILL.md` § 3 passes it.
  `ship` reads `result` from `claude -p` and does not pass it. **Check:**
  with the variable in `~/.claude/settings.json`, run `claude -p 'Reply ok.'
  --output-format json` from a logged-in shell and read `result`.
  **Options:** (a) `ship` passes the same `--settings` argument; (b) remove
  the variable from `settings-recommended.json` and start brief sessions with
  `CLAUDE_CODE_BRIEF=1 claude`. **Default if nothing is decided:** the
  variable stays.

- **CAVEMAN-CHECK-SKIPS-BRIEF-REPLIES** (LOW, skills) — CONFIRMED 2026-11-23.
  `skills/caveman/check.py` counts the last text block of a turn as the reply
  and reads no `SendUserMessage` call, so it measures the hidden text of a
  brief-mode session and not what the user read. **Fix:** count each
  delivered `SendUserMessage` message as a reply when a turn holds one. No
  test yet.

- **CAVEMAN-CHECK-COUNTS-MID-TURN-HOOK-LINES** (LOW, skills) — found
  2026-11-29. `check.py` counts every UserPromptSubmit hook attachment but
  counts a prompt only for a user record that is not a tool result. A message
  sent mid-turn arrives after a tool result or a queue operation, so the
  report reads "hook line on 20 of 4 prompts" on a recent transcript (14 of
  the 21 attachments followed a `tool_result`). **Fix:** count a prompt for
  each queued message too, or count hook lines only beside counted prompts.
  Test: a transcript with one queued message reports 1 of 1.

- **CAVEMAN-KEY-SPENT-TWICE-BY-PARALLEL-CALLS** (LOW, hooks) — CONFIRMED
  2026-11-23. `hooks/caveman.py` reads and removes the key stamp without a
  lock. Two `SendUserMessage` calls of one session that run at once can both
  read one key: the first passes, the second removes a stamp a later denial
  wrote and passes too. **Fix:** take the stamp with an atomic rename before
  reading it. No test yet.

- **HOOKS-CI-COVERAGE-GAPS** (MED, ops) — `.github/workflows/test-hooks.yml`
  runs the hooks tests on Python 3.12 only, while the hooks claim 3.9 support;
  a 3.11+ regex reached master before deca986 unseen. Under 3.9 the suite
  passes: `uvx --python 3.9 --with pyyaml pytest -q` over `TEST_FILES`. Its
  push triggers omit `skills/caveman/**`, `output-styles/**` and
  `codex/AGENTS.md`, which the hooks tests read, so a change there runs
  nothing, and name `kronael/sync/**`, which no hooks test reads. No workflow runs
  `skills/caveman/test_check.py`. The
  token lacks `workflow` scope, so the
  workflow file cannot be pushed; no test — ops. **Fix:** add a 3.9 matrix
  entry, the three trigger paths, and a `uvx pytest -q
  skills/caveman/test_check.py` step, and drop `kronael/sync/**` from
  `Makefile`'s `test-hooks` line. Status: open (record only).

- **HOOKS-MUTATION-RUN-HAS-NO-PYPROJECT** (LOW, config) — CONFIRMED 2026-11-13.
  `skills/software/mut_changed.py` exits 2 with `no pyproject.toml` when run
  from `hooks/`: the hooks tests take their root from `hooks/pytest.ini`, and
  no `[tool.mutmut]` names the hook scripts as `source_paths`. `refine` →
  `diff.md` § Mutation run on changed core logic requires that run for a
  changed hook, so it cannot pass there. **Fix:** add `hooks/pyproject.toml`
  with `[tool.mutmut]` `source_paths` and `also_copy` (`lib`, `pytest.ini`),
  and take the tests that read `pytestconfig.rootpath` out of the mutation
  run, because `mutants/` moves that root. Reproduce with
  `cd hooks && python3 ../skills/software/mut_changed.py origin/master`; no
  test — config.

- **WISDOM-NUDGE-FOLLOWS-NAMES** (LOW, design) — deliberate limit. The
  `/wisdom` nudge in `hooks/pretool_nudge.py` keys on a file name (`SKILL.md`,
  `CLAUDE.md`, `AGENTS.md`) or a `skills` path component. `.claude/rules/*.md`,
  `CLAUDE.local.md` and a shell command run from inside a skill directory
  (`sed -i ... notes.md`) get no nudge; WISDOM § Environment states the rule
  for every instruction file. No test — design.

- **PERMISSION-PROMPT-HIDES-A-FILE-BODY** (LOW, design) — needs sign-off.
  The prompt `hooks/pretool_nudge.py:270` raises for an approving review or a
  PR merge shows the command and a fixed reason. A body passed by file
  (`--body-file`, `--input`) is not in it, so the user approves text the
  prompt never showed; WISDOM § Git requires the payload only in a request
  the agent writes. **Options:** (a) the hook reads the body file into the
  prompt reason; (b) keep. **Default if nothing is decided:** (b). No test —
  design.

- **STOP-COMMIT-NUDGE-BLAMES-OTHER-WRITERS** (MED, design) — needs sign-off.
  `hooks/stop.py` `commit_nudge()` blocks on every dirty tracked file under
  the payload `cwd`; it cannot tell the session's edits from another
  session's, a Codex worker's or a finished background agent's in the same
  tree, or in a worker's worktree the session `cd`'d into. Two cases are
  covered: a Claude Code Stop that lists a `subagent`, `workflow` or
  `teammate` in `background_tasks` skips the tree, and a tree the session was
  told about is not reported again until it changes. Measured over three days
  of sessions that drive workers, without those two: about one commit block in
  ten led to a commit; the rest were answered "that change belongs to the
  worker". Ownership by the session's `Edit`/`Write` paths would silence most
  of them, and also a real case where the session edited with `sed -i` in
  Bash. **Options:** (a) block only on a
  dirty file whose mtime falls inside one of the session's own tool calls in
  `transcript_path` (covers Bash edits; one transcript read per Stop, tens of
  MB for a long session); (b) `Edit`/`Write`/`MultiEdit`/`NotebookEdit` paths
  only; (c) keep. **Default if nothing is decided:** (c). No test — design.

- **GOAL-EVALUATOR-REPEATS-AN-UNMET-VERDICT** (MED, config) — owner decision.
  Claude Code's `/goal` is a prompt Stop hook outside this repo
  (`hooks/flows.md` § stop.py, Not this hook). While its condition reads as
  unmet and the model can only wait for the user, it blocks every Stop until
  Claude Code's cap of 8 consecutive blocks ends the turn: nine verdicts in
  about 30 seconds, each restating the last. Measured in one 34-hour session
  with three goals: 65 of its 79 `Stop hook feedback` messages were goal
  verdicts and 14 `stop.py`'s; 56 of the 65 came in runs of nine or more
  inside a minute, and the evaluator never returned `impossible` for a target
  the transcript showed out of reach. The repo's one lever is
  `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP` in `settings-recommended.json` `env`,
  which caps every Stop hook's consecutive blocks; `stop.py` blocks once per
  chain and does not need more. **Options:** (a) set it to `2`, three
  verdicts per run; (b) keep Claude Code's 8. **Default if nothing is
  decided:** (b). No test — config.

- **HOOKS-TESTS-HOLD-23K-TMP-INODES** (LOW, tests) — found 2026-12-20.
  One `make -C hooks test` run leaves about 7,800 inodes under pytest's base
  temp, three autouse `mktemp` directories and a git repo per test, and
  pytest keeps its three newest runs. On a qemubox guest `/tmp` is a tmpfs of
  117,303 inodes; with 91,000 in use by other work a fourth run fails with
  `No space left on device`. **Fix:** `tmp_path_retention_count = 1` in
  `hooks/pytest.ini` keeps one run instead of three. No test — tests.

- **STOP-DIARY-BLOCK-REPEATS-THE-ANSWER** (LOW, design) — needs sign-off.
  `hooks/stop.py` blocks a Stop while the diary is due, after the answer is on
  screen. The model writes the entry and closes the turn; measured over two
  weeks of sessions, about one diary block in six closes on a repeat of the
  answer the block interrupted. No commit block did. **Options:** (a) the
  diary reason asks for a one-line close in place of the answer; (b) keep.
  **Default if nothing is decided:** (b). No test — design.

- **MEMORY-NUDGE-COUNTS-BACKGROUND-REPORTS** (LOW, design) — needs sign-off.
  `hooks/memory_nudge.py` counts every `UserPromptSubmit` event, and Claude
  Code fires that event for a background subagent's report, a scheduled task,
  a message queued mid-turn and a message from another session as well as a
  typed prompt. With `PROMPT_COUNT_THRESHOLD = 4`, a session that drives
  workers reaches the nudge minutes in, while they still run, so the memory
  pass lands mid-task. **Options:** (a) skip a payload whose `prompt` opens
  with `<task-notification>`, a text shape the hooks reference does not
  document; (b) fire on the time threshold alone; (c) keep. **Default if
  nothing is decided:** (c). No test — design.

- **PROMPT-NUDGE-FIRST-KEYWORD-WINS** (MED, correctness) — needs sign-off.
  `route_with_trigger` returns the route of the first `SKILL_KEYWORDS` word in
  prompt order. Measured over every session transcript (2026-09-05): of 51
  user-typed prompts that say "ship it" / "and ship" / "then ship" / "ship the
  …", 18 routed to `/ship` and 30 elsewhere, most often `/specs` (7),
  `/fable` (6) and `/fix` (4), because an earlier word matched.
  "spec this and build it" is in ship's own `when_to_use` and still routes
  `/specs`. Reproduce: `echo '{"prompt":"spec this and ship it"}' | python3
  hooks/prompt_nudge.py`. **Fix:** a precedence rule (workflow verbs before
  nouns, or all matches listed) — a routing redesign.

- **STOP-CLAUDE-EVAL-NO-PRODUCER** (LOW, config) — needs sign-off.
  `hooks/stop.py` `main` suppresses the commit/diary block when `CLAUDE_EVAL` is
  set. Nothing sets it: its other hits are `hooks/test_stop.py` `ENV`, which
  strips it from the test env, and `hooks/flows.md` § stop.py, which
  documents the clause — none in `Makefile`, `.github/`, or any
  `settings*.json` env block. Effect is the opposite of the intent: eval runs
  get the block messages injected into their transcripts. No eval runner
  exists in this tree, so nothing here can set it. **Options:** (a) delete
  the clause and its `hooks/flows.md` mention; (b) keep it for an
  external runner that sets `CLAUDE_EVAL` itself. **Default if nothing is
  decided:** (b); no test — config.

- **DIARY-SLUG-EDGES** (LOW, design) — proposed, no fix without the owner.
  The diary slug (`hooks/stop.py:47-49`, `skills/diary/SKILL.md` § Where it
  lives) and the ship record slug (`skills/ship/SKILL.md` § Work record)
  differ from Claude Code's project dir in three cases: a submodule or
  `--separate-git-dir` repo keys on its git dir, not the checkout; a path
  over 200 characters, which Claude Code truncates and suffixes with a hash;
  and a non-BMP character, one `-` against Claude Code's two. 0 of 156 dirs
  under `~/.claude/projects` hit the last two. Hook and skills agree, so only
  co-location with that tree's transcripts breaks. **Options:** (a) leave
  it; (b) mirror Claude Code's truncation and UTF-16 replacement in the hook
  and both skills. **Default if nothing is decided:** (a). No test — design.

- **SKILL-LINT-WRITE-LANDS-OUTSIDE-THE-COMMIT** (MED, design) — proposed. The
  pre-commit entry (`.pre-commit-config.yaml:11`) runs
  `hooks/skill_frontmatter_lint.py --write --fail-on-write` over every staged
  `.md`, and `skill_files()` maps a sibling to the `SKILL.md` that owns it, so
  a commit that stages only `skills/x/data.md` can rewrite `skills/x/SKILL.md`,
  a file it never staged. The run exits 1 and prints `fixed:`, so it is loud,
  but the write lands in the working tree outside the commit. **Proposal:**
  repair only the paths the caller named and report, never write, an owner
  reached through a sibling. Changes the `--write` contract — needs sign-off;
  no test — design.

- **SKILL-LINT-PRE-COMMIT-SCANS-HIDDEN-DIRS** (LOW, design) — proposed.
  Pre-commit hands the scan every staged `.md` (`files: \.md$`,
  `.pre-commit-config.yaml:14`), while `make skills-frontmatter` and CI walk
  the tree through `visible_files()`, which skips hidden directories
  (`hooks/skill_frontmatter_lint.py:145`). A tracked `.md` in a hidden dir is
  scanned on commit and skipped by the tree target. Latent: no tracked `.md`
  sits in a hidden dir. **Proposal:** one scope for both — the script drops
  hidden paths it is handed, or the pre-commit pattern excludes them.
  Changes the scan's input contract — needs sign-off; no test — design.

- **LINT-CI-DISPATCH-EMPTY-REFS** (LOW, config) — CONFIRMED 2026-10-07.
  `.github/templates/lint.yml.tmpl` passes
  `--from-ref ${{ github.event.pull_request.base.sha || github.event.before }}`
  and the matching `--to-ref` to pre-commit; on `workflow_dispatch` both are
  empty, and `pre-commit run --from-ref --to-ref HEAD` exits 2 with "expected
  one argument", so a manual run fails before any hook. **Fix:** drop
  `extra_args` so every trigger runs `--all-files` (`pre-commit run
  --all-files` passes at HEAD 2026-10-10), or drop the trigger.

- **GH-GATE-READS-DIRECT-GH-ONLY** (LOW, hooks) — CONFIRMED at HEAD
  2026-10-08. `hooks/gh_text_lint.py` `GH` matches a `gh` word at the head of
  a command segment, after `VAR=value` assignments and one wrapper (`env`,
  `timeout`, `sudo`, `command`, a path). `bash -c 'gh pr create ...'`,
  `g=gh; $g pr create ...` and `xargs gh pr create` post without a check.
  No proposal: each is a way around the gate an agent has to choose, and a
  shell parser is the wrong size for a hook.

- **SETTINGS-PR-ATTRIBUTION-SAYS-LAST** (LOW, config) — proposed, needs
  sign-off. `settings-recommended.json` sets `attribution.pr` to `"🤖"`, so
  every session's harness reminder reads "End pull request descriptions
  with: 🤖" while WISDOM § Git puts the robot first and the lint refuses it
  last; WISDOM wins by precedence and the hook enforces it, at the cost of a
  contradicting reminder in every session. **Proposal:** set `attribution.pr`
  to `""` once a logged-in `claude -p --settings '{"attribution":{"pr":""}}'`
  shows the reminder drops its PR line rather than falling back to the
  `Generated with [Claude Code]` footer (unverified here: the nested probe
  was not logged in); then `kronael/sync/reference.md` § Settings and
  `kronael/sync/SKILL.md` step 5 name the new value. No test — config.

- **GH-GATE-REST-CREATE-UNCHECKED** (LOW, hooks) — CONFIRMED at HEAD
  2026-10-14. `POSTS` in `hooks/gh_text_lint.py` matches a `gh api` call on
  `pulls/<N>` or `issues/<N>` but not the create routes, so `gh api -X POST
  repos/<o>/<r>/issues -f body=…` and `… /pulls -f body=…` post a body the
  lint never sees (`command_reason` returns None). **Fix:** two `POSTS`
  entries for `API + r'\b(?:issues|pulls)(?![\w/])'`, kind by the path, body
  required; test in `REFUSED` with a body lacking the opener.

- **GH-LINT-FLAGS-RANGES-AND-FLAG-NAMES** (LOW, hooks) — CONFIRMED at HEAD
  2026-10-08. `SHORTENED` in `hooks/gh_text_lint.py` reads a git range
  `c98c2da...c1bcf64` as a shortened hash, and `MARKETING` reads the flag
  name in "drop the `--robust` flag" as a marketing word, so a comment or
  body naming either is refused with the wrong reason. **Proposal:** skip a
  match inside backticks. No test yet.

- **GH-LINT-MARKETING-REFUSES-DOMAIN-TERMS** (LOW, hooks) — PROPOSAL, found
  2026-12-19, red team. `MARKETING` in `hooks/gh_text_lint.py:63-66` refuses
  "leverage" and "robust" even as domain terms: a body saying "Cap position
  leverage at 3x" or "fit with a robust regression" fails with `marketing word`,
  and the rewrite names the concept wrongly ("margin multiple"). **Options:**
  (a) drop `leverag\w*` and `robust` from the list; (b) skip a match inside
  backticks, as GH-LINT-FLAGS-RANGES-AND-FLAG-NAMES proposes, which still
  refuses a plain domain word. The word-list choice is the owner's. No test yet.

- **PRETOOL-IMPORTS-OUTSIDE-SUPPRESS** (LOW, hooks) — CONFIRMED at HEAD
  2026-10-08. `hooks/pretool_nudge.py:16-17` imports `gh_text_lint` and
  `lib.state` at module level, outside the `suppress(Exception)` around
  `main()`. An install that lacks either file, or `python3 -I`, tracebacks on
  every tool call and no
  unsafe-command block fires (exit 1, shown to the user, not blocking). Same
  shape as the `lib.state` imports in `local.py` and `memory_nudge.py`;
  `hooks/ARCHITECTURE.md` § lib states the install contract.

- **GH-GATE-REGEX-SHELL-PARSE** (MED, design) — proposed, needs sign-off.
  `hooks/gh_text_lint.py` reads the command with regexes (`GH`, `QUOTED`,
  `BODY_TEXT`, `BODY_FILE`, `HEREDOC`, `JSON_BODY`), so its parse and bash's
  disagree. Measured at 63ad23b. Posts unchecked: `gh pr edit 5 -b"…"` (the
  attached flag; a required kind is refused as body-not-found instead),
  `--body "…""…"` adjacent strings (only the first is read), `--body "🤖
  $BODY"` (the shell expands it after the lint), `--input` JSON with
  `{"body":""}` (empty bodies are skipped — the review-submit event needs it)
  or a `body` key, `gh api -X PATCH …/pulls/1 -f "body=…"` (quoted key),
  and `gh pr close`/`gh issue close --comment "…"` (not in `POSTS`). Refused
  wrongly: `printf 'x; gh pr create --fill'` (a `;` inside quotes opens a
  segment), `--body '🤖 Run $(make test)'` (single quotes never substitute),
  `-F "per_page=5"` read as a body file (a quoted key fails the `[\w-]+=`
  lookahead) — a GET `search/issues` whose query names `pulls/5` is allowed
  on its own and becomes a false block the moment such a `-F` follows — and a
  `<<\EOF` heredoc (`HEREDOC` accepts only `'`/`"` quoting) whose contents
  are read as commands. **Options:** (a) split segments and tokenize each
  with `shlex`, then read flags from tokens; (b) keep the regexes and add a
  case per miss. **Default if nothing is decided:** (a). No test — design.

- **PRETOOL-UNSAFE-SCAN-READS-QUOTED-TEXT** (LOW, design) — the maintainer's
  call. `unsafe_command_reason` (`hooks/pretool_nudge.py:155-157`) runs
  `UNSAFE_COMMAND_PATTERNS` over the whole command text, so a commit message
  that names a blocked command is blocked as that command: `git commit -m
  "docs: never killall by name"` → `killall` (measured at 63ad23b). Masking
  heredocs before the scan would let `bash <<EOF` through, and the
  `Co-Authored-By` pattern (`:34`) must keep reading the message, so the
  scope is a judgment call. The hook carries no `gh release create` pattern;
  that command's `ask` entry is RELEASE-GH-RELEASE-CREATE-ASK-VS-BAN.
  **Options:** (a) skip quoted text for the patterns that name a bare
  command; (b) leave it — phrase commit messages around the words.
  **Default if nothing is decided:** (b). No test — design.

- **PRETOOL-HTTPS-REMOTE-GUARD-READS-RAW-TEXT** (LOW, correctness) — CONFIRMED
  at 665f2f1. The two `HTTPS remote` patterns in `UNSAFE_COMMAND_PATTERNS`
  (`hooks/pretool_nudge.py:38-39`) match raw command text. A quoted key or a
  quoted `-C` path hides a write: `git config "remote.origin.url" https://…`
  and `git -C "repo with spaces" remote add origin https://…` pass. A removal
  and a read are blocked as writes: `git remote set-url --delete origin
  https://…` and `git config --get remote.origin.url https://…`. **Fix:**
  split the command with `shlex` and read the git subcommand and its flags
  before the URL test. Measured:
  `hooks/test_pretool_nudge.py::test_process_blocks_a_quoted_https_remote_write`,
  `hooks/test_pretool_nudge.py::test_process_allows_an_https_remote_removal_or_read`.

- **SKILL-LINT-PATH-TOKEN-SKIPS-SPACED-NAMES** (LOW, correctness) — CONFIRMED
  at 63ad23b. `PATH_TOKEN` (`hooks/skill_frontmatter_lint.py:72`) admits only
  `[\w.-]` and `/` in a written path, so a sibling named `user guide.md` or
  `guide(v2).md` is named by no token, and `check_reachable` (`:344`) reports
  it as a `skill-orphan` however SKILL.md spells it. Measured:
  `hooks/test_skill_frontmatter_lint.py::test_named_sibling_with_a_space_or_parens_is_reachable`.
  **Fix:** search the text for each doc's own name forms instead of
  tokenizing the text.


- **CI-SKIPS-RECALL-AND-SKILL-DRIVEN-HOOK-TESTS** (LOW, config) —
  CONFIRMED 2026-10-12, no test — config. Root `make test` runs
  `skills/recall-memories/test_recall.py` (`Makefile:66`), but no workflow
  runs root `make test` (`grep -rn recall .github` is empty);
  `test-hooks.yml` triggers on `hooks/**` only while
  `hooks/test_prompt_nudge.py:40,48` reads `skills/*/SKILL.md`, so a push
  touching only `skills/` skips it. **Fix:** add
  `test_recall.py` to `lint.yml.tmpl` and `skills/**` to
  the hooks path filter.

- **AGENTS-TASK-IS-A-LEGACY-ALIAS** (LOW, config) — owner decision, no test
  — config. `settings-recommended.json:4` allows `Task(*)`; Claude Code
  renamed it to `Agent` in 2.1.63 and keeps `Task` as an alias. **Default if
  nothing is decided:** keep `Task` until the alias goes.

- **SETTINGS-ALLOW-GIT-BRANCH** (LOW, config) — owner decision, no test —
  config. `settings-recommended.json:10` allows `Bash(git branch*)` while
  WISDOM § Git bans `git branch <name>`; `unsafe_command_reason` returns
  None for `git branch foo`, `git push --force`, `git push -f` and `git
  clean -fd`. Four keys (`alwaysThinkingEnabled`,
  `skipDangerousModePermissionPrompt`, `promptSuggestionEnabled`,
  `spinnerTipsEnabled`) fall under step 5's diff-and-ask with no rule naming
  them. Policy over enforcement is the house rule. **Default if nothing is
  decided:** as written.

- **SETTINGS-ASK-RULES-VS-WISDOM-GIT-TEXT** (LOW, config) — owner decision,
  no test — config. (i) `skills/global/SKILL.md:131-138` gates a push to
  `<default head>`, a merge and an approval, and says opening a PR needs no
  approval; `settings-recommended.json` has no `allow` rule for `rip -g` or
  `gh pr create`, and with `"defaultMode": "default"` (`:37`) any Bash command
  outside `allow` still prompts, so removing `gh pr create*` from `ask`
  changed nothing in that mode. (ii) The ask rules hard-code
  `refs/heads/master` and `refs/heads/main` (`:25-26`) while the text resolves
  `<default head>` from `git ls-remote --symref origin HEAD`
  (`skills/global/SKILL.md:117`), so a repo whose default head is `trunk` is
  unguarded, and the trailing `*` makes `refs/heads/master-fix` ask (a dated
  `refs/heads/20261013_master-fix` does not match). (iii) `rip -g
  v1:refs/tags/v1`, the tag push `skills/release/SKILL.md:131` calls the
  publication, matches no ask rule. (iv) The permissions docs state a Bash rule matches the
  command text as written, after wrapper stripping, so `~/.local/bin/rip -g …`
  or `env X=1 rip -g …` meets no rule either. **Options:** (a) add `allow` rules for
  `Bash(rip -g *)` and `Bash(gh pr create*)`, an `ask` rule for `rip -g
  *refs/tags/*`, and the default-head rule per repo in project settings;
  (b) leave the rules and let the WISDOM text say the settings default
  prompts. **Default if nothing is decided:** as written.

- **GH-GATE-SUBMIT-REVIEW-READS-CLAUDE-TRANSCRIPTS-ONLY** (LOW, correctness) —
  open (record only). `prompt_text` in `hooks/gh_text_lint.py` accepts only a
  Claude Code transcript record (`type: user`, `message.content` text blocks),
  so under Codex a review submit is refused even after the user typed SUBMIT
  REVIEW: a Codex `response_item` record with `payload.role: user` and
  `input_text` content yields `None`, and `command_reason` answers `review
  submit refused`. Upstream v0.4.42–v0.4.48 replaced the transcript read with a
  permission dialog (`command_decision`, see HOOKS-UPSTREAM-REDESIGN-HELD-BACK).
  **Fix:** read the Codex record shape too, keeping the newest-message check;
  or adopt the dialog with the redesign. Measured by hand with
  `iter_lines_reversed` stubbed to one Codex record; the test is still to write.

- **HOOKS-PRECOMPACT-HAS-NO-CONTEXT-CHANNEL** (HIGH, correctness) — needs
  sign-off. `local.py` and `reclaude.py` answer PreCompact with `{"ok": true,
  "systemMessage": ...}`; the hooks reference says "Claude Code discards a
  PreCompact hook's `systemMessage` and `continue` fields", so `LOCAL.md` (the
  leak scan's private-name source) and `RECLAUDE.md` never reach the model
  after a compaction. `codex_hook.py` suppresses both Codex PreCompact entries
  (`codex-hooks.json`). Five of the thirteen RECLAUDE rules are in WISDOM,
  which survives compaction; the other eight reach no model today.
  **Options:** (a) rewire both under `SessionStart` matcher `compact` with
  `additionalContext`, as `memory_nudge.py` does; (b) delete `RECLAUDE.md`,
  `reclaude.py` and their sync bundle entries. Test: compact a session and look
  for `LOCAL.md` text in the next context.

- **HOOKS-PRETOOL-BLOCK-USES-TOP-LEVEL-DECISION** (MED, correctness) — open
  (record only). `pretool_nudge.py:152,157,277` block an unsafe command or a
  failing GitHub text with top-level `{"decision": "block", "reason"}`; the
  hooks reference documents PreToolUse control as
  `hookSpecificOutput.permissionDecision` (`allow|deny|ask|defer`) with
  `permissionDecisionReason`, and the top-level pair only as a deprecated alias
  that maps `block` to `deny`. The gate works while the alias lives. **Fix:**
  emit the `hookSpecificOutput` form and update the `decision` check and the
  tests; Codex accepts both.

- **HOOKS-CODEX-APPLY-PATCH-READS-PATCH-KEY** (MED, correctness) — open
  (record only), unverified live. `pretool_nudge.py:106` reads
  `tool_input["patch"]` for `apply_patch`, and `test_codex_hook.py:43-50` and
  `test_pretool_nudge.py:73-104` fixture the same key; the Codex hooks
  reference says `Bash` and `apply_patch` carry `tool_input.command`. A Codex
  patch payload with `command` produces no nudge. **Fix:** read `command`,
  keep `patch` while a Codex build still sends it, fixture both; one probe hook
  under a throwaway `CODEX_HOME` settles which key arrives.

- **HOOKS-UNWRITABLE-STATE-DEFAULTS-DIFFER** (LOW, correctness) — open (record
  only). With an unwritable state dir `local.py` treats every prompt as the
  first and injects LOCAL.md each time, and `pretool_nudge.py` `main` repeats
  each file nudge and each repository's rules on every call, while
  `prompt_nudge.py` stays silent. **Fix:** one rule for the three; repeating
  is the loud one.

- **AGY-TOOL-NAMES-IN-FOUR-LISTS** (LOW, duplication) — the
  Antigravity tool names are written in `hooks/agy_hook.py` `TOOL_MAP`, in
  both matchers of `hooks/agy-hooks.json` and in
  `skills/recall-memories/recall.py` `AGY_EDIT_TOOLS`; a tool agy adds needs
  all four. Whether agy runs an entry without a `matcher` for every tool is
  unverified. **Fix:** if it does, drop both matchers and let `TOOL_MAP`
  filter. No test — duplication.

- **PRETOOL-SECOND-SUBSTITUTION-SCANNER** (LOW, duplication) —
  needs sign-off. `hooks/pretool_nudge.py` `substitutions` and
  `hooks/gh_text_lint.py` `shell_substitutions` both find `$(...)` and
  backtick bodies, and they differ: the first also returns plain `(...)`
  bodies and returns nothing for an unclosed `$(`, where the second raises.
  Splitting segments on parentheses to drop the first loses the outer
  command: `git push $(echo origin) master` stops matching a `git push *
  master` rule. **Options:** (a) one tokenizer for both hooks, with
  GH-GATE-REGEX-SHELL-PARSE; (b) keep both. **Default if nothing is
  decided:** (b). No test — design.

## kvs

- **KVS-VALUE-WITH-A-LEADING-DASH-IS-AN-OPTION** (LOW, correctness) — found
  2026-12-20. `kvs/main.go` `parse` reads every argument that starts with `-`
  as an option wherever it stands, except a number after `incr`, so
  `kvs set k -5` exits 2 with `unknown option -5`. A `--` ends the options,
  so `kvs set k -- -5` and `kvs -- set k -5` both write, and
  `hooks/lib/kvs.py` puts `--` before the command on every call;
  `kvs/README.md` names `--` for `lock` only. **Fix:** document `--` for
  `set`, or treat the argument after `set KEY` as the value. Reproduce:
  `kvs set k -5; echo $?`.

- **KVS-GOLANGCI-LINT-REPORTS-NINE** (LOW, config) — found 2026-12-20.
  `golangci-lint run ./...` in `kvs/` reports 8 `errcheck` on unchecked
  `fmt.Fprint*` writes in `main.go` and one `ST1005` capitalised error string;
  `kvs/Makefile` `test` runs `go vet` and the race tests only. **Fix:** check
  or mark the writes, lowercase the string, and add the lint to `test`.

## rig

- **RIG-DEMO-GIF-STALE** (LOW, docs) — CONFIRMED 2026-10-01. `rig/demo/demo.gif`
  still plays the removed `riq` section and the reflog line with 90 days;
  `rig/demo/run.ts` has neither. `make -C rig demo` needs `asciinema` and
  `agg`, which this host lacks. **Fix:** re-record with `make -C rig demo` on
  a host that has both.

- **RIG-CHECK-SKIPS-TEST-SH-SYNTAX** (LOW, tests) — found 2026-12-23,
  release audit. `rig/Makefile` and `diskclean/Makefile` run `bash -n <tool>
  test.sh`, which parses the first file and passes `test.sh` as `$1`: a
  syntax error in `test.sh` passes `make check`. **Fix:** one `bash -n` per
  file, as `dispatch/Makefile` does.

- **RIG-MAKEFILE-STALE-NAME-CLEANUP** (LOW, dead code) — owner decision.
  `rig/Makefile:7-12` removes retired `gt*`/`gb`/`gpo` symlinks under
  `~/.local/bin` and `~/bin`; `cmd_install` (`rig/rig:268-287`, proven by
  `rig/test.sh:296-312`) already removes every stray symlink to `rig` in the
  install dir, so only the `~/bin` line and non-symlink entries do anything.
  **Default if nothing is decided:** keep until a host without the old names
  is confirmed.

- **RIG-PUSH-G-USER-RULE-TIES-ON-FULL-URL** (LOW, correctness) — open
  (record only). `rip -g` passes `-c url.<url>.insteadOf=<url> -c
  url.<url>.pushInsteadOf=<url>` (`rig/rig:291`) and its help promises to beat
  only a rule on a shorter base (`rig/rig:247`, `rig/reference.md` § Push and fetch with the gh token). A
  user rule whose base is the exact full HTTPS URL ties with them, and the
  user's rule wins. Measured: `GIT_CONFIG_GLOBAL` holding `[url
  "git@github.com:o/r.git"] pushInsteadOf = https://github.com/o/r.git`, origin
  set to that HTTPS URL, then `git -c url.<url>.insteadOf=<url> -c
  url.<url>.pushInsteadOf=<url> remote get-url --push origin` printed
  `git@github.com:o/r.git`. The xfail test in `rig/test.sh` is still to write.
  **Fix:** a lookup that refuses when the URL comes back rewritten.
  `git ls-remote --get-url <url>` applies `insteadOf` only: it printed the
  unrewritten HTTPS URL in the same setup, so the push side needs
  `git remote get-url --push` against a remote set to the URL.

- **CLAUDE-SKILL-VS-SHIP-CLI-TOKEN-SCRAPE** (LOW, design) — owner decision.
  `skills/claude/SKILL.md` says NEVER scrape a parent process's environment
  for tokens; `skills/ship/cli.md` allows reading `/proc/$CLAUDE_PID/environ`
  with the owner's OK to launch `claude -p` workers. The two order opposite
  actions for one step. **Options:** (a) drop the ship exception; (b) name
  it in the claude skill.
- **GH-COMMENT-CLEAR-PENDING-DELETES-HUMAN-DRAFT** (LOW, design, not reproduced
  live) — owner decision. `skills/gh-comment/SKILL.md` deletes any pending
  review before posting; GitHub keeps one pending review per user per PR and
  the agent posts with the owner's token, so a review the owner drafts in the
  web UI is deleted with no prompt. **Options:** (a) list the pending review's
  comments and ask before deleting one this task did not create; (b) keep it.
- **UDFIX-CUTS-WALL-AT-MISDRAWN-CORNER** (LOW, design) — owner decision.
  `udfix/main.go` rewrites cells in place, row by row, so where two
  neighbouring glyphs disagree the one scanned first wins. A box whose bottom
  corner is misdrawn next to a `├───►` branch comes out with the wall cut
  (`│ api  └───►`) and the corner still missing, and `udfix -lint` passes the
  output. Over one example layout, 4 of 198 single-glyph slips come out wrong.
  **Options:** (a) iterate to a fixed point; (b) let a junction's own arm win
  the tie. Either changes what every rewrite produces.
- **RIG-PUSH-PUBLISHES-ALL-TAGS** (LOW, design) — owner decision. A plain
  `rip`/`rig push` adds `--tags` (`rig/rig`, `cmd_push`), so `rip <dated head>`
  runs with no prompt and publishes every local tag, an unvetted release tag
  or one a parallel session made included; a local tag that differs from
  origin's makes the push exit 1 after the branch already went out. `rip -g`
  passes `--no-follow-tags` and is not affected. Neither `rig/README.md` nor
  `rig/reference.md` says plain `rip` pushes tags. **Options:** (a)
  `--follow-tags` in place of `--tags`; (b) drop the flag; (c) one README line
  that names the behaviour.
- **RIG-FETCH-G-REFSPEC-UNCHECKED** (LOW, design) — owner decision. The refspec
  shape check in `cmd_gh_op` runs only for push (`rig/rig:272`), so `rif -g`
  forwards any refspec: `rif -g -n ':refs/heads/x'`, `'+refs/heads/*:refs/heads/*'`
  and `''` all print a fetch command and exit 0, and `git fetch <url> :refs/heads/x`
  creates a local branch, which WISDOM § Git forbids. `GH_HELP` (`rig/rig:242-251`)
  says both commands refuse "deletes", which reads as the refspec form but means
  the `-d`/`--delete` flags; `rig/reference.md` § Push and fetch with the gh token
  states the push-only shape check correctly. **Options:** (a) `rif -g` refuses an
  empty source and a destination outside `refs/remotes/`; (b) keep fetch open and
  reword `GH_HELP` to "the force, --tags, --all, --mirror and delete flags".
  **Default if nothing is decided:** (b), the wording. No test — design.

- **RIG-INSTALL-REPORTS-FAILED-LINK** (LOW, correctness) — open (record only).
  `cmd_install` (`rig/rig:303-322`) has no `set -e` and echoes after each
  `ln -sf` (`:306`) and `rm -f --` (`:319`) whatever they returned. In a directory
  made read-only, `rig install` printed `installed 24 symlinks` and `removed
  <dir>/ghpush` beside 25 `Permission denied` lines and exited 0, with the stale
  link still present. **Fix:** fail loud — exit non-zero on the first failed
  `ln`/`rm`, and echo only after success. Measured by hand; the test is still
  to write.

- **RIG-INSTALL-CLEANUP-TARGET-SHAPES** (LOW, correctness) — open (record
  only). The stray-link sweep (`rig/rig:313-321`) matches a link only when
  `readlink` returns exactly `rig` or `$dir/rig`: links written as `./rig`,
  `../<dir>/rig`, `rig/`, or through a symlinked parent directory survive, while
  any unlisted link to rig is deleted — a user's own `rig2 -> rig` too — and
  neither `rig/README.md` nor the help says so (`reference.md` § How It Works says
  only that `rig install` owns the symlink list). The comments at `rig/rig:310`
  and `rig/test.sh:321` narrate history ("leftovers of a dropped alias", "no
  longer ships") where WISDOM § Documentation wants the present rule. **Fix:**
  compare `readlink -f "$l"` with `readlink -f "$dir/rig"`, document that every
  unlisted link to rig in the install dir is removed, and reword the two
  comments. `rig/test.sh` covers the relative and the absolute shape only.

- **RIG-URL-EMPTY-PATH** (LOW, correctness) — open (record only).
  `github_https_url` (`rig/rig:218-234`) accepts an origin whose path is empty:
  `git@github.com:` and `ssh://git@github.com:22/` both yield
  `https://github.com/.git`, so `rip -g -u` prints a URL no push can use and
  `rip -g` fails inside git instead of at the parser. **Fix:** refuse an empty
  `path` after the `case`, with the "not a GitHub remote" error.

## speclint

- **SPECLINT-POINTER-NOISE-SLASH-TOKENS** (LOW, correctness) — open.
  `pointer_path` in `speclint/speclint.py` accepts slash tokens such as
  `turn/start` and `3/7` as code pointers. An en-dash line range also warns
  because `AT_LINE` accepts a hyphen. These warnings do not fail a run.
  Measured: `speclint/test_speclint.py::test_non_file_slash_token_is_not_a_pointer`.
  **Fix:** restrict extensionless tokens to existing directory prefixes and
  accept an en-dash range separator.

- **SPECLINT-INSTALL-REUSES-CACHED-BUILD** (MED, ops) — CONFIRMED 2026-11-29
  with uv 0.10.9. `speclint/Makefile:23` runs `uv tool install --force .`,
  and uv reuses its cached build of the directory when only `speclint.py`
  changed: after an edit to the argparse description the installed module
  kept the old text, and `uv tool install --reinstall .` installed the new
  text. A sync can therefore leave a stale `speclint`, the failure that
  `kronael/sync/reference.md` § CLI tools names. **Fix:** `--reinstall` in
  place of `--force`, as in `ship/Makefile`. No test — ops.

## qemubox

- **QEMUBOX-LOCAL-AGENT-REPLACES-FORWARDED** (MEDIUM, usability, needs
  sign-off) — found 2026-12-23. A `gpg` call in the guest can start a local
  `gpg-agent`, which binds `~/.gnupg/S.gpg-agent` over the forwarded socket.
  `ss -xlp` then shows the live `sshd-session` listeners and the local agent
  on one path, and every signed commit fails with `No secret key` until a new
  session from the host rebinds the path. What starts the agent is not
  known. **Proposed:** `guest-init` writes `no-autostart` to the guest's
  `~/.gnupg/gpg.conf`, the option `gpg(1)` names for a redirected agent
  socket. Not tested.

- **QEMUBOX-RESTART-DROPS-BOOT-FLAGS** (MEDIUM, security, needs sign-off)
  — found 2026-12-22. A stopped box boots with the flags of the launch that
  starts it, not those of its first launch: `qemubox -H -n x ~/p`, `qemubox
  stop x`, then `qemubox start x` or `cd ~/p && qemubox` boots `x` with
  outbound network on; extra dirs, `-v` mounts and `--swap` drop too, and a
  custom swap size then fails `guest-init:32-35`. **Options:** (a) save the
  boot flags beside `config/workdir` and replay them on `start`; (b) refuse
  to boot a box whose saved `config/mounts` or network differ. **Default if
  nothing is decided:** (a) for `-H` only. No test yet.

- **QEMUBOX-SPARK-ALIAS-MODEL-GONE** (LOW, config) — needs sign-off,
  CONFIRMED 2026-12-22. `qemubox spark` runs `codex -m gpt-5.3-codex-spark`
  (`qemubox/qemubox:115`, `:1540`, `qemubox/README.md:96`), a slug absent
  from `~/.codex/models_cache.json`; `codex exec -m gpt-5.3-codex-spark`
  fails with `The 'gpt-5.3-codex-spark' model is not supported when using
  Codex with a ChatGPT account.` No spark model replaces it. **Options:**
  (a) drop the alias from the usage text, the tool `case` and the README;
  (b) keep it for API-key Codex accounts. **Default if nothing is decided:**
  (b). No test — config.

- **QEMUBOX-PROJECT-RC-MOUNTS-CREDENTIAL-DIRS** (HIGH, security, needs
  sign-off) — found 2026-12-19, red-team round. A repo-shipped
  `.qemuboxrc` line `-v ./../../.config/gh:rw` mounts the host's GitHub
  credentials read-write on a plain trusted launch: `is_sensitive` refuses
  only `/`, a top-level dir, `$HOME`, an ancestor or a hidden dir directly in
  `$HOME`, so `~/.config/*`, `~/.local/*`, `~/.gnupg/private-keys-v1.d` and
  the qemubox state dir pass. The untrusted repo, not the user, picks the
  path. **Options:** a project rc `-v` must resolve inside the project tree,
  or the project rc loses `-v`; both change documented, tested behavior.

- **QEMUBOX-JOIN-IGNORES-H-U** (LOW, usability) — found 2026-12-19,
  red-team round. Joining a running box with `-H` or `-U` keeps its boot
  network and trust with no notice; only `-c`, `-m` and `--swap` warn.
  **Fix:** compare the requested `net`/`trust` with the recorded ones and add
  one `warnings+=` line.

- **QEMUBOX-BOX-NOTE-PAST-24000-BYTES** (LOW, correctness) — found
  2026-12-19. `qemubox/guest-init` writes the box note as its own agy rule; agy
  cuts a rule at 24,000 bytes, and the note grows with the mount list, so a very
  long list loses its last lines in agy. **Fix:** split the mount list into its
  own rule or shorten it.

- **QEMUBOX-MZSH-ON-OLD-IMAGE** (LOW, usability) — found 2026-12-14, release
  audit. A box keeps the image it was created on, so `qemubox mzsh` in a box
  older than `qemubox/mzshrc` starts plain zsh with no message. **Fix:** test
  for `/etc/zsh/mobile/.zshrc` and say to start a new box.

- **QEMUBOX-ZSWAP-CHECK-NOT-IN-SUITE** (LOW, coverage) — found 2026-12-13,
  release audit. `qemubox/test.sh` sources `test-kernel.sh`, whose
  effective-config check runs only when the file runs directly with a config
  path, and the image build accepts any non-empty `kernel.config`. **Fix:** run
  that check on the exported config before the build accepts a kernel.

- **ENV-ORDER-LETS-HOST-VALUE-WIN** (MED, qemubox) — found 2026-12-05. `-g`
  appends the host `GH_TOKEN`/`GITHUB_TOKEN` after an earlier `-e
  GH_TOKEN=value`, and a project `.qemuboxrc` `-e NAME` (host value) parses
  after the command line, so the later host value wins in the session file
  (`qemubox/qemubox` `apply_flag` `g` and `project_rc`). A narrower credential
  the caller passed is silently replaced. **Fix:** an explicit `-e NAME=value`
  wins in either flag order: `-g`, the token loop and a project rc skip a name
  the command line set. Test: `-e GH_TOKEN=cli -g` and `-g -e GH_TOKEN=cli`
  with a host token both leave only `cli`.

- **GUEST-INIT-LINKS-OVER-A-MOUNTED-HOST-HOME** (HIGH, qemubox) — found
  2026-12-05. `qemubox/guest-init` runs `ln -sf /mnt/qemubox-home/$rel
  "$home_dir/$rel"` for `.gitconfig` and `.gnupg/pubring.kbx`. When the host
  home is mounted over the guest home, the link replaces the host file with a
  link that dangles on the host: a run from `~` before `efc8b5bc` left the
  host with no git config and no public keyring. `efc8b5bc` refuses `$HOME`
  unless `--mount-sensitive` is given; with that flag the overwrite still
  happens. **Fix:** skip the links when `$home_dir` is a host share, or
  refuse `$HOME` outright. The same script installs the VM login key over
  `$home_dir/.ssh/authorized_keys` (`install -m 600`), so a mounted host home
  also loses its `authorized_keys`; the fix and the test must cover that path
  too. Test: `--mount-sensitive` from a fixture home leaves its `.gitconfig`
  and `.ssh/authorized_keys` unchanged.

- **GPG-SOCKET-SHARED-ACROSS-SESSIONS** (MED, design) — needs sign-off. Every
  trusted session binds the same guest path `~/.gnupg/S.gpg-agent`
  (`qemubox/qemubox` `ssh_box`) with `StreamLocalBindUnlink yes`
  (`qemubox/Dockerfile` sshd config). A second session replaces the first's
  listener, and when the second exits the first can lose signing. It existed
  with `-K` and is now the default. **Options:** a per-session socket path
  plus guest gpg-agent config pointing at it, or one guest-side relay that
  every session reaches. Test: two sessions on one box, the second exits,
  the first still signs.

- **BOXES-SHARE-CLAUDE-RUNTIME-STATE** (MED, design) — needs sign-off.
  VMs bind the whole `~/.claude` rw (`qemubox/qemubox` `assemble_mounts`). It holds persistent state the
  contract wants shared (`projects/`, `memory`, `skills`, `settings.json`,
  `.credentials.json`) and per-process runtime state it does not: besides
  `sessions/` (a private tmpfs per box) the installed Claude Code
  2.1.286 keeps `tasks/`, `session-env/`, `bridge-spawn/`, `ccr/`,
  `server.lock`, `server-sessions.json` and `ide/*.lock` there (names from
  the binary's config-dir list). Through those, one box's agent can read
  another box's or the host's background-task outputs and IDE lock files
  (port and auth token of a host IDE server, reachable from a `-H` box),
  and the host's `claude agents` daemon state mixes with box state.
  **Proposal:** split the bind — persistent dirs stay shared, runtime dirs
  become per-box tmpfs like `sessions/`. Tradeoffs: the
  host's agent view stops listing box background sessions (it already
  cannot attach to them: their sockets are box-private), `tasks/` output of
  a box's subagents dies with the box, and the list is version-bound, so it
  needs re-checking on Claude Code upgrades. A contract change; not shipped.

- **QEMUBOX-IDLE-MISSES-ENTERING-SESSION** (MED, correctness) — open
  (unverified; release audit 2026-10-27). A session that enters while the
  idle checker probes Docker is not in the SSH count the checker took
  earlier, so the checker can shut down a VM with an active session.
  **Fix:** count sessions after the Docker probe, or hold the box lock.

- **QEMUBOX-DOCKER-RESTORES-BEFORE-MOUNTS** (MED, correctness) — open
  (unverified; release audit 2026-10-27). `qemubox/guest-init` starts
  dockerd before the project and build mounts exist, so a container with a
  restart policy can bind the underlying guest directory and write there,
  not to the share. **Fix:** start dockerd after the mounts.

- **QEMUBOX-UNIT-NAMES-IGNORE-STATE-DIR** (LOW, correctness) — CONFIRMED.
  `box_unit` (`qemubox/qemubox`) names the unit `qemubox@<name>.service`
  without `QEMUBOX_HOME`, so two state dirs with the same box name share
  one unit; `stop` in one stops the other's VM. **Fix:** put a hash of the
  state dir in the unit name.

- **QEMUBOX-IMAGE-PACKAGES-UNUSED** (LOW, design) — owner decision, no test —
  design. `qemubox/Dockerfile` installs `ipset` and `aggregate`;
  no script in the repo calls them. `iptables` supports guest Docker;
  `iproute2` and `dnsutils` give the guest `ip`, `ss` and `dig`.
  **Options:** (a) drop `ipset aggregate` at the next image rebuild;
  (b) keep both. **Default if nothing is decided:**
  (b).

- **QEMUBOX-MAN-CACHE-OWNERSHIP** (LOW, ops) — confirmed in the production
  guest, no test — ops. The rootfs export collapses every image owner to
  guest root in `qemubox/qemubox:900`. The man-db trigger runs as `man` and
  cannot update the root-owned directories under `/var/cache/man`; package
  installation succeeds but prints permission errors. **Fix:** give the
  manual cache its service ownership on the writable guest filesystem.

- **QEMUBOX-ACCELERATION-LOG-USES-LAUNCHER-GROUPS** (LOW, ops) — open,
  no test — ops. `start_box` checks KVM access in the launcher while
  `run_qemu` checks it in the user manager at `qemubox/qemubox:623,723`.
  When only the manager has a newly added KVM group, the launcher says
  software emulation but QEMU runs with `-enable-kvm`. **Fix:** report
  acceleration from the process that starts QEMU. Deferred as a temporary
  group-membership mismatch.

- **QEMUBOX-KERNEL-PRUNE-DURING-LAUNCH** (LOW, ops) — open, no test — ops.
  `run_qemu` reads `base/kernel/current` before it waits for share sockets
  at `qemubox/qemubox:708`. A concurrent kernel rebuild can publish a new
  pointer and `prune_bases` can delete the selected artifacts before QEMU
  opens them at `qemubox/qemubox:1131`. Source review only; no runtime
  reproduction. A launch then fails with a missing kernel or initrd.
  **Fix:** retain the selected artifacts through launch. This rare race
  remains deferred under the disposable-VM policy.

- **QEMUBOX-SSH-READS-TERMINAL** (LOW, ux) — open (record only), no test.
  `ssh_plain_box` (`qemubox/qemubox:548`) runs `ssh` without `-n`, so every
  helper SSH call reads the terminal. A `qemubox rm <box> &` job stops on
  SIGTTIN at the `fstrim` call and looks like it waits for input until `fg`.
  On 2026-10-21 both the `fstrim` and the `poweroff` SSH calls then failed,
  cause not found, and `rm` sat the full 90 s guest wait before QMP `quit`.
  Part 3 runs the shutdown as `ExecStop` with no terminal; the other helper
  calls (`ls`, start-up) keep the read. **Fix:** `ssh -n` in `ssh_plain_box`,
  except the calls that feed a heredoc.

- **QEMUBOX-NO-EGRESS-FILTER** (HIGH, hardening) — needs sign-off.
  `qemubox/README.md` § Security posture states the gap plainly — live `~/.claude` /
  `~/.codex` tokens are shared read-write with the guest, outbound is open unless `-H`,
  and "the path for exfiltration is open". `-H` is all-or-nothing: an agent
  that needs `api.anthropic.com` gets the whole internet with it. An in-guest
  sandbox cannot close this: the guest mounts agent config read-write at
  the host paths (`qemubox/reference.md` § What crosses into the VM) and the guest user has
  passwordless sudo (`:236`), so anything in the guest can widen its own
  limits. Only a host-side wall holds, and qemubox already sits on one: slirp,
  with `restrict=on` at `qemubox:713`. **Fix (proposal):** a fixed-at-boot
  flag `-p host1,host2` alongside `-H`: start a host proxy on
  `127.0.0.1:$pport` with the allowlist, add
  `,restrict=on,guestfwd=tcp:10.0.2.100:3128-tcp:127.0.0.1:$pport` to the
  `-nic` at `qemubox:734`, and put `HTTP_PROXY`/`HTTPS_PROXY`/`NO_PROXY` into
  `envs` so `send_envs` (`qemubox:1326-1332`) carries them.
  Claude Code honours those variables. `stop_box` kills the pid, `remove_box`
  removes the files. Roughly 40-60 lines of shell plus docs and three parse
  assertions in `test.sh`. Under `restrict=on` the guest cannot reach slirp's
  DNS, so the host proxy resolves names and there is no UDP/53 side channel.
  Unmeasured: that slirp actually drops guest DNS under `restrict=on` — the
  documentation says the guest is "not able to contact the host", and no one
  has tested it here, because this box has no `/dev/kvm` access.

- **QEMUBOX-CODEX-MEMORIES-PRIVATE-DB** (MED, correctness) — open (record
  only), unverified, no test — correctness. Each session sets
  `CODEX_SQLITE_HOME=/tmp/codex-sqlite` (`qemubox/qemubox`, where `envs` is
  built), so a guest Codex reads a private `memories_1.sqlite` but writes the
  memory files in the shared `~/.codex/memories`. With Codex memories
  enabled, consolidation syncs those files to its own database and deletes
  summaries the database lacks (Codex 0.162.0,
  `codex-rs/memories/write/src/storage.rs`), so a guest can delete memories
  the host wrote. Inert while memories are off: no `config.toml` key enables
  them and `~/.codex/memories` is empty. **Fix:** turn memories off for the
  guest Codex, or keep its memory files on the guest disk too.

- **QEMUBOX-GUEST-WRITES-HOST-CODE** (MED, design) — needs sign-off. A trusted
  box mounts `~/.claude`, `~/.pi` and the project rw (`qemubox/qemubox`
  `assemble_mounts`), and `-U` keeps the project rw. Guest code can write a
  hook or a pi extension, and the host runs it at the next host agent start;
  README § Security posture states the path. virtiofsd runs with
  `--sandbox=none`. **Options:** share `~/.claude/hooks` and the pi
  extensions read-only; test virtiofsd `--sandbox=namespace` with the uid
  translation. Test: a guest write to `~/.claude/hooks/` fails.

- **QEMUBOX-TEST-REFINE-NAMES-A-PASS** (LOW, docs) —
  `qemubox/test-refine.sh` holds ten unrelated regressions (`trust_test`,
  `resume_test`, `base_test`, `no_current_test`, `random_name_test`,
  `half_box_test`, `missing_mount_test`, `plugins_test`, `base_lock_test`,
  `metadata_test`) under the name of a review pass, and
  `qemubox/test-parity.sh` holds the tool alias, resume and rc tokenizer
  checks with `project_persist_test`, `literal_env_test`, `capture_test`,
  `native_busy_test`, `forward_config_test` and `codex_bridge_test` under the
  name of a parity pass; every other test file is named for its subject.
  **Fix:** move each to the file of its subject and delete both files; `bash
  test.sh` keeps its count. No test — the suite.

- **QEMUBOX-IMAGE-LACKS-RIG** (MED, correctness) — CONFIRMED 2026-12-13.
  WISDOM § Git (`skills/global/SKILL.md`) tells an agent to push with `rip -g`,
  and a trusted box runs agents under that wisdom file, but
  `qemubox/Dockerfile` copies only `udfix/`, `kvs/` and `ship/` from the repo:
  `command -v rip rig` prints nothing in a box. The agent has to run `make -C
  rig install` once per box disk, or push with a hand-built `git push`.
  `speclint` is absent the same way. **Fix:** `COPY rig/rig
  /usr/local/bin/rig` and `RUN /usr/local/bin/rig install` before the `COPY
  codex/AGENTS.md` line, `!rig/rig` in `.dockerignore`, and a `test-image.sh`
  check that the Dockerfile holds both lines. No test yet.

- **QEMUBOX-DOCKERFILE-KEEPS-CONTAINER-PARTS** (LOW, design) — owner decision,
  no test — design. `build_base` builds only `--target vm` and exports the
  filesystem, and the guest starts through `initrd-init`, so these parts of
  `qemubox/Dockerfile` serve nothing: the `ENTRYPOINT`, which no boot path
  reads (`docker run --entrypoint du`, `docker create <image> /unused`);
  `WORKDIR /workspace` and the `/workspace` directory, which no script names; and the
  first stage's `/usr/local/bin/claude`, which the `vm` stage rewrites with
  `sed` (it deletes the `nvm.sh` line and adds `--settings`). The Codex
  wrapper runs `qemubox-codex-bridge` on every start, and `guest-init`
  already runs it at each trusted boot; an untrusted box has no
  `~/.claude/skills`, so the bridge exits at its first line there.
  **Options:** (a) at the next image rebuild, write each wrapper once in its
  final form, drop the `ENTRYPOINT`, the `WORKDIR` pair and `/workspace`, and
  drop the bridge line from the Codex wrapper (`test-image.sh`
  `codex_wrapper_test` substitutes that line); (b) keep. **Default if nothing
  is decided:** (b).

## llm-server

- **LLM-SERVER-SCHEMA-INTEGER-ROUNDING** (LOW, correctness) — proposal, found
  2026-12-20, release audit. The request parser (orjson) rounds JSON-schema
  integers above 2^64, so a `const` beyond that range no longer equals the
  caller's value and a non-conforming answer can pass the schema. **Fix:**
  reject schemas holding integers outside the 64-bit range with 400, or parse
  them exactly; not chosen. Test: a schema with `const: 18446744073709551617`.

- **LLM-SERVER-SCHEMA-OVER-ARGV-LIMIT** (LOW, correctness) — proposal, found
  2026-12-20, release audit. The Claude backend passes the `--json-schema`
  value as one argv element. A schema over the OS limit for one argument
  (about 128 KiB on Linux) makes the spawn fail and the request returns 502,
  though the body limit is 32 MiB. **Fix:** reject an oversized schema with
  400 before the spawn, or lower the documented schema size; not chosen.
  Test: a 200 KiB schema request.

## kvs

- **KVS-LIST-OMITS-KEYS-AT-UPPER-BOUND** (LOW, correctness) — proposal, found
  2026-12-20, release audit. `kvs ls` with prefix `p` queries
  `key >= p AND key < p||U+10FFFF` (`kvs/store.go` `List`). The upper bound is
  exclusive, so keys equal to or beginning with `p` + U+10FFFF are omitted.
  **Fix:** a `substr(key, 1, length(p)) = p` check, which gives up the index
  bound; not chosen. Test: a key `p` + U+10FFFF listed under prefix `p`.

## Root Makefile

- **ROOT-MAKE-FORCED-CI-TREATS-TEMPLATE-AS-PROJECT** (LOW, config) — open,
  no test — config. `make -B gen-ci` selects the root `test-%` pattern
  while remaking `.github/templates/test-go.yml.tmpl`. The recipe runs
  `make -C .github/templates/go.yml.tmpl test` and fails before generating CI.
  **Fix:** constrain project test targets so template names cannot match them.

## Fetchers (dc-fetch, tg-fetch, tw-fetch)

- **DC-FETCH-HIDES-429-AND-SORTS-IDS-AS-TEXT** (MED, correctness) — found
  2026-12-14, release audit. `dc-fetch/main.py` reads the JSON of an HTTP 429
  as an empty page and reports the channel done, and it orders messages by id
  as text, so a resume after `--limit` can start from the wrong message when
  ids change width. **Fix:** check the status code and exit non-zero; sort by
  `int(m['id'])`.

- **TW-FETCH-DUPLICATED-SCROLL-LOOP** (LOW, duplication) — CONFIRMED
  2026-10-10. `tw-fetch/main.py:192-212` (`collect_round`) and `:286-306`
  (`user`) are the same 21-line scroll-parse-append loop, differing only in
  `range(30)`/`range(200)` and `stale >= 3`/`>= 5`. **Fix:** one helper with
  the two bounds as parameters.
- **TG-FETCH-DUPLICATED-MAIN** (LOW, duplication) — CONFIRMED 2026-10-10.
  `tg-fetch/main.py:118-139` and `tg-fetch/users.py:63-84` (`run`, `main`,
  the `__main__` guard) differ only in two strings. **Fix:** one entrypoint
  in `main.py`, imported by `users.py`.

## ship

- **SHIP-INTO-TOOLS-AS-STEP-RUNNER** (MED, design, proposed) — make `ship/`
  a runner of steps: each step has a role, a shell gate and a review mode
  (pause or auto), and the spec planner becomes one producer of steps beside
  the ship skill's plan file. Ship's pipeline (validate, plan, run, judge,
  replan, verify) is the owner's workflow model; Claude Code's Workflow tool
  is a script per job inside one session and does not replace it. Ship runs
  outside a session, with state on disk across usage-limit outages. Done: a
  usage limit or a lost login exits 75 with the state kept
  (`ship/judge.py:94-101`, `ship/__main__.py:247-250`), and `-1` stops after
  each task (`ship/judge.py:103-110`). Open, in order: a per-step shell gate
  decides COMPLETED (the reviewer's verdict is only logged,
  `ship/judge.py:144-147`); a plan-file producer; one worker by default
  outside `-1` and `depends_on` enforced, since workers share one cwd; then
  cost in the trace and the `--help` text, which promises a `SPEC.md`
  discovery (`ship/__main__.py:206`) that `ship/__main__.py:498` refuses.
  Waits for the owner's sign-off. Recorded 2026-10-06.

- **SHIP-CLI-FIXED-ROLE-EFFORTS** (LOW, design) — CONFIRMED 2026-11-29.
  `--model`, `--plan-model` and `--review-model` set one model per tier
  (`ship/__main__.py:151-164`), but effort and permission mode are fixed per
  role (`ship/config.py:55-67`): workers `high`, every other role `xhigh`.
  `dispatch` runs Coding at `medium` and Judgment at `high`, and plans on
  Opus where `--plan-model` defaults to `fable` (`ship/config.py:10`).
  **Fix:** an effort flag per tier. Until then `skills/ship/cli.md` passes
  the models `dispatch` selects and reports the fixed efforts. No test —
  design.

- **SHIP-ROLE-TABLE-DEAD-ROWS** (LOW, design) — CONFIRMED 2026-11-29. No
  module builds a client from the `INCORPORATE` or `DETAIL_PLANNER` rows
  (`ship/config.py:57-60`), yet `ship -h` names both roles
  (`ship/__main__.py:152`, `ship/__main__.py:156`). The verifier builds its
  client from the `REVIEWER` row (`ship/judge.py:216`) and takes only the
  timeout of the `VERIFIER` row (`ship/judge.py:230`), whose codex backend,
  `gpt-6.3-astra` model, `high` effort and `read-only` sandbox nothing reads
  (`ship/config.py:66`). **Fix:** delete the two unused rows, and either run
  the verifier from its own row or cut that row to its timeout. No test —
  design.

- **SHIP-CLI-TRACE-LOG-IN-TREE** (LOW, ship) — RECORDED 2026-10-10. The
  `ship` CLI writes its trace log under the working
  directory's `.ship/`: `ship/claude_code.py:333` hard-codes
  `.ship/log/trace.jl` apart from `DATA_DIR` and `LOG_DIR`
  (`ship.log` and the lock follow `DATA_DIR`, `ship/config.py:165-166`). With
  `DATA_DIR` moved out of the tree (`skills/ship/cli.md`), that log is the
  one `.ship/` a repository still acquires, and `make -C ship test` writes
  one into `ship/`. **Fix:** write the trace log under `DATA_DIR`; then drop
  `.ship/` from this repository's `.gitignore`. Waits for the owner.

- **SHIP-CODE-OUTSIDE-RUFF** (LOW, design) — owner decision. `ruff.toml`
  excludes `ship/*.py`: the modules are byte-identical to the ship repository
  at f6b4859614e8cc33af347ec687994f17e28a96d7, and the pinned ruff 0.12.1
  reports 231 findings on them, 212 after `--fix` (SLF001 69, LOG015 47,
  T201 33, ARG001 15, 19 other rules). No type check runs on them either.
  **Options:** (a) keep the exclude while the modules stay as they came from
  the ship repository; (b) remove it, run `ruff format` and
  `ruff check --fix`, then fix or ignore each remaining rule by name.
  **Default if nothing is decided:** (a). No test — design.

- **SHIP-TESTS-OUTSIDE-DEV-MODE** (LOW, hardening) — CONFIRMED 2026-11-29.
  `ship/Makefile` runs the tests without the `-X dev -W error` that
  `skills/software/dynamic-analysis.md` sets for a `test` target. With the
  flags, pytest-asyncio 1.5.0 stops on its warning that
  `asyncio_default_fixture_loop_scope` is unset; with that option set, the 96
  tests pass. **Fix:** set the option in `ship/pyproject.toml`, then add the
  flags to the target.

- **SHIP-TESTS-NOT-IN-CI** (LOW, ops) — owner decision. `ship/` has no
  `.github/workflows/test-ship.yml`: `.github/templates/test-uv.yml.tmpl`
  runs speclint's targets (`prepare check right test integration build`),
  and `ship/Makefile` has `test` alone. `make test` runs the ship tests on
  the developer's machine. **Options:** (a) give the template a placeholder
  for the target list and generate `test-ship.yml`; (b) keep. **Default if
  nothing is decided:** (b). No test — ops.

- **SHIP-SPEC-CHANGE-KEEP-PLANS-NOTHING** (MED, design) — CONFIRMED
  2026-11-29 by reading. On a changed spec the "keep" answer only resumes
  the old tasks (`ship/__main__.py:440-442`): nothing plans the new spec, and
  `work.json` keeps the old `spec_hash` and goal text. Each later run asks
  again, and the replanner compares against the old goal
  (`ship/replanner.py:64`). **Fix:** on keep, plan the new spec with the
  completed tasks as context, then store the new hash and goal. No test —
  design.

- **SHIP-SPEC-CHECK-ERROR-WIPES-STATE** (MED, design) — needs sign-off.
  `ship/__main__.py:299-301` answers "replan" when the spec-change check
  times out or fails for a reason other than a usage limit or a lost login,
  and `ship/__main__.py:445` then deletes the data dir with every completed
  task. **Options:** (a) an inconclusive check exits non-zero with state
  kept, as a limit does; (b) keep. **Default if nothing is decided:** (b).
  No test — design.

- **SHIP-FAILED-CHALLENGE-RESTARTS-VERIFICATION** (MED, ops) — CONFIRMED
  2026-11-29 by reading, not by a run. A failed verifier challenge clears
  its batch and every round counter (`ship/judge.py:343-350`). The judge
  then retries the failed task up to 10 times with no backoff
  (`ship/judge.py:313-337`), and verification starts again from round 0.
  **Fix:** cap the retries of a challenge task, or report the task and exit.
  No test — ops.

- **SHIP-RUN-NEEDS-CODEX-WITHOUT-X** (LOW, correctness) — CONFIRMED
  2026-11-29. `Judge.__init__` builds the refiner for every run
  (`ship/judge.py:70`), and the refiner's `CodexClient` raises "codex CLI not
  found" when no `codex` binary is on `PATH` or in `~/.bun/bin`
  (`ship/codex_cli.py:32-44`). A run without `-x` therefore stops after
  planning on a host without `codex`. Reproduce: build a `Judge` with
  `use_codex=False` under a `PATH` and a `HOME` that hold no `codex`.
  **Fix:** build the refiner only when `use_codex` is set.

- **SHIP-PLANNER-SWALLOWS-UNAVAILABLE** (MED, ops) — CONFIRMED 2026-11-29 by
  reading. `ship/planner.py:71-73` catches `RuntimeError`, which
  `ClaudeUnavailable` is (`ship/claude_code.py:17-24`), so a usage limit or a
  lost login during planning ends the run with "no tasks generated from
  design" (`ship/__main__.py:590`) and exit 1 instead of exit 75. Nothing is
  lost: `tasks.json` is never written, so the next launch wipes the data dir
  and starts fresh, validation included. **Fix:** re-raise
  `ClaudeUnavailable` ahead of the `RuntimeError` handler, as
  `ship/judge.py:137-138` does. Measured 2026-10-06 in the ship repository:
  exit 1, calls `validator, planner`.

- **SHIP-VALIDATOR-RETRIES-UNAVAILABLE** (LOW, ops) — CONFIRMED 2026-11-29 by
  reading. `ship/validator.py:53-58` retries every `ClaudeError`, so with the
  default `max_retries=2` (`ship/validator.py:30`) a limit costs two more
  calls before the re-raised `ClaudeUnavailable` exits 75. **Fix:** re-raise
  `ClaudeUnavailable` without a retry. Measured 2026-10-06 in the ship
  repository: three validator calls, exit 75.

- **SHIP-SAFETY-NET-SEES-OTHER-WORKERS** (MED, design) — needs sign-off.
  The plan-mode worktree check (`ship/claude_code.py:249-266`) cannot tell
  who changed the tree. Outside `-1` the reviewer runs on a finished task
  (`ship/judge.py:306-308`) while the workers keep editing, since a worker
  takes the next task at once, even with `-n 1` (`ship/worker.py:57-67`);
  the reviewer call then fails with "reviewer changed the worktree in plan
  mode" and logs `judge skip` (`ship/judge.py:139-142`). Validator,
  planner, spec-change check, replanner and verifier run when no worker is
  active. **Options:** (a) review inside the worker's step loop and, with
  parallel workers, scope the check to the step's paths or pause the other
  workers during a review; (b) keep. **Default if nothing is decided:** (b).
  No test — design.

- **SHIP-PLAN-MODE-PLAN-FILE** (LOW, ops) — RECORDED 2026-10-06 in the ship
  repository, inferred, not run. Plan mode lets the model write its plan
  file ("with the exception of the plan file", in the plan-mode system
  prompt of claude 2.1.291). A target repo whose `plansDirectory` is inside
  the tree and not gitignored then fails the worktree check of a read-only
  role: the check hashes `git status` and `git diff`
  (`ship/claude_code.py:44-58`) and skips only `DATA_DIR`, `LOG_DIR` and
  `.ship` (`ship/claude_code.py:103`). **Fix:** add the resolved
  `plansDirectory` to `ignore_dirs`. No test — ops.

- **SHIP-PLANNER-WORKER-PIN-IGNORED** (LOW, correctness) — `ship/prompts.py`
  § Rules for Worker Assignment tells the planner that `worker="w0"` pins a
  task to one worker "for ordered sequences". `ship/planner.py` parses the
  attribute into `Task.worker` and nothing reads it: `grep -n '\.worker\b'
  ship/*.py` prints the `to_dict` line of `ship/types_.py` alone, so a pinned
  task runs on any worker. The same record carries `files`, `[]` at every
  construction, and `session_id`, written and never read;
  `ship/__main__.py:491-492` cannot run, because `discover_spec` returns files
  for one argument only. The modules mirror the ship repository
  (SHIP-CODE-OUTSIDE-RUFF). **Fix:** there, drop the attribute and its prompt
  section, or have the scheduler honour it. No test yet.

- **SHIP-PROMPT-ARGV-LIMIT** (LOW, design) — PROPOSAL, CONFIRMED 2026-12-19
  by a run with a fake `claude`. `ship/claude_code.py:130-133` passes the whole
  prompt as one argv string, and Linux caps one argument at 128 KiB
  (`MAX_ARG_STRLEN`). The validator and worker prompts embed the full spec
  text (`ship/validator.py:39-42`, `ship/worker.py:103`), so `ship <dir>` over
  about 128 KiB of spec text dies with `OSError: [Errno 7] Argument list too
  long: 'claude'` and a traceback, and a worker hitting it burns its 10
  retries. Reproduce: eight `.md` files of about 18 KiB in one directory,
  `ship -k <dir>`. **Options:** (a) send the prompt on stdin, as
  `ship/codex_cli.py:89-100` does, which changes every call on the daily
  path; (b) keep. **Default if
  nothing is decided:** (b). Waits for the owner. Regression test: none
  until decided.

## Ruled not a defect

- **CAVEMAN-BUDGET-HAS-NO-HOOK** (LOW, design) — not a defect. No hook
  measures a plain reply against `skills/caveman/SKILL.md` § Budget. A Stop
  hook runs after the reply is on screen: a block cannot retract the reply, and
  the rewrite it requests is a second copy for the user to read. A
  `MessageDisplay` hook can replace the lines the terminal shows, but the model
  does not learn which lines the user read. `hooks/caveman.py` holds the
  ceiling on a brief-mode `SendUserMessage` call, where a denial reaches the
  model before the user reads anything, and `skills/caveman/check.py` measures
  a finished session.

- **QEMUBOX-DOCKER-VM-BOUNDARY** (LOW, design) — not a defect. Guest Docker
  uses the VM's process and network boundaries. It needs no extra isolation
  mode or flag.

- **QEMUBOX-CREDS-MOUNTED-RW** (MED, hardening) — not a defect. Qemubox shares
  `~/.claude` and `~/.codex` rw, API tokens included (`qemubox/qemubox` `assemble_mounts`).
  Claude Code and Codex both rewrite their token files on login refresh, so a
  ro or redacted token breaks auth inside the box. The README already says
  qemubox is not a boundary for hostile code with shared credentials.

- **SKILL-LINT-NO-ORG-REF-CHECK** (LOW, coverage) — not a defect. `AGENTS.md`
  bans local paths, org-specific refs and secrets in source;
  `hooks/skill_frontmatter_lint.py` checks the first and the last, and nothing
  checks the second: a pattern for an org ref would have to name the org,
  which is the string the rule exists to keep out of the repo. The rule stays
  a review check.
