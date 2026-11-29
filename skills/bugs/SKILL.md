---
name: bugs
description: The `BUGS.md` open-issues queue — record-don't-fix policy, entry format, pruning. NOT for resolved-bug history (git and /diary) or a feature backlog (use TODO.md/specs).
when_to_use: "log this bug, open issues, what's broken, prune BUGS.md, audit-record-only, debugging but not fixing now, deliberate limit, decision the owner owes, ruled not a defect, long-term technical debt, find more like this across the codebase, other instances of this bug class, audit the repo for a pattern"
---

# Bugs

A `BUGS.md` holds exactly three things:

1. **What is open** — defects still true of the code, and the decisions the
   owner still owes (a redesign, a deliberate limit, a licence or product call).
2. **Things that were reported as defects and are not** — so the next audit
   does not re-report them.
3. **Long-term technical debt** — a structural cost the owner accepts for
   now, awaiting no decision (§ Long-term technical debt).

Nothing else. It is NOT a log of audits, reviews, sessions or sweeps: no
"Status — <date> — <what I checked>" blocks, no lead paragraphs describing a
review pass, no counts of what was verified. That narrative belongs in
the diary. A reader opens `BUGS.md` to learn what is broken, not what someone
did.

## Where it lives

- ALWAYS record an entry in the `BUGS.md` of the component that owns the
  code — beside that directory's `AGENTS.md` and `README.md`, the hierarchy
  `readme` → `topology.md` § Instruction files sets. NEVER a component's entry
  in the repository root.
- ALWAYS keep cross-cutting entries in the root `BUGS.md`, and ALWAYS name
  every component `BUGS.md` in its opening lines — a new component file adds
  its line in the same commit.
- ALWAYS search every queue before recording or answering "is it known":
  `git ls-files '*BUGS.md'`.
- ALWAYS match the case the project already uses: uppercase `BUGS.md` by
  default, lowercase where the project has it.

## Bug Triage Protocol — record, don't fix

WISDOM § Bug triage owns it: a bug found during any check is recorded here
and fixed only when the user asks.

## When NOT to record

- NEVER record when the user is currently driving a fix — just fix
- NEVER record trivial / one-shot issues a code comment covers
- NEVER record feature requests — those go in `TODO.md` or a new spec
- NEVER duplicate — when an open entry covers the same root cause, append
  context to it instead
- NEVER record what you did. An entry describes the defect, not the pass that
  found it. Provenance is at most one clause inside the entry (`CONFIRMED at
  HEAD <date>`), never a section.
- NEVER footnote a different repo's defect here — file it (`/gh-issue`) at
  the repo that owns it

## Structure

Group by **subject** — the component or surface the defects live in — not by
when they were found:

```markdown
## Code bugs (in source/SQL, not the tests)
## Coverage gaps (edge cases / untested branches)
## <component or subsystem>
```

An existing section that fits takes the entry; only add a section when no
current one covers the subject. A defect dated in its own entry is enough —
the file needs no dated scaffolding around it.

## Entry format

One **bullet** per bug: bold UPPERCASE-KEBAB id, a `(SEVERITY, type)` tag, an
em-dash, then the body. An existing `BUGS.md` in another shape keeps it: ALWAYS
add entries in the file's own format, NEVER convert it, and NEVER ask to.

```markdown
- **COMPONENT-SHORT-NAME** (SEVERITY, type) — <what's broken>, at `file:line`;
  <why / failure mode>. **Fix:** <sketch>.
```

- **ID** — `COMPONENT-DESCRIPTIVE-NAME`, UPPERCASE-KEBAB, component-prefixed
  and self-describing (`ME-SNAPSHOT-NO-INDEX-DEDUP-REBUILD`,
  `GW-OUTBOUND-UNBOUNDED`), not a short opaque code.
- **SEVERITY** — `CRITICAL | HIGH | MED | LOW` (or `MED-HIGH`).
- **type** — one word for the class: `latency`, `correctness`, `docs`,
  `design`, `duplication`, `perf`, `ops`, `config`, `resource/DoS`,
  `hardening`, `traceability`.
- **body** — concrete `file:line` cites, the failure/why, and often a
  **Fix:** sketch. Multi-line prose is fine for a hard one.
- **test** — cites the failing test that proves it:
  `Measured: <file>::<test-name>`. Omit only for a carve-out type (see below).
- **status** — inline, as a clause: `CONFIRMED at HEAD <date>`,
  `open (record only)`, `deferred — <why>`, `needs sign-off`,
  `owner decision`. A fix that changes behaviour says so, with what was
  measured.
- A redesign proposal (new contract, changed control flow, cross-cutting) or
  any other call the owner owes is an entry whose status is `needs sign-off`
  or `owner decision`. ALWAYS give it `**Options:** (a) …; (b) …` and
  `**Default if nothing is decided:** …` — what applies until the owner
  answers, so the queue never stalls on silence. A gate the entry holds is
  one more clause: `blocks go-live`, `blocks publication`. The user signs off
  on the approach BEFORE it is built.

## Pin it with a failing test

Prose plus a `file:line` cite is a claim; a test the reader can run is
evidence. Every entry gets one, in the project's own test idiom — grep for an
existing ignored/skipped test and match it; never invent a second convention.

- ALWAYS write the test to assert the CORRECT behavior, not the buggy output,
  so it fails against today's code. Shape: a doc comment states the mechanism,
  the test drives the real code path (faking only external systems), and the
  skip reason restates why it currently fails.
- ALWAYS run it and watch it fail before the entry counts as recorded — a test
  that passes today proves nothing, recorded or not.
- ALWAYS mark it a known failure so the suite stays green: Rust
  `#[ignore = "..."]`, pytest `xfail`/`skip(reason=...)`, Go `t.Skip("...")`,
  or whatever this project already uses.
- ALWAYS put the entry id in the skip/ignore reason next to the mechanism
  (`"<ENTRY-ID>: <mechanism>"`) — either side greps straight to the other.
- NEVER let writing this test become writing the fix. The test asserts correct
  behavior and stays red; producing it is recording, exactly WISDOM § Bug
  triage's "record, don't fix" — the assertion, never the code that
  makes it pass.

**Carve-out — no test required:** `docs`, `ops`, `config`, `design`,
`duplication`, `traceability` entries, and a `perf`/`latency` finding that
needs production-scale data or infra a test suite can't construct. State the
carve-out inline in the body: `no test — <type>`.

## Not-a-defect section

A permanent section — the project may already name it `## Design invariants —
intentional, do not re-report` — holds one compressed line per ruling:
what was reported, and why it is correct behaviour. These are NEVER deleted;
they exist to stop the same finding coming back. A refuted finding (premise
was false) goes here too, with the evidence that refuted it.

## Long-term technical debt

A permanent `## Long-term technical debt` section holds a known structural
cost the owner accepts for now: two parallel type sets nobody will unify
soon, a helper pattern that one day becomes a standard mechanism. It
qualifies when nothing fails and it is not a feature request; a cost still
awaiting the owner's call is `needs sign-off` instead. Same bullet format,
type `design` (carve-out, no test), status `deferred — long-term technical
debt`, `**Options:**`, and `**Trigger:**` — what would make paying it down
worth it. ALWAYS triage it on its own cadence — the trigger firing or the
owner asking — NEVER in the defect sweep, and NEVER prune it as
not-a-defect or for want of a red test; it leaves with the commit that pays
it down.

## Pruning

A fixed defect leaves the file. Its history is the commit that fixed it, so
delete the entry once the fix is committed — do not mark it fixed and keep it.
The fix un-ignores/un-skips the cited test as part of landing; a still-red or
still-ignored test means the fix isn't done, whatever the commit message
claims. Deferred entries stay as-is. Not-a-defect lines stay forever.

Invoke with `prune` to sweep entries whose defect no longer holds. ALWAYS
re-verify against the current code before deleting — an entry's own status
line is a claim, not evidence.

Invoke with `sweep [<class>]` to hunt one bug class across the repo and
record every instance (no class: the class of the latest fix): read `sweep.md`.

## Aggregation (optional)

If a project accumulates issue reports in multiple scratch files, consolidate
into the owning `BUGS.md` on request (`aggregate`): enumerate the scratch
entries read-only, fold them into the subject sections above, and note in each
scratch file "Consolidated to `<path>/BUGS.md` <date>". The owner wipes the scratch
files after the merge.
