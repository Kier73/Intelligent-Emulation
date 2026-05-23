"""Bounded local and internet tools for the operator."""

from __future__ import annotations

import os
import subprocess
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True)
class ToolResult:
    """Finite receipt returned by a tool call."""

    ok: bool
    output: Mapping[str, object]
    error: str = ""

    def summary(self) -> dict[str, object]:
        # Math: tool receipts are finite observations with Boolean success plus
        # structured output/error coordinates.
        return {"ok": bool(self.ok), "output": dict(self.output), "error": self.error}


class LocalToolset:
    """Small tool layer used by the autonomous operator."""

    def __init__(self, workspace: str | Path) -> None:
        # Math: workspace is the root coordinate for local file and command
        # actions emitted by this toolset.
        self.workspace = Path(workspace).resolve()

    def workspace_path(self, *parts: str) -> Path:
        # Math: path resolution maps a relative coordinate tuple into one
        # absolute filesystem coordinate.
        return self.workspace.joinpath(*parts).resolve()

    def read_text(self, path: str | Path, *, limit: int = 120_000) -> ToolResult:
        # Math: bounded read takes the first min(n, limit) characters so tool
        # observations have finite energy.
        active = Path(path)
        if not active.is_absolute():
            active = self.workspace_path(str(active))
        try:
            text = active.read_text(encoding="utf-8", errors="replace")[: max(0, int(limit))]
            return ToolResult(True, {"path": str(active), "text": text, "chars": len(text)})
        except Exception as exc:
            return ToolResult(False, {"path": str(active)}, str(exc))

    def run_command(
        self,
        command: list[str],
        *,
        timeout_seconds: int = 120,
        env_patch: Mapping[str, str] | None = None,
    ) -> ToolResult:
        # Math: command execution is bounded by timeout T, producing finite
        # stdout/stderr projections for ledger storage.
        try:
            env = os.environ.copy()
            if env_patch:
                env.update({str(key): str(value) for key, value in env_patch.items()})
            completed = subprocess.run(
                command,
                cwd=str(self.workspace),
                env=env,
                text=True,
                capture_output=True,
                timeout=max(1, int(timeout_seconds)),
                check=False,
            )
            return ToolResult(
                completed.returncode == 0,
                {
                    "command": command,
                    "returncode": completed.returncode,
                    "stdout": completed.stdout[-20_000:],
                    "stderr": completed.stderr[-20_000:],
                },
            )
        except Exception as exc:
            return ToolResult(False, {"command": command}, str(exc))

    def fetch_url(self, url: str, *, timeout_seconds: int = 30, limit: int = 250_000) -> ToolResult:
        # Math: internet fetch is bounded by byte limit B and timeout T, turning
        # an unbounded web source into a finite observation.
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "C_AGI/0.1"})
            with urllib.request.urlopen(request, timeout=max(1, int(timeout_seconds))) as response:
                data = response.read(max(1, int(limit)))
                content_type = response.headers.get("content-type", "")
            text = data.decode("utf-8", errors="replace")
            return ToolResult(True, {"url": url, "content_type": content_type, "bytes": len(data), "text": text})
        except Exception as exc:
            return ToolResult(False, {"url": url}, str(exc))
