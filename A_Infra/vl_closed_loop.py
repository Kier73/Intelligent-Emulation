from __future__ import annotations

"""Closed-loop Virtual Layer improvement.

This module turns a measured task failure into a deterministic overlay, verifies
the improvement, and persists the result into the MathByte state journal. The
loops are intentionally finite and executable: affine regression, affine
classification, and byte-transition emulation all produce receipts that can be
recomputed from the supplied state and payload.
"""

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from mathbyte_500b_model import build_10t_mathbyte_model, commit_model_state, digest_payload


SCHEMA = "intelligent_emulation.vl_closed_loop.v1"


def _canonical_json(value: Any) -> str:
    # Math: canonical JSON J(x) is the byte normal form for closed-loop task,
    # field, and overlay digests.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def _hash_u64(value: Any) -> int:
    # Math: BLAKE2b64(J(x)) maps one finite observation into the VL address ring.
    return int.from_bytes(hashlib.blake2b(_canonical_json(value).encode("utf-8"), digest_size=8).digest(), "big")


def _matrix(raw: Any, *, name: str, limit: int = 4096) -> np.ndarray:
    # Math: a numeric matrix is a finite n*m coordinate rectangle; bounds keep
    # the proof object small enough for API receipts.
    array = np.asarray(raw, dtype=np.float64)
    if array.ndim == 1:
        array = array.reshape(-1, 1)
    if array.ndim != 2:
        raise ValueError(f"{name} must be a rank-2 numeric matrix")
    if array.size == 0:
        raise ValueError(f"{name} must be non-empty")
    if array.size > int(limit):
        raise ValueError(f"{name} exceeds closed-loop proof limit of {limit} numbers")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} contains non-finite values")
    return array


def _field_digest(parts: Sequence[Any], *, size: int = 16) -> str:
    # Math: field digest H(parts) is the coordinate label for a generated VL
    # basis, independent of host object identity.
    return hashlib.blake2b(_canonical_json(list(parts)).encode("utf-8"), digest_size=size).hexdigest()


def vl_seed_basis(out_features: int, in_features: int, seed_dim: int, *, field_id: str) -> np.ndarray:
    # Math: Phi[o,i,k] is a deterministic sinusoidal field over tensor and seed
    # coordinates; W = fan_scale * reshape(Phi @ seed) is the generated map.
    rows = max(1, int(out_features))
    cols = max(1, int(in_features))
    active_seed = max(1, int(seed_dim))
    total = rows * cols * active_seed
    idx = np.arange(total, dtype=np.float64).reshape(rows * cols, active_seed)
    phase_a = _hash_u64([field_id, "a"]) % 104729
    phase_b = _hash_u64([field_id, "b"]) % 130363
    waves = np.sin((idx + phase_a) * 0.61803398875) + np.cos((idx + phase_b) * 0.41421356237)
    return waves / math.sqrt(float(active_seed))


def materialize_linear(seed: Sequence[float], bias: Sequence[float], *, out_features: int, in_features: int, field_id: str) -> dict[str, Any]:
    # Math: seed coordinates expand through Phi into W, then bias is an affine
    # translation in each output lane.
    seed_array = np.asarray(seed, dtype=np.float64).reshape(-1)
    bias_array = np.asarray(bias, dtype=np.float64).reshape(-1)
    if bias_array.size != int(out_features):
        raise ValueError("bias length must equal out_features")
    basis = vl_seed_basis(out_features, in_features, int(seed_array.size), field_id=field_id)
    fan_scale = math.sqrt(6.0 / max(1, int(out_features) + int(in_features)))
    weight = (basis @ seed_array).reshape(int(out_features), int(in_features)) * fan_scale
    return {"weight": weight, "bias": bias_array, "fan_scale": fan_scale}


def predict_linear(inputs: np.ndarray, seed: Sequence[float], bias: Sequence[float], *, out_features: int, field_id: str) -> np.ndarray:
    # Math: prediction y = X W^T + b executes the generated affine transform on
    # every observed input row.
    materialized = materialize_linear(seed, bias, out_features=out_features, in_features=inputs.shape[1], field_id=field_id)
    return inputs @ materialized["weight"].T + materialized["bias"]


def mean_squared_error(prediction: np.ndarray, target: np.ndarray) -> float:
    # Math: MSE = mean((prediction-target)^2) is the scalar failure energy the
    # closed loop tries to reduce.
    residual = np.asarray(prediction, dtype=np.float64) - np.asarray(target, dtype=np.float64)
    return float(np.mean(residual * residual))


def classification_cross_entropy(logits: np.ndarray, labels: np.ndarray) -> float:
    # Math: CE = mean(log(sum_j exp(z_j-max(z))) + max(z) - z_label) is the
    # stable negative log likelihood for the affine class field.
    matrix = np.asarray(logits, dtype=np.float64)
    targets = np.asarray(labels, dtype=np.int64).reshape(-1)
    if matrix.ndim != 2:
        raise ValueError("classification logits must be rank-2")
    if matrix.shape[0] != targets.size:
        raise ValueError("logits and labels must have the same row count")
    if np.any(targets < 0) or np.any(targets >= matrix.shape[1]):
        raise ValueError("labels must be valid class indices")
    row_max = np.max(matrix, axis=1, keepdims=True)
    logsum = np.log(np.sum(np.exp(matrix - row_max), axis=1)) + row_max.reshape(-1)
    return float(np.mean(logsum - matrix[np.arange(targets.size), targets]))


def classification_accuracy(logits: np.ndarray, labels: np.ndarray) -> float:
    # Math: accuracy = |{i: argmax_j z_ij = y_i}| / n measures whether the
    # generated class geometry routes each observation to the correct basin.
    matrix = np.asarray(logits, dtype=np.float64)
    targets = np.asarray(labels, dtype=np.int64).reshape(-1)
    if matrix.shape[0] != targets.size:
        raise ValueError("logits and labels must have the same row count")
    return float(np.mean(np.argmax(matrix, axis=1) == targets))


def _labels(raw: Any, *, name: str, limit: int = 4096) -> np.ndarray:
    # Math: labels are integer coordinates in a finite class simplex; the bound
    # keeps the proof matrix API-sized.
    vector = np.asarray(raw, dtype=np.int64).reshape(-1)
    if vector.size == 0:
        raise ValueError(f"{name} must be non-empty")
    if vector.size > int(limit):
        raise ValueError(f"{name} exceeds closed-loop proof limit of {limit} labels")
    if np.any(vector < 0):
        raise ValueError(f"{name} must not contain negative labels")
    return vector


def _one_hot(labels: np.ndarray, class_count: int) -> np.ndarray:
    # Math: e_y is the simplex basis vector with 1 at the observed class and 0
    # elsewhere, making classification solvable by the same affine VL seed law.
    active_classes = max(1, int(class_count))
    if np.any(labels >= active_classes):
        raise ValueError("class_count must exceed every label")
    target = np.zeros((labels.size, active_classes), dtype=np.float64)
    target[np.arange(labels.size), labels] = 1.0
    return target


def _initial_vector(raw: Any, *, length: int) -> np.ndarray:
    # Math: absent seed/bias means the initial transform is the zero vector, a
    # deterministic origin in the overlay coordinate space.
    if raw is None:
        return np.zeros(int(length), dtype=np.float64)
    vector = np.asarray(raw, dtype=np.float64).reshape(-1)
    if vector.size != int(length):
        raise ValueError(f"initial vector length must be {length}")
    if not np.all(np.isfinite(vector)):
        raise ValueError("initial vector contains non-finite values")
    return vector


def solve_linear_seed_overlay(
    *,
    inputs: np.ndarray,
    targets: np.ndarray,
    seed_dim: int,
    field_id: str,
    ridge: float,
    initial_seed: Sequence[float] | None = None,
    initial_bias: Sequence[float] | None = None,
) -> dict[str, Any]:
    # Math: because W=Phi@seed is linear in seed before the final affine model,
    # each observed y[n,o] becomes one row in A theta ~= y where theta is
    # [seed_0..seed_k,bias_0..bias_o].
    samples, in_features = inputs.shape
    if targets.shape[0] != samples:
        raise ValueError("inputs and targets must have the same row count")
    out_features = targets.shape[1]
    active_seed_dim = max(1, int(seed_dim))
    basis = vl_seed_basis(out_features, in_features, active_seed_dim, field_id=field_id)
    fan_scale = math.sqrt(6.0 / max(1, out_features + in_features))
    rows = samples * out_features
    cols = active_seed_dim + out_features
    design = np.zeros((rows, cols), dtype=np.float64)
    target_vector = targets.reshape(rows)
    for sample_index in range(samples):
        for output_index in range(out_features):
            row_index = sample_index * out_features + output_index
            for seed_index in range(active_seed_dim):
                # Math: d y[o]/d seed[k] = fan_scale * sum_i X[i]*Phi[o,i,k].
                start = output_index * in_features
                stop = start + in_features
                design[row_index, seed_index] = fan_scale * float(inputs[sample_index].dot(basis[start:stop, seed_index]))
            design[row_index, active_seed_dim + output_index] = 1.0
    regularization = max(0.0, float(ridge))
    normal = design.T @ design + np.eye(cols, dtype=np.float64) * regularization
    rhs = design.T @ target_vector
    try:
        solution = np.linalg.solve(normal, rhs)
    except np.linalg.LinAlgError:
        # Math: least squares returns the minimum-norm theta when the normal
        # system is singular, keeping the improvement operator total.
        solution = np.linalg.lstsq(normal, rhs, rcond=None)[0]
    seed = solution[:active_seed_dim]
    bias = solution[active_seed_dim:]
    baseline_seed = _initial_vector(initial_seed, length=active_seed_dim)
    baseline_bias = _initial_vector(initial_bias, length=out_features)
    baseline_prediction = predict_linear(inputs, baseline_seed, baseline_bias, out_features=out_features, field_id=field_id)
    candidate_prediction = predict_linear(inputs, seed, bias, out_features=out_features, field_id=field_id)
    baseline_loss = mean_squared_error(baseline_prediction, targets)
    candidate_loss = mean_squared_error(candidate_prediction, targets)
    improvement = baseline_loss - candidate_loss
    accepted = candidate_loss < baseline_loss
    # Math: overlay delta is the vector displacement from the previous seed
    # coordinate to the verified candidate coordinate.
    seed_delta = seed - baseline_seed
    bias_delta = bias - baseline_bias
    overlay = {
        "schema": SCHEMA,
        "kind": "vl_seed_overlay",
        "operation": "linear_seed_solve",
        "field_id": field_id,
        "codon_chain": ["ob", "fl", "sd", "vf", "cm"],
        "seed": np.round(seed, decimals=12).tolist(),
        "bias": np.round(bias, decimals=12).tolist(),
        "seed_delta": np.round(seed_delta, decimals=12).tolist(),
        "bias_delta": np.round(bias_delta, decimals=12).tolist(),
        "seed_digest": _field_digest([field_id, "seed", np.round(seed, decimals=12).tolist()], size=16),
        "bias_digest": _field_digest([field_id, "bias", np.round(bias, decimals=12).tolist()], size=16),
    }
    overlay["overlay_digest"] = digest_payload(overlay, size=24)
    return {
        "failure": {
            "metric": "mean_squared_error",
            "baseline_loss": baseline_loss,
            "baseline_digest": digest_payload(np.round(baseline_prediction, decimals=12).tolist(), size=24),
        },
        "change": overlay,
        "verification": {
            "candidate_loss": candidate_loss,
            "candidate_digest": digest_payload(np.round(candidate_prediction, decimals=12).tolist(), size=24),
            "absolute_improvement": improvement,
            "relative_improvement": float(improvement / baseline_loss) if baseline_loss > 0 else 0.0,
            "accepted": bool(accepted),
        },
        "materialized": {
            "weight": np.round(materialize_linear(seed, bias, out_features=out_features, in_features=in_features, field_id=field_id)["weight"], decimals=12).tolist(),
            "bias": np.round(bias, decimals=12).tolist(),
        },
    }


def solve_classification_seed_overlay(
    *,
    inputs: np.ndarray,
    labels: np.ndarray,
    seed_dim: int,
    field_id: str,
    ridge: float,
    class_count: int | None = None,
    initial_seed: Sequence[float] | None = None,
    initial_bias: Sequence[float] | None = None,
) -> dict[str, Any]:
    # Math: classification is encoded as affine navigation into a class simplex;
    # least-squares solves logits toward one-hot vertices, then argmax decodes
    # the selected class basin.
    if inputs.shape[0] != labels.size:
        raise ValueError("inputs and labels must have the same row count")
    active_classes = int(class_count or (int(np.max(labels)) + 1))
    target = _one_hot(labels, active_classes)
    solved = solve_linear_seed_overlay(
        inputs=inputs,
        targets=target,
        seed_dim=seed_dim,
        field_id=field_id,
        ridge=ridge,
        initial_seed=initial_seed,
        initial_bias=initial_bias,
    )
    seed = solved["change"]["seed"]
    bias = solved["change"]["bias"]
    baseline_seed = _initial_vector(initial_seed, length=max(1, int(seed_dim)))
    baseline_bias = _initial_vector(initial_bias, length=active_classes)
    baseline_logits = predict_linear(inputs, baseline_seed, baseline_bias, out_features=active_classes, field_id=field_id)
    candidate_logits = predict_linear(inputs, seed, bias, out_features=active_classes, field_id=field_id)
    baseline_ce = classification_cross_entropy(baseline_logits, labels)
    candidate_ce = classification_cross_entropy(candidate_logits, labels)
    baseline_accuracy = classification_accuracy(baseline_logits, labels)
    candidate_accuracy = classification_accuracy(candidate_logits, labels)
    change = dict(solved["change"])
    change.update(
        {
            "kind": "vl_classification_seed_overlay",
            "operation": "classification_seed_solve",
            "class_count": active_classes,
            "metric": "cross_entropy+accuracy",
            "class_digest": _field_digest([field_id, "classes", active_classes, labels.tolist()], size=16),
        }
    )
    change["overlay_digest"] = digest_payload(change, size=24)
    return {
        "failure": {
            "metric": "classification_cross_entropy",
            "baseline_loss": baseline_ce,
            "baseline_accuracy": baseline_accuracy,
            "baseline_digest": digest_payload(np.round(baseline_logits, decimals=12).tolist(), size=24),
        },
        "change": change,
        "verification": {
            "candidate_loss": candidate_ce,
            "candidate_accuracy": candidate_accuracy,
            "candidate_digest": digest_payload(np.round(candidate_logits, decimals=12).tolist(), size=24),
            "absolute_improvement": baseline_ce - candidate_ce,
            "relative_improvement": float((baseline_ce - candidate_ce) / baseline_ce) if baseline_ce > 0 else 0.0,
            "accepted": bool(candidate_ce < baseline_ce or candidate_accuracy > baseline_accuracy),
        },
        "materialized": solved["materialized"] | {
            "class_count": active_classes,
            "predictions": np.argmax(candidate_logits, axis=1).astype(int).tolist(),
        },
    }


def _byte_sequence(raw: Any, *, name: str, limit: int = 16384) -> list[int]:
    # Math: bytes are coordinates in Z_256; every sequence is reduced into that
    # finite ring before transition counts are built.
    if isinstance(raw, bytes):
        values = list(raw)
    elif isinstance(raw, bytearray):
        values = list(bytes(raw))
    elif isinstance(raw, str):
        values = list(raw.encode("utf-8"))
    else:
        values = [int(item) & 0xFF for item in raw]
    if not values:
        raise ValueError(f"{name} must be non-empty")
    if len(values) > int(limit):
        raise ValueError(f"{name} exceeds closed-loop proof limit of {limit} bytes")
    return values


def solve_byte_transition_overlay(task: Mapping[str, Any]) -> dict[str, Any]:
    # Math: T[a,b]=count(next=b | current=a) is a first-order Markov emulator;
    # each active row decodes by argmax_b T[a,b], giving O(1) next-byte
    # navigation after the row table is materialized.
    if "inputs" in task and "targets" in task:
        inputs = _byte_sequence(task.get("inputs"), name="inputs")
        targets = _byte_sequence(task.get("targets"), name="targets")
        if len(inputs) != len(targets):
            raise ValueError("byte_transition inputs and targets must have the same length")
    else:
        sequence = _byte_sequence(task.get("sequence", []), name="sequence")
        if len(sequence) < 2:
            raise ValueError("byte_transition sequence must contain at least two bytes")
        inputs = sequence[:-1]
        targets = sequence[1:]
    counts = np.zeros((256, 256), dtype=np.int64)
    for current, nxt in zip(inputs, targets):
        counts[int(current), int(nxt)] += 1
    target_hist = np.bincount(np.asarray(targets, dtype=np.int64), minlength=256)
    default_byte = int(np.argmax(target_hist))
    initial_default = int(task.get("initial_default_byte", 0)) & 0xFF
    row_totals = counts.sum(axis=1)
    rule = np.full(256, default_byte, dtype=np.int64)
    active_rows = np.flatnonzero(row_totals)
    rule[active_rows] = np.argmax(counts[active_rows], axis=1)
    input_array = np.asarray(inputs, dtype=np.int64)
    target_array = np.asarray(targets, dtype=np.int64)
    baseline_predictions = np.full(target_array.shape, initial_default, dtype=np.int64)
    candidate_predictions = rule[input_array]
    baseline_accuracy = float(np.mean(baseline_predictions == target_array))
    candidate_accuracy = float(np.mean(candidate_predictions == target_array))
    active_rules = []
    for row in active_rows.tolist():
        nonzero = np.flatnonzero(counts[row]).astype(int).tolist()
        active_rules.append(
            {
                "current_byte": int(row),
                "next_byte": int(rule[row]),
                "support": int(row_totals[row]),
                "counts": [{"byte": int(byte), "count": int(counts[row, byte])} for byte in nonzero[:16]],
            }
        )
    overlay = {
        "schema": SCHEMA,
        "kind": "vl_byte_transition_overlay",
        "operation": "byte_transition_argmax",
        "codon_chain": ["bt", "tr", "mk", "arg", "vf"],
        "default_byte": default_byte,
        "initial_default_byte": initial_default,
        "active_row_count": int(active_rows.size),
        "rules": active_rules[:256],
        "transition_digest": digest_payload(active_rules, size=24),
    }
    overlay["overlay_digest"] = digest_payload(overlay, size=24)
    return {
        "failure": {
            "metric": "byte_error_rate",
            "baseline_loss": 1.0 - baseline_accuracy,
            "baseline_accuracy": baseline_accuracy,
            "baseline_digest": digest_payload(baseline_predictions.astype(int).tolist(), size=24),
        },
        "change": overlay,
        "verification": {
            "candidate_loss": 1.0 - candidate_accuracy,
            "candidate_accuracy": candidate_accuracy,
            "candidate_digest": digest_payload(candidate_predictions.astype(int).tolist(), size=24),
            "absolute_improvement": candidate_accuracy - baseline_accuracy,
            "relative_improvement": float((candidate_accuracy - baseline_accuracy) / (1.0 - baseline_accuracy)) if baseline_accuracy < 1.0 else 0.0,
            "accepted": bool(candidate_accuracy > baseline_accuracy),
        },
        "materialized": {
            "transition_count": int(len(targets)),
            "default_byte": default_byte,
            "predictions": candidate_predictions.astype(int).tolist(),
            "target_digest": digest_payload(target_array.astype(int).tolist(), size=24),
        },
    }


def closed_loop_improve(state_root: str | Path, payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: the loop maps observation -> failure scalar -> seed overlay ->
    # verified improvement -> persistent state commit.
    task_raw = payload.get("task", {}) if isinstance(payload.get("task", {}), Mapping) else {}
    if not task_raw:
        task_raw = {
            "kind": "linear_seed_overlay",
            "inputs": [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0]],
            "targets": [[0.0], [2.0], [3.0], [5.0]],
        }
    kind = str(task_raw.get("kind", "linear_seed_overlay"))
    seed_dim = int(payload.get("seed_dim", task_raw.get("seed_dim", 32)))
    field_id = str(payload.get("field_id", task_raw.get("field_id", f"vl.closed_loop.{digest_payload(task_raw, size=8)}")))
    ridge = float(payload.get("ridge", task_raw.get("ridge", 1e-9)))
    tolerance = float(payload.get("tolerance", task_raw.get("tolerance", 1e-12)))
    task_summary: dict[str, Any] = {"kind": kind, "task_digest": digest_payload(task_raw, size=24)}
    if kind == "linear_seed_overlay":
        inputs = _matrix(task_raw.get("inputs", []), name="inputs")
        targets = _matrix(task_raw.get("targets", []), name="targets")
        solved = solve_linear_seed_overlay(
            inputs=inputs,
            targets=targets,
            seed_dim=seed_dim,
            field_id=field_id,
            ridge=ridge,
            initial_seed=task_raw.get("initial_seed"),
            initial_bias=task_raw.get("initial_bias"),
        )
        task_summary.update({"input_shape": list(inputs.shape), "target_shape": list(targets.shape)})
    elif kind == "classification_seed_overlay":
        inputs = _matrix(task_raw.get("inputs", []), name="inputs")
        labels = _labels(task_raw.get("labels", task_raw.get("targets", [])), name="labels")
        solved = solve_classification_seed_overlay(
            inputs=inputs,
            labels=labels,
            seed_dim=seed_dim,
            field_id=field_id,
            ridge=ridge,
            class_count=int(task_raw["class_count"]) if "class_count" in task_raw else None,
            initial_seed=task_raw.get("initial_seed"),
            initial_bias=task_raw.get("initial_bias"),
        )
        task_summary.update({"input_shape": list(inputs.shape), "label_count": int(labels.size)})
    elif kind == "byte_transition_overlay":
        solved = solve_byte_transition_overlay(task_raw)
        task_summary.update({"transition_count": int(solved["materialized"]["transition_count"])})
    else:
        raise ValueError(f"unsupported closed_loop_improve kind: {kind}")
    accepted = bool(solved["verification"]["accepted"]) and float(solved["verification"]["candidate_loss"]) <= float(solved["failure"]["baseline_loss"]) - tolerance
    solved["verification"]["accepted"] = accepted
    model = build_10t_mathbyte_model(payload.get("constraints", {}) if isinstance(payload.get("constraints", {}), Mapping) else {})
    state = {
        "schema": SCHEMA,
        "kind": "closed_loop_improvement_state",
        "task_kind": kind,
        "task_digest": digest_payload(task_raw, size=24),
        "field_id": field_id,
        "failure": solved["failure"],
        "change": solved["change"],
        "verification": solved["verification"],
    }
    commit = commit_model_state(
        state_root,
        model=model,
        state=state,
        label=str(payload.get("label", "closed-loop-improvement")),
    )
    result = {
        "schema": SCHEMA,
        "status": "improved" if accepted else "measured",
        "kind": "closed_loop_improvement",
        "task": task_summary,
        "field_id": field_id,
        "seed_dim": seed_dim,
        "failure": solved["failure"],
        "change": solved["change"],
        "verification": solved["verification"],
        "materialized": solved["materialized"],
        "state_receipt": commit,
    }
    result["result_digest"] = digest_payload(result, size=24)
    return result
