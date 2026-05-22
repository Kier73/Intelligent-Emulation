"""Virtual Layer ground operations applied to RAI state (A_Infra-backed).

Runs the full **post-ground navigate** operation family from ``post_ground_compute``
(``affine_mod``, ``repeated_add_mod``, ``lcg``) plus the **universal compute frontier**
report that classifies VL routes. This is the architectural glue: Intelligent Emulation
grounds are not a single demo payload—they are the coordinate system RAI evolution
records against.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from rai.workspace import a_infra_path, intelligent_emulation_root

_SCHEMA = "rai.vl_ground_operations.v1"

# Navigation targets: algebraic cost is O(log t); large t exercises VL collapse.
_POST_GROUND_SPECS: tuple[tuple[str, dict[str, Any]], ...] = (
    (
        "repeated_add_mod",
        {
            "operation": "repeated_add_mod",
            "bits": 64,
            "initial": 7,
            "increment": 3,
            "ground_timestamp": 64,
            "target_timestamp": 10**15,
        },
    ),
    (
        "affine_mod",
        {
            "operation": "affine_mod",
            "bits": 48,
            "multiplier": 5,
            "increment": 11,
            "initial": 3,
            "ground_timestamp": 48,
            "target_timestamp": 10**12,
        },
    ),
    (
        "lcg",
        {
            "operation": "lcg",
            "bits": 32,
            "multiplier": 1103515245,
            "increment": 12345,
            "initial": 1,
            "ground_timestamp": 16,
            "target_timestamp": 10**9,
        },
    ),
)


def _summarize_navigation(summary: dict[str, Any]) -> dict[str, Any]:
    proof = summary.get("proof") if isinstance(summary.get("proof"), dict) else {}
    econ = summary.get("economics") if isinstance(summary.get("economics"), dict) else {}
    return {
        "operation": summary.get("operation"),
        "status": summary.get("status"),
        "proven": bool(proof.get("proven")),
        "theorem": proof.get("theorem"),
        "navigation_steps": econ.get("navigation_steps"),
        "hardware_steps_replaced": econ.get("hardware_steps_replaced"),
        "post_ground_collapse_ratio": econ.get("post_ground_collapse_ratio"),
    }


def run_vl_ground_operations_suite(*, state_root: Path) -> dict[str, Any]:
    """
    Execute all VL byte-ring post-ground navigations and attach a frontier report.

    Writes per-operation artifacts under ``state_root/vl_ground_operations/<name>/``.
    """
    root = intelligent_emulation_root()
    infra = a_infra_path()
    if not infra.is_dir():
        return {
            "schema": _SCHEMA,
            "status": "skipped",
            "reason": "A_Infra not found",
            "workspace": str(root),
        }

    try:
        s = str(infra)
        if s not in sys.path:
            sys.path.insert(0, s)
        from post_ground_compute import navigate_post_ground  # type: ignore
        from universal_compute_frontier import frontier_report  # type: ignore
    except Exception as exc:
        return {
            "schema": _SCHEMA,
            "status": "error",
            "reason": repr(exc),
            "workspace": str(root),
        }

    base = Path(state_root).resolve() / "vl_ground_operations"
    base.mkdir(parents=True, exist_ok=True)

    post_ground: dict[str, Any] = {}
    all_proven = True
    for name, payload in _POST_GROUND_SPECS:
        sub = base / name
        sub.mkdir(parents=True, exist_ok=True)
        try:
            summary = navigate_post_ground(payload, state_root=sub)
        except Exception as exc:
            post_ground[name] = {"operation": name, "status": "error", "reason": repr(exc), "proven": False}
            all_proven = False
            continue
        rec = _summarize_navigation(summary)
        rec["full_summary_path"] = str(sub / "navigation_summary.json")
        (sub / "navigation_summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
        post_ground[name] = rec
        if not rec.get("proven"):
            all_proven = False

    frontier: dict[str, Any]
    try:
        frontier = frontier_report(
            {
                "operation": "repeated_add_mod",
                "ground_timestamp": 64,
                "target_timestamp": 10**15,
            }
        )
        (base / "universal_compute_frontier.json").write_text(
            json.dumps(frontier, indent=2, default=str),
            encoding="utf-8",
        )
    except Exception as exc:
        frontier = {"schema": "rai.vl_ground_operations.frontier_error.v1", "status": "error", "reason": repr(exc)}
        all_proven = False

    out: dict[str, Any] = {
        "schema": _SCHEMA,
        "status": "ok" if all_proven else "partial",
        "all_post_ground_proven": bool(all_proven),
        "post_ground": post_ground,
        "universal_frontier": frontier,
        "ground_root": str(base),
    }
    (base / "vl_ground_suite_summary.json").write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    return out
