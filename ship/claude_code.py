from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import signal
import subprocess
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from ship.config import Config, Role


class ClaudeError(RuntimeError):
    def __init__(self, msg: str, partial: str = "", session_id: str = ""):
        super().__init__(msg)
        self.partial = partial
        self.session_id = session_id


class ClaudeUnavailable(ClaudeError):
    """a usage limit or a lost login: no retry helps until the limit
    resets or the owner logs in again, so the run stops with state kept"""


UNAVAILABLE = re.compile(
    r"usage limit reached|session limit|hit your [^\n]{0,40}?(?:limit|cap)"
    r"|not logged in",
    re.IGNORECASE,
)


def is_unavailable(text: str) -> bool:
    return UNAVAILABLE.search(text) is not None


def _git(cwd: str, *args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True).stdout


def _tree_state(cwd: str, ignore_dirs: list[str]) -> str:
    top_out = _git(cwd, "rev-parse", "--show-toplevel").decode().strip()
    if not top_out:
        return ""
    top = Path(top_out).resolve()
    paths = ["--", "."]
    for d in ignore_dirs:
        p = Path(cwd, d).resolve()
        if p != top and p.is_relative_to(top):
            paths.append(f":(exclude){p.relative_to(top)}")
    h = hashlib.sha256()
    h.update(_git(str(top), "rev-parse", "HEAD"))
    h.update(_git(str(top), "status", "--porcelain", "--untracked-files=all", *paths))
    h.update(_git(str(top), "diff", "HEAD", "--binary", *paths))
    return h.hexdigest()


class ClaudeCodeClient:
    """claude CLI wrapper; returns (output, session_id)"""

    def __init__(
        self,
        model: str = "sonnet",
        cwd: str = ".",
        permission_mode: str = "bypassPermissions",
        max_turns: int | None = None,
        role: str = "unknown",
        effort: str = "high",
        timeout: int = 120,
        ignore_dirs: list[str] | None = None,
    ):
        self.model = model
        self.cwd = cwd
        self.permission_mode = permission_mode
        self.max_turns = max_turns
        self.role = role
        self.effort = effort
        self.timeout = timeout
        self.ignore_dirs = ignore_dirs or []
        self._proc: asyncio.subprocess.Process | None = None

    @classmethod
    def for_role(
        cls,
        cfg: Config,
        role: Role,
        name: str = "",
        max_turns: int | None = None,
    ) -> ClaudeCodeClient:
        """client with the role table's model, effort, timeout and mode;
        name overrides the SHIP_ROLE value"""
        rc = cfg.role(role)
        return cls(
            model=rc.model,
            permission_mode=rc.mode,
            max_turns=max_turns,
            role=name or role.value,
            effort=rc.effort,
            timeout=rc.timeout,
            ignore_dirs=[cfg.data_dir, cfg.log_dir, ".ship"],
        )

    async def execute(
        self,
        prompt: str,
        timeout: int | None = None,
        on_progress: Callable[[str], None] | None = None,
        on_text: Callable[[str], None] | None = None,
    ) -> tuple[str, str]:
        """returns (output, session_id); raises ClaudeError on failure/timeout
        and ClaudeUnavailable when a failed call reports a usage limit or
        a lost login

        output is the final result only; on_text receives every assistant
        text block, the final one included, and the plan an ExitPlanMode
        call carries. timeout defaults to the client's. the child runs the
        user's full setup (settings, hooks, skills, CLAUDE.md) and sees
        SHIP_ROLE=<role>, so the user's hooks can tell a ship child from
        an interactive session. in plan mode a change to the worktree
        outside ignore_dirs fails the call
        """
        if timeout is None:
            timeout = self.timeout
        # never --bare: it skips hooks, skills and CLAUDE.md, the setup every
        # role needs; no --tools or --allowedTools either, so the user's
        # permission rules and the mode alone decide
        args = [
            "claude",
            "-p",
            prompt,
            "--model",
            self.model,
            "--effort",
            self.effort,
            "--permission-mode",
            self.permission_mode,
            "--output-format",
            "stream-json",
            "--verbose",
            "--no-session-persistence",
        ]
        if self.max_turns is not None:
            args.extend(["--max-turns", str(self.max_turns)])
        env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
        env["SHIP_ROLE"] = self.role
        read_only = self.permission_mode == "plan"
        tree_before = ""
        if read_only:
            tree_before = await asyncio.to_thread(
                _tree_state, self.cwd, self.ignore_dirs
            )
        proc = await asyncio.create_subprocess_exec(
            *args,
            cwd=self.cwd,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
            limit=16 * 1024 * 1024,  # 16MB, stream-json lines can be large
        )
        self._proc = proc

        result_text = ""
        session_id = ""
        subtype = ""
        is_error = False
        try:
            async with asyncio.timeout(timeout):
                assert proc.stdout is not None
                assert proc.stderr is not None
                async for raw in proc.stdout:
                    line = raw.decode().strip()
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    etype = event.get("type", "")
                    if etype == "assistant":
                        msg = event.get("message", {})
                        for block in msg.get("content", []):
                            if block.get("type") == "text":
                                text = block.get("text", "")
                            elif block.get("name") == "ExitPlanMode":
                                text = block.get("input", {}).get("plan", "")
                            else:
                                continue
                            if on_text:
                                on_text(text)
                            if on_progress:
                                for m in re.finditer(
                                    r"<progress>(.*?)</progress>",
                                    text,
                                ):
                                    on_progress(m.group(1).strip())
                    elif etype == "result":
                        result_text = event.get("result", "")
                        session_id = event.get("session_id", "")
                        subtype = event.get("subtype", "")
                        is_error = event.get("is_error", False) is True
                stderr_bytes = await proc.stderr.read()
                await proc.wait()
        except asyncio.CancelledError:
            await self._kill_proc(proc)
            raise
        except TimeoutError:
            await self._kill_proc(proc)
            self._trace(
                len(prompt),
                len(result_text),
                timeout,
                False,
                prompt=prompt,
                response=result_text,
            )
            raise ClaudeError(
                f"claude CLI timeout after {timeout}s",
                partial=result_text,
                session_id=session_id,
            )
        finally:
            self._proc = None

        stderr_text = stderr_bytes.decode().strip()
        # only a failed call is scanned: a successful report may well
        # mention a limit or a login
        failed = proc.returncode != 0 or is_error
        reported = [t for t in (result_text, stderr_text) if is_unavailable(t)]
        if failed and reported:
            self._trace(
                len(prompt),
                0,
                timeout,
                False,
                prompt=prompt,
                response=result_text,
            )
            raise ClaudeUnavailable(
                f"claude CLI unavailable: {reported[0]}",
                partial=result_text,
                session_id=session_id,
            )

        if read_only:
            tree_after = await asyncio.to_thread(
                _tree_state, self.cwd, self.ignore_dirs
            )
            if tree_after != tree_before:
                self._trace(
                    len(prompt),
                    0,
                    timeout,
                    False,
                    prompt=prompt,
                    response=result_text,
                )
                raise ClaudeError(
                    f"{self.role} changed the worktree in plan mode",
                    partial=result_text,
                    session_id=session_id,
                )

        if proc.returncode != 0:
            error = stderr_text or result_text or f"exit {proc.returncode}"
            self._trace(
                len(prompt),
                0,
                timeout,
                False,
                prompt=prompt,
                response=result_text,
            )
            raise ClaudeError(
                f"claude CLI failed (exit {proc.returncode}): {error}",
                partial=result_text,
                session_id=session_id,
            )

        if not result_text:
            raise ClaudeError(
                "claude CLI returned empty output",
                session_id=session_id,
            )

        if subtype == "error_max_turns":
            raise ClaudeError(
                "reached max turns",
                partial=result_text,
                session_id=session_id,
            )

        self._trace(
            len(prompt),
            len(result_text),
            timeout,
            True,
            prompt=prompt,
            response=result_text,
        )
        return result_text, session_id

    @staticmethod
    async def _kill_proc(proc: asyncio.subprocess.Process) -> None:
        """SIGTERM the process group, SIGKILL after 10s"""
        if proc.returncode is not None:
            return
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except (OSError, ProcessLookupError):
            return
        try:
            await asyncio.wait_for(proc.wait(), timeout=10)
        except asyncio.TimeoutError:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (OSError, ProcessLookupError):
                pass

    def _trace(
        self,
        prompt_len: int,
        response_len: int,
        timeout: int,
        ok: bool,
        prompt: str = "",
        response: str = "",
    ) -> None:
        trace_path = Path(".ship/log/trace.jl")
        try:
            trace_path.parent.mkdir(parents=True, exist_ok=True)
            entry = {
                "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
                "role": self.role,
                "model": self.model,
                "effort": self.effort,
                "prompt_len": prompt_len,
                "response_len": response_len,
                "timeout": timeout,
                "ok": ok,
                "prompt": prompt,
                "response": response,
            }
            with open(trace_path, "a") as f:
                f.write(json.dumps(entry) + "\n")
        except OSError:
            pass
