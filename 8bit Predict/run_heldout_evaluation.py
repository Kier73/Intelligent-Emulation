"""Leakage-resistant held-out evaluation for byte-lane recurrence prediction.

The recurrence law is fitted from the training prefix only. Admission is based
on fit within that prefix; all reported prediction scores use later snapshots.
Structural innovation labels are descriptive finite-window rank diagnostics,
not probabilities or claims of semantic independence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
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
from programs_6502 import fibonacci, linear_counter, memory_scatter, memory_transform
from execution_context import capture_execution_contexts, capture_memory_access_traces, context_from_snapshot
from contextual_byte_predictor import ContextualByteDaemonPredictor
from semantic_store_predictor import predict_zero_page_store
from semantic_transition_predictor import (
    compose_semantic_transition, predict_semantic_transition,
    TransitionEvidenceLedger,
)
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


def _program(name: str, iterations: int, variant: int = 0) -> tuple[bytes, str]:
    if variant not in (0, 1, 2):
        raise ValueError("variant must be 0, 1, or 2")
    if name == "linear":
        step = (1, 3, 7)[variant]
        return linear_counter(step_val=step, iterations=iterations)[0], f"step-{step}"
    if name == "fibonacci":
        seeds = ((1, 1), (2, 3), (7, 11))[variant]
        return fibonacci(iterations=iterations, seed_a=seeds[0], seed_b=seeds[1])[0], f"seeds-{seeds[0]}-{seeds[1]}"
    if name == "scatter":
        layouts = ((0x41, 0x30), (0x55, 0x40), (0x80, 0x50))
        start_value, base_address = layouts[variant]
        count = max(40, iterations // 2)
        return memory_scatter(count=count, start_value=start_value, base_address=base_address)[0], f"base-{base_address:02x}-value-{start_value:02x}"
    if name == "memory_transform":
        settings = (
            (1, (0x7F, 0xFF, 0x00, 0x81, 0x01)),
            (3, (0x10, 0x7F, 0x01, 0xFF, 0x80)),
            (7, (0xF0, 0x00, 0xFF, 0x55, 0xAA)),
        )
        step, initial = settings[variant]
        return memory_transform(
            iterations=iterations, step_value=step, initial=initial
        )[0], f"step-{step}-initial-" + "-".join(f"{value:02x}" for value in initial)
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



def _program_counter(snapshot: bytes) -> int:
    if len(snapshot) < 6:
        raise ValueError("6502 snapshots must include the two-byte program counter")
    return snapshot[4] | (snapshot[5] << 8)


def discover_context_features(contexts: list[dict[str, str]], *, min_support: int = 4) -> dict:
    """Measure context support/fragmentation using source-side observations only."""
    if not contexts:
        raise ValueError("at least one execution context is required")
    feature_names = tuple(contexts[0])
    if any(tuple(context) != feature_names for context in contexts):
        raise ValueError("all contexts must expose the same feature names")
    report = {}
    total = len(contexts)
    for feature in feature_names:
        counts: dict[str, int] = {}
        for context in contexts:
            key = context[feature]
            counts[key] = counts.get(key, 0) + 1
        supported = [count for count in counts.values() if count >= min_support]
        singleton_count = sum(count == 1 for count in counts.values())
        entropy = -sum((count / total) * math.log2(count / total) for count in counts.values())
        report[feature] = {
            "distinct_contexts": len(counts),
            "supported_contexts": len(supported),
            "transitions_in_supported_contexts": sum(supported),
            "supported_transition_coverage": sum(supported) / total,
            "singleton_contexts": singleton_count,
            "context_entropy_bits": entropy,
            "minimum_support": min_support,
        }
    return report


def evaluate_phase_conditioned(
    snapshots: list[bytes],
    *,
    train_count: int = 100,
    offsets: Iterable[int] = (1, 4, 8, 16, 32),
    admission_threshold: float = 0.8,
    contexts: list[dict[str, str]] | None = None,
    context_name: str = "pc",
) -> dict:
    """Evaluate one-step lane recurrence conditioned on the *source* PC.

    Each training example is (PC before instruction, byte lane after
    instruction). The current PC is available before the transition, so this
    does not inspect the target snapshot's PC to choose a model. Held-out
    target values are never fed back into recurrence fitting.
    """
    if train_count < 5 or train_count >= len(snapshots):
        raise ValueError("train_count must be >= 5 and leave at least one holdout")
    width = len(snapshots[0])
    if width < 6 or any(len(frame) != width for frame in snapshots):
        raise ValueError("snapshots must have one shared width of at least six bytes")
    if not 0.0 <= admission_threshold <= 1.0:
        raise ValueError("admission_threshold must be in [0, 1]")

    if contexts is not None and len(contexts) != len(snapshots):
        raise ValueError("contexts must align one-to-one with snapshots")
    phase_values: dict[str, list[list[int]]] = {}
    for source_index in range(train_count - 1):
        phase = contexts[source_index][context_name] if contexts is not None else f"{_program_counter(snapshots[source_index]):04X}"
        lanes = phase_values.setdefault(phase, [[] for _ in range(width)])
        target = snapshots[source_index + 1]
        for lane, value in enumerate(target):
            lanes[lane].append(value)

    estimator = ByteOrbitEstimator()
    phase_models: dict[str, list[ByteDaemon | None]] = {}
    for phase, lanes in phase_values.items():
        models: list[ByteDaemon | None] = []
        rates: list[float] = []
        for values in lanes:
            model = None
            rate = 0.0
            if len(values) >= 4:
                key = estimator.estimate(*values[:4])
                if key is not None:
                    candidate = ByteDaemon(c1=key[0], c2=key[1], a0=values[0], a1=values[1])
                    rate = sum(candidate.eval(i) == value for i, value in enumerate(values)) / len(values)
                    if rate >= admission_threshold:
                        model = candidate
            models.append(model)
            rates.append(rate)
        phase_models[phase] = models

    phase_counts = {phase: len(lanes[0]) for phase, lanes in phase_values.items()}
    requested = {int(value) for value in offsets if int(value) > 0}
    scores = []
    for source_index in range(train_count - 1, len(snapshots) - 1):
        phase = contexts[source_index][context_name] if contexts is not None else f"{_program_counter(snapshots[source_index]):04X}"
        phase_index = phase_counts.get(phase, 0)
        history = phase_values.get(phase)
        models = phase_models.get(phase)
        actual = snapshots[source_index + 1]
        fallback = [
            history[lane][-1] if history and history[lane] else snapshots[train_count - 1][lane]
            for lane in range(width)
        ]
        active = [lane for lane, model in enumerate(models or []) if model is not None]
        predicted = bytes(
            models[lane].eval(phase_index) if models and models[lane] is not None else fallback[lane]
            for lane in range(width)
        )
        offset = source_index - train_count + 2
        if offset in requested:
            baseline_matches = sum(fallback[lane] == actual[lane] for lane in range(width))
            hybrid_matches = sum(predicted[lane] == actual[lane] for lane in range(width))
            model_matches = sum(models[lane].eval(phase_index) == actual[lane] for lane in active) if models else 0
            changed_lanes = [lane for lane in range(width) if snapshots[source_index][lane] != actual[lane]]
            active_changed = [lane for lane in active if lane in changed_lanes]
            baseline_changed = sum(fallback[lane] == actual[lane] for lane in changed_lanes)
            hybrid_changed = sum(predicted[lane] == actual[lane] for lane in changed_lanes)
            model_changed = sum(models[lane].eval(phase_index) == actual[lane] for lane in active_changed) if models else 0
            lane_details = [
                {
                    "lane_position": lane,
                    "changed": snapshots[source_index][lane] != actual[lane],
                    "baseline_match": fallback[lane] == actual[lane],
                    "hybrid_match": predicted[lane] == actual[lane],
                    "active_model": bool(models and models[lane] is not None),
                    "model_match": (
                        models[lane].eval(phase_index) == actual[lane]
                        if models and models[lane] is not None else None
                    ),
                }
                for lane in range(width)
            ]
            scores.append({
                "offset_from_last_training_state": offset,
                "target_snapshot_index": source_index + 1,
                "source_context": phase,
                "context_feature": context_name,
                "phase_occurrence_index": phase_index,
                "phase_local_persistence_accuracy": baseline_matches / width,
                "phase_conditioned_hybrid_accuracy": hybrid_matches / width,
                "hybrid_accuracy_delta_vs_phase_persistence": (hybrid_matches - baseline_matches) / width,
                "active_phase_model_accuracy": model_matches / len(active) if active else None,
                "active_phase_model_lane_count": len(active),
                "phase_model_coverage": len(active) / width,
                "changed_lane_count": len(changed_lanes),
                "phase_local_persistence_changed_lane_accuracy": baseline_changed / len(changed_lanes) if changed_lanes else None,
                "phase_conditioned_changed_lane_accuracy": hybrid_changed / len(changed_lanes) if changed_lanes else None,
                "active_changed_model_lane_count": len(active_changed),
                "active_changed_model_accuracy": model_changed / len(active_changed) if active_changed else None,
                "lane_details": lane_details,
            })
        phase_counts[phase] = phase_index + 1

    total_phase_lane_slots = len(phase_values) * width
    admitted_slots = sum(
        model is not None
        for models in phase_models.values()
        for model in models
    )
    return {
        "schema": "intelligent_emulation.phase_conditioned_byte_holdout.v1",
        "conditioning": f"source-side {context_name} observed before the predicted instruction transition",
        "scope": "one-step conditional prediction on a finite held-out suffix; target bytes are not fed back",
        "training_transition_count": train_count - 1,
        "training_phase_count": len(phase_values),
        "admitted_phase_lane_models": admitted_slots,
        "phase_lane_model_coverage": admitted_slots / total_phase_lane_slots if total_phase_lane_slots else 0.0,
        "admission_threshold": admission_threshold,
        "holdout": scores,
    }


def summarize_context_candidate(report: dict) -> dict:
    """Aggregate transition-sensitive holdout metrics without static-byte bias."""
    rows = report["holdout"]
    changed = sum(row["changed_lane_count"] for row in rows)
    baseline_correct = sum(
        (row["phase_local_persistence_changed_lane_accuracy"] or 0.0) * row["changed_lane_count"]
        for row in rows
    )
    hybrid_correct = sum(
        (row["phase_conditioned_changed_lane_accuracy"] or 0.0) * row["changed_lane_count"]
        for row in rows
    )
    modeled_changed = sum(row["active_changed_model_lane_count"] for row in rows)
    modeled_correct = sum(
        (row["active_changed_model_accuracy"] or 0.0) * row["active_changed_model_lane_count"]
        for row in rows
    )
    baseline = baseline_correct / changed if changed else None
    hybrid = hybrid_correct / changed if changed else None
    lane_totals: dict[int, dict[str, int]] = {}
    for row in rows:
        for detail in row.get("lane_details", []):
            if not detail["changed"]:
                continue
            lane = detail["lane_position"]
            total = lane_totals.setdefault(lane, {
                "changed": 0, "baseline_correct": 0, "hybrid_correct": 0,
                "model_changed": 0, "model_correct": 0,
            })
            total["changed"] += 1
            total["baseline_correct"] += int(detail["baseline_match"])
            total["hybrid_correct"] += int(detail["hybrid_match"])
            if detail["active_model"]:
                total["model_changed"] += 1
                total["model_correct"] += int(bool(detail["model_match"]))
    per_lane = {}
    for lane, total in lane_totals.items():
        count = total["changed"]
        baseline_lane = total["baseline_correct"] / count
        hybrid_lane = total["hybrid_correct"] / count
        modeled = total["model_changed"]
        per_lane[str(lane)] = {
            "changed_lane_observations": count,
            "phase_persistence_accuracy": baseline_lane,
            "hybrid_accuracy": hybrid_lane,
            "hybrid_delta_vs_persistence": hybrid_lane - baseline_lane,
            "active_model_changed_lane_observations": modeled,
            "active_model_changed_lane_coverage": modeled / count,
            "active_model_changed_lane_accuracy": total["model_correct"] / modeled if modeled else None,
        }
    return {
        "context_feature": report["conditioning"],
        "per_lane": per_lane,
        "training_context_count": report["training_phase_count"],
        "admitted_context_lane_models": report["admitted_phase_lane_models"],
        "context_lane_model_coverage": report["phase_lane_model_coverage"],
        "changed_lane_observations": changed,
        "phase_persistence_changed_lane_accuracy": baseline,
        "hybrid_changed_lane_accuracy": hybrid,
        "hybrid_delta_vs_phase_persistence": hybrid - baseline if baseline is not None and hybrid is not None else None,
        "admitted_model_changed_lane_observations": modeled_changed,
        "admitted_model_changed_lane_accuracy": modeled_correct / modeled_changed if modeled_changed else None,
        "admitted_model_changed_lane_coverage": modeled_changed / changed if changed else 0.0,
    }


_CONTEXT_FEATURE_BITS = {
    "pc": 16,
    "opcode": 8,
    "opcode_group": 3,
    "flags": 4,
    "opcode_flags": 12,
    "pc_opcode": 24,
    "pc_opcode_flags": 28,
    "register_bucket": 6,
    "operation": 8,
    "operation_family": 3,
    "addressing_mode": 4,
    "memory_effect": 2,
    "destination": 3,
    "operation_mode": 10,
    "operation_flags": 12,
    "family_flags": 7,
    "pc_operation": 24,
    "pc_operation_mode": 28,
    "family_destination": 6,
    "effective_address": 16,
    "effective_address_bucket": 12,
    "memory_region": 2,
    "memory_write_role": 2,
    "memory_write_source": 2,
}


def select_context_feature(
    snapshots: list[bytes],
    contexts: list[dict[str, str]],
    *,
    fit_count: int,
    validation_count: int,
    features: Iterable[str] = (
        "pc", "opcode", "opcode_group", "flags", "opcode_flags",
        "pc_opcode", "pc_opcode_flags", "register_bucket",
        "operation", "operation_family", "addressing_mode", "memory_effect",
        "destination", "operation_mode", "operation_flags", "family_flags",
        "pc_operation", "pc_operation_mode", "family_destination",
        "effective_address", "effective_address_bucket", "memory_region",
        "memory_write_role", "memory_write_source",
    ),
) -> dict:
    """Select context complexity on a chronological validation window only."""
    if fit_count < 5 or validation_count < 1:
        raise ValueError("fit_count must be >= 5 and validation_count must be positive")
    if fit_count + validation_count >= len(snapshots):
        raise ValueError("a separate untouched test suffix must remain after validation")
    if len(contexts) != len(snapshots):
        raise ValueError("contexts must align one-to-one with snapshots")

    features = tuple(features)
    fit_contexts = contexts[:fit_count - 1]
    fit_diagnostics = discover_context_features(fit_contexts, min_support=4)
    comparisons = {}
    for feature in features:
        validation = evaluate_phase_conditioned(
            snapshots,
            train_count=fit_count,
            offsets=range(1, validation_count + 1),
            contexts=contexts,
            context_name=feature,
        )
        summary = summarize_context_candidate(validation)
        support = fit_diagnostics[feature]
        summary.update({
            "fit_distinct_contexts": support["distinct_contexts"],
            "fit_supported_transition_coverage": support["supported_transition_coverage"],
            "fit_singleton_contexts": support["singleton_contexts"],
            "fit_context_entropy_bits": support["context_entropy_bits"],
            "feature_complexity_bits": _CONTEXT_FEATURE_BITS[feature],
        })
        comparisons[feature] = summary

    def score(item):
        feature, summary = item
        delta = summary["hybrid_delta_vs_phase_persistence"]
        delta = delta if delta is not None else -1.0
        return (
            delta,
            summary["admitted_model_changed_lane_coverage"],
            -summary["fit_distinct_contexts"],
            -summary["fit_context_entropy_bits"],
            -summary["feature_complexity_bits"],
        )

    selected = max(comparisons.items(), key=score)[0]
    selected_by_lane: dict[str, str] = {}
    lane_selection_status: dict[str, str] = {}
    for lane in range(len(snapshots[0])):
        lane_options = []
        for feature, summary in comparisons.items():
            lane_metrics = summary["per_lane"].get(str(lane))
            if not lane_metrics:
                continue
            if lane_metrics["changed_lane_observations"] < 4:
                continue
            if lane_metrics["active_model_changed_lane_coverage"] < 0.5:
                continue
            if lane_metrics["hybrid_delta_vs_persistence"] <= 0:
                continue
            lane_score = (
                lane_metrics["hybrid_delta_vs_persistence"],
                lane_metrics["active_model_changed_lane_coverage"],
                -summary["fit_distinct_contexts"],
                -summary["fit_context_entropy_bits"],
                -summary["feature_complexity_bits"],
            )
            lane_options.append((lane_score, feature))
        if lane_options:
            selected_by_lane[str(lane)] = max(lane_options)[1]
            lane_selection_status[str(lane)] = "validation_supported"
        else:
            selected_by_lane[str(lane)] = selected
            lane_selection_status[str(lane)] = "global_fallback"

    usage: dict[str, int] = {}
    for feature in selected_by_lane.values():
        usage[feature] = usage.get(feature, 0) + 1
    return {
        "schema": "intelligent_emulation.training_only_context_selection.v1",
        "fit_transition_count": fit_count - 1,
        "validation_transition_count": validation_count,
        "untouched_test_transition_count": len(snapshots) - fit_count - validation_count,
        "selected_feature": selected,
        "selected_feature_by_lane": selected_by_lane,
        "lane_selection_status": lane_selection_status,
        "lane_feature_usage": usage,
        "minimum_changed_validation_observations_per_lane": 4,
        "minimum_active_model_coverage_per_lane": 0.5,
        "selection_rule": (
            "select per lane only when at least two validation changes exist, an admitted model covers "
            "a changed observation, and hybrid accuracy improves over context-local persistence; "
            "otherwise use the global validation-selected feature. Tie-break by coverage, fewer fit "
            "contexts, lower entropy, then lower encoded feature cost."
        ),
        "selection_source": "chronological validation window only; test suffix is not inspected",
        "validation_candidate_comparison": comparisons,
    }


def evaluate_lane_adaptive_holdout(
    snapshots: list[bytes],
    contexts: list[dict[str, str]],
    *,
    train_count: int,
    offsets: Iterable[int],
    selected_feature_by_lane: dict[str, str],
    fallback_feature: str,
) -> dict:
    """Compose independently selected context models across byte lanes."""
    features = set(selected_feature_by_lane.values()) | {fallback_feature}
    evaluations = {
        feature: {
            row["target_snapshot_index"]: row
            for row in evaluate_phase_conditioned(
                snapshots,
                train_count=train_count,
                offsets=offsets,
                contexts=contexts,
                context_name=feature,
            )["holdout"]
        }
        for feature in features
    }
    width = len(snapshots[0])
    feature_usage = {}
    for lane in range(width):
        feature = selected_feature_by_lane.get(str(lane), fallback_feature)
        feature_usage[feature] = feature_usage.get(feature, 0) + 1

    rows = []
    for target_index in sorted(next(iter(evaluations.values()))):
        source_index = target_index - 1
        baseline_matches = 0
        hybrid_matches = 0
        changed_count = 0
        baseline_changed_matches = 0
        hybrid_changed_matches = 0
        active_changed_count = 0
        active_changed_matches = 0
        for lane in range(width):
            feature = selected_feature_by_lane.get(str(lane), fallback_feature)
            detail = evaluations[feature][target_index]["lane_details"][lane]
            baseline_matches += int(detail["baseline_match"])
            hybrid_matches += int(detail["hybrid_match"])
            if detail["changed"]:
                changed_count += 1
                baseline_changed_matches += int(detail["baseline_match"])
                hybrid_changed_matches += int(detail["hybrid_match"])
                if detail["active_model"]:
                    active_changed_count += 1
                    active_changed_matches += int(bool(detail["model_match"]))
        rows.append({
            "source_snapshot_index": source_index,
            "target_snapshot_index": target_index,
            "baseline_accuracy": baseline_matches / width,
            "lane_adaptive_accuracy": hybrid_matches / width,
            "accuracy_delta_vs_lane_local_persistence": (hybrid_matches - baseline_matches) / width,
            "changed_lane_count": changed_count,
            "baseline_changed_lane_accuracy": baseline_changed_matches / changed_count if changed_count else None,
            "lane_adaptive_changed_lane_accuracy": hybrid_changed_matches / changed_count if changed_count else None,
            "changed_lane_accuracy_delta": (
                (hybrid_changed_matches - baseline_changed_matches) / changed_count
                if changed_count else None
            ),
            "active_model_changed_lane_count": active_changed_count,
            "active_model_changed_lane_coverage": active_changed_count / changed_count if changed_count else 0.0,
            "active_model_changed_lane_accuracy": (
                active_changed_matches / active_changed_count if active_changed_count else None
            ),
        })

    changed = sum(row["changed_lane_count"] for row in rows)
    baseline_correct = sum(
        (row["baseline_changed_lane_accuracy"] or 0.0) * row["changed_lane_count"]
        for row in rows
    )
    hybrid_correct = sum(
        (row["lane_adaptive_changed_lane_accuracy"] or 0.0) * row["changed_lane_count"]
        for row in rows
    )
    modeled = sum(row["active_model_changed_lane_count"] for row in rows)
    modeled_correct = sum(
        (row["active_model_changed_lane_accuracy"] or 0.0) * row["active_model_changed_lane_count"]
        for row in rows
    )
    baseline = baseline_correct / changed if changed else None
    hybrid = hybrid_correct / changed if changed else None
    return {
        "schema": "intelligent_emulation.lane_adaptive_context_holdout.v1",
        "scope": "one-step held-out prediction; context feature selected independently per lane using validation only",
        "fallback_feature": fallback_feature,
        "feature_usage_by_lane": feature_usage,
        "changed_lane_observations": changed,
        "baseline_changed_lane_accuracy": baseline,
        "lane_adaptive_changed_lane_accuracy": hybrid,
        "changed_lane_accuracy_delta": hybrid - baseline if baseline is not None and hybrid is not None else None,
        "active_model_changed_lane_observations": modeled,
        "active_model_changed_lane_coverage": modeled / changed if changed else 0.0,
        "active_model_changed_lane_accuracy": modeled_correct / modeled if modeled else None,
        "holdout": rows,
    }


def evaluate_open_loop_rollout(
    program: bytes,
    snapshots: list[bytes],
    contexts: list[dict[str, str]],
    *,
    train_count: int,
    steps: int,
    memory_traces: list[dict] | None = None,
) -> dict:
    """Evaluate recursively predicted states without consulting future contexts."""
    predictor = ContextualByteDaemonPredictor.fit(
        snapshots,
        contexts,
        train_count=train_count,
        validation_count=min(24, max(8, train_count // 4)),
    )
    current = bytes(snapshots[train_count - 1])
    rows = []
    all_write_addresses = set()
    all_read_addresses = set()
    zero_page_write_observations = 0
    zero_page_write_correct = 0
    zero_page_write_modeled = 0
    zero_page_write_model_correct = 0
    zero_page_write_rule_modeled = 0
    zero_page_write_rule_correct = 0
    untracked_write_events = 0
    semantic_actual_writes = 0
    semantic_predicted_writes = 0
    semantic_address_covered_writes = 0
    semantic_matched_writes = 0
    semantic_value_correct = 0
    semantic_transition_steps = 0
    semantic_register_observations = 0
    semantic_register_correct = 0
    semantic_status_observations = 0
    semantic_status_correct = 0
    semantic_pc_observations = 0
    semantic_pc_correct = 0
    semantic_transition_actual_writes = 0
    semantic_transition_predicted_writes = 0
    semantic_transition_address_covered = 0
    semantic_transition_matched_writes = 0
    composition_semantic_only_fields = 0
    composition_agreements = 0
    composition_conflicts = 0
    semantic_evidence_ledger = TransitionEvidenceLedger()
    semantic_source_trusted = True
    semantic_source_match_steps = 0
    semantic_evidence_comparisons = 0
    semantic_unverifiable_source_steps = 0
    for step in range(steps):
        predicted_source_context = context_from_snapshot(current, program)
        actual_source_context = contexts[train_count + step - 1]
        prediction = predictor.predict_next(predicted_source_context)
        actual_target = snapshots[train_count + step]
        actual_source = snapshots[train_count + step - 1]
        active_lanes = set(prediction.modeled_lane_positions)
        changed_lanes = [
            lane for lane in range(len(actual_target))
            if actual_source[lane] != actual_target[lane]
        ]
        baseline_changed = sum(
            prediction.persistence_bytes[lane] == actual_target[lane]
            for lane in changed_lanes
        )
        predicted_changed = sum(
            prediction.predicted_bytes[lane] == actual_target[lane]
            for lane in changed_lanes
        )
        active_changed = [lane for lane in changed_lanes if lane in active_lanes]
        trace = memory_traces[train_count + step - 1] if memory_traces is not None else {
            "read_addresses": [], "write_addresses": []
        }
        read_addresses = trace["read_addresses"]
        write_addresses = trace["write_addresses"]
        semantic_predictions = predict_zero_page_store(current, program)
        transition_prediction = predict_semantic_transition(current, program)
        composition = compose_semantic_transition(
            current, prediction.predicted_bytes, transition_prediction,
            active_lanes=active_lanes,
            source_trusted=semantic_source_trusted,
        )
        composed_snapshot = composition["snapshot"]
        semantic_source_trusted = composition["semantic_applied"]
        composition_semantic_only_fields += len(composition["semantic_only_fields"])
        composition_agreements += len(composition["agreements"])
        composition_conflicts += len(composition["conflicts"])
        actual_memory_writes = {
            item["address"]: item["value"]
            for item in trace.get("accesses", [])
            if item.get("kind") == "write"
        }
        semantic_transition_register_accuracy = None
        semantic_transition_status_correct = None
        semantic_transition_pc_correct = None
        semantic_transition_source_match = current == actual_source
        semantic_transition_evidence_status = None
        if semantic_transition_source_match:
            semantic_source_match_steps += 1
        else:
            semantic_unverifiable_source_steps += 1
        if transition_prediction["supported"]:
            semantic_transition_steps += 1
            predicted_registers = {
                "A": current[0], "X": current[1],
                "Y": current[2], "SP": current[3],
            }
            predicted_registers.update(transition_prediction["register_updates"])
            register_indices = {"A": 0, "X": 1, "Y": 2, "SP": 3}
            semantic_register_observations += len(register_indices)
            register_correct = sum(
                predicted_registers[name] == actual_target[index]
                for name, index in register_indices.items()
            )
            semantic_register_correct += register_correct
            semantic_transition_register_accuracy = register_correct / len(register_indices)
            predicted_status = (
                transition_prediction["status"]
                if transition_prediction["status"] is not None else current[6]
            )
            semantic_status_observations += 1
            semantic_transition_status_correct = predicted_status == actual_target[6]
            semantic_status_correct += int(semantic_transition_status_correct)
            actual_pc = actual_target[4] | (actual_target[5] << 8)
            semantic_pc_observations += 1
            semantic_transition_pc_correct = transition_prediction["next_pc"] == actual_pc
            semantic_pc_correct += int(semantic_transition_pc_correct)
            predicted_writes = transition_prediction["memory_writes"]
            semantic_transition_predicted_writes += len(predicted_writes)
            semantic_transition_actual_writes += len(actual_memory_writes)
            semantic_transition_address_covered += sum(
                address in predicted_writes for address in actual_memory_writes
            )
            semantic_transition_matched_writes += sum(
                address in actual_memory_writes and actual_memory_writes[address] == value
                for address, value in predicted_writes.items()
            )
            if semantic_transition_source_match:
                semantic_only_projection = compose_semantic_transition(
                    current, current, transition_prediction, active_lanes=set()
                )["snapshot"]
                projection_matches = semantic_only_projection == actual_target
                has_write_trace = "accesses" in trace
                evidence_scope = (
                    "263-byte-snapshot-plus-memory-write-trace"
                    if has_write_trace else "263-byte-snapshot-projection"
                )
                evidence_matches = (
                    projection_matches and (
                        transition_prediction["memory_writes"] == actual_memory_writes
                        if has_write_trace else True
                    )
                )
                evidence = semantic_evidence_ledger.record(
                    hashlib.sha256(current).hexdigest(),
                    hashlib.sha256(program).hexdigest(),
                    evidence_scope,
                    evidence_matches,
                )
                semantic_evidence_comparisons += 1
                semantic_transition_evidence_status = evidence["status"]
                if not evidence_matches:
                    semantic_source_trusted = False
        actual_zero_page_writes = {
            item["address"]: item["value"]
            for item in trace.get("accesses", [])
            if item.get("kind") == "write" and 0 <= item.get("address", -1) < 256
        }
        semantic_actual_writes += len(actual_zero_page_writes)
        semantic_predicted_writes += len(semantic_predictions)
        semantic_address_covered_writes += sum(
            address in semantic_predictions for address in actual_zero_page_writes
        )
        semantic_matched_writes += sum(
            address in actual_zero_page_writes and actual_zero_page_writes[address] == value
            for address, value in semantic_predictions.items()
        )
        semantic_value_correct += sum(
            semantic_predictions.get(address) == value
            for address, value in actual_zero_page_writes.items()
            if address in semantic_predictions
        )
        all_read_addresses.update(read_addresses)
        all_write_addresses.update(write_addresses)
        zero_page_writes = sorted({address for address in write_addresses if 0 <= address < 256})
        untracked_write_events += sum(address >= 256 for address in write_addresses)
        zero_page_lanes = [7 + address for address in zero_page_writes]
        zero_page_write_observations += len(zero_page_lanes)
        zero_page_write_correct += sum(
            prediction.predicted_bytes[lane] == actual_target[lane]
            for lane in zero_page_lanes
        )
        active_zero_page_writes = [lane for lane in zero_page_lanes if lane in active_lanes]
        rule_lanes = set(prediction.rule_predicted_lane_positions)
        rule_zero_page_writes = [lane for lane in zero_page_lanes if lane in rule_lanes]
        zero_page_write_modeled += len(active_zero_page_writes)
        zero_page_write_model_correct += sum(
            prediction.recurrence_bytes[lane] == actual_target[lane]
            for lane in active_zero_page_writes
        )
        zero_page_write_rule_modeled += len(rule_zero_page_writes)
        zero_page_write_rule_correct += sum(
            prediction.predicted_bytes[lane] == actual_target[lane]
            for lane in rule_zero_page_writes
        )
        active_correct = sum(
            prediction.predicted_bytes[lane] == actual_target[lane]
            for lane in active_changed
        )
        width = len(actual_target)
        rows.append({
            "rollout_step": step + 1,
            "target_snapshot_index": train_count + step,
            "all_byte_accuracy": sum(
                prediction.predicted_bytes[lane] == actual_target[lane]
                for lane in range(width)
            ) / width,
            "composed_all_byte_accuracy": sum(
                composed_snapshot[lane] == actual_target[lane]
                for lane in range(width)
            ) / width,
            "composed_changed_lane_accuracy": (
                sum(composed_snapshot[lane] == actual_target[lane] for lane in changed_lanes)
                / len(changed_lanes) if changed_lanes else None
            ),
            "composition_semantic_applied": composition["semantic_applied"],
            "composition_blocked_by_untrusted_source": composition["blocked_by_untrusted_source"],
            "composition_semantic_only_field_count": len(composition["semantic_only_fields"]),
            "composition_agreement_count": len(composition["agreements"]),
            "composition_conflict_count": len(composition["conflicts"]),
            "changed_lane_count": len(changed_lanes),
            "persistence_changed_lane_accuracy": (
                baseline_changed / len(changed_lanes) if changed_lanes else None
            ),
            "open_loop_changed_lane_accuracy": (
                predicted_changed / len(changed_lanes) if changed_lanes else None
            ),
            "changed_lane_accuracy_delta": (
                (predicted_changed - baseline_changed) / len(changed_lanes)
                if changed_lanes else None
            ),
            "active_model_changed_lane_count": len(active_changed),
            "active_model_changed_lane_coverage": (
                len(active_changed) / len(changed_lanes) if changed_lanes else 0.0
            ),
            "active_model_changed_lane_accuracy": (
                active_correct / len(active_changed) if active_changed else None
            ),
            "predicted_source_pc": predicted_source_context["pc"],
            "actual_source_pc": actual_source_context["pc"],
            "source_pc_match": predicted_source_context["pc"] == actual_source_context["pc"],
            "source_opcode_match": predicted_source_context["opcode"] == actual_source_context["opcode"],
            "source_operation_family_match": (
                predicted_source_context["operation_family"]
                == actual_source_context["operation_family"]
            ),
            "source_accumulator_match": (
                predicted_source_context["accumulator"] == actual_source_context["accumulator"]
            ),
            "source_x_register_match": (
                predicted_source_context["x_register"] == actual_source_context["x_register"]
            ),
            "source_y_register_match": (
                predicted_source_context["y_register"] == actual_source_context["y_register"]
            ),
            "source_effective_address_match": (
                predicted_source_context["effective_address"] == actual_source_context["effective_address"]
            ),
            "memory_write_address_match": (
                predicted_source_context["memory_write_address"] == actual_source_context["memory_write_address"]
                if actual_source_context["memory_write_address"] != "none" else None
            ),
            "memory_write_value_match": (
                predicted_source_context["memory_write_value"] == actual_source_context["memory_write_value"]
                if actual_source_context["memory_write_value"] != "none" else None
            ),
            "unique_memory_read_addresses": len(set(read_addresses)),
            "unique_memory_write_addresses": len(set(write_addresses)),
            "zero_page_write_count": len(zero_page_lanes),
            "predicted_zero_page_write_accuracy": (
                sum(prediction.predicted_bytes[lane] == actual_target[lane] for lane in zero_page_lanes)
                / len(zero_page_lanes) if zero_page_lanes else None
            ),
            "zero_page_write_model_coverage": (
                len(active_zero_page_writes) / len(zero_page_lanes) if zero_page_lanes else 0.0
            ),
            "active_model_zero_page_write_accuracy": (
                sum(prediction.recurrence_bytes[lane] == actual_target[lane] for lane in active_zero_page_writes)
                / len(active_zero_page_writes) if active_zero_page_writes else None
            ),
            "semantic_rule_zero_page_write_count": len(rule_zero_page_writes),
            "semantic_rule_zero_page_write_coverage": (
                len(rule_zero_page_writes) / len(zero_page_lanes) if zero_page_lanes else 0.0
            ),
            "semantic_rule_zero_page_write_accuracy": (
                sum(prediction.predicted_bytes[lane] == actual_target[lane] for lane in rule_zero_page_writes)
                / len(rule_zero_page_writes) if rule_zero_page_writes else None
            ),
            "untracked_write_events": sum(address >= 256 for address in write_addresses),
            "semantic_transition_supported": transition_prediction["supported"],
            "semantic_transition_source_match": semantic_transition_source_match,
            "semantic_transition_evidence_status": semantic_transition_evidence_status,
            "semantic_transition_register_accuracy": semantic_transition_register_accuracy,
            "semantic_transition_status_correct": semantic_transition_status_correct,
            "semantic_transition_pc_correct": semantic_transition_pc_correct,
            "semantic_transition_predicted_write_count": len(transition_prediction["memory_writes"]) if transition_prediction["supported"] else 0,
            "semantic_transition_actual_write_count": len(actual_memory_writes),
            "semantic_store_predicted_count": len(semantic_predictions),
            "semantic_store_actual_count": len(actual_zero_page_writes),
            "semantic_store_address_covered_count": sum(
                address in semantic_predictions for address in actual_zero_page_writes
            ),
            "semantic_store_matched_count": sum(
                address in actual_zero_page_writes and actual_zero_page_writes[address] == value
                for address, value in semantic_predictions.items()
            ),
            "semantic_store_precision": (
                sum(address in actual_zero_page_writes and actual_zero_page_writes[address] == value
                    for address, value in semantic_predictions.items()) / len(semantic_predictions)
                if semantic_predictions else None
            ),
            "semantic_store_recall": (
                sum(address in semantic_predictions and semantic_predictions[address] == value
                    for address, value in actual_zero_page_writes.items()) / len(actual_zero_page_writes)
                if actual_zero_page_writes else None
            ),
        })
        predictor.advance_predicted_transition(
            predicted_source_context, composed_snapshot
        )
        current = composed_snapshot

    changed = sum(row["changed_lane_count"] for row in rows)
    baseline_correct = sum(
        (row["persistence_changed_lane_accuracy"] or 0.0) * row["changed_lane_count"]
        for row in rows
    )
    predicted_correct = sum(
        (row["open_loop_changed_lane_accuracy"] or 0.0) * row["changed_lane_count"]
        for row in rows
    )
    composed_correct = sum(
        (row["composed_changed_lane_accuracy"] or 0.0) * row["changed_lane_count"]
        for row in rows
    )
    modeled = sum(row["active_model_changed_lane_count"] for row in rows)
    modeled_correct = sum(
        (row["active_model_changed_lane_accuracy"] or 0.0) * row["active_model_changed_lane_count"]
        for row in rows
    )
    baseline = baseline_correct / changed if changed else None
    accuracy = predicted_correct / changed if changed else None
    return {
        "schema": "intelligent_emulation.open_loop_contextual_rollout.v1",
        "scope": "recursive prediction; next context is decoded from the prior predicted snapshot",
        "selection_source": "training-only fit/validation split; test states are not supplied as context",
        "selected_feature_by_lane": predictor.selected_feature_by_lane,
        "changed_lane_observations": changed,
        "persistence_changed_lane_accuracy": baseline,
        "open_loop_changed_lane_accuracy": accuracy,
        "composed_open_loop_changed_lane_accuracy": composed_correct / changed if changed else None,
        "composed_accuracy_delta_vs_recurrence": (
            composed_correct / changed - accuracy
            if changed and accuracy is not None else None
        ),
        "semantic_composition_semantic_only_fields": composition_semantic_only_fields,
        "semantic_composition_agreements": composition_agreements,
        "semantic_composition_conflicts": composition_conflicts,
        "changed_lane_accuracy_delta": accuracy - baseline if accuracy is not None and baseline is not None else None,
        "active_model_changed_lane_observations": modeled,
        "active_model_changed_lane_coverage": modeled / changed if changed else 0.0,
        "active_model_changed_lane_accuracy": modeled_correct / modeled if modeled else None,
        "source_pc_match_rate": sum(row["source_pc_match"] for row in rows) / len(rows) if rows else 0.0,
        "source_opcode_match_rate": sum(row["source_opcode_match"] for row in rows) / len(rows) if rows else 0.0,
        "source_operation_family_match_rate": (
            sum(row["source_operation_family_match"] for row in rows) / len(rows)
            if rows else 0.0
        ),
        "source_accumulator_match_rate": (
            sum(row["source_accumulator_match"] for row in rows) / len(rows) if rows else 0.0
        ),
        "source_x_register_match_rate": (
            sum(row["source_x_register_match"] for row in rows) / len(rows) if rows else 0.0
        ),
        "source_y_register_match_rate": (
            sum(row["source_y_register_match"] for row in rows) / len(rows) if rows else 0.0
        ),
        "source_effective_address_match_rate": (
            sum(row["source_effective_address_match"] for row in rows) / len(rows) if rows else 0.0
        ),
        "memory_write_address_match_rate": (
            sum(row["memory_write_address_match"] is True for row in rows)
            / sum(row["memory_write_address_match"] is not None for row in rows)
            if any(row["memory_write_address_match"] is not None for row in rows) else None
        ),
        "memory_write_value_match_rate": (
            sum(row["memory_write_value_match"] is True for row in rows)
            / sum(row["memory_write_value_match"] is not None for row in rows)
            if any(row["memory_write_value_match"] is not None for row in rows) else None
        ),
        "unique_memory_read_addresses": len(all_read_addresses),
        "unique_memory_write_addresses": len(all_write_addresses),
        "zero_page_write_observations": zero_page_write_observations,
        "predicted_zero_page_write_accuracy": (
            zero_page_write_correct / zero_page_write_observations
            if zero_page_write_observations else None
        ),
        "zero_page_write_model_coverage": (
            zero_page_write_modeled / zero_page_write_observations
            if zero_page_write_observations else 0.0
        ),
        "active_model_zero_page_write_accuracy": (
            zero_page_write_model_correct / zero_page_write_modeled
            if zero_page_write_modeled else None
        ),
        "semantic_rule_zero_page_write_observations": zero_page_write_rule_modeled,
        "semantic_rule_zero_page_write_coverage": (
            zero_page_write_rule_modeled / zero_page_write_observations
            if zero_page_write_observations else 0.0
        ),
        "semantic_rule_zero_page_write_accuracy": (
            zero_page_write_rule_correct / zero_page_write_rule_modeled
            if zero_page_write_rule_modeled else None
        ),
        "untracked_write_events_outside_zero_page": untracked_write_events,
        "semantic_transition_supported_steps": semantic_transition_steps,
        "semantic_transition_source_match_steps": semantic_source_match_steps,
        "semantic_transition_source_match_rate": semantic_source_match_steps / steps if steps else 0.0,
        "semantic_transition_evidence_comparisons": semantic_evidence_comparisons,
        "semantic_transition_unverifiable_source_steps": semantic_unverifiable_source_steps,
        "semantic_transition_evidence_ledger": semantic_evidence_ledger.summary(),
        "semantic_transition_register_accuracy": semantic_register_correct / semantic_register_observations if semantic_register_observations else None,
        "semantic_transition_status_accuracy": semantic_status_correct / semantic_status_observations if semantic_status_observations else None,
        "semantic_transition_pc_accuracy": semantic_pc_correct / semantic_pc_observations if semantic_pc_observations else None,
        "semantic_transition_actual_writes": semantic_transition_actual_writes,
        "semantic_transition_predicted_writes": semantic_transition_predicted_writes,
        "semantic_transition_address_covered_writes": semantic_transition_address_covered,
        "semantic_transition_matched_writes": semantic_transition_matched_writes,
        "semantic_transition_write_precision": semantic_transition_matched_writes / semantic_transition_predicted_writes if semantic_transition_predicted_writes else None,
        "semantic_transition_write_recall": semantic_transition_matched_writes / semantic_transition_actual_writes if semantic_transition_actual_writes else None,
        "semantic_store_actual_writes": semantic_actual_writes,
        "semantic_store_predicted_writes": semantic_predicted_writes,
        "semantic_store_address_covered_writes": semantic_address_covered_writes,
        "semantic_store_matched_writes": semantic_matched_writes,
        "semantic_store_precision": semantic_matched_writes / semantic_predicted_writes if semantic_predicted_writes else None,
        "semantic_store_recall": semantic_matched_writes / semantic_actual_writes if semantic_actual_writes else None,
        "semantic_store_value_accuracy_on_address_covered_writes": semantic_value_correct / semantic_address_covered_writes if semantic_address_covered_writes else None,
        "rollout": rows,
    }


def run_program(name: str, *, train_count: int = 100, max_offset: int = 32, variant: int = 0) -> dict:
    total = train_count + max_offset
    program, variant_label = _program(name, iterations=min(200, total + 5), variant=variant)
    snapshots = capture_snapshots(program, total)
    contexts = capture_execution_contexts(program, total)
    memory_traces = capture_memory_access_traces(program, total - 1)
    holdout_offsets = range(1, max_offset + 1)
    report = evaluate_snapshots(
        snapshots,
        train_count=train_count,
        offsets=holdout_offsets,
    )
    report["phase_conditioned"] = summarize_context_candidate(
        evaluate_phase_conditioned(
            snapshots, train_count=train_count, offsets=holdout_offsets,
            contexts=contexts, context_name="pc",
        )
    )
    validation_count = min(24, max(8, train_count // 4))
    fit_count = train_count - validation_count
    selection = select_context_feature(
        snapshots, contexts, fit_count=fit_count, validation_count=validation_count
    )
    report["context_feature_discovery"] = discover_context_features(contexts[:train_count - 1])
    report["context_selection"] = selection
    selected_feature = selection["selected_feature"]
    selected_holdout = evaluate_phase_conditioned(
        snapshots, train_count=train_count, offsets=holdout_offsets,
        contexts=contexts, context_name=selected_feature,
    )
    report["selected_context_holdout"] = {
        "feature": selected_feature,
        "metrics": summarize_context_candidate(selected_holdout),
    }
    report["lane_adaptive_holdout"] = evaluate_lane_adaptive_holdout(
        snapshots, contexts, train_count=train_count, offsets=holdout_offsets,
        selected_feature_by_lane=selection["selected_feature_by_lane"],
        fallback_feature=selected_feature,
    )
    report["open_loop_rollout"] = evaluate_open_loop_rollout(
        program, snapshots, contexts, train_count=train_count, steps=max_offset,
        memory_traces=memory_traces,
    )
    report["program"] = name
    report["program_variant"] = variant_label
    report["variant_index"] = variant
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", choices=("linear", "fibonacci", "scatter", "memory_transform", "all"), default="all")
    parser.add_argument("--train", type=int, default=100)
    parser.add_argument("--variants", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--max-offset", type=int, default=32)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    names = ("linear", "fibonacci", "scatter", "memory_transform") if args.program == "all" else (args.program,)
    reports = [
        run_program(name, train_count=args.train, max_offset=args.max_offset, variant=variant)
        for name in names
        for variant in range(args.variants)
    ]
    result = {"schema": "intelligent_emulation.byte_lane_holdout_suite.v1", "reports": reports}
    rendered = json.dumps(result, indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
