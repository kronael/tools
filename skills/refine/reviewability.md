# Reviewability lens

Can a person approve this range in one sitting: read each commit once, in
order, and see everything it changes? A finding is something an approver
would sign without having seen it.

## List the commits first

- ALWAYS list `git log --reverse --numstat --format='%h %s' <range>` and give
  each commit one line: its single concern. ALWAYS read the commits with the
  most production lines first.

## Hunts

Each names its hit, then the reading that looks like one and is not.

- **One concern per commit.** ALWAYS read each commit's stat against its one
  line. Hit: the line needs "and" — a fix with a refactor, two unrelated
  fixes, a feature with a format pass; a large commit holds several
  mechanisms that each build and pass alone — state the split. Not a hit: a
  fix with its test and its doc (`commit` § Splitting); a contract change
  that has to land with its callers.
- **Message against diff.** ALWAYS read each subject and body against
  `git show <sha>`: a count, a named file, "no behaviour change", the type.
  Hit: the quoted words beside the diff line that contradicts them — four
  entries said closed where the diff closes three, a `refa` that changes a
  value, a `docs` that changes code.
- **A defect and its repair in one range.** ALWAYS list the files more than
  one commit touches (`git log --name-only --format= <range> | sort | uniq -c
  | sort -rn`) and `git blame` the lines each later commit removes. Hit: an
  earlier commit of the same range added them, so the reader studies the
  broken version first. Not a hit: a pushed commit, which stays as it is.
- **Order.** ALWAYS read the range in order for a commit that leans on a
  later one: it calls a name a later commit adds, or changes code whose test
  arrives later (`software/refactor-stack.md` § Order). Hit: checked out
  alone in a detached worktree, that commit fails the test target.
- **Moves apart from edits.** For a commit that moves or renames, ALWAYS run
  `git show -M --summary <sha>` and compare the lines it removes with the
  lines it adds:

  ```sh
  diff <(git show --format= <sha> | grep '^-[^-]' | cut -c2- | sort) \
       <(git show --format= <sha> | grep '^+[^+]' | cut -c2- | sort)
  ```

  Hit: a rename under 100%, or a line on one side only, in a commit whose
  subject says move. Not a hit: the differences the destination forces,
  listed in the body (`software/code.md` § System changes).
- **Noise beside judgment.** ALWAYS split each commit's numstat into
  hand-written and mechanical lines: formatter output, generated files,
  lockfiles, re-recorded fixtures, a mass rename. Hit: mechanical lines in
  one commit with the hand-written hunks they bury. Not a hit: a lockfile
  beside the dependency bump that causes it.
- **Tests that show the behaviour.** ALWAYS read each behaviour-changing
  commit for its test hunk and the test's intro (`software/testing.md`
  § Descriptions). Hit: no test in the commit; an intro naming an outcome no
  assertion checks. Not a hit: a docs or config commit.
- **A description that says why.** ALWAYS read the PR body, or the commit
  bodies where no PR exists, for each choice the diff shows and does not
  explain: a new dependency, a removed test, a changed default, a feature
  larger than its ask. Hit: no sentence of why. `pr-draft` § Format owns the
  body's shape.

NEVER rewrite history from this lens — ALWAYS report the split, the reorder
or the pair to fold: `squash` reworks an unpushed range, and a pushed range
keeps its commits unless the owner asks.

## Left to the other lenses

ALWAYS judge how the change is cut and shown, NEVER what it does: a hunk the
ask does not need is `minimality.md`'s, whether a moved function now sits
with its owner is `structure.md`'s, whether a test fails without its change
is `feature.md`'s.

## Severity

- `HIGH` — an approver signs what they cannot see: an edit inside a move, a
  behaviour change under a `refa`, `docs` or `style` subject, a message the
  diff contradicts, a commit that fails alone.
- `MED` — two concerns in one commit; a test apart from its change; noise in
  one commit with judgment; a choice with no why.
- `LOW` — subject wording; an order that still builds.

## Done

Every commit carries its one-line concern and a result for message, order,
moves and noise, and the description has been read against the whole diff.
