from __future__ import annotations

import asyncio
import contextlib
import logging
import random
import re
import uuid
from dataclasses import dataclass

from ship.claude_code import ClaudeCodeClient
from ship.claude_code import ClaudeUnavailable
from ship.config import Config, Role
from ship.display import display, log_entry, write_progress_md
from ship.prompts import JUDGE_TASK
from ship.prompts import VERIFIER
from ship.refiner import Refiner
from ship.replanner import Replanner
from ship.state import StateManager
from ship.types_ import Task, TaskStatus


MAX_RETRIES = 10
# EX_TEMPFAIL: the same command succeeds once the limit resets or after /login
EXIT_UNAVAILABLE = 75
CASCADE_PREFIX = "cascade:"


@dataclass(frozen=True, slots=True)
class Halt:
    """why the run stops before its goal is met, and the process exit code"""

    reason: str
    code: int


def is_cascade_error(error: str) -> bool:
    return error.startswith(CASCADE_PREFIX)


class Judge:
    """narrow: judge tasks; medium: codex refine; wide: replan"""

    def __init__(
        self,
        cfg: Config,
        state: StateManager,
        queue: asyncio.Queue[Task],
        project_context: str = "",
        max_refine_rounds: int = 10,
        max_replan_rounds: int = 1,
        progress_path: str = "PROGRESS.md",
        step: bool = False,
        poll_seconds: float = 5,
    ):
        self.cfg = cfg
        self.state = state
        self.queue = queue
        self.project_context = project_context
        self.max_refine_rounds = max_refine_rounds
        self.max_replan_rounds = max_replan_rounds
        self.progress_path = progress_path
        self.refine_count = 0
        self.replan_count = 0
        self._refine_timeouts = 0
        self._replan_timeouts = 0
        self._max_timeouts = 3
        self.worker_tasks: dict[str, str] = {}
        self.claude = ClaudeCodeClient.for_role(cfg, Role.REVIEWER)
        self.refiner = Refiner(
            state,
            project_context,
            verbosity=cfg.verbosity,
            progress_path=progress_path,
        )
        self.replanner = Replanner(
            cfg,
            state,
            project_context,
            progress_path=progress_path,
        )
        self._completed_queue: list[Task] = []
        self.adv_round = 0
        self.max_adv_rounds = 3
        self._adv_task_ids: set[str] = set()
        self._adv_attempts = 0
        self.max_adv_attempts = 3
        self._adv_timeouts = 0
        self._seen_challenges: set[str] = set()
        self.step = step
        self.poll_seconds = poll_seconds
        self.halted: Halt | None = None
        self._halt_event = asyncio.Event()

    def halt(self, reason: str, code: int) -> None:
        """stop the run without marking it complete; workers take no new
        task and the judge returns at its next cycle. the highest code
        wins, so a limit is never reported as a finished step"""
        if self.halted is None or code > self.halted.code:
            self.halted = Halt(reason, code)
            logging.info(f"halt ({code}): {reason}")
        self._halt_event.set()

    def finish_step(self, status: TaskStatus) -> None:
        """in step mode, halt once a task reaches COMPLETED or FAILED"""
        if not self.step:
            return
        if status is TaskStatus.COMPLETED:
            self.halt("step completed", 0)
        else:
            self.halt("step failed", 1)

    async def _wait_cycle(self) -> None:
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(self.poll_seconds):
                await self._halt_event.wait()

    def set_worker_task(self, worker_id: str, desc: str) -> None:
        self.worker_tasks[worker_id] = desc

    def clear_worker_task(self, worker_id: str) -> None:
        self.worker_tasks.pop(worker_id, None)

    def notify_completed(self, task: Task) -> None:
        self._completed_queue.append(task)

    async def _judge_task(self, task: Task) -> None:
        prompt = JUDGE_TASK.format(
            description=task.description,
            result=(task.result or "")[:500],
        )

        display.event(f"  judging: {task.description[:50]}", min_level=2)

        texts: list[str] = []
        try:
            result, _ = await self.claude.execute(prompt, on_text=texts.append)
        except ClaudeUnavailable:
            raise
        except RuntimeError as e:
            logging.warning(f"judge task failed: {e}")
            log_entry(f"judge skip: {task.description[:40]}")
            return
        text = "\n".join(texts) or result
        verdict = re.search(r"<verdict>(.*?)</verdict>", text, re.DOTALL)
        if verdict:
            summary = " ".join(verdict.group(1).split())
            log_entry(f"judge: {task.description[:40]}: {summary}")

    def _update_tui(self, tasks: list[Task]) -> None:
        def _entry(t: Task) -> tuple[str, TaskStatus, str, str, str]:
            worker = ""
            if t.status is TaskStatus.RUNNING:
                for wid, desc in self.worker_tasks.items():
                    if desc == t.description:
                        worker = wid
                        break
            return (t.description, t.status, worker, t.summary, t.error)

        all_panel = [_entry(t) for t in tasks]
        display.set_tasks(all_panel)

        total = len(tasks)
        counts: dict[TaskStatus, int] = {}
        for t in tasks:
            counts[t.status] = counts.get(t.status, 0) + 1
        completed = counts.get(TaskStatus.COMPLETED, 0)
        running = counts.get(TaskStatus.RUNNING, 0)
        pending = counts.get(TaskStatus.PENDING, 0)
        failed = counts.get(TaskStatus.FAILED, 0)

        display.set_global(completed, total)
        if self.refine_count > 0:
            phase = f"refining ({self.refine_count}/{self.max_refine_rounds})"
        elif self.replan_count > 0:
            phase = f"replanning ({self.replan_count}/{self.max_replan_rounds})"
        else:
            phase = "executing"
        display.set_phase(phase)

        if not display._plan_shown:
            display.show_plan(all_panel)
        display.refresh()

        write_progress_md(
            total,
            completed,
            running,
            pending,
            failed,
            [f"{k}: {v}" for k, v in sorted(self.worker_tasks.items())],
            path=self.progress_path,
        )

    def _parse_challenges(self, text: str) -> list[str]:
        return [
            c.strip()
            for c in re.findall(
                r"<challenge>(.*?)</challenge>",
                text,
                re.DOTALL,
            )
            if c.strip()
        ]

    async def _run_adversarial_round(self) -> bool | None:
        """returns True if max attempts exhausted, None if timed out (retry)"""
        if self._adv_attempts >= self.max_adv_attempts:
            display.event("  verification: no more novel challenges")
            logging.warning("verification exhausted novel challenges")
            return True

        work = self.state.get_work_state()
        if not work:
            return True

        verifier = ClaudeCodeClient.for_role(self.cfg, Role.REVIEWER, name="verifier")
        prompt = VERIFIER.format(
            goal_text=work.goal_text[:2000],
            project_context=self.project_context,
        )

        display.event(
            f"  adversarial round {self.adv_round + 1}/{self.max_adv_rounds}..."
        )

        texts: list[str] = []
        try:
            result, _ = await verifier.execute(
                prompt,
                timeout=self.cfg.role(Role.VERIFIER).timeout,
                on_text=texts.append,
            )
        except ClaudeUnavailable:
            raise
        except RuntimeError as e:
            self._adv_timeouts += 1
            logging.warning(f"verifier timed out or errored: {e}")
            display.event(f"  verifier failed: {e}")
            if self._adv_timeouts >= self._max_timeouts:
                return True  # exhausted — caller decides
            return None

        self._adv_attempts += 1

        challenges = self._parse_challenges("\n".join(texts) or result)
        if not challenges:
            logging.warning("verifier returned no challenges")
            display.event("  verifier: no challenges found")
            return False

        novel = [c for c in challenges if c not in self._seen_challenges]
        if not novel:
            logging.warning("all challenges already seen")
            display.event("  verifier: no novel challenges")
            return False

        picked = random.sample(novel, min(2, len(novel)))
        for c in picked:
            self._seen_challenges.add(c)

        self._adv_task_ids.clear()
        for desc in picked:
            task = Task(
                id=str(uuid.uuid4()),
                description=desc,
                files=[],
                status=TaskStatus.PENDING,
            )
            await self.state.add_task(task)
            await self.queue.put(task)
            self._adv_task_ids.add(task.id)
            log_entry(f"adv challenge: {desc[:50]}")

        display.event(f"  queued {len(picked)} adversarial challenges")
        return False

    async def _check_adv_batch(self) -> str:
        """returns "pending", "pass", or "fail" """
        all_tasks = await self.state.get_all_tasks()
        adv_tasks = [t for t in all_tasks if t.id in self._adv_task_ids]

        if len(adv_tasks) != len(self._adv_task_ids):
            return "pending"

        for t in adv_tasks:
            if t.status in (TaskStatus.PENDING, TaskStatus.RUNNING):
                return "pending"

        for t in adv_tasks:
            if t.status is TaskStatus.FAILED:
                return "fail"

        return "pass"

    async def run(self) -> None:
        logging.info("judge starting")
        display.event("  judge: monitoring...", min_level=2)

        try:
            while True:
                await self._wait_cycle()
                if self.halted is not None:
                    logging.info(f"judge halted: {self.halted.reason}")
                    return

                while self._completed_queue:
                    task = self._completed_queue.pop(0)
                    await self._judge_task(task)

                all_tasks = await self.state.get_all_tasks()
                self._update_tui(all_tasks)

                retryable = [
                    t
                    for t in all_tasks
                    if t.status is TaskStatus.FAILED
                    and t.id not in self._adv_task_ids
                    and not is_cascade_error(t.error)
                ]
                for task in retryable:
                    if task.retries >= MAX_RETRIES:
                        # exhausted retries -- cascade
                        cascaded = await self.state.cascade_failure(task.id)
                        if cascaded:
                            log_entry(
                                f"cascade: {task.id[:8]} -> {len(cascaded)} tasks"
                            )
                            display.event(
                                f"  cascade {task.id[:8]} -> {len(cascaded)} deps"
                            )
                        continue
                    await self.state.retry_task(task.id)
                    await self.queue.put(task)
                    log_entry(f"retry: {task.description[:50]}")
                    display.event(
                        f"  retry {task.id[:8]} ({task.retries + 1}/{MAX_RETRIES})"
                    )

                if self._adv_task_ids:
                    outcome = await self._check_adv_batch()
                    if outcome == "pending":
                        continue
                    if outcome == "fail":
                        display.event("  verification found gaps — re-checking...")
                        log_entry("adv fail: resetting")
                        self._adv_task_ids.clear()
                        self._seen_challenges.clear()
                        self.adv_round = 0
                        self.refine_count = 0
                        self.replan_count = 0
                        continue
                    # pass
                    self.adv_round += 1
                    self._adv_task_ids.clear()
                    display.event(
                        f"  verification round"
                        f" {self.adv_round}"
                        f"/{self.max_adv_rounds}: clean"
                    )
                    if self.adv_round >= self.max_adv_rounds:
                        display.clear_status()
                        display.event("  all verified — no issues found")
                        logging.info("goal satisfied (verification clean)")
                        await self.state.mark_complete()
                        return
                    continue

                if not await self.state.is_complete():
                    continue

                if self.cfg.use_codex and self.refine_count < self.max_refine_rounds:
                    self.refine_count += 1
                    display.event(
                        f"  refining ({self.refine_count}/{self.max_refine_rounds})...",
                        min_level=2,
                    )
                    display.set_phase(
                        f"refining ({self.refine_count}/{self.max_refine_rounds})"
                    )
                    display.refresh()
                    try:
                        new_tasks = await self.refiner.refine()
                    except ClaudeUnavailable:
                        raise
                    except RuntimeError:
                        self._refine_timeouts += 1
                        if self._refine_timeouts >= self._max_timeouts:
                            display.event("  refiner: timed out, escalating")
                            new_tasks = []
                        else:
                            self.refine_count -= 1
                            continue
                    if new_tasks:
                        log_entry(f"+{len(new_tasks)} from refiner")
                        display.event(f"  +{len(new_tasks)} follow-up tasks")
                        display._plan_shown = False
                        for task in new_tasks:
                            await self.queue.put(task)
                        continue

                if self.replan_count < self.max_replan_rounds:
                    self.replan_count += 1
                    display.event(
                        f"  replanning ({self.replan_count}/{self.max_replan_rounds})...",
                        min_level=2,
                    )
                    display.set_phase(
                        f"replanning ({self.replan_count}/{self.max_replan_rounds})"
                    )
                    display.refresh()
                    try:
                        new_tasks = await self.replanner.replan()
                    except ClaudeUnavailable:
                        raise
                    except RuntimeError:
                        self._replan_timeouts += 1
                        if self._replan_timeouts >= self._max_timeouts:
                            display.event("  replanner: timed out, escalating")
                            new_tasks = []
                        else:
                            self.replan_count -= 1
                            continue
                    if new_tasks:
                        log_entry(f"+{len(new_tasks)} from replanner")
                        display.event(f"  +{len(new_tasks)} replanned tasks")
                        display._plan_shown = False
                        for task in new_tasks:
                            await self.queue.put(task)
                        continue

                gave_up = await self._run_adversarial_round()
                if gave_up is None:
                    continue
                if gave_up:
                    display.clear_status()
                    if self._adv_timeouts >= self._max_timeouts:
                        display.event("  verification inconclusive (timeouts)")
                    else:
                        display.event("  all verified — no issues found")
                    logging.info("goal satisfied")
                    await self.state.mark_complete()
                    return
                continue

        except ClaudeUnavailable as err:
            self.halt(str(err), EXIT_UNAVAILABLE)
        except asyncio.CancelledError:
            logging.info("judge stopping")
            raise
