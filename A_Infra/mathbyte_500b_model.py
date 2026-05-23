from __future__ import annotations

"""Virtual 500B MathByte model parameter field.

This module defines a real, deterministic 500B+ parameter address space. It does
not allocate a dense checkpoint. Parameters are generated on demand from tensor
coordinates, seed, and MathByte architecture metadata.
"""

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import numpy as np


SCHEMA = "intelligent_emulation.mathbyte_500b_model.v1"
TARGET_PARAMETERS = 500_000_000_000
TEN_TRILLION_PARAMETERS = 10_000_000_000_000
PARAMETER_FIELD = "vl_feistel_static_field_v1"
MASK32 = (1 << 32) - 1
MASK64 = (1 << 64) - 1
ROUND_KEYS = (0x87A549D8, 0x1F9B3C4A, 0x9B4E5D6C, 0xF2A3B4C5)

LOCAL_TENSOR_NAMES = (
    "local.byte_embedding.weight",
    "local.patch_projection.weight",
    "local.patch_projection.bias",
)

LAYER_TENSOR_SUFFIXES = (
    "attn.q_proj.weight",
    "attn.q_proj.bias",
    "attn.k_proj.weight",
    "attn.k_proj.bias",
    "attn.v_proj.weight",
    "attn.v_proj.bias",
    "attn.o_proj.weight",
    "attn.o_proj.bias",
    "ffn.up.weight",
    "ffn.up.bias",
    "ffn.down.weight",
    "ffn.down.bias",
    "norm1.weight",
    "norm1.bias",
    "norm2.weight",
    "norm2.bias",
    "geodesic_gate.weight",
)

FINAL_TENSOR_NAMES = (
    "final_norm.weight",
    "final_norm.bias",
    "byte_head.weight",
    "byte_head.bias",
)


def _jsonable(value: Any) -> Any:
    # Math: every model coordinate is projected into finite JSON form before
    # hashing, so parameter pages and architecture receipts are reproducible.
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, set):
        return [_jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, Path):
        return str(value)
    return value


def _canonical_json(value: Any) -> str:
    # Math: canonical JSON J(x) is the byte normal form for architecture and
    # page digests.
    return json.dumps(_jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: digest(x)=BLAKE2b(J(x)) compresses a finite model coordinate into a
    # stable address.
    return hashlib.blake2b(_canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def verify_model_digest(model: Mapping[str, Any]) -> bool:
    # Math: digest verification recomputes H(model_without_digest) and checks
    # that the embedded model_digest is the fixed point committed at creation.
    if "model_digest" not in model:
        return False
    payload = dict(model)
    expected = str(payload.pop("model_digest", ""))
    return digest_payload(payload, size=24) == expected


def _hash_u64(parts: Sequence[Any]) -> int:
    # Math: the PRF maps a parameter coordinate tuple to a 64-bit integer in a
    # deterministic pseudo-random field.
    payload = _canonical_json(list(parts)).encode("utf-8")
    raw = hashlib.blake2b(payload, digest_size=8).digest()
    return int.from_bytes(raw, "little", signed=False)


def _prf_float(parts: Sequence[Any], *, scale: float) -> float:
    # Math: unsigned 64-bit hash values are mapped to [-scale, scale] for a
    # deterministic initializer with zero-centered support.
    unit = _hash_u64(parts) / float((1 << 64) - 1)
    return (2.0 * unit - 1.0) * float(scale)


def _feistel4_u64(seed: int, address: int) -> int:
    # Math: Feistel4 is a bijection on 64-bit words; xor mixes seed and address
    # before four invertible rounds scatter nearby coordinates apart.
    mixed = (int(seed) ^ int(address)) & MASK64
    left = (mixed >> 32) & MASK32
    right = mixed & MASK32
    for key in ROUND_KEYS:
        xr = (right ^ int(key)) & MASK32
        xr ^= xr >> 16
        xr = (xr * 0x45D9F3B) & MASK32
        xr ^= xr >> 16
        left, right = right, (left ^ xr) & MASK32
    return ((left << 32) | right) & MASK64


def _feistel4_simd(seed: int, start: int, length: int) -> np.ndarray:
    # Math: SIMD Feistel evaluates G(seed, start+i) for a contiguous interval,
    # turning a tensor page into one vectorized permutation over uint64 lanes.
    active_length = max(0, int(length))
    if active_length == 0:
        return np.empty((0,), dtype=np.uint64)
    addresses = (np.arange(active_length, dtype=np.uint64) + np.uint64(int(start) & MASK64)) & np.uint64(MASK64)
    mixed = (addresses ^ np.uint64(int(seed) & MASK64)) & np.uint64(MASK64)
    left = (mixed >> np.uint64(32)) & np.uint64(MASK32)
    right = mixed & np.uint64(MASK32)
    for key in ROUND_KEYS:
        xr = (right ^ np.uint64(int(key))) & np.uint64(MASK32)
        xr = xr ^ (xr >> np.uint64(16))
        xr = (xr * np.uint64(0x45D9F3B)) & np.uint64(MASK32)
        xr = xr ^ (xr >> np.uint64(16))
        left, right = right, (left ^ xr) & np.uint64(MASK32)
    return ((left << np.uint64(32)) | right) & np.uint64(MASK64)


def _tensor_field_seed(model: Mapping[str, Any], tensor: Mapping[str, Any]) -> int:
    # Math: one tensor seed commits model id, tensor identity, role, shape, and
    # global offset, so equal tensor-local indices in different tensors diverge.
    return _hash_u64(
        (
            PARAMETER_FIELD,
            model.get("model_id", ""),
            tensor.get("name", ""),
            tuple(int(item) for item in tensor.get("shape", [])),
            tensor.get("role", ""),
            int(tensor.get("offset_start", 0)),
        )
    )


def _scaled_feistel_value(seed: int, index: int, *, scale: float) -> float:
    # Math: raw Feistel residues in [0,2^64-1] are affinely mapped into
    # [-scale,+scale], yielding a deterministic zero-centered parameter field.
    unit = _feistel4_u64(seed, index) / float(MASK64)
    return round((2.0 * unit - 1.0) * float(scale), 10)


def _scaled_feistel_values(seed: int, start: int, length: int, *, scale: float) -> list[float]:
    # Math: vectorized residues form a finite page P_i=G(seed,start+i); the same
    # affine map used by scalar reads keeps every overlap coordinate-stable.
    raw = _feistel4_simd(seed, start, length).astype(np.float64)
    values = ((raw / float(MASK64)) * 2.0 - 1.0) * float(scale)
    return np.round(values, decimals=10).astype(np.float64).tolist()


def parameter_field_summary(model: Mapping[str, Any], tensor_name: str) -> dict[str, Any]:
    # Math: field summary exposes the deterministic generator seed coordinate
    # without materializing the virtual tensor itself.
    tensor = tensor_spec(model, tensor_name)
    seed = _tensor_field_seed(model, tensor)
    return {
        "name": PARAMETER_FIELD,
        "tensor_name": tensor_name,
        "seed_hex": f"{seed:016x}",
        "rounds": len(ROUND_KEYS),
        "round_keys_hex": [f"{key:08x}" for key in ROUND_KEYS],
        "scale": _fan_scale(tensor),
        "role": tensor.get("role", ""),
    }


@dataclass(frozen=True)
class TensorSpec:
    """One tensor in the virtual MathByte model."""

    name: str
    shape: tuple[int, ...]
    role: str
    layer: int | None = None

    @property
    def parameter_count(self) -> int:
        # Math: tensor cardinality is the product of its shape coordinates.
        total = 1
        for size in self.shape:
            total *= int(size)
        return int(total)

    def summary(self, *, offset: int) -> dict[str, Any]:
        # Math: tensor summary exposes the inclusive-exclusive global address
        # interval [offset, offset+n) occupied by this tensor.
        count = self.parameter_count
        return {
            "name": self.name,
            "shape": list(self.shape),
            "role": self.role,
            "layer": self.layer,
            "parameter_count": count,
            "offset_start": int(offset),
            "offset_end": int(offset + count),
        }


def _constraint_int(constraints: Mapping[str, Any], name: str, *, default: int, lower: int, upper: int) -> int:
    # Math: caller dimensions are clamped into a finite design interval so the
    # architecture generator cannot create invalid tensor shapes.
    try:
        value = int(constraints.get(name, default))
    except (TypeError, ValueError):
        value = default
    return max(lower, min(upper, value))


def _base_dimensions(constraints: Mapping[str, Any] | None = None) -> dict[str, int]:
    # Math: dimensions define the transformer lattice. The default d=32768,
    # heads=256, and patch=4112 preserve the existing MathByte/bGPT lineage.
    active = dict(constraints or {})
    d_model = _constraint_int(active, "d_model", default=32768, lower=1024, upper=131072)
    n_heads = _constraint_int(active, "n_heads", default=256, lower=1, upper=2048)
    while d_model % n_heads and n_heads > 1:
        n_heads -= 1
    ffn_multiplier = _constraint_int(active, "ffn_multiplier", default=4, lower=1, upper=16)
    patch_size = _constraint_int(active, "patch_size", default=4112, lower=1, upper=65536)
    vocab_size = _constraint_int(active, "vocab_size", default=257, lower=2, upper=4096)
    target_parameters = _constraint_int(active, "target_parameters", default=TARGET_PARAMETERS, lower=1_000_000, upper=10_000_000_000_000)
    return {
        "d_model": d_model,
        "n_heads": n_heads,
        "head_dim": d_model // n_heads,
        "ffn_multiplier": ffn_multiplier,
        "ffn_dim": d_model * ffn_multiplier,
        "patch_size": patch_size,
        "vocab_size": vocab_size,
        "target_parameters": target_parameters,
    }


def _non_layer_parameter_count(dimensions: Mapping[str, int]) -> int:
    # Math: non-layer params cover byte embeddings, patch projection, final
    # normalization, and output head outside the repeated transformer blocks.
    d_model = int(dimensions["d_model"])
    patch_size = int(dimensions["patch_size"])
    vocab_size = int(dimensions["vocab_size"])
    byte_embedding = vocab_size * d_model
    patch_projection = patch_size * d_model + d_model
    final_norm = 2 * d_model
    output_head = d_model * 256 + 256
    return int(byte_embedding + patch_projection + final_norm + output_head)


def _per_layer_parameter_count(dimensions: Mapping[str, int]) -> int:
    # Math: each layer has attention projections 4d^2, FFN projections
    # 2*d*ffn_dim, biases, two layer norms, and one geodesic gate vector.
    d_model = int(dimensions["d_model"])
    ffn_dim = int(dimensions["ffn_dim"])
    attention = 4 * d_model * d_model
    attention_bias = 4 * d_model
    ffn = 2 * d_model * ffn_dim
    ffn_bias = ffn_dim + d_model
    layer_norms = 4 * d_model
    geodesic_gate = d_model
    return int(attention + attention_bias + ffn + ffn_bias + layer_norms + geodesic_gate)


def choose_layer_count(dimensions: Mapping[str, int]) -> int:
    # Math: n_layers=ceil((target-non_layer)/per_layer) is the smallest depth
    # whose exact parameter count reaches the target.
    target = int(dimensions["target_parameters"])
    non_layer = _non_layer_parameter_count(dimensions)
    per_layer = _per_layer_parameter_count(dimensions)
    if target <= non_layer:
        return 1
    return int(math.ceil((target - non_layer) / per_layer))


def _tensor_specs(dimensions: Mapping[str, int], n_layers: int) -> tuple[TensorSpec, ...]:
    # Math: tensor specs enumerate the complete parameter basis; no tensor is
    # implicit in the final parameter total.
    d_model = int(dimensions["d_model"])
    ffn_dim = int(dimensions["ffn_dim"])
    patch_size = int(dimensions["patch_size"])
    vocab_size = int(dimensions["vocab_size"])
    specs: list[TensorSpec] = [
        TensorSpec("local.byte_embedding.weight", (vocab_size, d_model), "embedding"),
        TensorSpec("local.patch_projection.weight", (d_model, patch_size), "patch_projection"),
        TensorSpec("local.patch_projection.bias", (d_model,), "bias"),
    ]
    for layer in range(n_layers):
        prefix = f"layers.{layer}"
        specs.extend(
            (
                TensorSpec(f"{prefix}.attn.q_proj.weight", (d_model, d_model), "attention_weight", layer),
                TensorSpec(f"{prefix}.attn.q_proj.bias", (d_model,), "bias", layer),
                TensorSpec(f"{prefix}.attn.k_proj.weight", (d_model, d_model), "attention_weight", layer),
                TensorSpec(f"{prefix}.attn.k_proj.bias", (d_model,), "bias", layer),
                TensorSpec(f"{prefix}.attn.v_proj.weight", (d_model, d_model), "attention_weight", layer),
                TensorSpec(f"{prefix}.attn.v_proj.bias", (d_model,), "bias", layer),
                TensorSpec(f"{prefix}.attn.o_proj.weight", (d_model, d_model), "attention_weight", layer),
                TensorSpec(f"{prefix}.attn.o_proj.bias", (d_model,), "bias", layer),
                TensorSpec(f"{prefix}.ffn.up.weight", (ffn_dim, d_model), "ffn_weight", layer),
                TensorSpec(f"{prefix}.ffn.up.bias", (ffn_dim,), "bias", layer),
                TensorSpec(f"{prefix}.ffn.down.weight", (d_model, ffn_dim), "ffn_weight", layer),
                TensorSpec(f"{prefix}.ffn.down.bias", (d_model,), "bias", layer),
                TensorSpec(f"{prefix}.norm1.weight", (d_model,), "norm_weight", layer),
                TensorSpec(f"{prefix}.norm1.bias", (d_model,), "bias", layer),
                TensorSpec(f"{prefix}.norm2.weight", (d_model,), "norm_weight", layer),
                TensorSpec(f"{prefix}.norm2.bias", (d_model,), "bias", layer),
                TensorSpec(f"{prefix}.geodesic_gate.weight", (d_model,), "geodesic_weight", layer),
            )
        )
    specs.extend(
        (
            TensorSpec("final_norm.weight", (d_model,), "norm_weight"),
            TensorSpec("final_norm.bias", (d_model,), "bias"),
            TensorSpec("byte_head.weight", (256, d_model), "output_projection"),
            TensorSpec("byte_head.bias", (256,), "bias"),
        )
    )
    return tuple(specs)


def _local_tensor_specs(dimensions: Mapping[str, int]) -> tuple[TensorSpec, ...]:
    # Math: local tensors are the fixed prefix of the global tensor ledger.
    d_model = int(dimensions["d_model"])
    patch_size = int(dimensions["patch_size"])
    vocab_size = int(dimensions["vocab_size"])
    return (
        TensorSpec("local.byte_embedding.weight", (vocab_size, d_model), "embedding"),
        TensorSpec("local.patch_projection.weight", (d_model, patch_size), "patch_projection"),
        TensorSpec("local.patch_projection.bias", (d_model,), "bias"),
    )


def _layer_tensor_specs(dimensions: Mapping[str, int], layer: int) -> tuple[TensorSpec, ...]:
    # Math: one transformer layer expands to the same ordered tensor basis for
    # every layer coordinate.
    d_model = int(dimensions["d_model"])
    ffn_dim = int(dimensions["ffn_dim"])
    prefix = f"layers.{int(layer)}"
    return (
        TensorSpec(f"{prefix}.attn.q_proj.weight", (d_model, d_model), "attention_weight", layer),
        TensorSpec(f"{prefix}.attn.q_proj.bias", (d_model,), "bias", layer),
        TensorSpec(f"{prefix}.attn.k_proj.weight", (d_model, d_model), "attention_weight", layer),
        TensorSpec(f"{prefix}.attn.k_proj.bias", (d_model,), "bias", layer),
        TensorSpec(f"{prefix}.attn.v_proj.weight", (d_model, d_model), "attention_weight", layer),
        TensorSpec(f"{prefix}.attn.v_proj.bias", (d_model,), "bias", layer),
        TensorSpec(f"{prefix}.attn.o_proj.weight", (d_model, d_model), "attention_weight", layer),
        TensorSpec(f"{prefix}.attn.o_proj.bias", (d_model,), "bias", layer),
        TensorSpec(f"{prefix}.ffn.up.weight", (ffn_dim, d_model), "ffn_weight", layer),
        TensorSpec(f"{prefix}.ffn.up.bias", (ffn_dim,), "bias", layer),
        TensorSpec(f"{prefix}.ffn.down.weight", (d_model, ffn_dim), "ffn_weight", layer),
        TensorSpec(f"{prefix}.ffn.down.bias", (d_model,), "bias", layer),
        TensorSpec(f"{prefix}.norm1.weight", (d_model,), "norm_weight", layer),
        TensorSpec(f"{prefix}.norm1.bias", (d_model,), "bias", layer),
        TensorSpec(f"{prefix}.norm2.weight", (d_model,), "norm_weight", layer),
        TensorSpec(f"{prefix}.norm2.bias", (d_model,), "bias", layer),
        TensorSpec(f"{prefix}.geodesic_gate.weight", (d_model,), "geodesic_weight", layer),
    )


def _final_tensor_specs(dimensions: Mapping[str, int]) -> tuple[TensorSpec, ...]:
    # Math: final tensors map the last hidden coordinate back to byte logits.
    d_model = int(dimensions["d_model"])
    return (
        TensorSpec("final_norm.weight", (d_model,), "norm_weight"),
        TensorSpec("final_norm.bias", (d_model,), "bias"),
        TensorSpec("byte_head.weight", (256, d_model), "output_projection"),
        TensorSpec("byte_head.bias", (256,), "bias"),
    )


def tensor_count(n_layers: int) -> int:
    # Math: tensor count = local prefix + repeated layer tensors + final suffix.
    return len(LOCAL_TENSOR_NAMES) + (int(n_layers) * len(LAYER_TENSOR_SUFFIXES)) + len(FINAL_TENSOR_NAMES)


def _architecture_basis(dimensions: Mapping[str, int]) -> dict[str, Any]:
    # Math: architecture basis contains the exact scalar ledger needed to prove
    # the full parameter total without enumerating every tensor.
    n_layers = int(dimensions["n_layers"])
    non_layer = _non_layer_parameter_count(dimensions)
    per_layer = _per_layer_parameter_count(dimensions)
    total_parameters = non_layer + (n_layers * per_layer)
    return {
        "dimensions": dict(dimensions),
        "non_layer_parameters": non_layer,
        "per_layer_parameters": per_layer,
        "tensor_count": tensor_count(n_layers),
        "total_parameters": total_parameters,
        "target_reached": total_parameters >= int(dimensions["target_parameters"]),
    }


def build_streaming_mathbyte_model(constraints: Mapping[str, Any] | None = None) -> dict[str, Any]:
    # Math: streaming architecture generation proves the total from scalar
    # formulas and exposes ledgers through finite windows instead of full lists.
    dimensions = _base_dimensions(constraints)
    requested_layers = dict(constraints or {}).get("n_layers")
    n_layers = int(requested_layers) if requested_layers is not None else choose_layer_count(dimensions)
    dimensions["n_layers"] = max(1, n_layers)
    basis = _architecture_basis(dimensions)
    shard_size = _constraint_int(dict(constraints or {}), "shard_size_params", default=1_000_000_000, lower=1_000, upper=100_000_000_000)
    shard_count = int(math.ceil(int(basis["total_parameters"]) / shard_size))
    model = {
        "schema": SCHEMA,
        "kind": "streaming_virtual_mathbyte_model",
        "status": "modeled",
        "architecture": "byte_patch_transformer_with_streaming_virtual_parameter_field",
        "parameter_field": PARAMETER_FIELD,
        "precision": "fp32_values_generated_on_demand",
        "streaming": True,
        "mathbyte_chains": {
            "attention": ["mm3", "mt3", "fb", "ad", "dv", "mm3"],
            "weight_load": ["wt", "ld", "mf"],
            "goal_navigation": ["gd", "sl", "cm"],
            "navigation_cycle": ["ob", "cm", "sl", "cl"],
        },
        "architecture_basis": basis,
        "ledger": {
            "tensor_count": int(basis["tensor_count"]),
            "tensor_window_max": 4096,
            "shard_size_params": shard_size,
            "shard_count": shard_count,
            "shard_window_max": 4096,
        },
    }
    model["model_id"] = f"mathbyte_large_{digest_payload(basis, size=12)}"
    model["model_digest"] = digest_payload(model, size=24)
    return model


def build_10t_mathbyte_model(constraints: Mapping[str, Any] | None = None) -> dict[str, Any]:
    # Math: the 10T builder forces the target coordinate to 10^13 parameters
    # unless the caller explicitly requests a larger target.
    active = dict(constraints or {})
    active["target_parameters"] = max(int(active.get("target_parameters", TEN_TRILLION_PARAMETERS)), TEN_TRILLION_PARAMETERS)
    return build_streaming_mathbyte_model(active)


def _tensor_summaries(specs: Sequence[TensorSpec]) -> tuple[dict[str, Any], ...]:
    # Math: cumulative offsets turn tensor-local indices into a single global
    # parameter address line.
    offset = 0
    rows: list[dict[str, Any]] = []
    for spec in specs:
        summary = spec.summary(offset=offset)
        rows.append(summary)
        offset = int(summary["offset_end"])
    return tuple(rows)


def _shard_manifest(total_parameters: int, *, shard_size_params: int) -> dict[str, Any]:
    # Math: the global parameter interval [0,N) is partitioned into equal-size
    # shard intervals plus one possible shorter tail interval.
    shard_size = max(1, int(shard_size_params))
    shard_count = int(math.ceil(total_parameters / shard_size))
    shards = []
    for shard_id in range(shard_count):
        start = shard_id * shard_size
        end = min(total_parameters, start + shard_size)
        shards.append({"shard_id": shard_id, "offset_start": start, "offset_end": end, "parameter_count": end - start})
    return {
        "shard_size_params": shard_size,
        "shard_count": shard_count,
        "shards": shards,
    }


def build_500b_mathbyte_model(constraints: Mapping[str, Any] | None = None) -> dict[str, Any]:
    # Math: architecture generation chooses the smallest transformer depth whose
    # exact tensor-spec parameter sum reaches target_parameters.
    dimensions = _base_dimensions(constraints)
    requested_layers = dict(constraints or {}).get("n_layers")
    n_layers = int(requested_layers) if requested_layers is not None else choose_layer_count(dimensions)
    n_layers = max(1, n_layers)
    dimensions["n_layers"] = n_layers
    specs = _tensor_specs(dimensions, n_layers)
    summaries = _tensor_summaries(specs)
    total_parameters = sum(int(item["parameter_count"]) for item in summaries)
    dimensions["total_parameters"] = total_parameters
    shard_size = _constraint_int(dict(constraints or {}), "shard_size_params", default=1_000_000_000, lower=1_000, upper=100_000_000_000)
    architecture_basis = {
        "dimensions": dimensions,
        "tensor_count": len(summaries),
        "total_parameters": total_parameters,
        "target_reached": total_parameters >= int(dimensions["target_parameters"]),
    }
    model = {
        "schema": SCHEMA,
        "kind": "virtual_mathbyte_500b_model",
        "status": "modeled",
        "architecture": "byte_patch_transformer_with_virtual_parameter_field",
        "parameter_field": PARAMETER_FIELD,
        "precision": "fp32_values_generated_on_demand",
        "mathbyte_chains": {
            "attention": ["mm3", "mt3", "fb", "ad", "dv", "mm3"],
            "weight_load": ["wt", "ld", "mf"],
            "goal_navigation": ["gd", "sl", "cm"],
        },
        "architecture_basis": architecture_basis,
        "tensors": list(summaries),
        "sharding": _shard_manifest(total_parameters, shard_size_params=shard_size),
    }
    model["model_id"] = f"mathbyte500b_{digest_payload(architecture_basis, size=12)}"
    model["model_digest"] = digest_payload(model, size=24)
    return model


def _dimensions_from_model(model: Mapping[str, Any]) -> dict[str, int]:
    # Math: dimensions are recovered from architecture_basis so streaming and
    # full manifests share one tensor-addressing equation.
    basis = model.get("architecture_basis", {}) if isinstance(model.get("architecture_basis"), Mapping) else {}
    dims = basis.get("dimensions", {}) if isinstance(basis.get("dimensions", {}), Mapping) else {}
    if not dims:
        raise ValueError("model missing architecture dimensions")
    return {str(key): int(value) for key, value in dims.items()}


def tensor_spec_by_index(model: Mapping[str, Any], index: int) -> tuple[TensorSpec, int]:
    # Math: tensor index maps into local, layer, or final ledger regions, and
    # offset is computed from closed-form prefix sums.
    dimensions = _dimensions_from_model(model)
    n_layers = int(dimensions["n_layers"])
    active_index = int(index)
    local_specs = _local_tensor_specs(dimensions)
    offset = 0
    if active_index < len(local_specs):
        for prior in local_specs[:active_index]:
            offset += prior.parameter_count
        return local_specs[active_index], offset
    offset += sum(spec.parameter_count for spec in local_specs)
    layer_region = n_layers * len(LAYER_TENSOR_SUFFIXES)
    layer_index = active_index - len(local_specs)
    if layer_index < layer_region:
        layer = layer_index // len(LAYER_TENSOR_SUFFIXES)
        within = layer_index % len(LAYER_TENSOR_SUFFIXES)
        offset += layer * _per_layer_parameter_count(dimensions)
        layer_specs = _layer_tensor_specs(dimensions, layer)
        for prior in layer_specs[:within]:
            offset += prior.parameter_count
        return layer_specs[within], offset
    offset += n_layers * _per_layer_parameter_count(dimensions)
    final_index = layer_index - layer_region
    final_specs = _final_tensor_specs(dimensions)
    if final_index < 0 or final_index >= len(final_specs):
        raise IndexError("tensor index out of model ledger bounds")
    for prior in final_specs[:final_index]:
        offset += prior.parameter_count
    return final_specs[final_index], offset


def tensor_window(model: Mapping[str, Any], *, start: int = 0, limit: int = 32) -> dict[str, Any]:
    # Math: tensor windows expose a finite contiguous slice of the tensor ledger
    # for streaming inspection of 10T-scale architectures.
    basis = model.get("architecture_basis", {}) if isinstance(model.get("architecture_basis"), Mapping) else {}
    total = int(basis.get("tensor_count", 0))
    active_start = max(0, int(start))
    active_limit = max(0, min(int(limit), 4096))
    end = min(total, active_start + active_limit)
    tensors = []
    for index in range(active_start, end):
        spec, offset = tensor_spec_by_index(model, index)
        row = spec.summary(offset=offset)
        row["tensor_index"] = index
        tensors.append(row)
    window = {
        "schema": SCHEMA,
        "kind": "tensor_ledger_window",
        "model_id": model.get("model_id", ""),
        "start": active_start,
        "end": end,
        "total": total,
        "tensors": tensors,
    }
    window["window_digest"] = digest_payload(window, size=24)
    return window


def shard_window(model: Mapping[str, Any], *, start: int = 0, limit: int = 32) -> dict[str, Any]:
    # Math: shard windows expose contiguous partitions of the global parameter
    # interval [0,N) without returning every shard.
    basis = model.get("architecture_basis", {}) if isinstance(model.get("architecture_basis"), Mapping) else {}
    ledger = model.get("ledger", {}) if isinstance(model.get("ledger"), Mapping) else {}
    total_parameters = int(basis.get("total_parameters", 0))
    shard_size = int(ledger.get("shard_size_params", 1_000_000_000))
    total_shards = int(math.ceil(total_parameters / max(1, shard_size)))
    active_start = max(0, int(start))
    active_limit = max(0, min(int(limit), 4096))
    end = min(total_shards, active_start + active_limit)
    shards = []
    for shard_id in range(active_start, end):
        offset_start = shard_id * shard_size
        offset_end = min(total_parameters, offset_start + shard_size)
        shards.append({"shard_id": shard_id, "offset_start": offset_start, "offset_end": offset_end, "parameter_count": offset_end - offset_start})
    window = {
        "schema": SCHEMA,
        "kind": "parameter_shard_window",
        "model_id": model.get("model_id", ""),
        "start": active_start,
        "end": end,
        "total": total_shards,
        "shards": shards,
    }
    window["window_digest"] = digest_payload(window, size=24)
    return window


def _tensor_map(model: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    # Math: tensor lookup maps a tensor name to its shape/count/address summary.
    tensors = model.get("tensors", ())
    return {str(tensor.get("name", "")): tensor for tensor in tensors if isinstance(tensor, Mapping)}


def tensor_spec(model: Mapping[str, Any], tensor_name: str) -> Mapping[str, Any]:
    # Math: tensor lookup must resolve exactly one named tensor coordinate.
    mapping = _tensor_map(model)
    if tensor_name not in mapping:
        dimensions = _dimensions_from_model(model)
        n_layers = int(dimensions["n_layers"])
        local_specs = {spec.name: spec for spec in _local_tensor_specs(dimensions)}
        if tensor_name in local_specs:
            spec = local_specs[tensor_name]
            offset = sum(item.parameter_count for item in _local_tensor_specs(dimensions)[:LOCAL_TENSOR_NAMES.index(tensor_name)])
            return spec.summary(offset=offset)
        final_specs = {spec.name: spec for spec in _final_tensor_specs(dimensions)}
        if tensor_name in final_specs:
            offset = sum(spec.parameter_count for spec in _local_tensor_specs(dimensions)) + n_layers * _per_layer_parameter_count(dimensions)
            final_order = list(FINAL_TENSOR_NAMES)
            for spec in _final_tensor_specs(dimensions)[: final_order.index(tensor_name)]:
                offset += spec.parameter_count
            return final_specs[tensor_name].summary(offset=offset)
        if tensor_name.startswith("layers."):
            parts = tensor_name.split(".")
            if len(parts) >= 4 and parts[0] == "layers":
                layer = int(parts[1])
                if layer < 0 or layer >= n_layers:
                    raise KeyError(f"layer out of bounds: {layer}")
                suffix = ".".join(parts[2:])
                layer_specs = {spec.name: spec for spec in _layer_tensor_specs(dimensions, layer)}
                full_name = f"layers.{layer}.{suffix}"
                if full_name in layer_specs:
                    offset = sum(spec.parameter_count for spec in _local_tensor_specs(dimensions)) + layer * _per_layer_parameter_count(dimensions)
                    suffix_order = list(LAYER_TENSOR_SUFFIXES)
                    for spec in _layer_tensor_specs(dimensions, layer)[: suffix_order.index(suffix)]:
                        offset += spec.parameter_count
                    return layer_specs[full_name].summary(offset=offset)
        raise KeyError(f"unknown tensor: {tensor_name}")
    return mapping[tensor_name]


def _fan_scale(tensor: Mapping[str, Any]) -> float:
    # Math: Xavier-style scale sqrt(6/(fan_in+fan_out)) keeps generated weight
    # magnitudes bounded by tensor shape.
    shape = [int(item) for item in tensor.get("shape", [])]
    role = str(tensor.get("role", ""))
    if role == "bias":
        return 0.0
    if role == "norm_weight":
        return 1.0
    if len(shape) >= 2:
        fan_out, fan_in = shape[0], shape[1]
        return math.sqrt(6.0 / max(1, fan_in + fan_out))
    return 1.0 / math.sqrt(max(1, shape[0] if shape else 1))


def parameter_value(model: Mapping[str, Any], tensor_name: str, index: int) -> float:
    # Math: parameter value is one coordinate of the tensor's Feistel static
    # field, so dense storage is replaced by deterministic navigation.
    tensor = tensor_spec(model, tensor_name)
    count = int(tensor.get("parameter_count", 0))
    active_index = int(index)
    if active_index < 0 or active_index >= count:
        raise IndexError("parameter index out of tensor bounds")
    role = str(tensor.get("role", ""))
    if role == "bias":
        return 0.0
    if role == "norm_weight":
        return 1.0
    scale = _fan_scale(tensor)
    seed = _tensor_field_seed(model, tensor)
    return _scaled_feistel_value(seed, active_index, scale=scale)


def parameter_values(model: Mapping[str, Any], tensor_name: str, start: int = 0, length: int = 16) -> list[float]:
    # Math: a batch read evaluates the same parameter field over the contiguous
    # tensor interval [start,start+length), preserving scalar/page equivalence.
    tensor = tensor_spec(model, tensor_name)
    count = int(tensor.get("parameter_count", 0))
    active_start = max(0, int(start))
    active_length = max(0, int(length))
    if active_start >= count and active_length:
        raise IndexError("parameter batch start out of tensor bounds")
    end = min(count, active_start + active_length)
    active_length = max(0, end - active_start)
    role = str(tensor.get("role", ""))
    if role == "bias":
        return [0.0 for _ in range(active_length)]
    if role == "norm_weight":
        return [1.0 for _ in range(active_length)]
    seed = _tensor_field_seed(model, tensor)
    return _scaled_feistel_values(seed, active_start, active_length, scale=_fan_scale(tensor))


def parameter_page(model: Mapping[str, Any], tensor_name: str, start: int = 0, length: int = 16) -> dict[str, Any]:
    # Math: a parameter page is the finite interval [start,start+length) in one
    # tensor's virtual weight field.
    tensor = tensor_spec(model, tensor_name)
    active_start = max(0, int(start))
    active_length = max(0, min(int(length), 4096))
    count = int(tensor.get("parameter_count", 0))
    if active_start >= count:
        raise IndexError("page start out of tensor bounds")
    end = min(count, active_start + active_length)
    values = parameter_values(model, tensor_name, active_start, end - active_start)
    page = {
        "schema": SCHEMA,
        "kind": "virtual_parameter_page",
        "model_id": model.get("model_id", ""),
        "model_digest": model.get("model_digest", ""),
        "parameter_field": parameter_field_summary(model, tensor_name),
        "tensor": tensor,
        "start": active_start,
        "end": end,
        "length": len(values),
        "values": values,
    }
    page["page_digest"] = digest_payload(page, size=24)
    return page


def _matrix_value(model: Mapping[str, Any], tensor_name: str, row: int, col: int) -> float:
    # Math: row-major matrix addressing maps (row,col) to index row*cols+col.
    tensor = tensor_spec(model, tensor_name)
    shape = [int(item) for item in tensor.get("shape", [])]
    if len(shape) != 2:
        raise ValueError("projection tensor must be rank-2")
    if row < 0 or row >= shape[0] or col < 0 or col >= shape[1]:
        raise IndexError("matrix coordinate out of bounds")
    return parameter_value(model, tensor_name, row * shape[1] + col)


def _matrix_row_values(model: Mapping[str, Any], tensor_name: str, row: int, col_count: int) -> list[float]:
    # Math: a row prefix is the contiguous row-major interval
    # [row*cols,row*cols+col_count), so it can be fetched as one Feistel page.
    tensor = tensor_spec(model, tensor_name)
    shape = [int(item) for item in tensor.get("shape", [])]
    if len(shape) != 2:
        raise ValueError("projection tensor must be rank-2")
    if row < 0 or row >= shape[0]:
        raise IndexError("matrix row out of bounds")
    active_count = max(0, min(int(col_count), shape[1]))
    return parameter_values(model, tensor_name, row * shape[1], active_count)


def prefix_projection(
    model: Mapping[str, Any],
    *,
    tensor_name: str,
    vector: Sequence[float],
    row_start: int = 0,
    row_count: int = 4,
) -> dict[str, Any]:
    # Math: prefix projection computes y_r=sum_c W[r,c]x_c for a bounded row
    # interval and supplied vector prefix, proving the on-demand weight field is
    # executable without materializing W.
    tensor = tensor_spec(model, tensor_name)
    shape = [int(item) for item in tensor.get("shape", [])]
    if len(shape) != 2:
        raise ValueError("prefix projection requires a rank-2 tensor")
    cols = shape[1]
    active_vector = [float(item) for item in vector[:cols]]
    if not active_vector:
        raise ValueError("projection vector must be non-empty")
    start = max(0, int(row_start))
    count = max(1, min(int(row_count), 64))
    end = min(shape[0], start + count)
    outputs: list[float] = []
    traces: list[dict[str, Any]] = []
    for row in range(start, end):
        total = 0.0
        terms = []
        weights = _matrix_row_values(model, tensor_name, row, len(active_vector))
        for col, value in enumerate(active_vector):
            weight = weights[col]
            product = weight * value
            total += product
            terms.append({"col": col, "weight": weight, "input": value, "product": round(product, 10)})
        output = round(total, 10)
        outputs.append(output)
        traces.append({"row": row, "terms": terms, "output": output})
    projection = {
        "schema": SCHEMA,
        "kind": "virtual_parameter_prefix_projection",
        "model_id": model.get("model_id", ""),
        "tensor_name": tensor_name,
        "parameter_field": parameter_field_summary(model, tensor_name),
        "row_start": start,
        "row_end": end,
        "input_length": len(active_vector),
        "outputs": outputs,
        "trace": traces,
    }
    projection["projection_digest"] = digest_payload(projection, size=24)
    return projection


def architecture_summary(model: Mapping[str, Any]) -> dict[str, Any]:
    # Math: summary folds the complete model into the proof fields most useful
    # for external review: total parameters, tensors, shards, and digest.
    basis = model.get("architecture_basis", {}) if isinstance(model.get("architecture_basis"), Mapping) else {}
    sharding = model.get("sharding", {}) if isinstance(model.get("sharding"), Mapping) else {}
    ledger = model.get("ledger", {}) if isinstance(model.get("ledger"), Mapping) else {}
    return {
        "schema": SCHEMA,
        "kind": "virtual_mathbyte_large_model_summary",
        "model_id": model.get("model_id", ""),
        "model_digest": model.get("model_digest", ""),
        "total_parameters": int(basis.get("total_parameters", 0)),
        "target_parameters": int(basis.get("dimensions", {}).get("target_parameters", TARGET_PARAMETERS)) if isinstance(basis.get("dimensions", {}), Mapping) else TARGET_PARAMETERS,
        "target_reached": bool(basis.get("target_reached")),
        "tensor_count": int(basis.get("tensor_count", 0)),
        "shard_count": int(sharding.get("shard_count", ledger.get("shard_count", 0))),
        "streaming": bool(model.get("streaming", False)),
    }


def state_journal_path(state_root: str | Path, model_id: str) -> Path:
    # Math: model state journals are partitioned by model id so persistent
    # states form independent append-only chains.
    safe_model_id = "".join(ch for ch in str(model_id) if ch.isalnum() or ch in {"_", "-"})
    return Path(state_root).resolve() / "mathbyte_large_model_state" / safe_model_id / "journal.jsonl"


def _read_journal_rows(path: Path) -> list[dict[str, Any]]:
    # Math: reading folds the append-only state chain into an ordered row list
    # while ignoring malformed non-coordinate lines.
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(raw, Mapping):
            rows.append(dict(raw))
    return rows


def commit_model_state(
    state_root: str | Path,
    *,
    model: Mapping[str, Any],
    state: Mapping[str, Any],
    label: str = "",
) -> dict[str, Any]:
    # Math: a state commit appends S_n with previous digest d_{n-1}, forming a
    # hash chain over persistent model states.
    model_id = str(model.get("model_id", "unknown_model"))
    path = state_journal_path(state_root, model_id)
    rows = _read_journal_rows(path)
    previous_digest = str(rows[-1].get("entry_digest", "")) if rows else ""
    entry_basis = {
        "schema": SCHEMA,
        "kind": "mathbyte_model_state_commit",
        "model_id": model_id,
        "model_digest": model.get("model_digest", ""),
        "step": len(rows),
        "label": label,
        "previous_entry_digest": previous_digest,
        "state": _jsonable(state),
        "state_digest": digest_payload(state, size=24),
    }
    entry = dict(entry_basis)
    entry["entry_digest"] = digest_payload(entry_basis, size=24)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(_canonical_json(entry) + "\n")
    return {
        "schema": SCHEMA,
        "status": "modeled",
        "journal_path": str(path),
        "commit": entry,
        "journal_length": len(rows) + 1,
    }


def read_model_state_journal(state_root: str | Path, *, model_id: str, limit: int = 10) -> dict[str, Any]:
    # Math: journal read returns a finite suffix of the persistent state chain
    # and verifies adjacent previous-digest links.
    path = state_journal_path(state_root, model_id)
    rows = _read_journal_rows(path)
    chain_valid = True
    previous = ""
    for row in rows:
        if str(row.get("previous_entry_digest", "")) != previous:
            chain_valid = False
            break
        previous = str(row.get("entry_digest", ""))
    active_limit = max(0, int(limit))
    suffix = rows[-active_limit:] if active_limit else []
    result = {
        "schema": SCHEMA,
        "kind": "mathbyte_model_state_journal",
        "status": "modeled",
        "model_id": model_id,
        "journal_path": str(path),
        "journal_length": len(rows),
        "chain_valid": chain_valid,
        "entries": suffix,
    }
    result["journal_digest"] = digest_payload({"model_id": model_id, "rows": rows}, size=24)
    return result


def _prompt_bytes(prompt: str | bytes | Sequence[int]) -> list[int]:
    # Math: prompts are normalized into byte residues in Z/(256 Z), matching
    # the byte-native MathByte model surface.
    if isinstance(prompt, bytes):
        return [int(item) for item in prompt]
    if isinstance(prompt, str):
        return list(prompt.encode("utf-8"))
    return [int(item) & 0xFF for item in prompt]


def initial_geodesic_state(prompt: str | bytes | Sequence[int], *, width: int = 16) -> list[float]:
    # Math: prompt bytes are folded into a bounded geodesic state vector using
    # modular lane accumulation and centering to [-1,1].
    active_width = max(1, min(int(width), 256))
    lanes = [0 for _ in range(active_width)]
    for index, byte in enumerate(_prompt_bytes(prompt)):
        lane = index % active_width
        lanes[lane] = (lanes[lane] + int(byte) * (index + 1)) % 257
    return [round((value / 128.0) - 1.0, 10) for value in lanes]


def projected_geodesic_step(model: Mapping[str, Any], state: Sequence[float], *, cursor: int) -> dict[str, Any]:
    # Math: one streaming step applies every virtual transformer layer to a
    # low-dimensional geodesic projection, using coordinate-stable weights from
    # the 10T parameter field and then projecting to byte logits.
    dimensions = _dimensions_from_model(model)
    n_layers = int(dimensions["n_layers"])
    head_dim = max(1, int(dimensions.get("head_dim", 1)))
    width = len(state)
    active = [float(item) for item in state]
    layer_stride = max(1, int(dimensions["d_model"]) // max(1, width))
    for layer in range(n_layers):
        next_state: list[float] = []
        for lane, value in enumerate(active):
            col = (cursor + lane * layer_stride) % int(dimensions["d_model"])
            q = parameter_value(model, f"layers.{layer}.attn.q_proj.weight", lane * int(dimensions["d_model"]) + col)
            k = parameter_value(model, f"layers.{layer}.attn.k_proj.weight", lane * int(dimensions["d_model"]) + col)
            v = parameter_value(model, f"layers.{layer}.attn.v_proj.weight", lane * int(dimensions["d_model"]) + col)
            o = parameter_value(model, f"layers.{layer}.attn.o_proj.weight", lane * int(dimensions["d_model"]) + col)
            up = parameter_value(model, f"layers.{layer}.ffn.up.weight", lane * int(dimensions["d_model"]) + col)
            down = parameter_value(model, f"layers.{layer}.ffn.down.weight", lane * int(dimensions["ffn_dim"]) + (col % int(dimensions["ffn_dim"])))
            gate = parameter_value(model, f"layers.{layer}.geodesic_gate.weight", col)
            attention = math.tanh((value * q * k) / math.sqrt(head_dim)) * v
            ffn = math.tanh((value + attention) * up) * down
            next_state.append(math.tanh(value + attention * o + ffn + gate))
        active = next_state
    logits: list[float] = []
    for byte in range(256):
        score = parameter_value(model, "byte_head.bias", byte)
        for lane, value in enumerate(active):
            score += value * parameter_value(model, "byte_head.weight", byte * int(dimensions["d_model"]) + lane)
        logits.append(round(score, 10))
    byte_out = max(range(256), key=lambda item: (logits[item], -item))
    state_out = [round(item, 10) for item in active]
    event = {
        "schema": SCHEMA,
        "kind": "mathbyte10t_projected_stream_step",
        "model_id": model.get("model_id", ""),
        "cursor": int(cursor),
        "byte": int(byte_out),
        "byte_hex": f"{byte_out:02x}",
        "state": state_out,
        "state_digest": digest_payload(state_out, size=24),
        "logit_digest": digest_payload(logits, size=24),
    }
    event["event_digest"] = digest_payload(event, size=24)
    return event


def stream_projected_generation(
    model: Mapping[str, Any],
    *,
    prompt: str | bytes | Sequence[int],
    steps: int,
    width: int = 16,
    start_cursor: int = 0,
    state: Sequence[float] | None = None,
) -> Iterable[dict[str, Any]]:
    # Math: streaming generation yields a finite event sequence where each
    # event advances the persistent geodesic state by one byte coordinate.
    active_state = [float(item) for item in state] if state is not None else initial_geodesic_state(prompt, width=width)
    cursor = int(start_cursor)
    for _ in range(max(0, int(steps))):
        event = projected_geodesic_step(model, active_state, cursor=cursor)
        yield event
        active_state = [float(item) for item in event["state"]]
        cursor += 1


def session_root_path(state_root: str | Path) -> Path:
    # Math: all streaming sessions share one state-root partition.
    return Path(state_root).resolve() / "mathbyte10t_sessions"


def session_path(state_root: str | Path, session_id: str) -> Path:
    # Math: session ids are sanitized coordinates inside the session partition.
    safe = "".join(ch for ch in str(session_id) if ch.isalnum() or ch in {"_", "-"})
    return session_root_path(state_root) / safe


def create_stream_session(
    state_root: str | Path,
    *,
    model: Mapping[str, Any],
    prompt: str | bytes | Sequence[int],
    width: int = 16,
    label: str = "",
) -> dict[str, Any]:
    # Math: session creation commits the initial prompt-derived geodesic state
    # as cursor zero in an append-only event directory.
    prompt_vector = _prompt_bytes(prompt)
    state = initial_geodesic_state(prompt_vector, width=width)
    session_basis = {
        "model_id": model.get("model_id", ""),
        "model_digest": model.get("model_digest", ""),
        "prompt_digest": digest_payload(prompt_vector, size=24),
        "width": len(state),
        "label": label,
    }
    session_id = f"mb10t_{digest_payload(session_basis, size=12)}"
    root = session_path(state_root, session_id)
    root.mkdir(parents=True, exist_ok=True)
    session = {
        "schema": SCHEMA,
        "kind": "mathbyte10t_stream_session",
        "session_id": session_id,
        "model_id": model.get("model_id", ""),
        "model_digest": model.get("model_digest", ""),
        "prompt": prompt_vector,
        "prompt_digest": session_basis["prompt_digest"],
        "width": len(state),
        "cursor": 0,
        "state": state,
        "state_digest": digest_payload(state, size=24),
        "label": label,
    }
    session["session_digest"] = digest_payload(session, size=24)
    (root / "session.json").write_text(_canonical_json(session) + "\n", encoding="utf-8")
    events = root / "events.jsonl"
    if not events.exists():
        events.write_text("", encoding="utf-8")
    return session


def load_stream_session(state_root: str | Path, session_id: str) -> dict[str, Any]:
    # Math: loading is the inverse of session creation over persisted session
    # coordinates.
    path = session_path(state_root, session_id) / "session.json"
    if not path.exists():
        raise FileNotFoundError(f"stream session not found: {session_id}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping):
        raise ValueError("session payload must be a JSON object")
    return dict(raw)


def _append_session_event(state_root: str | Path, session_id: str, event: Mapping[str, Any]) -> None:
    # Math: event append extends the session's byte-generation chain by one
    # cursor coordinate.
    path = session_path(state_root, session_id) / "events.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(_canonical_json(event) + "\n")


def advance_stream_session(
    state_root: str | Path,
    *,
    model: Mapping[str, Any],
    session_id: str,
    steps: int,
) -> list[dict[str, Any]]:
    # Math: advancing a session resumes from its persisted cursor and appends
    # each generated byte event before updating the session checkpoint.
    session = load_stream_session(state_root, session_id)
    events: list[dict[str, Any]] = []
    for event in stream_projected_generation(
        model,
        prompt=session.get("prompt", []),
        steps=steps,
        width=int(session.get("width", 16)),
        start_cursor=int(session.get("cursor", 0)),
        state=session.get("state", []),
    ):
        event = dict(event)
        event["session_id"] = session_id
        _append_session_event(state_root, session_id, event)
        events.append(event)
        session["cursor"] = int(event["cursor"]) + 1
        session["state"] = list(event["state"])
        session["state_digest"] = event["state_digest"]
        session["session_digest"] = digest_payload(session, size=24)
        (session_path(state_root, session_id) / "session.json").write_text(_canonical_json(session) + "\n", encoding="utf-8")
    return events


def read_stream_session(state_root: str | Path, *, session_id: str, limit: int = 10) -> dict[str, Any]:
    # Math: reading a stream session returns its latest checkpoint plus a finite
    # suffix of persisted generation events.
    session = load_stream_session(state_root, session_id)
    events_path = session_path(state_root, session_id) / "events.jsonl"
    events = _read_journal_rows(events_path)
    active_limit = max(0, int(limit))
    suffix = events[-active_limit:] if active_limit else []
    result = {
        "schema": SCHEMA,
        "kind": "mathbyte10t_stream_session_read",
        "status": "modeled",
        "session": session,
        "event_count": len(events),
        "events": suffix,
    }
    result["read_digest"] = digest_payload({"session": session, "events": events}, size=24)
    return result
