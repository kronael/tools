from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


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

    def role_timeout(self, base: int) -> int:
        return int(base * self.timeout_scale)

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
        )
