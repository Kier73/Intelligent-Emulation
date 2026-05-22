"""Optional Virtual Layer GPU fabric probe for adaptive RAI scheduling."""

from __future__ import annotations

import os
from typing import Any, Mapping

from rai.workspace import a_infra_path, intelligent_emulation_root


def _ram_bytes() -> int | None:
    try:
        import psutil  # type: ignore

        return int(psutil.virtual_memory().total)
    except Exception:
        return None


def adaptive_fabric_profile() -> str:
    """Choose smoke vs proof intent from env and coarse host RAM."""
    env = str(os.environ.get("RAI_VL_PROFILE", "") or "").strip().lower()
    if env in {"smoke", "proof"}:
        return env
    ram = _ram_bytes()
    if ram is None or ram < 16 * (1024**3):
        return "smoke"
    return "proof"


def try_build_gpu_fabric_field(*, profile: str | None = None) -> dict[str, Any]:
    """
    If A_Infra is importable, return vl_gpu_fabric.build_gpu_fabric_field summary.
    Otherwise return a structured skip record (still hash-stable for manifests).
    """
    root = intelligent_emulation_root()
    profile = profile or adaptive_fabric_profile()
    infra = a_infra_path()
    if not infra.is_dir():
        return {
            "schema": "rai.vl_fabric_runtime.v1",
            "status": "skipped",
            "reason": "A_Infra not found next to RAI package",
            "workspace": str(root),
        }
    try:
        import sys

        s = str(infra)
        if s not in sys.path:
            sys.path.insert(0, s)
        from vl_gpu_fabric import build_gpu_fabric_field  # type: ignore

        field = build_gpu_fabric_field(profile=profile)
        return {
            "schema": "rai.vl_fabric_runtime.v1",
            "status": "ok",
            "profile": profile,
            "field_digest": field.get("field_digest", ""),
            "gpu_count": field.get("gpu_count"),
            "total_memory_bytes": field.get("total_memory_bytes"),
            "workspace": str(root),
        }
    except Exception as exc:
        return {
            "schema": "rai.vl_fabric_runtime.v1",
            "status": "error",
            "reason": repr(exc),
            "profile": profile,
            "workspace": str(root),
        }
