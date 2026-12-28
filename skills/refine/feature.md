# Feature implementation lens

Does the change do what was asked: every case the request names, from the
entry point to the effect, with the callers, documents and tests that make it
real? A finding is an asked case that fails, an input that breaks the change,
or a caller, document or test that still describes the tree before it.

## List the cases first

- ALWAYS list every case the ask, the issue, the spec and each commit subject
  name, one row each: the case, the `file:line` that handles it, the test
  that fails without it, the document that states it. ALWAYS take the cases
  from the ask and the behaviour from the diff, NEVER either from the
  description.
- ALWAYS run a case where a probe is cheap — the hook on a crafted input, the
  CLI in a temporary directory, the handler in a test — and quote the command
  and its output. ALWAYS list apart the cases traced by reading only.

## Hunts

Each names its hit, then the reading that looks like one and is not.

- **Sibling inputs.** For each fixed or added site, ALWAYS list its siblings:
  the other parameter of a pair (`to` beside `from`), the other entry point,
  the other subtype, every site of the old spelling (`rg` it). Hit: a sibling
  still on the old behaviour, shown by the same probe. Not a hit: a sibling
  that a layer above already normalises — cite that line.
- **Every exit.** For a flow the range gives a start record, a marker or a
  status, ALWAYS list every exit — early return, error, cancel, timeout,
  refusal, continuation — and what each writes. Hit: an exit that leaves the
  start record open; a done marker written under "did not fail" on an exit
  that did not succeed; a value the first leg holds and the continuation
  lacks. Not a hit: an exit whose caller writes the end — cite the write.
- **Contract change.** For a parameter made required, a field renamed or a
  status given a new meaning, ALWAYS grep every caller, example, prompt and
  document, and decode the producer's real output into the consumer's type.
  Hit: a caller or an example on the old contract; a page that omits the new
  field; a consumer reading zero values while its test double returns the
  consumer's own shape. Not a hit: a generated file the build rewrites.
- **Gates on a new path.** For a new way to reach an existing effect — run a
  command, send a message, write a row — ALWAYS list the checks, hooks, limits
  and logs the existing entry passes, and show each on the new one. For a gate
  that matches text, ALWAYS try the other spellings of the same act: flag
  order, the equivalent API call. Hit: the effect reached with one skipped.
  Not a hit: a gate applied below both entries.
- **Shared limits and keys.** When the range raises a write rate, reuses a
  key, an override or a counter, or adds a deadline, ALWAYS find every reader
  of the shared thing and redo its arithmetic with the new numbers. Hit: an
  override issued for one check that lifts another; a fixed window the new
  writes fill, hiding the rows another reader needs; two timers computed to
  the same instant. Not a hit: a reader that derives its own bound.
- **Recipes and statements.** ALWAYS run every recipe and example, and check
  every behaviour sentence, that the range adds or leaves beside changed
  code: README, skill text, help text, spec, comment, description. Hit: the
  documented steps are refused; the code contradicts the sentence; two
  documents of the range state one fact differently. `claims.md` owns how
  each kind of claim settles.
- **Tests that hide the case.** ALWAYS read each added test's setup against
  the scenario its name states. Hit: a reset, a seed or a stub that removes
  the condition under test — drop it and the test fails on the asked case.
  Not a hit: setup the production flow also performs.

ALWAYS run every `correctness` section of each `refine.md` the brief's
`Rules:` rows name, `software/refine.md` § Changed behaviour no test pins
among them. The mutation run on changed lines is `diff.md`'s gate, or the
repo's own target.

## Left to the other lenses

ALWAYS report what is missing or wrong, NEVER what is extra, misplaced or hard
to read: a piece that works and is not needed is `minimality.md`'s, a piece
that works in the wrong home is `structure.md`'s, a correct change cut badly
into commits is `reviewability.md`'s.

## Severity

- `HIGH` — a case the ask names fails; an effect is reached around its gate;
  state is lost, corrupted or marked done when it is not.
- `MED` — a case the ask implies fails; a caller, example or document a user
  will follow is on the old contract; a changed behaviour no test pins.
- `LOW` — a sentence that is off; a working outcome nothing asserts.

## Done

Every case row carries its three citations or a finding, and every hunt and
`correctness` section has a result or the reason it does not apply.
