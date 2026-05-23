"""Architectural reconstruction engine for missing C_AGI workspace components.

This module is responsible for restoring missing directories and baseline
skeletons (e.g. CHIP, vl_CPU, vl_GPU) to ensure the system can move beyond
shimming into active native operation.
"""

from __future__ import annotations
from pathlib import Path
from typing import Any, Mapping
from .types import canonical_json, stable_id, utc_now

class WorkspaceReconstructor:
    def __init__(self, workspace: str | Path, state_root: str | Path) -> None:
        self.workspace = Path(workspace).resolve()
        self.state_root = Path(state_root).resolve()
        self.root = self.state_root / "workspace_reconstruction"
        self.root.mkdir(parents=True, exist_ok=True)

    def reconstruct(self, directory: str, purpose: str) -> Mapping[str, Any]:
        """Create the missing directory and a purpose-describing README."""
        target = self.workspace / directory
        target.mkdir(parents=True, exist_ok=True)

        readme = target / "README.md"
        content = f"# {directory}\n\nPurpose: {purpose}\n\nReconstructed at: {utc_now()}\n"
        readme.write_text(content, encoding="utf-8")

        # Add a placeholder __init__.py if it's a python target
        if directory == "CHIP":
            (target / "__init__.py").touch()

        return {
            "directory": directory,
            "path": str(target),
            "status": "bounded",
            "files_created": [str(readme.relative_to(self.workspace))],
        }

    def write_artifact(self, result: Mapping[str, Any]) -> Path:
        artifact_id = stable_id("reconstruction", result)
        path = self.root / f"{artifact_id}.reconstruction.json"
        path.write_text(canonical_json(result) + "\n", encoding="utf-8")
        return path
