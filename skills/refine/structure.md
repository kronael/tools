# Code structure lens

Taking every piece as needed and correct: does each sit with its owner, under
the name the tree already uses, with one writer for each piece of state, one
place for each rule and one place where a failure is sorted? A finding names
two places that must agree and shows that nothing makes them.

## Map first

- ALWAYS list what the range adds or moves — functions, types, files, import
  edges, and state: a field, a row, a cache entry, a marker file — with the
  module that holds each.

## Hunts

Each names its hit, then the reading that looks like one and is not.

- **One rule, one place.** For each predicate, precedence, format or parse the
  range adds or changes, ALWAYS grep the other sites that decide the same
  thing: the open-coded test left beside a new helper, a second resolver with
  its own order, a consumer's own type for the producer's record. Hit: two
  sites that can drift, both `file:line`s shown. Not a hit: a copy in a
  package with no import edge to the other.
- **State and its owner.** For each piece of state, ALWAYS name its one
  writer, every reader and what removes it. Hit: two writers; an entry no
  path removes; one fact held twice — a count beside the rows it counts, two
  maps keyed alike that one path updates and another forgets. Not a hit: an
  append-only log.
- **Where it lives.** ALWAYS name, for each added function or type, the
  module that owns the data it reads or the verb it performs. Hit: it sits
  with a caller while the owner's module exists; it reaches into another
  component's store, private state or raw wire form. Not a hit: a privilege
  boundary that keeps it out of the owner's module — name the boundary.
- **Where a failure is sorted.** ALWAYS grep the range for a comparison
  against an error kind or a status outside the module that defines it. Hit:
  a second answer to "is this retryable, done or failed" beside the owner's.
  Not a hit: `main` or a test deciding to exit.
- **The interface at the wrong layer.** ALWAYS flag a local helper that only
  builds an error from an input, one parse or validation repeated at several
  call sites, and an `expect` or `panic` on a state the types allow but
  "cannot happen". Each asks for the redesign: parse at the boundary into a
  type that cannot hold the bad state.

ALWAYS run `software/refine.md` § Coined and drifted names, § Layout drift and
§ Component builds diverge from the repo.

ALWAYS mark a finding whose fix changes a contract or the control flow as a
proposal: refine step 8 records it in `BUGS.md` and builds nothing.

## Left to the other lenses

ALWAYS take the pieces as given: a piece the ask does not need, or a new path
beside a mechanism the tree had before the range, is `minimality.md`'s; an
input on which two sites already disagree, and an error that is swallowed, are
`feature.md`'s; the commit a move sits in is `reviewability.md`'s.

## Severity

- `HIGH` — one fact in two places with nothing keeping them in step; state
  with two writers or no remover; a component reading another's internals.
- `MED` — a function or type away from its owner; a second sorting of one
  failure; one thing under two names across layers.
- `LOW` — a local name; layout.

## Done

Every piece of state has its writer, readers and remover named; every added
rule has its other deciders listed, or a search that found none beside the
same search finding a known site; the three named sections have results.
