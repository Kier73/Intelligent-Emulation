from __future__ import annotations

import importlib.util
from pathlib import Path

import torch
import torch.nn.functional as F


ROOT = Path(__file__).resolve().parents[2]
MODEL_PATH = ROOT / "Procedural Architecture Generation" / "models" / "procedural_blt.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("procedural_blt_under_test", MODEL_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_systolic_linear_matches_dense_linear() -> None:
    # Math: tiled partial sums over input/output coordinates must equal the
    # dense affine equation y=xW^T+b.
    module = _load_module()
    layer = module.SystolicLinear(5, 7, tile_size=3)
    x = torch.randn(2, 4, 5)

    tiled = layer(x)
    dense = F.linear(x, layer.weight, layer.bias)

    assert torch.allclose(tiled, dense, atol=1e-6)


def test_procedural_blt_returns_byte_resolution_logits() -> None:
    # Math: a BLT forward pass must produce one 256-way byte distribution for
    # each input byte coordinate, even when internal patch padding is required.
    module = _load_module()
    model = module.ProceduralBLT(d_model=32, n_layers=1, n_heads=4, patch_size=4)
    byte_ids = torch.tensor([[1, 2, 3, 4, 5, 6]], dtype=torch.long)

    logits = model(byte_ids)

    assert logits.shape == (1, 6, 256)
    assert torch.isfinite(logits).all()
