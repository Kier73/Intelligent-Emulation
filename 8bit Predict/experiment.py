"""
experiment.py — The litmus test runner.

Phase 1: Ground Truth Generation — run 6502, capture byte snapshots
Phase 2: VL Ingestion — encode snapshots as S³ coordinates
Phase 3: Prediction — O(1) rotor jump to future cycle
Phase 4: Verification — compare predicted vs actual
Phase 5: Progressive — test increasing prediction horizons
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from emu6502 import CPU6502
from programs_6502 import PROGRAMS, linear_counter, fibonacci, memory_scatter
from vl_bridge import VLBridge


@dataclass
class ExperimentConfig:
    """Parameters for one prediction experiment."""
    program_name: str = "linear"
    train_instructions: int = 100
    predict_offsets: List[int] = None  # cycles beyond training to predict
    step_val: int = 3          # for linear counter
    iterations: int = 120      # program iterations (must exceed train+predict)
    data_dir: str = ""

    def __post_init__(self):
        if self.predict_offsets is None:
            self.predict_offsets = [1, 5, 10, 25, 50]


def run_experiment(config: ExperimentConfig) -> Dict:
    """
    Execute the full prediction experiment.

    Returns a comprehensive report with prediction results at each horizon.
    """
    t_start = time.time()
    data_dir = Path(config.data_dir) if config.data_dir else Path(__file__).parent / "data"

    # === Phase 1: Ground Truth Generation ===
    cpu = CPU6502()
    if config.program_name == "linear":
        program, desc = linear_counter(
            step_val=config.step_val,
            iterations=config.iterations,
        )
    elif config.program_name == "fibonacci":
        program, desc = fibonacci(iterations=config.iterations)
    elif config.program_name == "scatter":
        program, desc = memory_scatter(count=config.iterations)
    else:
        raise ValueError(f"Unknown program: {config.program_name}")

    cpu.load_program(program)

    # Capture initial state (before any execution)
    initial_snapshot = cpu.snapshot()

    # Run and collect ALL snapshots we'll need (train + predict)
    max_predict = max(config.predict_offsets) if config.predict_offsets else 1
    total_needed = config.train_instructions + max_predict + 1
    all_snapshots = cpu.run_instructions(total_needed)

    # Split into training and test sets
    train_snapshots = [initial_snapshot] + all_snapshots[:config.train_instructions]
    # test snapshots are the ones we want to predict
    test_data = {}
    for offset in config.predict_offsets:
        idx = config.train_instructions + offset
        if idx < len(all_snapshots):
            # The cycle number for the predicted state
            cycle_num = config.train_instructions + offset
            test_data[offset] = {
                "cycle": cycle_num,
                "snapshot": all_snapshots[idx - 1],  # -1 because all_snapshots[0] is after 1st instruction
            }

    phase1_time = time.time() - t_start

    # === Phase 2: VL Ingestion ===
    t_ingest = time.time()
    bridge = VLBridge(data_dir=data_dir)

    # Ingest training snapshots as confirmed grounds
    trace_points = bridge.ingest_trace(train_snapshots, start_cycle=0)

    # Compute trajectory curvature
    curvature = bridge.compute_curvature()

    # Estimate the empirical rotor
    emp_rotor = bridge.estimate_rotor()

    phase2_time = time.time() - t_ingest

    # === Phase 3 & 4: Prediction and Verification ===
    t_predict = time.time()
    predictions = []

    for offset in config.predict_offsets:
        if offset not in test_data:
            continue

        target_cycle = test_data[offset]["cycle"]
        actual_payload = test_data[offset]["snapshot"]

        result = bridge.predict_and_compare(actual_payload, target_cycle)
        result["prediction_offset"] = offset
        predictions.append(result)

    phase34_time = time.time() - t_predict

    # === Build Report ===
    report = {
        "experiment": "8bit_emulation_ground",
        "program": config.program_name,
        "program_description": desc,
        "config": {
            "train_instructions": config.train_instructions,
            "predict_offsets": config.predict_offsets,
            "program_params": {
                "step_val": config.step_val,
                "iterations": config.iterations,
            },
        },
        "cpu_final_state": cpu.state_summary(),
        "ingestion": {
            "grounds_registered": len(trace_points),
            "dense_traces": len(bridge.dense_memory.traces),
            "dense_memory_digest": bridge.dense_memory.digest(),
        },
        "trajectory": {
            "curvature": curvature.summary(),
            "empirical_rotor": {
                "axis": emp_rotor.axis,
                "angle": emp_rotor.angle,
                "consistency_variance": emp_rotor.consistency,
                "sample_count": emp_rotor.sample_count,
            },
        },
        "predictions": predictions,
        "timing": {
            "phase1_ground_truth_sec": round(phase1_time, 4),
            "phase2_ingestion_sec": round(phase2_time, 4),
            "phase34_prediction_sec": round(phase34_time, 4),
            "total_sec": round(time.time() - t_start, 4),
        },
    }

    # Save report
    report_path = data_dir / "experiment_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, default=str), encoding="utf-8"
    )

    return report


def print_report(report: Dict) -> None:
    """Print a human-readable summary of the experiment results."""
    print("\n" + "=" * 70)
    print("  8-BIT EMULATION GROUND — VL MANIFOLD PREDICTION EXPERIMENT")
    print("=" * 70)
    print(f"\n  Program: {report['program']} — {report['program_description']}")
    print(f"  Training: {report['config']['train_instructions']} instruction snapshots")
    print(f"  Grounds registered: {report['ingestion']['grounds_registered']}")

    rotor = report["trajectory"]["empirical_rotor"]
    print(f"\n  Empirical Rotor:")
    print(f"    Axis:  ({rotor['axis'][0]:.6f}, {rotor['axis'][1]:.6f}, {rotor['axis'][2]:.6f})")
    print(f"    Angle: {rotor['angle']:.8f} rad")
    print(f"    Consistency (variance): {rotor['consistency_variance']:.2e}")
    print(f"    Samples: {rotor['sample_count']}")

    curv = report["trajectory"]["curvature"]
    print(f"\n  Trajectory Curvature:")
    print(f"    Mean geodesic distance: {curv['mean_distance']:.8f}")
    print(f"    Mean curvature: {curv['mean_curvature']:.8f}")
    print(f"    Max curvature:  {curv['max_curvature']:.8f}")

    print(f"\n  {'Offset':>8}  {'Best err':>14}  {'Method':>8}  {'Stride':>6}  {'Near d':>12}  {'Pass':>6}")
    print(f"  {'--------':>8}  {'--------------':>14}  {'--------':>8}  {'------':>6}  {'------------':>12}  {'------':>6}")

    for pred in report["predictions"]:
        eps = pred["geodesic_error"]
        passed = "YES" if pred["prediction_pass"] else "NO"
        method = pred.get("best_method", "?")
        stride = pred.get("stride_used", "?")
        n_dist = pred.get("nearest_ground_distance")
        n_dist_str = f"{n_dist:.8f}" if n_dist is not None else "N/A"
        print(f"  {pred['prediction_offset']:>8}  {eps:>14.10f}  {method:>8}  {stride:>6}  {n_dist_str:>12}  {passed:>6}")

    t = report["timing"]
    print(f"\n  Timing: ground={t['phase1_ground_truth_sec']}s  ingest={t['phase2_ingestion_sec']}s"
          f"  predict={t['phase34_prediction_sec']}s  total={t['total_sec']}s")
    print("=" * 70 + "\n")
