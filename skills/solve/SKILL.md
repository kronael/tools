---
name: solve
description: Universal entry point — invoke BEFORE any domain skill to pick the best-matching skill from an index of all skills by category. NOT for skill authoring (use wisdom).
when_to_use: "which skill, what should I use, start of task, new task, mid-session new task, prompt after a pause, subagent brief, first message, no skill matched"
user-invocable: true
---

# Solve

Triage every incoming message. Internal only — NEVER emit the section
headings below or words like "Classification:".

## 1. Classify

**Continuation** — a follow-up to current work (yes, ok, a correction, a
reference to something just discussed). Skip steps 2 and 3: the skills
that matched the prior turn still apply until the entity changes.

**New task** — a distinct request, the first message in the session, or
the brief a subagent starts from. A prompt that names a new object of
work — another bug, feature, file set, repo or deliverable — is a new
task whatever opens it: `also`, `and`, `so` and `then` open new tasks as
often as continuations, and two new tasks can arrive a minute apart.
If unsure, treat as new task.

## 2. Recall (new task only)

- Every new task: the diary read WISDOM § Continuity requires.
- The user references prior work, a name you do not recognize, or "what
  we decided": `/recall-memories <term>` — it greps the session
  transcripts. NEVER answer from diary + memory alone.

## 3. Dispatch (new task only)

The listing in the system prompt shows the skills used least as a bare name,
without trigger words. This index holds every skill of the bundle. ALWAYS pick
the category first, then the skill in it. A skill without a hint has its text in
the listing.

- **Languages** — `go`, `py`, `sh`, `sql`, `ts`; `rs`: Rust; `tsx`: React, Next.js,
  web security headers; `htmx`: server-rendered HTML with `hx-*`; `solana`:
  on-chain programs, Anchor, contract audit; `mk`: a Makefile
- **Building** — `software`: the code rules, and runbooks for tests, debugging, a manual-step
  wizard, CI, a CLI, a
  service, a scraper or data pipeline, logs, money, stacked PRs; `ops`: deploy,
  Docker, systemd, Ansible; `server-init`: facts of this host, its ports, disks and
  services; `astgrep`: search or rewrite code by structure; `emacs`: Emacs setup
- **Pages, pictures and text** — `ui`: the screens, elements and style of an app;
  `create`: a landing page, CV, video, art, logo;
  `visual`: fix how a rendered screen looks; `demo`: a terminal recording as GIF or
  MP4; `diagrams`: ASCII diagrams; `writing`: how prose and a page read; `humanize`:
  remove the AI voice; `tweet`: a post or thread on X; `readme`: project docs and
  where each file goes; `caveman`: chat replies
- **Facts and research** — `recall-memories`: what earlier sessions decided or ran;
  `research`: backtests, reports, run tags and their directories; `ingest`: a PDF,
  office file, audio or video into text; `browse`: drive a browser
- **Planning and judging** — `specs`: write, place or retire a spec; `grill-me`:
  question the user until a plan is settled; `eval`: judge a product or UI from one
  lens; `review`: a code review; `refine`: the final pass on a change; `owner`: how
  the owner decides
- **Doing** — `ship`: build a spec-sized change to the end; `fin`: finish without
  stops; `continue`: resume paused work; `fix`: one small bug from a screenshot or a
  short report; `improve`: one targeted improvement; `evolve`: many tries against a score, typed by
  the owner only; `ans`: answer only, touch
  nothing; `next`: park a finding and go on; `bugs`: the queue of open defects
- **Git and GitHub** — `commit`, `merge`, `squash`, `release`, `pr-draft`,
  `gh-comment`; `gh-issue`: file an issue; `worktree`: a second checkout for a
  change, and its removal
- **Memory and rules** — `diary`, `compact-memories`; `learn`: lessons from sessions;
  `wisdom`: write or change a skill or an AGENTS.md
- **Other models** — `dispatch`: choose a worker, a second opinion; `claude`,
  `codex`, `agy`; `pi`: the pi CLI

When neither text nor hint decides between candidates, ALWAYS read their
frontmatter. The index leaves out project and plugin skills, so the same holds for
one of them with a bare name. The directory is `~/.claude/skills/<name>`,
`.claude/skills/<name>` of the project, or the one that the harness gives:

```bash
for d in <directory> <directory>; do sed -n '2,/^---$/p' "$d/SKILL.md"; done
```

A skill whose body is a table of files is a category too: ALWAYS open the file that
its matching row names.

- One skill matches → read its SKILL.md and follow it.
- Several match → take the one whose `NOT for` clause does not exclude
  this case; a language skill loads beside a workflow skill when both apply.
- None match → work from the `software` baseline.
  NEVER force the nearest skill.

## 4. Act

ALWAYS follow WISDOM § The owner before a design answer, plan, review or sub
brief, continuations included. Apply the matched skills; do not mention this one.

A skill reached later by another path — the file-extension hook, the
user naming it, a grep — is a skill whose frontmatter lacks the words
this request used. ALWAYS reconcile the output with it, then add the
missing phrase to its `when_to_use` (`wisdom`).
