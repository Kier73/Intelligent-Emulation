"""Leakage-resistant held-out evaluation for byte-lane recurrence prediction.

The recurrence law is fitted from the training prefix only. Admission is based
on fit within that prefix; all reported prediction scores use later snapshots.
Structural innovation labels are descriptive finite-window rank diagnostics,
not probabilities or claims of semantic independence.
"""
from __future__ import annotations

import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path
from typing import Iterable

_HERE = Path(__file__).resolve().parent
_VL_ROOT = _HERE.parent / "VL_Continuity"
if str(_VL_ROOT) not in sys.path:
    sys.path.insert(0, str(_VL_ROOT))

from BLM_D import ByteDaemon, ByteOrbitEstimator
from emu6502 import CPU6502
from programs_6502 import fibonacci, linear_counter, memory_scatter
from structural_evidence import exact_rank, second_moment_report


def capture_snapshots(program: bytes, count: int) -> list[bytes]:
    """Capture exactly count states, including the pre-execution state."""
    if count < 2:
        raise ValueError("count must be at least two")
    cpu = CPU6502()
    cpu.load_program(program)
    snapshots = [cpu.snapshot()]
    while len(snapshots) < count and not cpu.halted:
        cpu.step()
        snapshots.append(cpu.snapshot())
    if len(snapshots) != count:
        raise ValueError(f"program halted after {len(snapshots)} states; need {count}")
    return snapshots


def _program(name: str, iterations: int):
    if name == "linear":
        return linear_counter(step_val=3, iterations=iterations)[0]
    if name == "fibonacci":
        return fibonacci(iterations=iterations)[0]
    if name == "scatter":
        return memory_scatter(count=iterations)[0]
    raise ValueError(f"unknown program: {name}")


def _innovative_lane_indices(lane_vectors: list[list[int]]) -> set[int]:
    """Incremental exact row-basis admission; O(lanes × rank × width)."""
    basis: dict[int, list[Fraction]] = {}
    innovative: set[int] = set()
    for index, row in enumerate(lane_vectors):
        reduced = [Fraction(value) for value in row]
        for pivot in sorted(basis):
            factor = reduced[pivot]
            if factor:
                reduced = [a - factor * b for a, b in zip(reduced, basis[pivot])]
        pivot = next((column for column, value in enumerate(reduced) if value), None)
        if pivot is not None:
            scale = reduced[pivot]
            basis[pivot] = [value / scale for value in reduced]
            innovative.add(index)
    return innovative


def evaluate_snapshots(
    snapshots: list[bytes],
    *,
    train_count: int = 100,
    offsets: Iterable[int] = (1, 4, 8, 16, 32),
    admission_threshold: float = 0.8,
) -> dict:
    """Fit on a prefix, then score daemon and persistence baselines on holdout."""
    if train_count < 4 or train_count >= len(snapshots):
        raise ValueError("train_count must be >= 4 and leave at least one holdout")
    width = len(snapshots[0])
    if width == 0 or any(len(s) != width for s in snapshots):
        raise ValueError("snapshots must have one shared non-zero width")
    if not 0.0 <= admission_threshold <= 1.0:
        raise ValueError("admission_threshold must be in [0, 1]")

    train = snapshots[:train_count]
    lane_vectors = [[frame[position] for frame in train] for position in range(width)]
    innovative = _innovative_lane_indices(lane_vectors)
    observed_rank = exact_rank(lane_vectors)
    if observed_rank != len(innovative):
        raise AssertionError("incremental innovation count disagrees with exact shared rank")
    moments = second_moment_report(lane_vectors)
    estimator = ByteOrbitEstimator()
    models: list[ByteDaemon | None] = []
    train_rates: list[float] = []

    for lane in range(width):
        values = [frame[lane] for frame in train]
        key = estimator.estimate(*values[:4])
        model = ByteDaemon(c1=key[0], c2=key[1], a0=values[0], a1=values[1]) if key else None
        rate = (
            sum(model.eval(i) == value for i, value in enumerate(values)) / train_count
            if model else 0.0
        )
        models.append(model if model is not None and rate >= admission_threshold else None)
        train_rates.append(rate)

    admitted = [i for i, model in enumerate(models) if model is not None]
    admitted_innovative = [i for i in admitted if i in innovative]
    admitted_redundant = [i for i in admitted if i not in innovative]
    last = train[-1]
    scores = []

    for offset in offsets:
        target = train_count - 1 + int(offset)
        if int(offset) <= 0 or target >= len(snapshots):
            continue
        actual = snapshots[target]
        predicted = bytes(
            models[i].eval(target) if models[i] is not None else last[i]
            for i in range(width)
        )
        baseline_matches = sum(last[i] == actual[i] for i in range(width))
        hybrid_matches = sum(predicted[i] == actual[i] for i in range(width))
        model_matches = sum(models[i].eval(target) == actual[i] for i in admitted)
        innov_matches = sum(models[i].eval(target) == actual[i] for i in admitted_innovative)
        redund_matches = sum(models[i].eval(target) == actual[i] for i in admitted_redundant)
        scores.append({
            "offset_from_last_training_state": int(offset),
            "target_snapshot_index": target,
            "baseline_last_value_accuracy": baseline_matches / width,
            "hybrid_accuracy": hybrid_matches / width,
            "hybrid_accuracy_delta_vs_baseline": (hybrid_matches - baseline_matches) / width,
            "admitted_lane_accuracy": model_matches / len(admitted) if admitted else None,
            "admitted_lane_count": len(admitted),
            "innovative_admitted_accuracy": innov_matches / len(admitted_innovative) if admitted_innovative else None,
            "innovative_admitted_count": len(admitted_innovative),
            "redundant_admitted_accuracy": redund_matches / len(admitted_redundant) if admitted_redundant else None,
            "redundant_admitted_count": len(admitted_redundant),
        })

    return {
        "schema": "intelligent_emulation.byte_lane_holdout.v1",
        "scope": "one deterministic emulator run; finite training prefix and held-out suffix",
        "training_snapshot_count": train_count,
        "total_snapshot_count": len(snapshots),
        "lane_count": width,
        "admission_threshold": admission_threshold,
        "admitted_lane_count": len(admitted),
        "admitted_lane_coverage": len(admitted) / width,
        "training_fit_rate_mean": sum(train_rates) / len(train_rates),
        "structural_evidence": {
            "exact_observed_lane_rank": observed_rank,
            "innovative_lane_count": len(innovative),
            "redundant_lane_count": width - len(innovative),
            "participation_ratio": moments.participation_ratio,
            "interpretation": "rank labels describe linear independence in this training window; they are not prediction confidence",
        },
        "holdout": scores,
    }


def run_program(name: str, *, train_count: int = 100, max_offset: int = 32) -> dict:
    total = train_count + max_offset
    program = _program(name, iterations=min(200, total + 5))
    snapshots = capture_snapshots(program, total)
    report = evaluate_snapshots(
        snapshots,
        train_count=train_count,
        offsets=(1, 4, 8, 16, max_offset),
    )
    report["program"] = name
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", choices=("linear", "fibonacci", "scatter", "all"), default="all")
    parser.add_argument("--train", type=int, default=100)
    parser.add_argument("--max-offset", type=int, default=32)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    names = ("linear", "fibonacci", "scatter") if args.program == "all" else (args.program,)
    reports = [run_program(name, train_count=args.train, max_offset=args.max_offset) for name in names]
    result = {"schema": "intelligent_emulation.byte_lane_holdout_suite.v1", "reports": reports}
    rendered = json.dumps(result, indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
