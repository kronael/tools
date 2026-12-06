from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
import shutil
import tempfile
from pathlib import Path

from ship.claude_code import ClaudeUnavailable
from ship.claude_code import is_unavailable


class CodexClient:
    """client for calling Codex CLI non-interactively"""

    def __init__(
        self,
        model: str | None = None,
        cwd: str = ".",
        sandbox: str = "read-only",
        effort: str | None = None,
        output_schema: dict[str, object] | None = None,
    ):
        self.model = model
        self.cwd = cwd
        self.sandbox = sandbox
        self.effort = effort
        self.output_schema = output_schema
        self.binary = self._find_codex()

    def _find_codex(self) -> str:
        """locate codex CLI binary (PATH or bun default)"""
        found = shutil.which("codex")
        if found:
            return found

        bun_path = Path.home() / ".bun" / "bin" / "codex"
        if bun_path.exists():
            return str(bun_path)

        raise RuntimeError("codex CLI not found (expected in PATH or ~/.bun/bin/codex)")

    def _build_args(self, output_path: str, schema_path: str) -> list[str]:
        """build codex CLI arguments"""
        args = [
            self.binary,
            "exec",
            "--output-last-message",
            output_path,
            "--sandbox",
            self.sandbox,
        ]
        if self.model:
            args.extend(["--model", self.model])
        if self.effort:
            args.extend(["-c", f"model_reasoning_effort={self.effort}"])
        if schema_path:
            args.extend(["--output-schema", schema_path])
        return args

    async def execute(self, prompt: str, timeout: int = 120) -> str:
        """execute prompt via codex CLI

        runs: codex exec --output-last-message <file> --sandbox <mode>
        uses: stdin for prompt; output_schema goes to --output-schema as a
        temporary JSON file
        returns: final message from codex agent
        raises: ClaudeUnavailable when a failed call reports a usage limit,
        a spend cap or a lost login; RuntimeError on any other failure
        """
        tmp = tempfile.NamedTemporaryFile(delete=False)
        tmp.close()
        output_path = tmp.name
        schema_path = ""
        if self.output_schema is not None:
            with tempfile.NamedTemporaryFile(
                "w", suffix=".json", delete=False
            ) as schema_file:
                json.dump(self.output_schema, schema_file)
            schema_path = schema_file.name

        args = self._build_args(output_path, schema_path)
        proc = await asyncio.create_subprocess_exec(
            *args,
            cwd=self.cwd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
        )

        timed_out = False
        stdout = b""
        stderr = b""
        try:
            async with asyncio.timeout(timeout):
                stdout, stderr = await proc.communicate(input=prompt.encode())
        except TimeoutError:
            timed_out = True
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                await proc.wait()
            except Exception as e:
                logging.warning(f"error cleaning up process after timeout: {e}")

        try:
            output_text = Path(output_path).read_text().strip()
        except OSError:
            output_text = ""
        finally:
            try:
                Path(output_path).unlink(missing_ok=True)
                if schema_path:
                    Path(schema_path).unlink(missing_ok=True)
            except OSError:
                pass

        if timed_out:
            if output_text:
                logging.warning(
                    f"codex CLI timeout after {timeout}s, "
                    f"returning partial output ({len(output_text)} chars)"
                )
                return output_text
            raise RuntimeError(f"codex CLI timeout after {timeout}s")

        if proc.returncode != 0:
            error = stderr.decode().strip() or stdout.decode().strip()
            if is_unavailable(error):
                raise ClaudeUnavailable(f"codex CLI unavailable: {error}")
            raise RuntimeError(f"codex CLI failed: {error}")

        if not output_text:
            output_text = stdout.decode().strip()

        if not output_text:
            raise RuntimeError("codex CLI returned empty output")

        return output_text
