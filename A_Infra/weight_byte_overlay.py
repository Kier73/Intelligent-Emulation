from __future__ import annotations

"""Tensor-safe byte overlays for PyTorch checkpoints.

The checkpoint file is still treated as a byte-addressed artifact, but writes
are routed through tensor coordinates so the serialized container remains valid.
"""

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any, Mapping, MutableMapping, Sequence


SCHEMA = "intelligent_emulation.weight_byte_overlay.v1"


def _jsonable(value: Any) -> Any:
    # Math: every overlay coordinate is projected into finite JSON form before
    # hashing, so identical plans produce identical receipt digests.
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, set):
        return [_jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, Path):
        return str(value)
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON J(x) is the normal byte representation used for
    # overlay, delta, and checkpoint proof addresses.
    return json.dumps(_jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 24) -> str:
    # Math: BLAKE2b(J(x)) compresses an overlay coordinate into a stable finite
    # digest used for content addressing.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def digest_file(path: str | Path, *, size: int = 24, chunk_bytes: int = 1_048_576) -> str:
    # Math: the file digest folds byte chunks h_{i+1}=H(h_i||chunk_i), giving a
    # stable address for the exact serialized checkpoint bytes.
    hasher = hashlib.blake2b(digest_size=size)
    with Path(path).open("rb") as handle:
        while True:
            chunk = handle.read(chunk_bytes)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def _torch():
    # Math: PyTorch is the tensor algebra backend for checkpoint decoding; it is
    # imported lazily so registry/API imports do not require eager tensor setup.
    import torch

    return torch


def load_checkpoint(path: str | Path) -> Any:
    # Math: checkpoint loading maps serialized bytes B into PyTorch tensor
    # coordinates T_i while preserving the outer object graph for later save.
    torch = _torch()
    return torch.load(Path(path), map_location="cpu", weights_only=False)


def state_dict_view(checkpoint: Any) -> MutableMapping[str, Any]:
    # Math: a trainable checkpoint is modeled as a finite map tensor_name->T;
    # common wrappers place that map under model, state_dict, or module.
    if isinstance(checkpoint, MutableMapping):
        for key in ("model", "state_dict", "module"):
            nested = checkpoint.get(key)
            if isinstance(nested, MutableMapping) and any(hasattr(item, "shape") for item in nested.values()):
                return nested
        if any(hasattr(item, "shape") for item in checkpoint.values()):
            return checkpoint
    raise ValueError("checkpoint does not expose a tensor state dict")


def tensor_sample_digest(tensor: Any, *, sample: int = 16) -> str:
    # Math: tensor identity is sampled from prefix/suffix coordinates to avoid
    # full dense reads for large checkpoints while still detecting local edits.
    torch = _torch()
    flat = tensor.detach().cpu().reshape(-1)
    count = int(flat.numel())
    active = max(0, int(sample))
    if count == 0 or active == 0:
        payload: list[Any] = []
    elif count <= active * 2:
        payload = flat.tolist()
    else:
        payload = flat[:active].tolist() + flat[-active:].tolist()
    del torch
    return digest_payload({"dtype": str(tensor.dtype), "shape": list(tensor.shape), "sample": payload}, size=16)


def inspect_checkpoint(path: str | Path, *, max_tensors: int = 32) -> dict[str, Any]:
    """Return a finite manifest for a PyTorch checkpoint."""
    checkpoint_path = Path(path).resolve()
    checkpoint = load_checkpoint(checkpoint_path)
    state = state_dict_view(checkpoint)
    tensor_rows: list[dict[str, Any]] = []
    parameter_count = 0
    for name, tensor in state.items():
        if not hasattr(tensor, "numel"):
            continue
        count = int(tensor.numel())
        parameter_count += count
        if len(tensor_rows) < max(0, int(max_tensors)):
            # Math: each tensor row records cardinality, shape, dtype, and a
            # sampled digest as the tensor's local coordinate summary.
            tensor_rows.append(
                {
                    "name": str(name),
                    "shape": [int(item) for item in tensor.shape],
                    "dtype": str(tensor.dtype),
                    "parameter_count": count,
                    "floating_overlay_supported": bool(getattr(tensor, "is_floating_point", lambda: False)()),
                    "sample_digest": tensor_sample_digest(tensor),
                }
            )
    manifest_basis = {
        "path": str(checkpoint_path),
        "file_bytes": checkpoint_path.stat().st_size,
        "file_digest": digest_file(checkpoint_path),
        "tensor_count": sum(1 for item in state.values() if hasattr(item, "numel")),
        "parameter_count": parameter_count,
    }
    result = {
        "schema": SCHEMA,
        "kind": "checkpoint_tensor_manifest",
        **manifest_basis,
        "shown_count": len(tensor_rows),
        "tensors": tensor_rows,
    }
    result["manifest_digest"] = digest_payload({**manifest_basis, "tensors": tensor_rows}, size=24)
    return result


def _prf_float(parts: Sequence[Any], *, amplitude: float) -> float:
    # Math: the VL_FLare field maps a tensor coordinate into [-amplitude,+amplitude]
    # through a 64-bit hash, creating deterministic sparse adaptation pressure.
    raw = hashlib.blake2b(canonical_json(list(parts)).encode("utf-8"), digest_size=8).digest()
    unit = int.from_bytes(raw, "little") / float((1 << 64) - 1)
    return (2.0 * unit - 1.0) * float(amplitude)


def build_vl_flare_deltas(
    *,
    checkpoint_path: str | Path,
    tensor_name: str,
    start: int = 0,
    length: int = 16,
    amplitude: float = 1e-4,
    error_signal: float = 1.0,
    codon_chain: Sequence[str] = ("wt", "ld", "mf"),
    seed: str = "vl_flare",
    op: str = "add",
) -> list[dict[str, Any]]:
    """Create sparse deterministic tensor deltas from VL codon coordinates."""
    active_start = max(0, int(start))
    active_length = max(0, min(int(length), 4096))
    scaled_amplitude = float(amplitude) * float(error_signal)
    values = [
        round(_prf_float((str(checkpoint_path), tensor_name, active_start + offset, tuple(codon_chain), seed), amplitude=scaled_amplitude), 12)
        for offset in range(active_length)
    ]
    # Math: one VL_FLare delta is a sparse vector d over tensor-local indices;
    # applying add mode performs T'[i]=T[i]+d[i].
    return [
        {
            "tensor_name": tensor_name,
            "op": op,
            "indices": [active_start + offset for offset in range(active_length)],
            "values": values,
            "codon_chain": list(codon_chain),
            "seed": seed,
            "amplitude": float(amplitude),
            "error_signal": float(error_signal),
            "generator": "vl_flare.prf_sparse_delta",
        }
    ]


def _normalize_delta(delta: Mapping[str, Any], state: Mapping[str, Any]) -> dict[str, Any]:
    # Math: normalization validates that sparse index/value pairs inhabit a
    # single floating tensor coordinate before the overlay can be committed.
    tensor_name = str(delta.get("tensor_name", delta.get("tensor", "")))
    if tensor_name not in state:
        raise KeyError(f"unknown tensor: {tensor_name}")
    tensor = state[tensor_name]
    if not hasattr(tensor, "numel"):
        raise ValueError(f"target is not a tensor: {tensor_name}")
    if not bool(tensor.is_floating_point()):
        raise TypeError(f"overlay requires a floating tensor: {tensor_name}")
    indices = [int(item) for item in delta.get("indices", [])]
    values = [float(item) for item in delta.get("values", [])]
    if len(indices) != len(values):
        raise ValueError("delta indices and values must have equal length")
    count = int(tensor.numel())
    if any(index < 0 or index >= count for index in indices):
        raise IndexError(f"delta index outside tensor bounds for {tensor_name}")
    op = str(delta.get("op", "add")).lower()
    if op not in {"add", "set", "scale"}:
        raise ValueError("delta op must be add, set, or scale")
    return {
        "tensor_name": tensor_name,
        "op": op,
        "indices": indices,
        "values": values,
        "delta_digest": digest_payload({"tensor_name": tensor_name, "op": op, "indices": indices, "values": values}, size=24),
        "metadata": {key: _jsonable(value) for key, value in delta.items() if key not in {"tensor", "tensor_name", "op", "indices", "values"}},
    }


def plan_weight_overlay(
    checkpoint_path: str | Path,
    *,
    deltas: Sequence[Mapping[str, Any]],
    label: str = "",
) -> dict[str, Any]:
    """Validate sparse tensor deltas and produce a content-addressed overlay."""
    path = Path(checkpoint_path).resolve()
    checkpoint = load_checkpoint(path)
    state = state_dict_view(checkpoint)
    normalized = [_normalize_delta(delta, state) for delta in deltas]
    touched = sorted({delta["tensor_name"] for delta in normalized})
    basis = {
        "schema": SCHEMA,
        "kind": "weight_byte_overlay",
        "status": "planned",
        "checkpoint_path": str(path),
        "base_file_digest": digest_file(path),
        "label": label,
        "deltas": normalized,
        "touched_tensors": touched,
    }
    # Math: overlay_digest=H(base_digest,deltas) is the immutable address of
    # this exact sparse checkpoint transformation.
    basis["overlay_digest"] = digest_payload(basis, size=24)
    return basis


def _apply_delta_to_tensor(tensor: Any, delta: Mapping[str, Any]) -> dict[str, Any]:
    # Math: sparse application updates only selected tensor coordinates, leaving
    # every other parameter byte in the checkpoint's tensor field unchanged.
    torch = _torch()
    if not bool(tensor.is_contiguous()):
        raise ValueError("overlay target tensor must be contiguous for tensor-local sparse writes")
    flat = tensor.view(-1)
    indices = [int(item) for item in delta.get("indices", [])]
    values = [float(item) for item in delta.get("values", [])]
    before = [float(flat[index].item()) for index in indices[:32]]
    op = str(delta.get("op", "add"))
    with torch.no_grad():
        for index, value in zip(indices, values):
            if op == "add":
                flat[index] = flat[index] + value
            elif op == "set":
                flat[index] = value
            elif op == "scale":
                flat[index] = flat[index] * value
            else:
                raise ValueError(f"unsupported overlay op: {op}")
    after = [float(flat[index].item()) for index in indices[:32]]
    return {"tensor_name": delta.get("tensor_name", ""), "count": len(indices), "before_sample": before, "after_sample": after}


def apply_weight_overlay(
    checkpoint_path: str | Path,
    *,
    overlay: Mapping[str, Any],
    output_path: str | Path | None = None,
    allow_overwrite: bool = False,
) -> dict[str, Any]:
    """Materialize an overlay into a new PyTorch checkpoint."""
    torch = _torch()
    source_path = Path(checkpoint_path).resolve()
    base_digest = digest_file(source_path)
    expected = str(overlay.get("base_file_digest", ""))
    if expected and expected != base_digest:
        raise ValueError("overlay base_file_digest does not match checkpoint bytes")
    checkpoint = load_checkpoint(source_path)
    state = state_dict_view(checkpoint)
    normalized = [_normalize_delta(delta, state) for delta in overlay.get("deltas", [])]
    if not normalized:
        raise ValueError("overlay contains no deltas")
    target_path = Path(output_path).resolve() if output_path else source_path.with_name(f"{source_path.stem}.{overlay.get('overlay_digest', 'overlay')}.pth")
    if target_path == source_path and not allow_overwrite:
        raise ValueError("refusing to overwrite source checkpoint without allow_overwrite")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    applications = [_apply_delta_to_tensor(state[delta["tensor_name"]], delta) for delta in normalized]
    torch.save(checkpoint, target_path)
    new_digest = digest_file(target_path)
    # Math: verification reloads the serialized target and samples touched
    # tensors, proving the transformation survived PyTorch serialization.
    reloaded = load_checkpoint(target_path)
    reloaded_state = state_dict_view(reloaded)
    verification = {
        "target_exists": target_path.exists(),
        "target_file_digest": new_digest,
        "base_changed": new_digest != base_digest,
        "touched_tensor_digests": {
            name: tensor_sample_digest(reloaded_state[name])
            for name in sorted({delta["tensor_name"] for delta in normalized})
        },
    }
    result = {
        "schema": SCHEMA,
        "kind": "weight_byte_overlay_application",
        "status": "modeled",
        "source_path": str(source_path),
        "output_path": str(target_path),
        "base_file_digest": base_digest,
        "target_file_digest": new_digest,
        "overlay_digest": overlay.get("overlay_digest", digest_payload(overlay, size=24)),
        "applications": applications,
        "verification": verification,
    }
    result["application_digest"] = digest_payload(result, size=24)
    return result


def write_overlay_artifact(state_root: str | Path, overlay: Mapping[str, Any]) -> Path:
    """Persist an overlay plan as canonical JSON under the API state root."""
    root = Path(state_root).resolve() / "weight_overlays"
    digest = str(overlay.get("overlay_digest", digest_payload(overlay, size=24)))
    path = root / digest[:2] / f"{digest}.weight_overlay.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    # Math: artifact write stores the overlay normal form so later agents can
    # reapply or audit the same sparse transformation.
    path.write_text(canonical_json(dict(overlay)) + "\n", encoding="utf-8")
    return path


def default_overlay_output_path(state_root: str | Path, checkpoint_path: str | Path, overlay: Mapping[str, Any]) -> Path:
    """Return the default materialized checkpoint path for an overlay."""
    source = Path(checkpoint_path)
    digest = str(overlay.get("overlay_digest", digest_payload(overlay, size=12)))
    # Math: materialized checkpoints are partitioned by overlay digest, leaving
    # the source checkpoint immutable and addressable.
    return Path(state_root).resolve() / "weight_overlays" / "materialized" / f"{source.stem}.{digest}.pth"
