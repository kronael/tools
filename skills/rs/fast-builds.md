# Fast dev builds on stable

Read from `SKILL.md` § Development Workflow before adding a profile, linker, cache or `rustflags`
entry to a Rust repo. Nightly codegen: `cranelift.md`. Timings: stable 1.97.1, x86_64 Linux,
2 vCPU, a 2.5k-line binary over 68 dependencies. Method and sources:
https://krons.fiu.wtf/pub/krons/research/rust-dev-builds/

## House default: one block in the root `Cargo.toml`
```toml
[profile.dev]
debug = "line-tables-only"

[profile.dev.package."*"]
debug = false
```
- ALWAYS add the block when a workspace gets its `Cargo.toml`. Clean build 7–15% faster
  (CPU 77 s → 69 s), `target/` 517 MB → 307 MB, binary 61 MB → 19 MB; a one-line rebuild
  stays at 2.3 s.
- NEVER put it in `.cargo/config.toml` — ALWAYS the manifest: Cargo reads config files from
  the working directory upward, so a build started elsewhere misses it.
- `test` inherits `dev`, so `cargo test` and CI get the block; `release` is untouched.
  Backtraces keep file and line for workspace crates; a dependency frame shows the function
  name only.
- NEVER run gdb, lldb or `rust-gdb` on a plain `dev` binary: it holds no variable or type
  info. ALWAYS build that session with `--config profile.dev.debug=true --config
  'profile.dev.package."*".debug=true'`; it recompiles every crate.

## Linker
- NEVER add `linker = "clang"` or `-fuse-ld=lld|mold|wild` for `x86_64-unknown-linux-gnu` —
  ALWAYS keep the default: rustc 1.90 or newer links with its bundled `rust-lld`. Link step:
  rust-lld 0.5 s, mold 1.10.1 0.6 s, GNU ld 2.2 s.
- Every other Linux target links with the system `ld`. ALWAYS put mold in that machine's
  `$CARGO_HOME/config.toml` (`[target.<triple>]`, `rustflags = ["-Clink-arg=-fuse-ld=mold"]`,
  GCC 12.1 or newer; measured on x86_64 only), NEVER in the repo's `.cargo/config.toml`: a
  machine without the linker stops at ``linker `clang` not found`` or `cannot find 'ld'`, the
  flags reach `--release`, and an exported `RUSTFLAGS` (CI's `-Dwarnings`) replaces every
  config `rustflags`.

## Keep Cargo's other defaults
- NEVER set `incremental`, `codegen-units`, `split-debuginfo` or a dependency `opt-level` in
  `dev` for build speed — ALWAYS leave them unset. Measured: `incremental = false` turns a
  2.1 s rebuild into 7.2 s; dependencies at `opt-level = 3` turn a 48 s clean build into
  199 s; `split-debuginfo = "unpacked"` gains nothing.
- NEVER add sccache (`RUSTC_WRAPPER`) for the edit loop — ALWAYS leave that loop to
  incremental compilation: sccache caches no incremental crate and no crate that links. Not
  measured here.
