# Python — async, threads and subprocesses

Read with `SKILL.md` before the first edit of async code.

## Async
- NEVER manually close async context managers (corrupts asyncpg) — ALWAYS `async with`
- ALWAYS return batches from data-fetch functions; use iterators when the caller controls scheduling or consumption.
- NEVER send short local file I/O (`open`, `stat`, `exists`, a small read, a chunk
  write) to a thread or `aiofiles`, which is the same thread pool — the handoff costs
  more than the I/O. ALWAYS run it inline and silence ruff with `# noqa: ASYNC230` /
  `ASYNC240` plus a one-clause reason.
- ALWAYS run long blocking work (unpacking a large archive) through the project's one
  shared `to_thread` helper — NEVER a per-module wrapper.
- ALWAYS write a thread's output through `.part` + `os.replace`, so a cancel leaves
  only a file the next run replaces; work that must stop on cancel ALWAYS runs as a
  subprocess — a thread cannot be cancelled.
- ALWAYS have a retry helper take a plain backoff sequence and `iter()` it on each
  call (`@retry(BACKOFF, …)`) — NEVER make call sites pass `lambda: iter(...)`.
- Use `async with asynccontextmanager` for resource cleanup, never bare `try/finally` for pools/connections

## Subprocesses
- ALWAYS start one with `asyncio.create_subprocess_exec(..., start_new_session=True)`
  — NEVER the stdlib `subprocess` from async code, it blocks the loop. The new
  session keeps Ctrl-C off the child and gives it a process group to signal.
- ALWAYS run it inside the project's one async context manager that yields the
  process: a normal block exit waits for it and reaps it; an exception or a cancel
  sends SIGTERM to the group, waits a grace period, sends SIGKILL, and reaps. NEVER
  a hand-rolled `os.killpg` at a call site.
- ALWAYS implement artifact capture and compression in the top-level Python
  runner when the whole orchestration stack is Python — NEVER require shell
  redirection for it
