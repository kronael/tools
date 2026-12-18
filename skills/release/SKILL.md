---
name: release
description: Prepare a release. NOT for a single commit (use commit).
when_to_use: "release, release it, do a release, prepare a release, cut a release, tag a release, finalize the crate or package, publish to crates.io/npm/PyPI"
user-invocable: true
---

# Release

Finalizing a library for an external audience — extraction from a host repo,
competitor survey, honest benchmarks, rtrb-style README, release verification
— is `library.md`: read it and run it first, then the process below for the
version, CHANGELOG and tag.

## Process

0. **Read local AGENTS.md** — `Read` the project's `AGENTS.md` (at CWD).
   Look for a `## Release` section. Any directive there **overrides** the
   defaults in this skill. Common overrides to watch for:
   - `No tagged releases` → skip step 6 entirely (no `git tag`)
   - Custom checklist → run those steps instead of (or in addition to) step 4
   - Pinned version file or changelog path → use that instead of discovering
   Apply found overrides before proceeding. If the section is absent, use
   skill defaults throughout.

1. **Detect scope** — ALWAYS fetch origin and merge `origin/<default head>`
   (`merge`) first; NEVER cut a release from a tree behind origin. Then
   `git tag --list` + `git log` since last tag.
   - No prior tags → first release. Default `v0.1.0` (matches pyproject's
     usual default); skip the bump step if pyproject already says it.
1.5. **Refine** — ALWAYS run `/refine` over `git diff <last>..HEAD` (the whole
   tree on a first release) before bumping anything. A bare "release" implies
   it — NEVER ask whether to refine. ALWAYS use refine's one whole-change
   audit over this release scope; it sizes any context reviews. `dispatch`
   selects the audit route and honors an explicit project override. NEVER
   substitute another model when that route is unavailable. A simple change
   needs no duplicate context pass; NEVER add a second whole-range opinion.
   Findings settle in refine step 7 and apply through step 8, NEVER in main
   context. Any change landing after the refine, other than the
   refine's own commits and the release commit, reruns it — NEVER tag code the
   refine did not see.
2. **Version bump** — patch default; components never carry (see Rules).
   Discover the version file:
   - Python: `pyproject.toml` `version = "..."` (each subdir pyproject
     in a monorepo gets bumped independently)
   - Rust: `Cargo.toml` `version = "..."`
   - JS/TS: `package.json` `"version": "..."`
   - AGENTS.md may pin which file is canonical when multiple exist;
     otherwise discover the deepest one and bump there.
   - ALWAYS bump the project version wherever `README.md`/`AGENTS.md` state it.
3. **Changelog** — `CHANGELOG.md` at repo root.
   - File exists with `[Unreleased]` → move to `[vX.Y.Z] — YYYYMMDD`.
   - File missing → create one ONLY when the project publishes versions to
     outside consumers (`readme` → `topology.md`), with one section
     `[vX.Y.Z] — YYYYMMDD` and no `[Unreleased]` placeholder; otherwise no
     file is created and the `Full notes:` line drops.
   - Multi-deployable repos (sibling subdirs with own pyproject) —
     each subdir that keeps a changelog has its OWN `CHANGELOG.md` for
     that deployable. Root changelog summarises across them.
   - Empty since-last-tag → generate entries from `git log <last>..HEAD`.
3.5. **Distill to ~20%.** Re-read the just-written entry — or, with no
   CHANGELOG, write the text from `git log <last>..HEAD`. Two passes:

   **Pass A — the `>` blockquote (broadcast).** This is the verbatim
   chat-broadcast — what the user reads in Telegram/Discord/email.
   Shape:

   ```markdown
   > <project> vX.Y.Z — <3-6 word tagline>
   >
   > <one sentence: what changed, why a user cares>
   >
   > • <change> — <what now works better>
   > • ...
   >
   > Full notes: <changelog URL>
   ```

   Audience: a sharp, curious 13-year-old skimming a channel AND an
   engineer asking "is this real?". Accessible, not dumbed down.

   - **Lede sentence** (≤ 22 words) is the ONLY prose permitted. Plain
     English distillation: a skimmer must learn what shipped from this
     sentence alone. Not a teaser.
     - Good: `Replies to the bot now count as mentions, so the agent actually answers when you tap reply.`
     - Bad: `We're excited to introduce a powerful new mention-detection pipeline.` (puffery)
     - Bad: `Promotes inbound reply_to_id to verb=mention via the ring-buffer matcher.` (jargon)
   - **Bullets**: 3–6 lines, ≤ 100 chars each. Each is a technical
     change framed as user-observable behavior. Name the API/verb —
     engineers want the hook — but lead with what now works.
     - Good: `• Routes get a #observe mode — store messages as context without firing the agent.`
     - Bad: `• Refactored impulse_config into match-key seq priority.` (no behavior delta)
   - **Banned**: "powerful", "seamless", "robust", "excited to announce",
     "we've improved", "various", exclamation marks (unless something
     actually exploded), emoji decoration, migration numbers, file
     paths, commit SHAs, internal symbol names without context.
   - **Group only when forced**: >6 bullets → collapse related ones
     (`• Voice & media — send_voice + per-platform dispatch`). 3 sharp
     bullets beat 6 padded ones.
   - Project may pin tagline/footer in its AGENTS.md `## Announcing`
     section — that overrides.

   **Pass B — the `### Added / ### Changed / ### Fixed` body.**
   Maintainer-facing. Compress to ~20% of raw commit-log paraphrase.

   - Keep only what a user, operator or caller of the component must
     know: new or removed features, modes, flags and config keys;
     changed behaviour or data format; breaking changes; deploy steps.
     Leave out how it works, function and module names, refactors,
     tests, evidence and reasons; those live in the code, the docs and
     the PR. An entry with nothing user-visible is one line.
   - One bullet = one sentence, at most 100 characters, NEVER a
     paragraph. A PR's entry is 1-6 bullets. Drop commit SHAs and
     internal-only file paths (migration numbers and
     `Spec: specs/X.md` pointers stay).
   - Collapse synonymous bullets across sections.
   - If total body bullets ≤ 5, collapse to a single un-headed list.
   - Preserve at full detail (never trim): security fixes, breaking
     changes, env-var renames, schema migrations, anything the
     blockquote already advertises as headline.
   - Preserve verbatim: the `>` blockquote, any `### Operator note`,
     `### Schema` env/migration tables.
   - Report ratio: "body 84 → 18 lines (21%)". Abort and ask if
     compression would drop a load-bearing item.

   Sizing guide: most entries land in the 15–30 line range after
   distill. 80+ line bodies are the smell. Look at the prior 3-5
   entries in this repo for what the project considers a typical wave.

   Then REVIEW-ON-WISDOM (WISDOM § Git) over both passes, with the Banned
   list and Pass B's preserve rules as the shape checklist. The tag message
   carries this blockquote. NEVER create a GitHub release object
   (`gh release create`) — the annotated tag is the release, and its push is
   the publication.
4. **Verify** — `make test`, `make smoke` if defined, and every release gate
   the project's AGENTS.md names. For monorepos with sibling deployables, run
   each subdir's `make test` too. Before the first gate, read each target for
   its required variables and set them; run a gate that needs `sudo`, docker
   or a tool cache outside the agent sandbox.
4.5. **Critique gate when unclear.** If verification passes but the release is
   still not obviously good enough from context, run the relevant critique lens
   before committing:
   - demo/readiness uncertainty → `eval` CEO lens
   - production/SLA/operations uncertainty → `eval` CTO lens
   - hostile input, corrupted state, replay, concurrency, exploitability, or
     "this needs a no-bullshit deep pass" → `eval` red lens
   - first-run comprehensibility or local tryability uncertainty → `eval`
     novice lens

   Treat any hold from those lenses as release-blocking unless the user
   explicitly accepts the risk in the release notes.
5. **Commit** — version files + the CHANGELOG(s) the repo keeps in one
   `release: vX.Y.Z` commit.
6. **Tag** — an ANNOTATED tag on the release commit whose message is the
   step-3.5 blockquote: `git tag -a vX.Y.Z -F <message file>`. ONE tag per repo
   (subdir versions track in their own pyprojects). **Collision-safe, ALWAYS:**
   - Pick a version NOT already tagged. If `git rev-parse -q --verify vX.Y.Z`
     succeeds, that version is taken — bump to the next free patch (prevents a
     duplicate when a rebase or a parallel release already minted it).
   - A tag already on origin (`git ls-remote --tags origin`) is reported,
     NEVER re-pointed. If an unpushed tag name points at a DIFFERENT / orphaned
     commit (e.g. rebased away), recreate it the same way:
     `git tag -d vX.Y.Z && git tag -a vX.Y.Z -F <message file>`. NEVER
     leave a version tag on an orphaned commit.
   - After a rebase renumbers releases, re-point EVERY affected tag (delete the
     stale ones, re-tag the rebased release commits as annotated tags) and
     verify each `vX.Y.Z` resolves to a commit on HEAD's history.

## Rules

- ALWAYS an ANNOTATED tag on the release commit, its message the step-3.5
  blockquote (`git tag -a vX.Y.Z -F <message file>`); pick a version NOT already
  tagged (bump past collisions), and recreate (`git tag -d` then re-tag) any tag
  that collides or points at an orphaned commit — NEVER mint a duplicate or
  leave a dangling version tag
- ALWAYS refine before the version bump, sized by the step-1.5 first pass — NEVER
  release a change the refine did not see, other than the refine's own commits
  and the release commit
- NEVER compress the `>` blockquote past the rules above — it's broadcast verbatim
- NEVER drop security fixes, breaking changes, schema migrations, env renames during distill
- ALWAYS bump the patch unless the user asks for minor or major. MAJOR, MINOR
  and PATCH are independent integers that never carry: `0.3.99` → `0.3.100`,
  `1.9.0` → `1.10.0`. NEVER roll a `99` or a `9` into the next component —
  `0.3.99` → `0.4.0` is a minor bump nobody asked for
- No changes since last tag → "nothing to release", stop
- If the release evidence is ambiguous, do not guess. Run the smallest critique
  lens that can resolve the ambiguity before the release commit.
- First release with no prior tag → tag whatever pyproject already
  says (typically 0.1.0). Don't fabricate a 0.0.0 → 0.1.0 bump just
  to have a delta.
- Monorepo sibling deployables → ONE `git tag` at repo root; each
  deployable's pyproject version is independent of the tag
