from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path

from ship.claude_code import ClaudeCodeClient
from ship.claude_code import ClaudeError
from ship.claude_code import ClaudeUnavailable
from ship.config import Config
from ship.config import Role
from ship.display import display, log_entry
from ship.judge import EXIT_UNAVAILABLE
from ship.judge import Judge
from ship.prompts import WORKER
from ship.state import StateManager
from ship.types_ import Task, TaskStatus


class Worker:
    """executes tasks from queue using claude code CLI"""

    def __init__(
        self,
        worker_id: str,
        cfg: Config,
        state: StateManager,
        project_context: str = "",
        override_prompt: str = "",
        judge: Judge | None = None,
        spec_files: str = "",
    ):
        self.worker_id = worker_id
        self.cfg = cfg
        self.state = state
        self.project_context = project_context
        self.override_prompt = override_prompt
        self.judge = judge
        self.spec_files = spec_files
        self.claude = ClaudeCodeClient.for_role(
            cfg,
            Role.WORKER,
            name=f"worker-{worker_id}",
            max_turns=cfg.max_turns,
        )

    def _is_halted(self) -> bool:
        return self.judge is not None and self.judge.halted is not None

    async def run(self, queue: asyncio.Queue[Task]) -> None:
        """take tasks until cancelled or the judge halts; a task taken
        after a halt stays PENDING for the next launch"""
        logging.info(f"{self.worker_id} starting")

        try:
            while True:
                task = await queue.get()
                try:
                    if self._is_halted():
                        logging.info(f"{self.worker_id} halted")
                        return
                    status = await self._execute(task)
                finally:
                    queue.task_done()
                if self.judge:
                    self.judge.finish_step(status)
        except asyncio.CancelledError:
            logging.info(f"{self.worker_id} stopping")
            raise

    async def _execute(self, task: Task) -> TaskStatus:
        short_desc = task.description[:60]
        display.event(f"  [{self.worker_id}] {short_desc}", min_level=2)

        if self.judge:
            self.judge.set_worker_task(self.worker_id, task.description)

        tidx, tsummary = display.task_info(task.description)
        display.set_worker_progress(
            self.worker_id,
            tidx,
            tsummary,
            "starting\u2026",
        )

        await self.state.update_task(task.id, TaskStatus.RUNNING)

        progress_log: list[str] = []

        try:
            data = Path(self.cfg.data_dir)
            prompt = WORKER.format(
                context=(
                    f"Project: {self.project_context}\n\n"
                    if self.project_context
                    else ""
                ),
                timeout_min=self.cfg.task_timeout // 60,
                description=task.description,
                plan_path=str(data / "PLAN.md"),
                project_path=str(data / "PROJECT.md"),
                spec_content=self._read_spec(),
                log_path=str(data / "LOG.md"),
            )
            if self.override_prompt:
                prompt = f"Override instructions: {self.override_prompt}\n\n{prompt}"
            if self.cfg.verbosity >= 3:
                sep = "=" * 60
                display.event(
                    f"\n{sep}\nPROMPT TO CLAUDE:\n{sep}\n{prompt}\n{sep}\n",
                    min_level=3,
                )

            head_before = await self._git_head()

            def on_progress(msg: str) -> None:
                display.event(
                    f"  [{self.worker_id}] {msg}",
                    min_level=2,
                )
                display.set_worker_progress(
                    self.worker_id,
                    tidx,
                    tsummary,
                    msg,
                )
                progress_log.append(msg)

            texts: list[str] = []
            result, session_id = await self.claude.execute(
                prompt,
                on_progress=on_progress,
                on_text=texts.append,
            )

            status, followups, summary = self._parse_output("\n".join(texts) or result)

            if status == "partial":
                await self.state.update_task(
                    task.id,
                    TaskStatus.FAILED,
                    error="worker reported partial",
                    result=result,
                    followups=followups,
                )
                log_entry(f"partial: {task.description[:60]}")
                display.event(f"  [{self.worker_id}] partial", min_level=2)
                logging.warning(f"{self.worker_id} partial: {task.description}")
                return TaskStatus.FAILED

            await self.state.update_task(
                task.id,
                TaskStatus.COMPLETED,
                result=result,
                summary=summary,
                session_id=session_id,
            )
            if self.judge:
                updated = Task(
                    id=task.id,
                    description=task.description,
                    files=task.files,
                    status=TaskStatus.COMPLETED,
                    result=result,
                )
                self.judge.notify_completed(updated)
            git_summary = await self._git_diff_stat(head_before)
            suffix = f" ({git_summary})" if git_summary else ""
            label = summary or task.description[:60]
            log_entry(f"done: {label}{suffix}")
            display.event(
                f"  [{self.worker_id}] done: {label}{suffix}",
                min_level=2,
            )
            logging.info(f"{self.worker_id} completed: {task.description}")
            return TaskStatus.COMPLETED

        except ClaudeUnavailable as err:
            await self.state.update_task(
                task.id,
                TaskStatus.FAILED,
                error=str(err),
                result=err.partial,
            )
            display.event(f"  [{self.worker_id}] stopped: {err}")
            logging.error(f"{self.worker_id} stopped: {task.description}: {err}")
            if self.judge:
                self.judge.halt(str(err), EXIT_UNAVAILABLE)
            return TaskStatus.FAILED

        except ClaudeError as e:
            error_msg = str(e) if str(e) else type(e).__name__
            summary = ""
            if e.partial:
                summary = e.partial
            elif progress_log:
                summary = "progress before failure:\n" + "\n".join(
                    f"- {p}" for p in progress_log[-10:]
                )
            result_text = summary or error_msg
            status, followups, _ = self._parse_output(result_text)
            await self.state.update_task(
                task.id,
                TaskStatus.FAILED,
                error=error_msg,
                result=result_text,
                followups=followups,
            )
            if "timeout" in error_msg.lower():
                display.event(
                    f"  [{self.worker_id}] timeout after {self.cfg.task_timeout}s"
                )
                logging.warning(f"{self.worker_id} {error_msg}: {task.description}")
            else:
                display.event(f"  [{self.worker_id}] error: {error_msg}")
                logging.error(
                    f"{self.worker_id} failed: {task.description}: {error_msg}"
                )
            return TaskStatus.FAILED

        except Exception as e:
            error_msg = str(e) if str(e) else type(e).__name__
            await self.state.update_task(task.id, TaskStatus.FAILED, error=error_msg)
            display.event(f"  [{self.worker_id}] error: {error_msg}")
            logging.error(f"{self.worker_id} failed: {task.description}: {error_msg}")
            return TaskStatus.FAILED

        finally:
            display.clear_worker(self.worker_id)
            if self.judge:
                self.judge.clear_worker_task(self.worker_id)

    def _read_spec(self) -> str:
        """read spec files into a string for the worker prompt"""
        if not self.spec_files:
            return "(no spec provided)"
        parts = []
        for name in self.spec_files.split(", "):
            p = Path(name)
            try:
                parts.append(p.read_text().strip())
            except OSError:
                parts.append(f"(could not read {name})")
        return "\n\n".join(parts)

    def _parse_output(self, text: str) -> tuple[str, list[str], str]:
        m = re.search(r"<status>(done|partial)</status>", text)
        status = m.group(1) if m else "done"

        followups: list[str] = []
        block = re.search(r"<followups>(.*?)</followups>", text, re.DOTALL)
        if block:
            followups = [
                d.strip()
                for d in re.findall(r"<task>(.*?)</task>", block.group(1), re.DOTALL)
                if d.strip()
            ]

        sm = re.search(r"<summary>(.*?)</summary>", text, re.DOTALL)
        summary = sm.group(1).strip() if sm else ""

        return status, followups, summary

    async def _git_head(self) -> str:
        """snapshot current HEAD"""
        try:
            proc = await asyncio.create_subprocess_exec(
                "git",
                "rev-parse",
                "HEAD",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            out, _ = await proc.communicate()
            return out.decode().strip()
        except Exception:
            return ""

    async def _git_diff_stat(self, old_head: str) -> str:
        """compact diff stat: '5 files, +120/-30'"""
        if not old_head:
            return ""
        try:
            proc = await asyncio.create_subprocess_exec(
                "git",
                "diff",
                "--shortstat",
                old_head,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            out, _ = await proc.communicate()
            text = out.decode().strip()
            if not text:
                return ""
            files = re.search(r"(\d+) file", text)
            ins = re.search(r"(\d+) insertion", text)
            dels = re.search(r"(\d+) deletion", text)
            f = files.group(1) if files else "0"
            i = ins.group(1) if ins else "0"
            d = dels.group(1) if dels else "0"
            return f"{f} files, +{i}/-{d}"
        except Exception:
            return ""
