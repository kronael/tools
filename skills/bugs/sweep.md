# Sweep one bug class

A bug is one instance of a class. Run this for the bug you just fixed or
recorded, for a pattern the person names, or, with no pattern given, for the
class of the latest fix commit. For the bug in hand, check its siblings before
you move on.

1. **Name the class** in one sentence, then search every place that fits it: "a
   daemon lacks a grant that the split did not wire" means every daemon; "a
   nullable column breaks this scan" means every scan of that column.
2. **Trace the flows beside it.** A gap in how a turn starts predicts the same
   gap in onboarding, in creation and in the first run.
3. **Verify each hit yourself.** Read the code or run it. A finding can be false,
   and a true one can be stated backwards: work out again which side is the
   baseline. When two reviewers disagree, measure.
4. **Record each real one** as its own entry (`SKILL.md` § Entry). Report the
   IDs and titles, and each hit you dropped with the reason.

The search only reads: a sweep of the whole repository goes to a read-only worker
through `dispatch`, one concern each, and you write the entries. Fix when the person
asked for it: one concern per change, one writer at a time on a shared tree, the
test in the same commit. ALWAYS read the diff and run the tests yourself; a
worker's report is not evidence.

If the suite was green while the bug was live, a test built by hand what
production lacked. ALWAYS make that test take the real path.
