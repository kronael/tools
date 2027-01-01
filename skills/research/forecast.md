# Forecast — how a model that beats a strong base is built

For a forecast of a price, a size or a chance from time series. `method.md` owns what its
score must carry, `search.md` the tuning of a knob.

## Does the target pay

ALWAYS test before the first model that a better forecast earns something. First count what
limits the business where the forecast is used: which rule blocks each opening, what ends each
position and how long a place stays empty. Often one of these rules costs more than any
forecast can win: test that rule first.

Then give the true answers every choice the forecast will have: which option takes the scarce
place, and when to skip a weak moment. NEVER force the skipping: a fixed share measures the lost
volume, not the answers. Try several shares, none included, and choose the share on other paths
than the ones that judge it. Compare with the rule as it is and with answers from the wrong time
that choose and skip as often; do the same with the true answers mixed half with chance.

Judge the gain against the spread that a harmless change makes, such as the same random choice
with another seed: on few simulated paths a paired t of 2 appears from nothing. When the true
answers do not pay, change the target or the rule. When only the full answers pay, a real
forecast is unlikely to. NEVER take ranking power offline as proof: it often does not convert.

## Information first, tuning last

ALWAYS look for new information first, then a new learner, then adapting to recent weeks, and
tune last. A part of the error that every learner leaves where it was lacks information: look
for a source there. ALWAYS map the error by the groups of the data, such as market and hour of
day, as shares of the whole with the largest single misses, on data the score does not use.
Show the map to the owner: a person who knows the domain names the missing source from it.

## Outside sources

- ALWAYS store a source as rows of `known_at, at, kind, source`: when the row became public,
  the moment it speaks of, what it is, and the full URL that shows it. A moved event keeps
  its first row and gets a new one.
- ALWAYS take `known_at` from evidence: the publisher's date, a feed's time stamp or the
  capture time of a web archive. NEVER from a rule of thumb, and NEVER a date or an event
  from a model's memory: a language model knows how the year went.
- **Leak** — ALWAYS shift the prices before the model gets them, so that the newest bar a step
  can read closed before it: a bar still open then cannot be read at all. ALWAYS run the cut
  test too, though it only samples: delete all rows and prices after each of some twenty
  random moments and run again. No forecast before a moment may change.
- **Screen** — ALWAYS compare a source with itself at the wrong time, on the same rows and
  seeds, paired over held-out weeks: a calendar moved by one weekday, any other series with
  its days shuffled. Several shuffles show how far two nulls lie apart. NEVER compare a
  forest with the forest that lacks the columns: any added column, noise too, changes which
  columns a split may try, and with few inputs that alone reads as a gain.
- ALWAYS prove a screen first, on a source known to help and on that source moved in time: a
  screen that misses the known source says nothing about a new one.
- **Rare events** — a forest with large leaves cannot see them: one kind has fewer rows than
  a leaf. Fit them as a second stage on the forest's logit: for each kind one effect that
  fades with the time until the event and one with the time since, each pulled toward the
  mean of all kinds.

## Learners

ALWAYS give a learner the base's own forecast: as an offset, in logits for a chance and in
logs for a size, or as one more input for a tree. ALWAYS give a tree relative inputs, a value
over its usual level at that time of day: a tree cannot answer beyond the levels it saw.

A ridge line on the base's offset is the floor that every other learner must beat. A random
forest is the first test of a source. Boosted trees take the last part of the gain, once the
inputs stand. A small neural net is at most one member of a blend.

- **Many thresholds, one forest** — for the chance that a size passes a threshold, give the
  forest one 0/1 column per threshold, from far below the asked one to far above it. Each
  split then serves the whole distribution, and the column of the asked threshold is the
  chance. The other learners fit the size too (`method.md` § Scoring rules).
- **Overlap** — rows minutes apart share their outcome. Give each tree a draw of whole days,
  and inside it steps one horizon apart with another start per tree: the leaf size then
  counts outcomes. NEVER read the out-of-bag score of a row bootstrap: a left-out row has
  its twin in the bag.
- **Blend** — blend chances in logits, clipped away from 0 and 1, and sizes in logs, with
  fixed simple shares. Leave each member out once, and drop it when the paired loss is not
  clear.

## Refits and drift

ALWAYS score the model as it will run: refit on a schedule, each fit on outcomes that are
complete by then. For slow drift between refits, add an offset per group from the model's own
errors of the last weeks, with a short half-life and a ridge toward zero.

A held-out part that has ranked many ideas flatters the next one. ALWAYS judge a late idea by
its paired difference over weeks, and say how many ideas that part has ranked.

## Before it goes live

ALWAYS score the final model on inputs as thin as the server stores them: with few quotes a
bar, high minus low reads far too low and a quote count means nothing. ALWAYS list for every
input where the server gets it at that moment, refits and stored outcomes included.
