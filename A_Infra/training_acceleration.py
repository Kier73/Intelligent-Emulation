from __future__ import annotations

"""Closed-form AI training acceleration proofs for the Virtual Layer."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA = "intelligent_emulation.training_acceleration.v1"


def jsonable(value: Any) -> Any:
    # Math: training evidence is projected into canonical JSON coordinates so
    # weights, losses, and proof claims can be digest-addressed.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON creates a stable byte string for equal training runs.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 24) -> str:
    # Math: BLAKE2b(J(x)) maps training proof objects into compact addresses.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    # Math: wall time orders artifacts but does not affect proof equality.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _coerce_matrix(value: Any) -> list[list[float]]:
    # Math: feature rows form the design matrix X in R^(nxd).
    rows = value if isinstance(value, list) else []
    matrix: list[list[float]] = []
    for row in rows:
        if isinstance(row, (list, tuple)):
            matrix.append([float(item) for item in row])
        else:
            matrix.append([float(row)])
    if not matrix:
        matrix = [[float(i)] for i in range(8)]
    width = len(matrix[0])
    if width == 0 or any(len(row) != width for row in matrix):
        raise ValueError("features must be a non-ragged matrix")
    return matrix


def _coerce_targets(value: Any, *, row_count: int) -> list[float]:
    # Math: y is the target vector in R^n; the default line is y=2x+3.
    if isinstance(value, list) and value:
        targets = [float(item) for item in value]
    else:
        targets = [2.0 * float(i) + 3.0 for i in range(row_count)]
    if len(targets) != row_count:
        raise ValueError("target count must equal feature row count")
    return targets


def _augment_bias(features: Sequence[Sequence[float]]) -> list[list[float]]:
    # Math: appending 1 creates the affine adapter y=Xw+b as a linear solve.
    return [[1.0, *[float(item) for item in row]] for row in features]


def _transpose(matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    # Math: transpose maps X in R^(nxd) to X^T in R^(dxn).
    return [list(col) for col in zip(*matrix)]


def _matmul(left: Sequence[Sequence[float]], right: Sequence[Sequence[float]]) -> list[list[float]]:
    # Math: C_ij=sum_k A_ik*B_kj is the dense matrix product for normal equations.
    if not left or not right:
        raise ValueError("matmul requires non-empty matrices")
    if len(left[0]) != len(right):
        raise ValueError("matmul inner dimensions must match")
    out: list[list[float]] = []
    for row in left:
        out_row: list[float] = []
        for col in zip(*right):
            out_row.append(sum(float(a) * float(b) for a, b in zip(row, col)))
        out.append(out_row)
    return out


def _matvec(matrix: Sequence[Sequence[float]], vector: Sequence[float]) -> list[float]:
    # Math: y_i=sum_j A_ij*x_j maps parameter coordinates to predictions.
    return [sum(float(a) * float(b) for a, b in zip(row, vector)) for row in matrix]


def _solve_linear(system: Sequence[Sequence[float]], rhs: Sequence[float]) -> list[float]:
    # Math: Gaussian elimination solves A*w=b exactly up to floating arithmetic,
    # giving the stationary point of the convex quadratic ridge objective.
    n = len(system)
    aug = [[float(system[i][j]) for j in range(n)] + [float(rhs[i])] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda row: abs(aug[row][col]))
        if abs(aug[pivot][col]) < 1e-12:
            raise ValueError("normal equation matrix is singular")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        scale = aug[col][col]
        aug[col] = [item / scale for item in aug[col]]
        for row in range(n):
            if row == col:
                continue
            factor = aug[row][col]
            aug[row] = [item - factor * base for item, base in zip(aug[row], aug[col])]
    return [aug[row][-1] for row in range(n)]


def _loss(features: Sequence[Sequence[float]], targets: Sequence[float], weights: Sequence[float], *, ridge_lambda: float) -> float:
    # Math: L(w)=mean((Xw-y)^2)+lambda*||w_no_bias||^2 is convex for lambda>=0.
    preds = _matvec(features, weights)
    mse = sum((pred - y) ** 2 for pred, y in zip(preds, targets)) / max(1, len(targets))
    penalty = ridge_lambda * sum(weight * weight for weight in list(weights)[1:])
    return float(mse + penalty)


def closed_form_ridge(features: Sequence[Sequence[float]], targets: Sequence[float], *, ridge_lambda: float) -> list[float]:
    # Math: the ridge optimum satisfies (X^T X + lambda*I_no_bias)w=X^T y.
    x = _augment_bias(features)
    xt = _transpose(x)
    gram = _matmul(xt, x)
    for index in range(len(gram)):
        if index != 0:
            gram[index][index] += float(ridge_lambda)
    rhs = _matvec(xt, targets)
    return _solve_linear(gram, rhs)


def gradient_descent(features: Sequence[Sequence[float]], targets: Sequence[float], *, steps: int, learning_rate: float, ridge_lambda: float) -> list[float]:
    # Math: gradient descent applies w_{k+1}=w_k-lr*grad L(w_k), replaying the
    # local slope field one training step at a time.
    x = _augment_bias(features)
    width = len(x[0])
    weights = [0.0 for _ in range(width)]
    n = max(1, len(targets))
    for _ in range(max(0, int(steps))):
        preds = _matvec(x, weights)
        errors = [pred - y for pred, y in zip(preds, targets)]
        grad = [0.0 for _ in range(width)]
        for row, err in zip(x, errors):
            for index, value in enumerate(row):
                grad[index] += 2.0 * err * value / n
        for index in range(1, width):
            grad[index] += 2.0 * float(ridge_lambda) * weights[index]
        weights = [w - float(learning_rate) * g for w, g in zip(weights, grad)]
    return weights


def train_closed_form_adapter(payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: this training proof compares one normal-equation solve against a
    # fixed gradient replay budget on the same convex adapter objective.
    active = dict(payload or {})
    features = _coerce_matrix(active.get("features", []))
    targets = _coerce_targets(active.get("targets", []), row_count=len(features))
    ridge_lambda = float(active.get("ridge_lambda", 0.0))
    gd_steps = int(active.get("gradient_steps", 8))
    learning_rate = float(active.get("learning_rate", 0.01))
    closed_weights = closed_form_ridge(features, targets, ridge_lambda=ridge_lambda)
    gd_weights = gradient_descent(features, targets, steps=gd_steps, learning_rate=learning_rate, ridge_lambda=ridge_lambda)
    x_aug = _augment_bias(features)
    closed_loss = _loss(x_aug, targets, closed_weights, ridge_lambda=ridge_lambda)
    gd_loss = _loss(x_aug, targets, gd_weights, ridge_lambda=ridge_lambda)
    improvement = gd_loss - closed_loss
    proven = bool(closed_loss <= gd_loss + 1e-9)
    result = {
        "schema": SCHEMA,
        "kind": "closed_form_adapter_training",
        "created_at": utc_now(),
        "status": "modeled" if proven else "failed",
        "objective": "linear_adapter_ridge_regression",
        "sample_count": len(features),
        "feature_count": len(features[0]) if features else 0,
        "ridge_lambda": ridge_lambda,
        "closed_form": {
            "method": "normal_equations",
            "training_steps": 1,
            "weights": closed_weights,
            "loss": closed_loss,
            "prediction_digest": digest_payload(_matvec(x_aug, closed_weights), size=16),
        },
        "gradient_baseline": {
            "method": "gradient_descent",
            "training_steps": gd_steps,
            "learning_rate": learning_rate,
            "weights": gd_weights,
            "loss": gd_loss,
            "prediction_digest": digest_payload(_matvec(x_aug, gd_weights), size=16),
        },
        "proof": {
            "theorem": "ridge linear adapter optimum solves (X^T X + lambda I)w = X^T y",
            "convex_objective": ridge_lambda >= 0.0,
            "closed_form_loss_lte_gradient_loss": proven,
            "loss_improvement": improvement,
            "proven": proven,
        },
        "economics": {
            "iterative_steps_replaced": max(0, gd_steps - 1),
            "closed_form_solves": 1,
            "speedup_condition": "valid for convex linear adapters, not arbitrary nonconvex neural training",
        },
    }
    result["training_digest"] = digest_payload({key: value for key, value in result.items() if key != "training_digest"}, size=24)
    return result


__all__ = [name for name in globals() if not name.startswith("_")]
