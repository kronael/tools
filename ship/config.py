from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_PLAN_MODEL = "fable"
DEFAULT_REVIEW_MODEL = "opus"


class Backend(Enum):
    CLAUDE = "claude"
    CODEX = "codex"


class Tier(Enum):
    """which model flag a role follows: --model, --plan-model, --review-model"""

    WORK = "work"
    PLAN = "plan"
    REVIEW = "review"


class Role(Enum):
    WORKER = "worker"
    INCORPORATE = "incorporate"
    DETAIL_PLANNER = "detail-planner"
    PLANNER = "planner"
    REPLANNER = "replanner"
    VALIDATOR = "validator"
    SPEC_CHECK = "spec-check"
    REVIEWER = "reviewer"
    VERIFIER = "verifier"


@dataclass(frozen=True, slots=True)
class RoleSpec:
    """one row of the role table

    model is a Tier, or a literal model name for a role no flag moves;
    timeout is the base seconds TIMEOUT_SCALE multiplies, None for the
    task timeout; mode is the claude permission mode or the codex sandbox
    """

    backend: Backend
    model: Tier | str
    effort: str
    timeout: int | None
    mode: str


ROLES: dict[Role, RoleSpec] = {
    Role.WORKER: RoleSpec(Backend.CLAUDE, Tier.WORK, "high", None, "bypassPermissions"),
    Role.INCORPORATE: RoleSpec(
        Backend.CLAUDE, Tier.WORK, "high", None, "bypassPermissions"
    ),
    Role.DETAIL_PLANNER: RoleSpec(Backend.CLAUDE, Tier.PLAN, "xhigh", 600, "plan"),
    Role.PLANNER: RoleSpec(Backend.CLAUDE, Tier.PLAN, "xhigh", 600, "plan"),
    Role.REPLANNER: RoleSpec(Backend.CLAUDE, Tier.PLAN, "xhigh", 600, "plan"),
    Role.VALIDATOR: RoleSpec(Backend.CLAUDE, Tier.REVIEW, "xhigh", 600, "plan"),
    Role.SPEC_CHECK: RoleSpec(Backend.CLAUDE, Tier.REVIEW, "xhigh", 300, "plan"),
    Role.REVIEWER: RoleSpec(Backend.CLAUDE, Tier.REVIEW, "xhigh", 600, "plan"),
    Role.VERIFIER: RoleSpec(Backend.CODEX, "gpt-6.2-astra", "high", 900, "read-only"),
}


@dataclass(frozen=True, slots=True)
class RoleConfig:
    backend: Backend
    model: str
    effort: str
    timeout: int
    mode: str


@dataclass(frozen=True, slots=True)
class Config:
    """runtime configuration for ship

    loads from .env file and environment variables
    CLI args override env vars which override .env file
    """

    num_workers: int
    log_dir: str
    data_dir: str
    max_turns: int
    task_timeout: int
    verbosity: int
    use_codex: bool
    model: str
    timeout_scale: float
    plan_model: str = DEFAULT_PLAN_MODEL
    review_model: str = DEFAULT_REVIEW_MODEL

    def role_timeout(self, base: int) -> int:
        return int(base * self.timeout_scale)

    def role(self, role: Role) -> RoleConfig:
        spec = ROLES[role]
        match spec.model:
            case Tier.WORK:
                model = self.model
            case Tier.PLAN:
                model = self.plan_model
            case Tier.REVIEW:
                model = self.review_model
            case str():
                model = spec.model
        if spec.timeout is None:
            timeout = self.task_timeout
        else:
            timeout = self.role_timeout(spec.timeout)
        return RoleConfig(spec.backend, model, spec.effort, timeout, spec.mode)

    @staticmethod
    def load(
        workers: int | None = None,
        timeout: int | None = None,
        max_turns: int | None = None,
        verbosity: int = 1,
        use_codex: bool = False,
        data_dir: str | None = None,
        model: str | None = None,
        timeout_scale: float | None = None,
        plan_model: str | None = None,
        review_model: str | None = None,
    ) -> Config:
        """load config from .env file and environment variables

        precedence: CLI args > env vars > .env file > defaults
        """
        env_file = Path(".env")
        if env_file.exists():
            load_dotenv(env_file)

        try:
            num_workers = (
                workers if workers is not None else int(os.getenv("NUM_WORKERS", "4"))
            )
            task_timeout = (
                timeout
                if timeout is not None
                else int(os.getenv("TASK_TIMEOUT", "2400"))
            )
            if max_turns is None:
                max_turns = int(os.getenv("MAX_TURNS", "50"))
            if timeout_scale is None:
                timeout_scale = float(os.getenv("TIMEOUT_SCALE", "1"))
        except ValueError as e:
            raise RuntimeError(f"invalid config value: {e}") from e

        if num_workers < 1:
            raise RuntimeError(f"NUM_WORKERS must be positive, got {num_workers}")
        if task_timeout < 1:
            raise RuntimeError(f"TASK_TIMEOUT must be positive, got {task_timeout}")
        if max_turns < 1:
            raise RuntimeError(f"MAX_TURNS must be positive, got {max_turns}")
        if timeout_scale <= 0:
            raise RuntimeError(f"TIMEOUT_SCALE must be positive, got {timeout_scale}")

        resolved_data_dir = os.getenv("DATA_DIR") or data_dir or ".ship"
        resolved_log_dir = os.getenv("LOG_DIR") or f"{resolved_data_dir}/log"

        return Config(
            num_workers=num_workers,
            log_dir=resolved_log_dir,
            data_dir=resolved_data_dir,
            max_turns=max_turns,
            task_timeout=task_timeout,
            verbosity=verbosity,
            use_codex=use_codex,
            model=model or os.getenv("MODEL") or "sonnet",
            timeout_scale=timeout_scale,
            plan_model=plan_model or os.getenv("PLAN_MODEL") or DEFAULT_PLAN_MODEL,
            review_model=(
                review_model or os.getenv("REVIEW_MODEL") or DEFAULT_REVIEW_MODEL
            ),
        )
