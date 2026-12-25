# Minimality lens

What is the smallest change that does the same job: what can be deleted, which
existing mechanism could have carried it, which knob, field, guard or test
earns nothing? A finding names the piece and shows every asked case working
without it.

## Measure first

- ALWAYS state `git diff --numstat <range>` split by kind — production, tests,
  docs, data — beside the size of the ask, and list what the range adds:
  files, functions, branches, fields, config keys, tests.

## Hunts

Each names its hit, then the reading that looks like one and is not.

- **Every hunk serves the ask.** ALWAYS walk every hunk against the nouns of
  the ask. Hit: a rename that changes no behaviour, a reflow of untouched
  lines, an unrelated refactor, whitespace churn — quote the hunk beside the
  ask. Not a hit: lines the repo's pinned formatter rewrites inside a hunk
  the change needed.
- **Delete it and run.** For each added mechanism, ALWAYS remove it in a
  throwaway detached worktree and run the test target and the asked cases.
  Hit: the tests stay green and every asked case still works. Not a hit:
  green only because no test pins an asked case — name the case; the missing
  test is `feature.md`'s finding.
- **A result nobody reads.** ALWAYS list each call the range adds whose value
  is dropped, and each value it computes, stores or returns that has no
  reader (`rg` the name). Hit: a parser, a classifier or a field kept for a
  caller that discards it — the chain behind it goes too. Not a hit: a call
  kept for the error it raises, when an asked case needs that refusal.

ALWAYS run every `simplify` section of each `refine.md` the brief's `Rules:`
rows name — a second path beside an existing mechanism, an abstraction, a
check, a knob and a test that earn nothing — except `software/refine.md`
§ Coined and drifted names, § Layout drift and § Component builds diverge from
the repo, which `structure.md` runs.

NEVER report a fix that adds an abstraction or trades lines for concepts —
ALWAYS a deletion or a reuse (`software/code.md` § Boring code). ALWAYS give,
with a finding that deletes code the range did not write, the reason its
constraint no longer holds (§ Grug rules).

## Left to the other lenses

ALWAYS ask whether a piece needs to exist, NEVER whether it is right or well
placed: a needed piece that fails is `feature.md`'s, a needed piece in the
wrong home or under a coined name is `structure.md`'s, a needed hunk in the
wrong commit is `reviewability.md`'s.

## Severity

- `HIGH` — a mechanism the ask does not need or the tree already has: a
  module, a service, a table, a dependency, a config surface, a kept old path.
- `MED` — a function, branch, knob, field, guard or test that earns nothing;
  a file or hunk the ask cannot explain.
- `LOW` — a simpler spelling of one line; a comment.

## Done

Every added file, function, branch, key and test carries the asked case that
needs it or a finding, and every hunt and `simplify` section has a result or
the reason it does not apply.
