"""Runtime one-step byte prediction with validation-selected source contexts.

The selector is trained on a chronological fit/validation split. The chosen
per-lane context is then refit on the full training prefix and used only with
source-side context supplied before the next transition.
"""
from __future__ import annotations

import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

_vl_root = Path(__file__).resolve().parent.parent / "VL_Continuity"
if str(_vl_root) not in sys.path:
    sys.path.insert(0, str(_vl_root))

from BLM_D import ByteDaemon, ByteOrbitEstimator
from execution_context import context_from_snapshot


@dataclass(frozen=True)
class ContextualBytePrediction:
    predicted_bytes: bytes
    persistence_bytes: bytes
    recurrence_bytes: bytes
    modeled_positions: int
    fallback_positions: int
    modeled_lane_positions: tuple[int, ...]
    rule_predicted_lane_positions: tuple[int, ...]
    selected_feature_by_lane: dict[str, str]


@dataclass(frozen=True)
class SelectiveContextualBytePrediction:
    """Partial prediction with explicit abstention and validation support."""

    predicted_values: tuple[int | None, ...]
    predicted_mask: bytes
    accepted_positions: tuple[int, ...]
    abstained_positions: tuple[int, ...]
    reasons_by_lane: dict[str, str]
    validation_support_by_lane: dict[str, dict]


class ContextualByteDaemonPredictor:
    """Sparse mixture of per-lane ByteDaemons selected by source context.

    This class predicts exactly one transition at a time. Call
    `observe_transition(source_context, actual_target)` after the real target
    becomes available to advance context occurrence counters and persistence
    fallbacks. Observed targets are not silently treated as predicted data.
    """

    def __init__(self) -> None:
        self.width = 0
        self.train_count = 0
        self.admission_threshold = 0.8
        self.selection: dict = {}
        self.selected_feature_by_lane: dict[str, str] = {}
        self._models: dict[tuple[int, str], ByteDaemon] = {}
        self._occurrence_counts: dict[tuple[int, str], int] = {}
        self._last_values: dict[tuple[int, str], int] = {}
        self._global_fallback = b""
        self._estimator = ByteOrbitEstimator()
        self._observed_transitions = 0
        self._predicted_rollout_steps = 0

    @classmethod
    def fit(
        cls,
        snapshots: list[bytes],
        contexts: list[dict[str, str]],
        *,
        train_count: int = 100,
        validation_count: int = 24,
        features: Iterable[str] | None = None,
        admission_threshold: float = 0.8,
    ) -> "ContextualByteDaemonPredictor":
        if not snapshots:
            raise ValueError("training snapshots are required")
        width = len(snapshots[0])
        if width == 0 or any(len(frame) != width for frame in snapshots):
            raise ValueError("snapshots must have a shared non-zero width")
        if len(contexts) != len(snapshots):
            raise ValueError("contexts must align one-to-one with snapshots")
        if train_count < 6 or train_count >= len(snapshots):
            raise ValueError("train_count must leave an untouched test suffix")
        if validation_count < 1 or train_count - validation_count < 5:
            raise ValueError("validation split must leave at least five fit snapshots")
        if not 0.0 <= admission_threshold <= 1.0:
            raise ValueError("admission_threshold must be in [0, 1]")

        # Lazy import avoids coupling the runtime predictor to the benchmark
        # module until a fit is requested.
        from run_heldout_evaluation import select_context_feature

        selection_args = {
            "fit_count": train_count - validation_count,
            "validation_count": validation_count,
        }
        if features is not None:
            selection_args["features"] = tuple(features)
        selection = select_context_feature(snapshots, contexts, **selection_args)

        predictor = cls()
        predictor.width = width
        predictor.train_count = train_count
        predictor.admission_threshold = admission_threshold
        predictor.selection = selection
        predictor.selected_feature_by_lane = dict(selection["selected_feature_by_lane"])
        predictor._global_fallback = bytes(snapshots[train_count - 1])

        series: dict[tuple[int, str], list[int]] = defaultdict(list)
        for source_index in range(train_count - 1):
            target = snapshots[source_index + 1]
            for lane in range(width):
                feature = predictor.selected_feature_by_lane[str(lane)]
                key = (lane, contexts[source_index][feature])
                series[key].append(target[lane])

        for key, values in series.items():
            predictor._occurrence_counts[key] = len(values)
            predictor._last_values[key] = values[-1]
            if len(values) < 4:
                continue
            signature = predictor._estimator.estimate(*values[:4])
            if signature is None:
                continue
            daemon = ByteDaemon(
                c1=signature[0], c2=signature[1],
                a0=values[0], a1=values[1],
            )
            fit_rate = sum(
                daemon.eval(index) == value
                for index, value in enumerate(values)
            ) / len(values)
            if fit_rate >= admission_threshold:
                predictor._models[key] = daemon

        return predictor

    def predict_next(self, source_context: dict[str, str]) -> ContextualBytePrediction:
        """Predict the next snapshot from context observed before the transition."""
        if self.width == 0:
            raise ValueError("fit the predictor before requesting predictions")
        recurrence = bytearray()
        persistence = bytearray()
        modeled_lanes = []
        for lane in range(self.width):
            feature = self.selected_feature_by_lane[str(lane)]
            if feature not in source_context:
                raise KeyError(f"source context is missing selected feature {feature!r}")
            key = (lane, source_context[feature])
            daemon = self._models.get(key)
            fallback_value = self._last_values.get(key, self._global_fallback[lane])
            persistence.append(fallback_value)
            if daemon is not None:
                occurrence = self._occurrence_counts.get(key, 0)
                recurrence.append(daemon.eval(occurrence) & 0xFF)
                modeled_lanes.append(lane)
            else:
                recurrence.append(fallback_value)

        predicted = bytearray(recurrence)
        rule_lanes = []
        address_text = source_context.get("memory_write_address", "none")
        value_text = source_context.get("memory_write_value", "none")
        if address_text != "none" and value_text != "none":
            address = int(address_text, 16)
            lane = 7 + address
            if 0 <= address < 256 and lane < self.width:
                predicted[lane] = int(value_text, 16)
                rule_lanes.append(lane)

        active_positions = set(modeled_lanes) | set(rule_lanes)
        return ContextualBytePrediction(
            predicted_bytes=bytes(predicted),
            persistence_bytes=bytes(persistence),
            recurrence_bytes=bytes(recurrence),
            modeled_positions=len(modeled_lanes),
            fallback_positions=self.width - len(active_positions),
            modeled_lane_positions=tuple(modeled_lanes),
            rule_predicted_lane_positions=tuple(rule_lanes),
            selected_feature_by_lane=dict(self.selected_feature_by_lane),
        )

    def predict_selective_next(
        self,
        source_context: dict[str, str],
        *,
        min_validation_changes: int = 4,
        min_model_coverage: float = 0.5,
        min_validation_delta: float = 0.0,
    ) -> SelectiveContextualBytePrediction:
        """Predict only lanes with a validation-supported active context model.

        This is a deterministic admission/abstention policy, not a calibrated
        probability. It never substitutes persistence for an abstained value
        and does not advance the predictor's state.
        """
        if self.width == 0:
            raise ValueError("fit the predictor before requesting predictions")
        if type(min_validation_changes) is not int or min_validation_changes < 1:
            raise ValueError("min_validation_changes must be a positive integer")
        if (
            isinstance(min_model_coverage, bool)
            or not isinstance(min_model_coverage, (int, float))
            or not 0.0 <= min_model_coverage <= 1.0
        ):
            raise ValueError("min_model_coverage must be in [0, 1]")
        if (
            isinstance(min_validation_delta, bool)
            or not isinstance(min_validation_delta, (int, float))
        ):
            raise ValueError("min_validation_delta must be numeric")

        comparisons = self.selection.get("validation_candidate_comparison", {})
        values: list[int | None] = []
        mask = bytearray(self.width)
        accepted: list[int] = []
        abstained: list[int] = []
        reasons: dict[str, str] = {}
        support_by_lane: dict[str, dict] = {}

        for lane in range(self.width):
            lane_key = str(lane)
            feature = self.selected_feature_by_lane[lane_key]
            if feature not in source_context:
                raise KeyError(f"source context is missing selected feature {feature!r}")
            metrics = (
                comparisons.get(feature, {}).get("per_lane", {}).get(lane_key, {})
            )
            validation_changes = int(metrics.get("changed_lane_observations", 0))
            coverage = float(metrics.get("active_model_changed_lane_coverage", 0.0))
            delta_value = metrics.get("hybrid_delta_vs_persistence")
            delta = None if delta_value is None else float(delta_value)
            accuracy_value = metrics.get("active_model_changed_lane_accuracy")
            accuracy = None if accuracy_value is None else float(accuracy_value)
            support_by_lane[lane_key] = {
                "selected_feature": feature,
                "validation_changed_observations": validation_changes,
                "validation_model_coverage": coverage,
                "validation_model_accuracy": accuracy,
                "validation_delta_vs_persistence": delta,
                "interpretation": "finite validation support; not a probability",
            }

            key = (lane, source_context[feature])
            daemon = self._models.get(key)
            reason = None
            # Report the weakest evidence boundary first: a lane with no
            # repeated validation changes has not earned model admission,
            # regardless of whether a training-prefix fit happened to exist.
            if validation_changes < min_validation_changes:
                reason = "insufficient-validation-changes"
            elif coverage < min_model_coverage:
                reason = "insufficient-validation-model-coverage"
            elif delta is None or delta <= min_validation_delta:
                reason = "no-positive-validation-improvement"
            elif daemon is None:
                reason = "no-admitted-context-model"

            if reason is not None:
                values.append(None)
                mask[lane] = 0
                abstained.append(lane)
                reasons[lane_key] = reason
                continue

            occurrence = self._occurrence_counts.get(key, 0)
            values.append(daemon.eval(occurrence) & 0xFF)
            mask[lane] = 1
            accepted.append(lane)

        return SelectiveContextualBytePrediction(
            predicted_values=tuple(values),
            predicted_mask=bytes(mask),
            accepted_positions=tuple(accepted),
            abstained_positions=tuple(abstained),
            reasons_by_lane=reasons,
            validation_support_by_lane=support_by_lane,
        )

    def _advance_transition(
        self,
        source_context: dict[str, str],
        target_snapshot: bytes,
        *,
        predicted: bool,
    ) -> None:
        if self.width == 0:
            raise ValueError("fit the predictor before advancing transitions")
        if len(target_snapshot) != self.width:
            raise ValueError("target width must match the training snapshots")
        for lane in range(self.width):
            feature = self.selected_feature_by_lane[str(lane)]
            if feature not in source_context:
                raise KeyError(f"source context is missing selected feature {feature!r}")
            key = (lane, source_context[feature])
            self._occurrence_counts[key] = self._occurrence_counts.get(key, 0) + 1
            self._last_values[key] = target_snapshot[lane]
        if predicted:
            self._predicted_rollout_steps += 1
        else:
            self._observed_transitions += 1

    def observe_transition(
        self,
        source_context: dict[str, str],
        actual_target: bytes,
    ) -> None:
        """Advance context counters only after the actual target is observed."""
        self._advance_transition(source_context, actual_target, predicted=False)

    def advance_predicted_transition(
        self,
        source_context: dict[str, str],
        predicted_target: bytes,
    ) -> None:
        """Advance an explicit open-loop rollout using its own predicted state.

        This state is synthetic model output, not an observation and not
        additional evidence for model fitting.
        """
        self._advance_transition(source_context, predicted_target, predicted=True)

    def rollout(
        self,
        program: bytes,
        initial_snapshot: bytes,
        *,
        steps: int,
        load_address: int = 0x0600,
    ) -> list[bytes]:
        """Perform open-loop one-step rollouts from predicted states.

        The supplied program image is assumed static and is used only to
        decode the next opcode from the predicted PC. Each predicted state
        advances the rollout counter through advance_predicted_transition;
        no real emulator target is read during the rollout.
        """
        if steps < 1:
            raise ValueError("steps must be positive")
        current = bytes(initial_snapshot)
        if len(current) != self.width:
            raise ValueError("initial snapshot width must match the fitted predictor")
        outputs = []
        for _ in range(steps):
            source_context = context_from_snapshot(
                current, program, load_address=load_address
            )
            prediction = self.predict_next(source_context)
            current = prediction.predicted_bytes
            self.advance_predicted_transition(source_context, current)
            outputs.append(current)
        return outputs

    def diagnostics(self) -> dict:
        """Return model coverage and the selected context distribution."""
        usage: dict[str, int] = {}
        for feature in self.selected_feature_by_lane.values():
            usage[feature] = usage.get(feature, 0) + 1
        return {
            "schema": "intelligent_emulation.contextual_byte_predictor.v1",
            "width": self.width,
            "training_snapshot_count": self.train_count,
            "selected_feature": self.selection.get("selected_feature"),
            "selected_feature_by_lane": dict(self.selected_feature_by_lane),
            "feature_usage_by_lane": usage,
            "fitted_context_lane_models": len(self._models),
            "known_context_lane_series": len(self._occurrence_counts),
            "model_coverage": len(self._models) / len(self._occurrence_counts) if self._occurrence_counts else 0.0,
            "observed_post_fit_transitions": self._observed_transitions,
            "predicted_rollout_steps": self._predicted_rollout_steps,
            "admission_threshold": self.admission_threshold,
        }
