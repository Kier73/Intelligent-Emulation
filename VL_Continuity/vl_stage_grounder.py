"""
vl_stage_grounder.py

Ground the local bGPT and VL_10T artifacts as concrete model stages, then
write a navigation receipt between them.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List, Tuple

try:
    from .vl_blm import CoordinateResolutionEngine
    from .vl_model_stage import ModelStageNavigator, ModelStageSpec, digest_file
except ImportError:
    from vl_blm import CoordinateResolutionEngine
    from vl_model_stage import ModelStageNavigator, ModelStageSpec, digest_file


def _existing(paths: List[Tuple[str, Path]]) -> List[Tuple[str, Path]]:
    """Keep only artifacts that exist in this workspace."""
    return [(role, path) for role, path in paths if path.exists()]


def build_workspace_stage_specs(workspace: Path, include_weights: bool = True) -> Tuple[ModelStageSpec, ModelStageSpec]:
    """
    Build bGPT-ground and VL_10T-target specs from local artifact receipts.

    Math: every file is collapsed to SHA-256, then the receipt list is hashed
    into architecture_digest/weights_digest for the stage coordinate.
    """
    bgpt_arch_paths = _existing(
        [
            ("bgpt_simchip_source", workspace / "Intelligent Emulator" / "vl_simchip_bgpt.py"),
            ("bgpt_theory_map", workspace / "VL_Continuity" / "map 05-07.md"),
            ("blm_daemon_source", workspace / "VL_Continuity" / "BLM_D.py"),
            ("bgpt_reference_readme", workspace / "Industry Forms and Approaches" / "bgpt" / "README.md"),
            ("bgpt_reference_config", workspace / "Industry Forms and Approaches" / "bgpt" / "config.py"),
        ]
    )
    bgpt_weight_paths = _existing(
        [
            ("bgpt_cpu_weights", workspace / "Intelligent Emulator" / "weights-cpu.pth"),
            ("bgpt_manifold_dataset", workspace / "Intelligent Emulator" / "manifold_trained_dataset.bin"),
        ]
    )
    ten_t_arch_paths = _existing(
        [
            ("vl_10t_substrate_source", workspace / "Address 168108" / "substrate_10t.py"),
            ("vl_10t_blueprint", workspace / "A_Infra" / "BLUEPRINT_10T_SUBSTRATE.md"),
            ("vl_10t_agent_genesis", workspace / "General Tests" / "agent_genesis_10t.py"),
            ("vl_10t_authenticity_proof", workspace / "General Tests" / "authenticity_proof.py"),
            ("vl_10t_cpu_emulation", workspace / "General Tests" / "cpu_emulation_10t.py"),
        ]
    )

    bgpt_arch = [digest_file(path, role) for role, path in bgpt_arch_paths]
    bgpt_weights = [digest_file(path, role) for role, path in bgpt_weight_paths] if include_weights else []
    ten_t_arch = [digest_file(path, role) for role, path in ten_t_arch_paths]

    bgpt = ModelStageSpec.from_artifacts(
        name="bgpt",
        stage_label="ground.bgpt.cpu-world-sim",
        architecture_artifacts=bgpt_arch,
        weight_artifacts=bgpt_weights,
        hardware_profile={
            "substrate": "byte_patch_transformer_plus_simchip",
            "source": "local_workspace",
            "weight_digest_mode": "full_sha256" if include_weights else "omitted_by_request",
        },
        capability_vector={
            "earned_dense_memory": 0.70 if include_weights else 0.42,
            "hardware_trace_grounding": 0.78,
            "procedural_scale": 0.28,
            "replayability": 0.62,
        },
        notes="Ground byte model from local bGPT/SimChip artifacts.",
    )
    target = ModelStageSpec.from_artifacts(
        name="vl_10t",
        stage_label="target.vl_10t.procedural-substrate",
        architecture_artifacts=ten_t_arch,
        weight_artifacts=(),
        hardware_profile={
            "substrate": "procedural_weight_field",
            "anchor_address": 168108,
            "d_model": 131072,
            "n_layers": 777,
            "n_heads": 2048,
            "patch_size": 65536,
            "weight_digest_mode": "zero_storage_prf",
        },
        capability_vector={
            "earned_dense_memory": 0.48,
            "hardware_trace_grounding": 0.82,
            "procedural_scale": 1.00,
            "replayability": 0.96,
        },
        notes="Target procedural model stage grounded in local 10T substrate and blueprint receipts.",
    )
    return bgpt, target


def ground_and_navigate(
    workspace: Path,
    root: Path,
    include_weights: bool = True,
    timestamp: float = 55.0,
) -> Dict[str, object]:
    """
    Ground bGPT and VL_10T stages, then emit a geodesic navigation receipt.

    Math: q_path(tau)=SLERP(q_bgpt(timestamp), q_10t(timestamp), tau).
    """
    engine = CoordinateResolutionEngine.create_default(root)
    navigator = ModelStageNavigator(engine)
    bgpt, target = build_workspace_stage_specs(workspace, include_weights=include_weights)
    bgpt_ground = navigator.ground_stage(bgpt, timestamp=0.0)
    target_ground = navigator.ground_stage(target, timestamp=timestamp)
    nav = navigator.navigate(bgpt, target, timestamp=timestamp, samples=9)
    report = {
        "schema": "vl_continuity.model_stage_navigation.v1",
        "workspace": str(workspace),
        "root": str(root),
        "timestamp": timestamp,
        "source_ground_id": bgpt_ground.ground_id,
        "target_ground_id": target_ground.ground_id,
        "source_evidence_digest": bgpt_ground.evidence.get("evidence_digest"),
        "target_evidence_digest": target_ground.evidence.get("evidence_digest"),
        "source_stage": json.loads(bgpt.to_bytes().decode("utf-8")),
        "target_stage": json.loads(target.to_bytes().decode("utf-8")),
        "navigation": nav.__dict__,
    }
    output = root / "data" / "model_stage_navigation.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Ground local model stages and write navigation receipt")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent))
    parser.add_argument("--timestamp", type=float, default=55.0)
    parser.add_argument("--skip-weights", action="store_true", help="omit large dense weight files from the bGPT digest")
    args = parser.parse_args()

    report = ground_and_navigate(
        workspace=Path(args.workspace),
        root=Path(args.root),
        include_weights=not args.skip_weights,
        timestamp=args.timestamp,
    )
    print(json.dumps({
        "source_ground_id": report["source_ground_id"],
        "target_ground_id": report["target_ground_id"],
        "distance": report["navigation"]["distance"],
        "receipt": str(Path(args.root) / "data" / "model_stage_navigation.json"),
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
