# Aspect: speed

A candidate makes a path a user or the test suite waits on measurably faster:
a hot loop, a query in a loop, a repeated parse or allocation, a serial wait
that can overlap, a slow test.

- **Evidence:** a profile or a timing of the real path (`go test -bench` with
  `-cpuprofile`, `py-spy`, `perf`, `hyperfine`, the test runner's per-test
  durations), NEVER a guess from reading code.
- **Number:** the median of at least 5 runs before and after, on the same host
  and command, with the spread.
- **Bar:** at least 20% faster on the measured path, with the difference
  larger than the spread.
- ALWAYS keep the benchmark or the timing command in the pull-request body so
  the reviewer reruns it.
- NEVER trade correctness, a bound or a timeout for speed, and NEVER add a
  cache that has no invalidation rule.
