---
name: bugs
description: The `BUGS.md` queue of open bugs — record one without fixing it, show and prune what is open, render the list as a local page, sweep for the siblings of a bug. NOT for filing an issue on GitHub (use gh-issue), a feature backlog (use TODO.md or a spec) or resolved history (git and /diary).
when_to_use: "log this bug, open issues, what's broken, is this known, prune BUGS.md, audit-record-only, debugging but not fixing now, deliberate limit, decision the owner owes, ruled not a defect, long-term technical debt, bugs page, similar bugs, other instances of this bug class, audit the repo for a pattern"
user-invocable: true
---

# Bugs

A bug is one of a class. ALWAYS read `sweep.md` and check for siblings before you
move on from a bug you fixed or recorded, and to hunt one class across the
repository. For all else this file is enough.

## Where a bug goes

One defect, one place:

- **The code of a repository you work in** → its `BUGS.md`, in the directory of
  the component that owns the code. The root file takes what crosses components
  and names every component file in its opening lines.
- **Another repository** → `gh-issue`, NEVER a note in your queue. Where it is not
  installed, write the symptom, the smallest repro, expected and actual to a file
  and hand it to the person.
- **A feature of your own project** → `TODO.md` or a spec, not a queue.

ALWAYS search every queue before you record or answer "is it known":
`git ls-files ':(top,icase)*bugs.md'`. An open entry with the same root cause takes the new
context. Keep the file name's case and the entry shape a queue already has;
NEVER convert it.

## Record, do not fix

A bug found during a check is recorded; it is fixed when the person asks. When
the person is driving a fix, fix it and record nothing. Record a redesign
nobody asked for as an entry that needs sign-off, before any code.

## Entry

```markdown
- **IMPORT-SKIPS-LAST-ROW** (MED, correctness, 2026-08-14) — The import drops the
  last row of a file without a final newline. `importer/read.py:62` yields a row only
  at a newline. **Expected:** every row is stored.
  **Measured:** `test_read.py::test_a_file_without_a_final_newline`.
```

- **ID**: component first, names the root cause, unique in the file.
- **Tag**: severity (`CRITICAL`, `HIGH`, `MED`, `LOW`), one word for the class
  (`correctness`, `perf`, `docs`, `design`, `ops`), the date first seen.
- **Text**: the first sentence is the title on the board. Then where, why and
  what you saw, with the exact message; then `**Expected:**`. A fix sketch is
  welcome as `**Fix:**`.
- **Measured**: a test that drives the real path and asserts the correct
  behaviour, seen to fail, then skipped with the entry's ID in the skip reason.
  NEVER let writing it become writing the fix. Without one, write
  `no test — <why>`: docs, ops, config, design, duplication, traceability, or a
  fault the suite cannot build.
- **A decision the owner owes**: write `needs sign-off`, `**Options:** (a) …;
  (b) …` and `**Default if nothing is decided:** …`.

Group entries by subject, never by date or by the review that found them. A
queue holds no account of what you checked; that goes to the diary.

Two sections are permanent. `## Not a defect` has one line per ruling: what was
reported and the evidence that it is right, so the next audit does not report it
again. `## Long-term technical debt` has each accepted cost with a `**Trigger:**`
that would make it worth paying. NEVER delete a ruling. ALWAYS look at a debt when
its trigger fires or the person asks, NEVER in a sweep, and NEVER prune it because it
has no failing test.

## Remove

A fixed entry leaves with the commit that fixes it, and its test loses the skip.
`prune` checks every open entry against today's code first: an entry's own
status is a claim. A deferred entry stays.

## Board

One page of the entries and their states, readable on a phone:

```bash
page=$(mktemp --suffix=.html)
python3 "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/skills/bugs/board.py \
  --title '<project> — open bugs' BUGS.md > "$page" && echo "$page"
```

ALWAYS pass every `BUGS.md` that belongs to the queue. It renders `## <ID> — <title> (<date>, <status>)`
entries as well as bullets, and leaves out rulings and accepted debt. ALWAYS read the page first: take a name, a token or a
private path out of the entry, then rebuild; NEVER edit the page.

The page is a local file. NEVER put it or an entry online from here: only `gh-issue`
files anything online, and it waits for the person's yes.
