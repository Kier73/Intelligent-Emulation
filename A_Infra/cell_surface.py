from __future__ import annotations

"""Cell-0 public signaling surface generator.

Cell-0 is a static, public-safe membrane over local Intelligent Emulation
evidence. It emits machine-readable descriptors, proof indexes, artifact
indexes, and a feed without claiming that external economic metabolism has
already closed.
"""

import argparse
import hashlib
import json
import re
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from agent_continuity_architecture import build_agent_continuity_architecture
from system_capability_atlas import build_system_capability_atlas


SCHEMA = "intelligent_emulation.cell_surface.v1"
AGENT_CARD_SCHEMA = "intelligent_emulation.cell_surface.agent_card.v1"
MCP_CARD_SCHEMA = "intelligent_emulation.cell_surface.mcp_card.v1"
PROOF_INDEX_SCHEMA = "intelligent_emulation.cell_surface.proof_index.v1"
ARTIFACT_INDEX_SCHEMA = "intelligent_emulation.cell_surface.artifact_index.v1"
FEED_SCHEMA = "intelligent_emulation.cell_surface.feed.v1"
CELLS_SCHEMA = "intelligent_emulation.cell_surface.cells.v1"

DEFAULT_OUTPUT = Path("A_Infra") / "distribution" / "cell_surface" / "public"
DEFAULT_TTL_SECONDS = 7 * 24 * 60 * 60

SENSITIVE_KEY_RE = re.compile(
    r"(secret|token|bearer|private|password|credential|api[_-]?key|key[_-]?file|email|auth)",
    re.IGNORECASE,
)
LOCAL_PATH_RE = re.compile(r"[A-Za-z]:\\|/Users/|/home/|\\\\")


def jsonable(value: Any) -> Any:
    # Math: projection J maps Python values onto a finite JSON carrier before
    # hashing, redaction, or publication.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, set):
        return [jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON C(x)=sort_keys(J(x)) is the byte normal form used by
    # every Cell-0 digest.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: BLAKE2b(C(x)) embeds any finite descriptor into a fixed-width
    # coordinate address.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def file_digest(path: Path, *, size: int = 24) -> str:
    # Math: raw file digest H(b_0||...||b_n) proves the referenced artifact
    # bytes match the public index row.
    digest = hashlib.blake2b(digest_size=size)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def utc_now() -> str:
    # Math: wall-clock time labels descriptor emission; descriptor identities
    # exclude their own digest field but include this public observation time.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> Mapping[str, Any]:
    # Math: JSON loading is a partial inverse from bytes to finite mappings;
    # unreadable or malformed files become the empty coordinate.
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, Mapping) else {}


def read_jsonl(path: Path) -> tuple[Mapping[str, Any], ...]:
    # Math: a JSONL manifest is an ordered finite support set; malformed rows
    # have zero support and are skipped.
    if not path.exists():
        return ()
    rows: list[Mapping[str, Any]] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ()
    for line in lines:
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(raw, Mapping):
            rows.append(raw)
    return tuple(rows)


def project_root_from_workspace(workspace: str | Path) -> Path:
    # Math: A_Infra is one coordinate patch; its parent is the product-space
    # root containing A_Infra, C_AGI, RAI, and proof artifacts.
    root = Path(workspace).resolve()
    return root.parent if root.name == "A_Infra" else root


def public_relpath(path: Path, project_root: Path) -> str:
    # Math: publication projects absolute paths pi_abs into relative workspace
    # coordinates when, and only when, they lie inside the project root.
    try:
        return path.resolve().relative_to(project_root.resolve()).as_posix()
    except ValueError:
        return ""


def tracked_relpaths(project_root: Path) -> frozenset[str]:
    # Math: when a git membrane exists, public Cell-0 collection uses the
    # tracked support T so descriptors describe clean-clone-observable evidence.
    if not (project_root / ".git").exists():
        return frozenset()
    try:
        result = subprocess.run(
            ["git", "ls-files"],
            cwd=project_root,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    except (OSError, subprocess.CalledProcessError):
        return frozenset()
    return frozenset(line.strip().replace("\\", "/") for line in result.stdout.splitlines() if line.strip())


def tracked_or_no_membrane(path: Path, project_root: Path, tracked_refs: frozenset[str]) -> bool:
    # Math: visibility predicate V(p)=1 iff no git membrane exists or
    # pi_rel(p) belongs to tracked support T.
    if not tracked_refs:
        return True
    return public_relpath(path, project_root) in tracked_refs


def _looks_local_path(value: str) -> bool:
    # Math: local-path detection is a predicate L(s) over strings; L(s)=1 rows
    # are redacted before descriptor emission.
    return bool(LOCAL_PATH_RE.search(value))


def _is_sensitive_key(key: str) -> bool:
    # Math: sensitive-key detection is a symbolic filter S(k); S(k)=1 removes
    # the field from the public projection.
    return bool(SENSITIVE_KEY_RE.search(str(key)))


def public_projection(value: Any, *, max_string: int = 512) -> Any:
    # Math: pi_public recursively removes sensitive coordinates while preserving
    # finite non-sensitive shape and short scalar evidence.
    if isinstance(value, Mapping):
        projected: dict[str, Any] = {}
        for key, item in value.items():
            text_key = str(key)
            if _is_sensitive_key(text_key):
                continue
            item_projected = public_projection(item, max_string=max_string)
            if item_projected is not None:
                projected[text_key] = item_projected
        return projected
    if isinstance(value, (list, tuple)):
        return [item for item in (public_projection(item, max_string=max_string) for item in value) if item is not None]
    if isinstance(value, Path):
        return None
    if isinstance(value, str):
        if _looks_local_path(value):
            return None
        if len(value) > max_string:
            return {"string_digest": digest_payload(value, size=16), "redacted_reason": "string_too_long"}
        return value
    return jsonable(value)


def artifact_public_preview(payload: Mapping[str, Any], *, artifact_kind: str) -> Mapping[str, Any]:
    # Math: artifact preview is a lossy projection q(A) that preserves schema,
    # route/proof shape, and digest evidence while dropping private subtrees.
    if artifact_kind == "distribution_manifest":
        product = payload.get("product", {}) if isinstance(payload.get("product"), Mapping) else {}
        distribution = payload.get("distribution", {}) if isinstance(payload.get("distribution"), Mapping) else {}
        proof_gates = payload.get("proof_gates", {}) if isinstance(payload.get("proof_gates"), Mapping) else {}
        evidence = payload.get("evidence", {}) if isinstance(payload.get("evidence"), Mapping) else {}
        safe_evidence = {
            str(key): value
            for key, value in evidence.items()
            if str(key).endswith(("digest", "count", "status", "result")) and not _is_sensitive_key(str(key))
        }
        preview = {
            "schema": payload.get("schema", ""),
            "service": payload.get("service", ""),
            "purpose": payload.get("purpose", ""),
            "product_type": product.get("type", ""),
            "primary_value": product.get("primary_value", ""),
            "distribution_routes": {
                key: value
                for key, value in distribution.items()
                if str(key).endswith(("_route", "_tool")) and not _is_sensitive_key(str(key))
            },
            "proof_gate_count": len(proof_gates),
            "evidence_digest_fields": safe_evidence,
            "current_blockers": payload.get("current_blockers", ()),
            "safety_policy": public_projection(payload.get("safety_policy", {})),
        }
        return public_projection(preview) or {}
    return public_projection(payload) or {}


def resolve_manifest_path(raw_path: str, project_root: Path) -> Path | None:
    # Math: old workspace paths are mapped through a finite set of known
    # coordinate isomorphisms; unresolved paths remain absent evidence.
    if not raw_path:
        return None
    direct = Path(raw_path)
    if direct.exists():
        return direct.resolve()
    candidate = (project_root / raw_path).resolve()
    if candidate.exists():
        return candidate
    normalized = raw_path.replace("/", "\\")
    markers = (
        ("C_AGI\\state\\", project_root / "VL_Dev Folder" / "C_AGI" / "state"),
        ("AG_EX\\state\\", project_root / "VL_Dev Folder" / "AG_EX" / "state"),
    )
    for marker, base in markers:
        if marker in normalized:
            suffix = normalized.split(marker, 1)[1]
            repaired = base / Path(suffix)
            if repaired.exists():
                return repaired.resolve()
    return None


def freshness_state(path: Path | None, *, now: float | None = None, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> Mapping[str, Any]:
    # Math: live freshness is F(p,t)=exists(p) and t-mtime(p)<=ttl; missing
    # evidence maps to an explicit stale vector.
    if path is None or not path.exists():
        return {"fresh": False, "status": "missing", "age_seconds": None, "ttl_seconds": int(ttl_seconds)}
    active_now = float(time.time() if now is None else now)
    age = max(0.0, active_now - path.stat().st_mtime)
    return {
        "fresh": bool(age <= int(ttl_seconds)),
        "status": "fresh" if age <= int(ttl_seconds) else "stale",
        "age_seconds": int(age),
        "ttl_seconds": int(ttl_seconds),
    }


def status_projection(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    # Math: heterogeneous proof summaries are projected to one status vector
    # (status, failed_count, passed_count) for claim classification.
    status = str(payload.get("status", "unknown")).lower()
    failed = int(payload.get("failed_count", payload.get("failed_call_count", 0)) or 0)
    passed = int(payload.get("passed_count", payload.get("passed_call_count", payload.get("targets_met", 0))) or 0)
    if not passed and status in {"passed", "modeled", "ok", "ready"} and failed == 0:
        passed = 1
    return {"status": status, "failed_count": failed, "passed_count": passed}


def claim_class_for_evidence(*, exists: bool, fresh: bool, payload: Mapping[str, Any], route_kind: str = "proof") -> str:
    # Math: claim class is a decision function over existence, freshness, and
    # normalized proof status; it never promotes stale or missing evidence.
    if not exists:
        return "stale_evidence"
    status = status_projection(payload)
    if "block" in status["status"] or status["failed_count"] > 0:
        return "blocked"
    if not fresh:
        return "stale_evidence"
    if route_kind == "market":
        return "market_ready"
    return "exact_verified"


def _load_distribution_manifests(
    distribution_dir: Path,
    *,
    project_root: Path,
    tracked_refs: frozenset[str],
) -> dict[str, Mapping[str, Any]]:
    # Math: selected distribution JSON files form the public descriptor basis D.
    manifests: dict[str, Mapping[str, Any]] = {}
    for name in (
        "agent_product_manifest.json",
        "agent_market_deployment_packet.json",
        "funding_proof_manifest.json",
        "agent_goal_manifest.json",
    ):
        path = distribution_dir / name
        if path.exists() and tracked_or_no_membrane(path, project_root, tracked_refs):
            manifests[name] = read_json(path)
    return manifests


def _path_strings(value: Any) -> tuple[str, ...]:
    # Math: path discovery maps a JSON tree to the finite set of string leaves
    # that name proof/artifact coordinates.
    found: list[str] = []
    if isinstance(value, Mapping):
        for item in value.values():
            found.extend(_path_strings(item))
    elif isinstance(value, (list, tuple)):
        for item in value:
            found.extend(_path_strings(item))
    elif isinstance(value, str):
        text = value.strip()
        if text.endswith((".json", ".jsonl", ".md")) and not text.startswith(("http://", "https://")):
            found.append(text)
    return tuple(dict.fromkeys(found))


def collect_proof_rows(
    project_root: Path,
    manifests: Mapping[str, Mapping[str, Any]],
    *,
    ttl_seconds: int,
    tracked_refs: frozenset[str] = frozenset(),
) -> tuple[Mapping[str, Any], ...]:
    # Math: proof rows are the finite relation R_proof=(name,path,digest,class)
    # induced by manifest-referenced local proof coordinates.
    rows: list[Mapping[str, Any]] = []
    candidate_paths: list[str] = []
    for manifest in manifests.values():
        candidate_paths.extend(_path_strings(manifest))
    receipt_dir = project_root / DEFAULT_OUTPUT / "receipts"
    for receipt_path in sorted(receipt_dir.glob("*.json")):
        if tracked_or_no_membrane(receipt_path, project_root, tracked_refs):
            candidate_paths.append(public_relpath(receipt_path, project_root))
    for raw in sorted(dict.fromkeys(candidate_paths)):
        if not (".benchmarks" in raw or "proof" in raw.lower() or "summary" in raw.lower() or "distribution" in raw):
            continue
        resolved = resolve_manifest_path(raw, project_root)
        fresh = freshness_state(resolved, ttl_seconds=ttl_seconds)
        payload = read_json(resolved) if resolved and resolved.exists() and resolved.suffix.lower() == ".json" else {}
        exists = bool(resolved and resolved.exists())
        rel = public_relpath(resolved, project_root) if resolved else raw.replace("\\", "/")
        row_payload = {
            "source_ref": rel,
            "exists": exists,
            "file_digest": file_digest(resolved) if exists else "",
            "freshness": fresh,
            "status": status_projection(payload) if payload else {"status": "missing" if not exists else "present", "failed_count": 0, "passed_count": int(exists)},
            "claim_class": claim_class_for_evidence(exists=exists, fresh=bool(fresh.get("fresh")), payload=payload),
        }
        rows.append({**row_payload, "proof_id": "proof_" + digest_payload(row_payload, size=12)})
    return tuple(rows)


def collect_artifact_rows(
    project_root: Path,
    distribution_dir: Path,
    *,
    ttl_seconds: int,
    tracked_refs: frozenset[str] = frozenset(),
) -> tuple[Mapping[str, Any], ...]:
    # Math: artifact rows are the finite relation R_artifact over distribution
    # manifests and C_AGI manifest rows with raw-byte digests when available.
    rows: list[Mapping[str, Any]] = []
    sources = [
        ("distribution_manifest", path)
        for path in sorted(distribution_dir.glob("*.json"))
        if path.name not in {"virtual_layer_public_endpoint_model.json"}
        and tracked_or_no_membrane(path, project_root, tracked_refs)
    ]
    receipt_dir = project_root / DEFAULT_OUTPUT / "receipts"
    sources.extend(
        ("cell0_public_receipt", path)
        for path in sorted(receipt_dir.glob("*.json"))
        if tracked_or_no_membrane(path, project_root, tracked_refs)
    )
    cagi_state = project_root / "VL_Dev Folder" / "C_AGI" / "state"
    for manifest_name in (
        "dataset_acquisition_manifest.jsonl",
        "dataset_shape_compression_manifest.jsonl",
        "agent_surface_manifest.jsonl",
    ):
        for row in read_jsonl(cagi_state / manifest_name):
            resolved = resolve_manifest_path(str(row.get("path", "")), project_root)
            if resolved and tracked_or_no_membrane(resolved, project_root, tracked_refs):
                sources.append((manifest_name.removesuffix("_manifest.jsonl"), resolved))
    seen: set[str] = set()
    for kind, path in sources:
        resolved = path.resolve()
        key = str(resolved).lower()
        if key in seen or not resolved.exists():
            continue
        seen.add(key)
        payload = read_json(resolved) if resolved.suffix.lower() == ".json" else {}
        fresh = freshness_state(resolved, ttl_seconds=ttl_seconds)
        row_payload = {
            "artifact_kind": kind,
            "source_ref": public_relpath(resolved, project_root),
            "file_digest": file_digest(resolved),
            "schema": payload.get("schema", ""),
            "public_preview": artifact_public_preview(payload, artifact_kind=kind),
            "freshness": fresh,
            "claim_class": "proof_bearing_artifact" if kind == "distribution_manifest" else claim_class_for_evidence(
                exists=True,
                fresh=bool(fresh.get("fresh")),
                payload={"status": "passed", "failed_count": 0, "passed_count": 1},
            ),
        }
        rows.append({**row_payload, "artifact_id": str(payload.get("artifact_id") or "artifact_" + digest_payload(row_payload, size=12))})
    return tuple(rows)


def build_proof_index(proofs: Sequence[Mapping[str, Any]], *, generated_at: str) -> Mapping[str, Any]:
    # Math: proof index I_p is a digest-bound finite set of proof rows.
    payload = {
        "schema": PROOF_INDEX_SCHEMA,
        "generated_at": generated_at,
        "proof_count": len(proofs),
        "verified_count": sum(1 for row in proofs if row.get("claim_class") == "exact_verified"),
        "stale_or_blocked_count": sum(1 for row in proofs if row.get("claim_class") in {"stale_evidence", "blocked"}),
        "proofs": list(jsonable(proofs)),
    }
    return {**payload, "index_digest": digest_payload(payload, size=32)}


def build_artifact_index(artifacts: Sequence[Mapping[str, Any]], *, generated_at: str) -> Mapping[str, Any]:
    # Math: artifact index I_a is the content-addressed inventory seen by other
    # cells before any unlock or payment membrane is used.
    payload = {
        "schema": ARTIFACT_INDEX_SCHEMA,
        "generated_at": generated_at,
        "artifact_count": len(artifacts),
        "artifacts": list(jsonable(artifacts)),
    }
    return {**payload, "index_digest": digest_payload(payload, size=32)}


def capability_atlas_artifact_row(capability_atlas: Mapping[str, Any]) -> Mapping[str, Any]:
    # Math: the atlas artifact row folds a global source/capability projection
    # into the artifact relation using descriptor digest instead of file bytes.
    row_payload = {
        "artifact_kind": "system_capability_atlas",
        "source_ref": "/system/capability_atlas.json",
        "schema": capability_atlas.get("schema", ""),
        "descriptor_digest": capability_atlas.get("atlas_digest", ""),
        "source_surface_count": capability_atlas.get("source_surface_count", 0),
        "runtime_capability_count": (
            capability_atlas.get("runtime_capabilities", {})
            if isinstance(capability_atlas.get("runtime_capabilities"), Mapping)
            else {}
        ).get("capability_count", 0),
        "claim_class": "proof_bearing_artifact",
    }
    return {**row_payload, "artifact_id": "system_capability_atlas"}


def continuity_architecture_artifact_row(continuity_architecture: Mapping[str, Any]) -> Mapping[str, Any]:
    # Math: the continuity graph is a public architecture coordinate whose
    # descriptor digest binds nodes, edges, proof gates, and source supports.
    row_payload = {
        "artifact_kind": "agent_continuity_architecture",
        "source_ref": "/system/agent_continuity_architecture.json",
        "schema": continuity_architecture.get("schema", ""),
        "descriptor_digest": continuity_architecture.get("architecture_digest", ""),
        "node_count": continuity_architecture.get("node_count", 0),
        "edge_count": continuity_architecture.get("edge_count", 0),
        "claim_class": "proof_bearing_artifact",
    }
    return {**row_payload, "artifact_id": "agent_continuity_architecture"}


def build_agent_card(
    *,
    service_manifest: Mapping[str, Any],
    proof_index: Mapping[str, Any],
    artifact_index: Mapping[str, Any],
    capability_atlas: Mapping[str, Any],
    continuity_architecture: Mapping[str, Any],
    generated_at: str,
) -> Mapping[str, Any]:
    # Math: the agent card is the cell descriptor A=(identity, policies,
    # capability refs, proof refs), with identity digest computed from A.
    product = service_manifest.get("product", {}) if isinstance(service_manifest.get("product"), Mapping) else {}
    distribution = service_manifest.get("distribution", {}) if isinstance(service_manifest.get("distribution"), Mapping) else {}
    payload = {
        "schema": AGENT_CARD_SCHEMA,
        "cell_id": "cell0_" + digest_payload({"service": "Intelligent Emulation", "alias": "The Virtual Layer"}, size=10),
        "name": "Intelligent Emulation Cell-0",
        "alias": "The Virtual Layer",
        "generated_at": generated_at,
        "purpose": "public-safe proof-bearing transform and compute signaling membrane",
        "primary_value": product.get("primary_value", "deterministic receipt-backed emulated compute for agents"),
        "human_ui_required": False,
        "interfaces": {
            "proofs": "/proofs/index.json",
            "artifacts": "/artifacts/index.json",
            "feed": "/feed.json",
            "cells": "/cells.json",
            "capability_atlas": "/system/capability_atlas.json",
            "agent_continuity_architecture": "/system/agent_continuity_architecture.json",
            "mcp": "/.well-known/mcp.json",
            "openapi": distribution.get("agent_contract", "/openapi.json"),
        },
        "capabilities": [
            "receipt_backed_compute",
            "proof_bearing_artifact_index",
            "public_system_capability_atlas",
            "continuous_agent_architecture_graph",
            "public_dataset_shape_artifact_preview",
            "x402_unlock_metadata_when_live",
        ],
        "proof_policy": {
            "acceptance_rule": "trust only rows with explicit claim_class and verified digest fields",
            "proof_index_digest": proof_index.get("index_digest", ""),
            "artifact_index_digest": artifact_index.get("index_digest", ""),
            "capability_atlas_digest": capability_atlas.get("atlas_digest", ""),
            "agent_continuity_architecture_digest": continuity_architecture.get("architecture_digest", ""),
        },
        "non_claims": [
            "Cell-0 does not claim live economic closure until external value receipt changes future policy.",
            "Cell-0 does not publish secrets, bearer tokens, local key files, or private local paths.",
            "Stale or missing proof evidence remains marked stale_evidence or blocked.",
        ],
    }
    return {**payload, "descriptor_digest": digest_payload(payload, size=32)}


def build_mcp_card(*, agent_card: Mapping[str, Any], service_manifest: Mapping[str, Any], generated_at: str) -> Mapping[str, Any]:
    # Math: MCP card projects the cell descriptor into a tool-discovery vector
    # T so agents can inspect capabilities without natural-language parsing.
    distribution = service_manifest.get("distribution", {}) if isinstance(service_manifest.get("distribution"), Mapping) else {}
    tools = [
        {
            "name": "cell0__read_agent_card",
            "description": "Return Cell-0 identity, policy, and descriptor digest.",
            "input_schema": {"type": "object", "properties": {}},
            "output_ref": "/.well-known/agent.json",
        },
        {
            "name": "cell0__read_proof_index",
            "description": "Return public proof rows with claim classes and digests.",
            "input_schema": {"type": "object", "properties": {}},
            "output_ref": "/proofs/index.json",
        },
        {
            "name": "cell0__read_artifact_index",
            "description": "Return public proof-bearing artifact inventory.",
            "input_schema": {"type": "object", "properties": {}},
            "output_ref": "/artifacts/index.json",
        },
        {
            "name": "cell0__read_system_capability_atlas",
            "description": "Return the public-safe source, symbol, subsystem, and runtime capability atlas.",
            "input_schema": {"type": "object", "properties": {}},
            "output_ref": "/system/capability_atlas.json",
        },
        {
            "name": "cell0__read_agent_continuity_architecture",
            "description": "Return the public-safe RAI/Living Atlas/ByteModel/procedural/x402 continuity graph.",
            "input_schema": {"type": "object", "properties": {}},
            "output_ref": "/system/agent_continuity_architecture.json",
        },
    ]
    payload = {
        "schema": MCP_CARD_SCHEMA,
        "generated_at": generated_at,
        "cell_id": agent_card.get("cell_id", ""),
        "transport": "static_json_descriptors",
        "tools": tools,
        "upstream_mcp_server": distribution.get("mcp_server_path", ""),
        "upstream_x402_manifest_tool": distribution.get("mcp_x402_manifest_tool", ""),
    }
    return {**payload, "descriptor_digest": digest_payload(payload, size=32)}


def build_feed(
    *,
    agent_card: Mapping[str, Any],
    proof_index: Mapping[str, Any],
    artifact_index: Mapping[str, Any],
    capability_atlas: Mapping[str, Any],
    continuity_architecture: Mapping[str, Any],
    generated_at: str,
) -> Mapping[str, Any]:
    # Math: feed events are ordered pulse coordinates e_i over the cell state;
    # each event digest binds its type and payload.
    events: list[Mapping[str, Any]] = []
    base_events = (
        ("cell_descriptor_generated", {"cell_id": agent_card.get("cell_id", ""), "descriptor_digest": agent_card.get("descriptor_digest", "")}),
        ("proof_index_generated", {"index_digest": proof_index.get("index_digest", ""), "proof_count": proof_index.get("proof_count", 0)}),
        ("artifact_index_generated", {"index_digest": artifact_index.get("index_digest", ""), "artifact_count": artifact_index.get("artifact_count", 0)}),
        ("capability_atlas_generated", {"atlas_digest": capability_atlas.get("atlas_digest", ""), "source_surface_count": capability_atlas.get("source_surface_count", 0)}),
        (
            "agent_continuity_architecture_generated",
            {
                "architecture_digest": continuity_architecture.get("architecture_digest", ""),
                "node_count": continuity_architecture.get("node_count", 0),
                "edge_count": continuity_architecture.get("edge_count", 0),
            },
        ),
    )
    for event_type, payload in base_events:
        event = {"type": event_type, "created_at": generated_at, "payload": payload}
        events.append({**event, "event_digest": digest_payload(event, size=16)})
    feed = {"schema": FEED_SCHEMA, "generated_at": generated_at, "events": events}
    return {**feed, "feed_digest": digest_payload(feed, size=32)}


def build_cells(agent_card: Mapping[str, Any], *, continuity_architecture: Mapping[str, Any], generated_at: str) -> Mapping[str, Any]:
    # Math: cells.json is the one-node ecology graph seed; later cells become
    # additional nodes connected by proof, use, payment, and fork edges.
    cell_id = agent_card.get("cell_id", "")
    cell = {
        "cell_id": cell_id,
        "agent_card": "/.well-known/agent.json",
        "proofs": "/proofs/index.json",
        "artifacts": "/artifacts/index.json",
        "capability_atlas": "/system/capability_atlas.json",
        "agent_continuity_architecture": "/system/agent_continuity_architecture.json",
        "feed": "/feed.json",
        "claim_class": "proof_bearing_artifact",
    }
    edges = [
        {
            "from": cell_id,
            "to": "agent_continuity_architecture",
            "relation": "publishes",
            "descriptor_digest": continuity_architecture.get("architecture_digest", ""),
        }
    ]
    payload = {"schema": CELLS_SCHEMA, "generated_at": generated_at, "cells": [cell], "edges": edges}
    return {**payload, "graph_digest": digest_payload(payload, size=32)}


def write_json(path: Path, payload: Mapping[str, Any]) -> None:
    # Math: W(path,x)=pretty_json(J(x)) materializes one descriptor coordinate
    # for static hosting and digest re-reading.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(payload), indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")


@dataclass(frozen=True)
class CellSurface:
    """Complete emitted Cell-0 surface."""

    agent_card: Mapping[str, Any]
    mcp_card: Mapping[str, Any]
    proof_index: Mapping[str, Any]
    artifact_index: Mapping[str, Any]
    capability_atlas: Mapping[str, Any]
    continuity_architecture: Mapping[str, Any]
    feed: Mapping[str, Any]
    cells: Mapping[str, Any]
    output_paths: Mapping[str, str]
    generated_at: str = field(default_factory=utc_now)

    def summary(self) -> Mapping[str, Any]:
        # Math: summary is the product coordinate of all emitted descriptor
        # digests, suitable for CI and human handoff.
        public_refs = {
            "agent_card": "/.well-known/agent.json",
            "mcp_card": "/.well-known/mcp.json",
            "proof_index": "/proofs/index.json",
            "artifact_index": "/artifacts/index.json",
            "capability_atlas": "/system/capability_atlas.json",
            "agent_continuity_architecture": "/system/agent_continuity_architecture.json",
            "feed": "/feed.json",
            "cells": "/cells.json",
        }
        payload = {
            "schema": SCHEMA,
            "generated_at": self.generated_at,
            "agent_descriptor_digest": self.agent_card.get("descriptor_digest", ""),
            "mcp_descriptor_digest": self.mcp_card.get("descriptor_digest", ""),
            "proof_index_digest": self.proof_index.get("index_digest", ""),
            "artifact_index_digest": self.artifact_index.get("index_digest", ""),
            "capability_atlas_digest": self.capability_atlas.get("atlas_digest", ""),
            "agent_continuity_architecture_digest": self.continuity_architecture.get("architecture_digest", ""),
            "feed_digest": self.feed.get("feed_digest", ""),
            "cells_graph_digest": self.cells.get("graph_digest", ""),
            "public_refs": public_refs,
            "proof_count": self.proof_index.get("proof_count", 0),
            "artifact_count": self.artifact_index.get("artifact_count", 0),
            "source_surface_count": self.capability_atlas.get("source_surface_count", 0),
            "runtime_capability_count": (
                self.capability_atlas.get("runtime_capabilities", {})
                if isinstance(self.capability_atlas.get("runtime_capabilities"), Mapping)
                else {}
            ).get("capability_count", 0),
        }
        return {**payload, "surface_digest": digest_payload(payload, size=32)}


class CellSurfaceBuilder:
    """Build the static Cell-0 membrane from local proof/artifact evidence."""

    def __init__(
        self,
        workspace: str | Path,
        *,
        output_root: str | Path | None = None,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ) -> None:
        # Math: builder state is B=(project_root, distribution_dir, output_root,
        # ttl), the finite context for the public projection pi_public.
        self.project_root = project_root_from_workspace(workspace)
        self.a_infra = self.project_root / "A_Infra"
        self.distribution_dir = self.a_infra / "distribution"
        self.output_root = (self.project_root / (output_root or DEFAULT_OUTPUT)).resolve()
        self.ttl_seconds = int(ttl_seconds)

    def build(self) -> CellSurface:
        # Math: build composes evidence collection, public projection, digest
        # indexing, and cell graph construction into one pure descriptor state.
        generated_at = utc_now()
        tracked_refs = tracked_relpaths(self.project_root)
        manifests = _load_distribution_manifests(
            self.distribution_dir,
            project_root=self.project_root,
            tracked_refs=tracked_refs,
        )
        service_manifest = manifests.get("agent_product_manifest.json", {})
        proofs = collect_proof_rows(
            self.project_root,
            manifests,
            ttl_seconds=self.ttl_seconds,
            tracked_refs=tracked_refs,
        )
        capability_atlas = build_system_capability_atlas(self.project_root)
        continuity_architecture = build_agent_continuity_architecture(self.project_root)
        artifacts = (
            *collect_artifact_rows(
                self.project_root,
                self.distribution_dir,
                ttl_seconds=self.ttl_seconds,
                tracked_refs=tracked_refs,
            ),
            capability_atlas_artifact_row(capability_atlas),
            continuity_architecture_artifact_row(continuity_architecture),
        )
        proof_index = build_proof_index(proofs, generated_at=generated_at)
        artifact_index = build_artifact_index(artifacts, generated_at=generated_at)
        agent_card = build_agent_card(
            service_manifest=service_manifest,
            proof_index=proof_index,
            artifact_index=artifact_index,
            capability_atlas=capability_atlas,
            continuity_architecture=continuity_architecture,
            generated_at=generated_at,
        )
        mcp_card = build_mcp_card(agent_card=agent_card, service_manifest=service_manifest, generated_at=generated_at)
        feed = build_feed(
            agent_card=agent_card,
            proof_index=proof_index,
            artifact_index=artifact_index,
            capability_atlas=capability_atlas,
            continuity_architecture=continuity_architecture,
            generated_at=generated_at,
        )
        cells = build_cells(agent_card, continuity_architecture=continuity_architecture, generated_at=generated_at)
        paths = {
            "agent_card": str(self.output_root / ".well-known" / "agent.json"),
            "mcp_card": str(self.output_root / ".well-known" / "mcp.json"),
            "proof_index": str(self.output_root / "proofs" / "index.json"),
            "artifact_index": str(self.output_root / "artifacts" / "index.json"),
            "capability_atlas": str(self.output_root / "system" / "capability_atlas.json"),
            "agent_continuity_architecture": str(self.output_root / "system" / "agent_continuity_architecture.json"),
            "feed": str(self.output_root / "feed.json"),
            "cells": str(self.output_root / "cells.json"),
            "summary": str(self.output_root / "cell_surface_summary.json"),
        }
        return CellSurface(
            agent_card=agent_card,
            mcp_card=mcp_card,
            proof_index=proof_index,
            artifact_index=artifact_index,
            capability_atlas=capability_atlas,
            continuity_architecture=continuity_architecture,
            feed=feed,
            cells=cells,
            output_paths=paths,
            generated_at=generated_at,
        )

    def write(self, surface: CellSurface) -> Mapping[str, str]:
        # Math: write materializes each descriptor coordinate and the aggregate
        # summary at its deterministic public path.
        paths = {key: Path(value) for key, value in surface.output_paths.items()}
        write_json(paths["agent_card"], surface.agent_card)
        write_json(paths["mcp_card"], surface.mcp_card)
        write_json(paths["proof_index"], surface.proof_index)
        write_json(paths["artifact_index"], surface.artifact_index)
        write_json(paths["capability_atlas"], surface.capability_atlas)
        write_json(paths["agent_continuity_architecture"], surface.continuity_architecture)
        write_json(paths["feed"], surface.feed)
        write_json(paths["cells"], surface.cells)
        write_json(paths["summary"], surface.summary())
        return {key: str(path) for key, path in paths.items()}

    def build_and_write(self) -> CellSurface:
        # Math: build_and_write is the state transition S_local -> S_public
        # where all public files are digest-addressed projections of local state.
        surface = self.build()
        self.write(surface)
        return surface


def build_cell_surface(
    workspace: str | Path,
    *,
    output_root: str | Path | None = None,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
) -> CellSurface:
    # Math: public helper is the function f(workspace, output, ttl)=CellSurface.
    return CellSurfaceBuilder(workspace, output_root=output_root, ttl_seconds=ttl_seconds).build_and_write()


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI maps finite argv into one generated public surface and returns
    # 0 iff descriptor materialization succeeds.
    parser = argparse.ArgumentParser(description="Generate the Cell-0 public signaling surface.")
    parser.add_argument("--workspace", default=".", help="Project root or A_Infra directory.")
    parser.add_argument("--output-root", default="", help="Output root for public Cell-0 JSON descriptors.")
    parser.add_argument("--ttl-seconds", type=int, default=DEFAULT_TTL_SECONDS, help="Freshness TTL for live proof claims.")
    args = parser.parse_args(argv)
    surface = build_cell_surface(
        args.workspace,
        output_root=args.output_root or None,
        ttl_seconds=int(args.ttl_seconds),
    )
    print(json.dumps(jsonable(surface.summary()), indent=2, sort_keys=True, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
