"""Persisted registry extensions (self-modifying registry, whitelisted)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rai import reference_ops as ro
from rai.registry import Operation, Registry, default_registry

_SCHEMA = "rai.registry_state.v1"

_ALLOWED_EXTENSIONS: dict[str, tuple[Any, str, tuple[Any, ...]]] = {
    "rotate_left_lane": (
        ro.ref_rotate_left_lane,
        "left rotate lane by 1 byte",
        (ro.inv_same_length,),
    ),
}


def registry_state_path(state_root: Path) -> Path:
    return Path(state_root).resolve() / "registry_state.json"


def load_registry_for_evolution(state_root: Path | None) -> Registry:
    """Default registry plus persisted extensions (safe, codified list only)."""
    reg = default_registry()
    if state_root is None:
        return reg
    path = registry_state_path(state_root)
    if not path.is_file():
        return reg
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return reg
    if data.get("schema") != _SCHEMA:
        return reg
    for entry in data.get("ops", []):
        if not isinstance(entry, dict):
            continue
        op_id = str(entry.get("op_id", ""))
        ref_key = str(entry.get("ref", ""))
        if op_id in reg.op_ids():
            continue
        spec = _ALLOWED_EXTENSIONS.get(ref_key)
        if spec is None or op_id != ref_key:
            continue
        ref_fn, desc, inv = spec
        try:
            reg.register(
                Operation(
                    op_id=op_id,
                    index=len(reg.op_ids()),
                    ref=ref_fn,
                    description=desc,
                    invariant_checks=inv,
                )
            )
        except ValueError:
            break
    return reg


def persist_registry_extension(state_root: Path, *, ref_key: str) -> bool:
    """Append one whitelisted extension to ``registry_state.json`` (idempotent)."""
    if ref_key not in _ALLOWED_EXTENSIONS:
        return False
    op_id = ref_key
    path = registry_state_path(state_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, Any] = {"schema": _SCHEMA, "ops": []}
    if path.is_file():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    ops = existing.get("ops") if isinstance(existing.get("ops"), list) else []
    if any(isinstance(o, dict) and o.get("op_id") == op_id for o in ops):
        return True
    ops.append({"op_id": op_id, "ref": ref_key})
    existing = {"schema": _SCHEMA, "ops": ops}
    path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
    return True
