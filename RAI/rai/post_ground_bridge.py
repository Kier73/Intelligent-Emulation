"""Bridge to A_Infra Virtual Layer ground operations (post-ground + frontier)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rai.vl_ground_operations import run_vl_ground_operations_suite
from rai.workspace import intelligent_emulation_root


def try_post_ground_navigation(*, state_root: Path) -> dict[str, Any]:
    """
    Run the full VL ground-operation suite (all affine-ring post-ground navigations
    plus universal compute frontier), and project a compact receipt compatible with
    earlier single-payload ``rai.post_ground_bridge.v1`` consumers.
    """
    root = intelligent_emulation_root()
    suite = run_vl_ground_operations_suite(state_root=state_root)
    if suite.get("status") == "skipped":
        return {
            "schema": "rai.post_ground_bridge.v1",
            "status": "skipped",
            "reason": suite.get("reason", "A_Infra not found"),
            "workspace": str(root),
            "vl_ground_operations": suite,
        }
    if suite.get("status") == "error":
        return {
            "schema": "rai.post_ground_bridge.v1",
            "status": "error",
            "reason": suite.get("reason", "vl ground suite error"),
            "workspace": str(root),
            "vl_ground_operations": suite,
        }

    pg = suite.get("post_ground") or {}
    primary = pg.get("repeated_add_mod") or next(iter(pg.values()), {})
    proven = bool(suite.get("all_post_ground_proven"))
    rec: dict[str, Any] = {
        "schema": "rai.post_ground_bridge.v1",
        "status": "ok" if proven else "failed",
        "theorem": primary.get("theorem"),
        "navigation_steps": primary.get("navigation_steps"),
        "hardware_steps_replaced": primary.get("hardware_steps_replaced"),
        "collapse_ratio": primary.get("post_ground_collapse_ratio"),
        "proven": proven,
        "vl_ground_operations": suite,
    }
    out_dir = Path(state_root).resolve() / "post_ground_bridge"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "bridge_summary.json").write_text(json.dumps(rec, indent=2), encoding="utf-8")
    return rec
