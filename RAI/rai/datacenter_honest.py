"""VL GPU fabric at proof scale: receipted runs, explicit OOM handling, optional smoke fallback."""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path
from typing import Any

from rai.workspace import a_infra_path, intelligent_emulation_root


def run_honest_datacenter_fabric_probe(
    *,
    state_root: Path,
    profile: str | None = None,
) -> dict[str, Any]:
    """
    Run VL GPU fabric at the requested profile (default **proof**).

    If `RAI_ALLOW_SMOKE_FALLBACK=1`, a MemoryError triggers a single smoke retry
    and the record is marked `degraded`. Otherwise failure is reported as-is
    (optimization and invention live in the failure artifact).
    """
    root = intelligent_emulation_root()
    infra = a_infra_path()
    allow_fallback = str(os.environ.get("RAI_ALLOW_SMOKE_FALLBACK", "")).strip() == "1"
    active_profile = (profile or str(os.environ.get("RAI_VL_HONEST_PROFILE", "proof"))).lower()
    if active_profile not in {"smoke", "proof"}:
        active_profile = "proof"

    if not infra.is_dir():
        return {
            "schema": "rai.datacenter_honest.v1",
            "status": "skipped",
            "reason": "A_Infra not found",
            "workspace": str(root),
        }

    out: dict[str, Any] = {
        "schema": "rai.datacenter_honest.v1",
        "profile_requested": active_profile,
        "workspace": str(root),
        "allow_smoke_fallback": allow_fallback,
    }

    def _run_once(prof: str) -> dict[str, Any]:
        s = str(infra)
        if s not in sys.path:
            sys.path.insert(0, s)
        from vl_gpu_fabric import run_vl_gpu_fabric_proof  # type: ignore

        run_dir = state_root / "vl_gpu_fabric_honest" / prof
        run_dir.mkdir(parents=True, exist_ok=True)
        return run_vl_gpu_fabric_proof(
            root,
            state_root=run_dir / "state",
            output_root=run_dir / "out",
            profile=prof,
        )

    try:
        summary = _run_once(active_profile)
        out["status"] = "passed" if summary.get("status") == "passed" else "failed"
        out["summary"] = {
            "run_id": summary.get("run_id"),
            "passed_count": summary.get("passed_count"),
            "failed_count": summary.get("failed_count"),
            "evidence_digest": (summary.get("evidence") or {}).get("field_digest"),
        }
        return out
    except MemoryError as exc:
        out["status"] = "memory_error"
        out["error"] = repr(exc)
        out["traceback"] = traceback.format_exc()
        if allow_fallback:
            try:
                summary = _run_once("smoke")
                out["degraded_to_smoke"] = True
                out["status"] = "passed" if summary.get("status") == "passed" else "failed"
                out["smoke_summary"] = {"run_id": summary.get("run_id")}
            except Exception as exc2:
                out["fallback_error"] = repr(exc2)
        return out
    except Exception as exc:
        out["status"] = "error"
        out["error"] = repr(exc)
        out["traceback"] = traceback.format_exc()
        return out
