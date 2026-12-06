# Aspect: simplify

A candidate removes code and keeps every behaviour: dead code, a forwarder or
wrapper with one caller, two near-copies of one function, an abstraction with
one implementation, a config knob nothing sets.

- **Evidence:** the language's dead-code tool (`deadcode ./...`, `vulture`,
  `ts-prune`, `cargo +nightly udeps`), a duplicate search (`ast-grep`,
  `jscpd`), and callers counted by the language server, NEVER by a text grep
  alone.
- **Number:** production lines removed (`wc -l` over non-test files), with the
  test count unchanged and green.
- **Bar:** at least 30 production lines removed, or one exported name or
  interface method gone.
- ALWAYS check that a "dead" symbol has no caller through reflection, a build
  tag, a plugin registry or a test-only seeding path before deleting it.
- NEVER count a moved line as removed, and NEVER shorten code by packing it
  denser: fewer lines at the same complexity is not a simplification.
