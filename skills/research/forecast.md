# Forecast — how a model that beats a strong base is built

For a forecast of a price, a size or a chance from time series. What its score must
carry is `method.md`; a search over many versions is the `evolve` skill.

## Does the target pay

A better forecast is worth nothing until something uses it. ALWAYS test that before
the first model: hand the true answers to the very rule that will use the forecast,
then the answers mixed half with chance, each against a control of the same volume.
When the true answers do not pay under that rule, change the target or the rule before
any search. When only the full answers pay, a real forecast is unlikely to. NEVER
infer the use from offline ranking power, which often does not convert.

## Work in this order

New information, then a new learner, then adapting to recent weeks, and tuning last:
each step usually pays less than the one before. When several learners leave one part
of the error where it was, suspect missing information there and look for a source.

ALWAYS map the error by market and hour of day, as a share of the whole, with the
largest single misses beside it, on data the score does not use. Show that map to
the owner: a person who knows the market names the missing source from it.

## Outside sources

- ALWAYS store a source as rows of `known_at, at, kind, source`: when the row became
  public, what moment it speaks of, what it is, and the full URL that shows it.
- `known_at` needs evidence: the publisher's own date, a feed's time stamp or the
  capture time of a web archive. NEVER fill it from a rule of thumb, and NEVER write
  a date or an event from a model's memory: a language model knows how the year went.
- A moved event keeps its first row; the new date is a new row. An unscheduled one has
  no row before it happened.
- **Cut test** — delete all rows and prices after some twenty random moments and run
  the forecast again: nothing before each moment may change.
- **Row shift** — hand the model prices one bar late, so that a bar still open cannot
  be read at all. The cut test samples; the shift makes the fault impossible.
- **Moved control** — run the same source moved in time: a calendar by one weekday, a
  daily series by some weeks. The true one must win on paired cases.
- **Rare events** — a forest with large leaves cannot see them: one kind has fewer rows
  than a leaf. Fit them as a second stage on the forest's logit: for each kind one
  effect that fades with the minutes until the event and one with the minutes since,
  each pulled toward the mean of all kinds.
- **Prove the screen first** — run it on a source known to help and on that source
  moved in time. A screen that misses the known one says nothing about a new one.

## Learners

ALWAYS give a learner the base's own forecast: as an offset, in logits for a chance and
in logs for a size, or as one more input for a tree. ALWAYS put relative inputs in: a
value over its usual level at that time of day, not the level itself. A tree cannot
answer beyond what it saw.

| Learner | Use it for |
|---|---|
| ridge line on the base's offset | the floor every other learner must beat |
| random forest | the first test of a source that has a value at every step; the whole distribution from one fit |
| boosted trees | the last part of the gain, once the inputs stand |
| small neural net | one member of a blend, only when leaving it out costs a clear loss |

A random forest is the fast first tool: few settings, no scaling, cheap to refit.

- **Screen a source** — compare the forest that has the source with one that has the same
  columns with their days shuffled, on the same rows and seeds, paired over held-out
  weeks. NEVER compare with the forest that lacks them: any added column, noise too,
  changes which columns a split may try, and with few inputs that alone looks like a
  gain. Several shuffles show how far apart two nulls lie. To rank inside one fit,
  permute all columns of a source together. NEVER rank by the impurity importance: it
  favours columns with many values and is measured on the training rows.
- **One fit, many thresholds** — give the forest one 0/1 column per threshold of the
  size, from far below the asked bar to far above it. Each split then serves the whole
  distribution, and the column of the asked bar is the chance. Often this beats a
  forest that sees only the asked bar. For any other quantile of the same outcome,
  weight the training rows: equal shares inside each leaf, then the mean over trees.
- **Overlap** — steps minutes apart share their outcome. Give each tree a draw of whole
  days, and inside it steps one horizon apart, with another start per tree; the leaf
  size then counts outcomes. NEVER use the out-of-bag score on overlapping rows: a
  left-out row mostly has its twin in the bag.
- **Settings** — the leaf size and the share of columns tried at a split (start at a
  third) matter; the number of trees only needs to be enough. Choose them on held-out
  weeks: leaves too small and too large both lose.

Teach the size, not only the side, to the other learners too. Blend chances in logits,
clipped away from 0 and 1, and sizes in logs, with fixed simple shares. Then leave each
member out once and drop it when the paired loss is unclear.

## Time

ALWAYS refit on a schedule, each time on outcomes that are complete by then, and score
that walk-forward, because it is what will run. Slow drift between refits: add an
offset per market and part of the day from the model's own errors of the last weeks,
with a short half-life and a ridge toward zero.

A held-out part that ranks many ideas wears out: the first large gains carry over,
small late ones often lose half or more. ALWAYS judge a late idea by its paired
difference over weeks, and say how many ideas the same part has ranked.

## Before it goes live

The live feed is not the research file. ALWAYS score the final model on inputs as thin
as the server stores them: with few quotes a bar, high minus low reads far too low and
a quote count means nothing. List for every input where the server gets it at that
moment, refits and stored outcomes included.
