from __future__ import annotations

import sys
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
A_INFRA = ROOT / "A_Infra"
sys.path.insert(0, str(A_INFRA))

from mathbyte_500b_model import (
    PARAMETER_FIELD,
    build_streaming_mathbyte_model,
    parameter_field_summary,
    parameter_page,
    parameter_value,
    parameter_values,
    prefix_projection,
)
from mathbyte_rehydrator import MathByteRehydrator


def _small_model() -> dict:
    # Math: tiny dimensions preserve the same tensor-address equations as the
    # 10T model while keeping tests bounded.
    return build_streaming_mathbyte_model(
        {
            "d_model": 1024,
            "n_heads": 16,
            "n_layers": 2,
            "target_parameters": 1_000_000,
            "patch_size": 64,
            "vocab_size": 32,
        }
    )


def test_feistel_field_pages_match_scalar_coordinates() -> None:
    model = _small_model()
    tensor_name = "layers.0.attn.q_proj.weight"

    page = parameter_page(model, tensor_name, start=2, length=5)
    batch = parameter_values(model, tensor_name, start=2, length=5)
    scalar = parameter_value(model, tensor_name, 6)
    field = parameter_field_summary(model, tensor_name)

    assert model["parameter_field"] == PARAMETER_FIELD
    assert page["values"] == batch
    assert batch[-1] == scalar
    assert page["parameter_field"]["seed_hex"] == field["seed_hex"]
    assert field["rounds"] == 4


def test_prefix_projection_uses_same_feistel_field_values() -> None:
    model = _small_model()
    tensor_name = "layers.0.attn.q_proj.weight"

    projection = prefix_projection(model, tensor_name=tensor_name, vector=[1.0, 0.5, -0.25], row_count=1)
    weights = parameter_values(model, tensor_name, start=0, length=3)
    expected = round(sum(weight * value for weight, value in zip(weights, [1.0, 0.5, -0.25])), 10)

    assert projection["parameter_field"]["name"] == PARAMETER_FIELD
    assert projection["outputs"] == [expected]
    assert [term["weight"] for term in projection["trace"][0]["terms"]] == weights


def test_rehydrator_batches_are_vectorized_and_overlap_stable() -> None:
    rehydrator = MathByteRehydrator(
        "test_rehydrator",
        {
            "d_model": 1024,
            "n_heads": 16,
            "n_layers": 2,
            "target_parameters": 1_000_000,
            "patch_size": 64,
            "vocab_size": 32,
        },
    )
    tensor_name = "layers.0.attn.q_proj.weight"

    first = rehydrator.get_parameter_batch(tensor_name, 0, 6, 1024, 1024)
    overlap = rehydrator.get_parameter_batch(tensor_name, 5, 1, 1024, 1024)
    page = rehydrator.rehydrate_page(tensor_name, 0, 6, (1024, 1024))

    assert np.isclose(first[-1], overlap[0])
    assert page["values"] == first.tolist()
    assert page["parameter_field"]["name"] == PARAMETER_FIELD
