"""Held-out risk/coverage audits for selective contextual byte prediction.

Policies are fixed before this evaluation. The held-out suffix is used only to
measure accepted-prediction error and coverage; it is not used to tune policy
thresholds or fit the underlying contextual models.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Sequence

from contextual_byte_predictor import ContextualByteDaemonPredictor


class SelectiveEvaluationError(ValueError):
    """Invalid selective evaluation inputs or predictor state."""


@dataclass(frozen=True, slots=True)
class SelectivePredictionPolicy:
    min_validation_changes: int = 4
    min_model_coverage: float = 0.5
    min_validation_delta: float = 0.0

    def __post_init__(self) -> None:
        if type(self.min_validation_changes) is not int or self.min_validation_changes < 1:
            raise SelectiveEvaluationError("min_validation_changes must be a positive integer")
        if (
            isinstance(self.min_model_coverage, bool)
            or not isinstance(self.min_model_coverage, (int, float))
            or not 0.0 <= self.min_model_coverage <= 1.0
        ):
            raise SelectiveEvaluationError("min_model_coverage must be in [0, 1]")
        if (
            isinstance(self.min_validation_delta, bool)
            or not isinstance(self.min_validation_delta, (int, float))
        ):
            raise SelectiveEvaluationError("min_validation_delta must be numeric")

    def to_dict(self) -> dict[str, Any]:
        return {
            "min_validation_changes": self.min_validation_changes,
            "min_model_coverage": float(self.min_model_coverage),
            "min_validation_delta": float(self.min_validation_delta),
        }


@dataclass(frozen=True, slots=True)
class SelectiveRiskCoveragePoint:
    policy: SelectivePredictionPolicy
    total_lane_predictions: int
    accepted_lane_predictions: int
    abstained_lane_predictions: int
    correct_accepted_predictions: int
    incorrect_accepted_predictions: int
    coverage: float
    selective_risk: float | None
    selective_accuracy: float | None
    full_width_accuracy: float
    persistence_accuracy: float
    per_lane: dict[str, dict[str, int]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy": self.policy.to_dict(),
            "total_lane_predictions": self.total_lane_predictions,
            "accepted_lane_predictions": self.accepted_lane_predictions,
            "abstained_lane_predictions": self.abstained_lane_predictions,
            "correct_accepted_predictions": self.correct_accepted_predictions,
            "incorrect_accepted_predictions": self.incorrect_accepted_predictions,
            "coverage": self.coverage,
            "selective_risk": self.selective_risk,
            "selective_accuracy": self.selective_accuracy,
            "full_width_accuracy": self.full_width_accuracy,
            "persistence_accuracy": self.persistence_accuracy,
            "per_lane": self.per_lane,
        }


@dataclass(frozen=True, slots=True)
class SelectiveRiskCoverageReport:
    width: int
    heldout_start_index: int
    heldout_transition_count: int
    points: tuple[SelectiveRiskCoveragePoint, ...]
    schema: str = "intelligent_emulation.selective-risk-coverage.v1"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "width": self.width,
            "heldout_start_index": self.heldout_start_index,
            "heldout_transition_count": self.heldout_transition_count,
            "points": [point.to_dict() for point in self.points],
            "interpretation": {
                "coverage": "fraction of held-out lane predictions accepted",
                "selective_risk": "empirical error fraction among accepted predictions",
                "probability_claim": False,
                "heldout_used_for_policy_tuning": False,
            },
        }


def evaluate_selective_risk_coverage(
    predictor: ContextualByteDaemonPredictor,
    snapshots: Sequence[bytes | bytearray | memoryview],
    contexts: Sequence[dict[str, str]],
    policies: Sequence[SelectivePredictionPolicy],
) -> SelectiveRiskCoverageReport:
    """Measure fixed selective policies on the post-fit held-out suffix."""
    if not isinstance(predictor, ContextualByteDaemonPredictor):
        raise SelectiveEvaluationError("predictor must be a fitted contextual byte predictor")
    if isinstance(snapshots, (str, bytes, bytearray, memoryview)):
        raise SelectiveEvaluationError("snapshots must be a sequence of byte frames")
    frames = tuple(bytes(frame) for frame in snapshots)
    if len(frames) < 2 or not frames[0]:
        raise SelectiveEvaluationError("at least two non-empty snapshots are required")
    if any(len(frame) != len(frames[0]) for frame in frames):
        raise SelectiveEvaluationError("snapshots must have one fixed width")
    if len(contexts) < len(frames) - 1:
        raise SelectiveEvaluationError("one source context is required for each transition")
    if len(frames[0]) != predictor.width:
        raise SelectiveEvaluationError("snapshot width must match the fitted predictor")
    diagnostics = predictor.diagnostics()
    if diagnostics["observed_post_fit_transitions"] or diagnostics["predicted_rollout_steps"]:
        raise SelectiveEvaluationError(
            "evaluation requires an unadvanced post-fit predictor; use a fresh fit"
        )
    start = predictor.train_count
    if start >= len(frames) - 1:
        raise SelectiveEvaluationError("no held-out transitions remain after the fit prefix")
    if isinstance(policies, (str, bytes)):
        raise SelectiveEvaluationError("policies must be a sequence of fixed policies")
    policy_values = tuple(policies)
    if not policy_values or any(not isinstance(item, SelectivePredictionPolicy) for item in policy_values):
        raise SelectiveEvaluationError("at least one SelectivePredictionPolicy is required")

    heldout_count = len(frames) - 1 - start
    width = predictor.width
    total = heldout_count * width
    points: list[SelectiveRiskCoveragePoint] = []

    for policy in policy_values:
        runtime = deepcopy(predictor)
        accepted = correct_accepted = incorrect_accepted = 0
        full_correct = persistence_correct = 0
        per_lane = {
            str(lane): {"accepted": 0, "abstained": 0, "correct": 0, "incorrect": 0}
            for lane in range(width)
        }
        for index in range(start, len(frames) - 1):
            context = contexts[index]
            full = runtime.predict_next(context)
            selective = runtime.predict_selective_next(
                context,
                min_validation_changes=policy.min_validation_changes,
                min_model_coverage=policy.min_model_coverage,
                min_validation_delta=policy.min_validation_delta,
            )
            actual = frames[index + 1]
            for lane in range(width):
                lane_stats = per_lane[str(lane)]
                if full.predicted_bytes[lane] == actual[lane]:
                    full_correct += 1
                if full.persistence_bytes[lane] == actual[lane]:
                    persistence_correct += 1
                predicted = selective.predicted_values[lane]
                if predicted is None:
                    lane_stats["abstained"] += 1
                    continue
                accepted += 1
                lane_stats["accepted"] += 1
                if predicted == actual[lane]:
                    correct_accepted += 1
                    lane_stats["correct"] += 1
                else:
                    incorrect_accepted += 1
                    lane_stats["incorrect"] += 1
            runtime.observe_transition(context, actual)

        points.append(SelectiveRiskCoveragePoint(
            policy=policy,
            total_lane_predictions=total,
            accepted_lane_predictions=accepted,
            abstained_lane_predictions=total - accepted,
            correct_accepted_predictions=correct_accepted,
            incorrect_accepted_predictions=incorrect_accepted,
            coverage=accepted / total,
            selective_risk=(incorrect_accepted / accepted) if accepted else None,
            selective_accuracy=(correct_accepted / accepted) if accepted else None,
            full_width_accuracy=full_correct / total,
            persistence_accuracy=persistence_correct / total,
            per_lane=per_lane,
        ))

    return SelectiveRiskCoverageReport(
        width=width,
        heldout_start_index=start,
        heldout_transition_count=heldout_count,
        points=tuple(points),
    )


__all__ = [
    "SelectiveEvaluationError",
    "SelectivePredictionPolicy",
    "SelectiveRiskCoveragePoint",
    "SelectiveRiskCoverageReport",
    "evaluate_selective_risk_coverage",
]
