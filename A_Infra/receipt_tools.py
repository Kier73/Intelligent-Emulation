from __future__ import annotations

"""Receipt replay and comparison tools for agent machine memory."""

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from agent_machine_api import AgentMachineAPI, digest_payload, jsonable


SCHEMA = "intelligent_emulation.receipt_tools.v1"


def validate_receipt_digest(receipt_digest: str) -> str:
    # Math: receipt ids are hex coordinates in the proof-address space.
    digest = str(receipt_digest).strip().lower()
    if len(digest) < 4 or any(ch not in "0123456789abcdef" for ch in digest):
        raise ValueError("receipt digest must be lowercase hex")
    return digest


def receipt_path(receipt_root: str | Path, receipt_digest: str) -> Path:
    # Math: radix partitioning maps digest d to d[0:2]/d[2:4]/d.json.
    digest = validate_receipt_digest(receipt_digest)
    root = Path(receipt_root).resolve()
    return root / digest[:2] / digest[2:4] / f"{digest}.json"


def legacy_receipt_path(receipt_root: str | Path, receipt_digest: str) -> Path:
    # Math: legacy lookup preserves the previous filename projection while new
    # receipts use the compact digest-only leaf.
    digest = validate_receipt_digest(receipt_digest)
    root = Path(receipt_root).resolve()
    return root / digest[:2] / digest[2:4] / f"{digest}.agent_machine_receipt.json"


def load_receipt(receipt_root: str | Path, receipt_digest: str) -> dict[str, Any]:
    # Math: loading is the inverse of receipt_path over persisted proof memory.
    path = receipt_path(receipt_root, receipt_digest)
    if not path.exists():
        path = legacy_receipt_path(receipt_root, receipt_digest)
    if not path.exists():
        raise FileNotFoundError(f"receipt not found: {receipt_digest}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping):
        raise ValueError("receipt payload must be a JSON object")
    return dict(raw)


def replay_receipt(api: AgentMachineAPI, receipt_root: str | Path, receipt_digest: str) -> dict[str, Any]:
    # Math: replay maps original receipt R=(capability,payload,proof) through
    # the current machine C again, then compares proof coordinates.
    original = load_receipt(receipt_root, receipt_digest)
    capability_id = str(original.get("capability_id", ""))
    payload = original.get("payload", {})
    if not capability_id:
        raise ValueError("receipt missing capability_id")
    if not isinstance(payload, Mapping):
        raise ValueError("receipt payload is not replayable JSON object")
    replay = api.call(capability_id, payload)
    replay_receipt_payload = replay.get("receipt", {}) if isinstance(replay.get("receipt"), Mapping) else {}
    original_proof = original.get("proof", {}) if isinstance(original.get("proof"), Mapping) else {}
    replay_proof = replay_receipt_payload.get("proof", {}) if isinstance(replay_receipt_payload.get("proof"), Mapping) else {}
    comparison = {
        "capability_id": capability_id,
        "original_receipt_digest": original.get("receipt_digest", receipt_digest),
        "replay_receipt_digest": replay_receipt_payload.get("receipt_digest", ""),
        "same_receipt_digest": original.get("receipt_digest", receipt_digest) == replay_receipt_payload.get("receipt_digest", ""),
        "same_exact_digest": original_proof.get("exact_digest", "") == replay_proof.get("exact_digest", ""),
        "same_navigated_digest": original_proof.get("navigated_digest", "") == replay_proof.get("navigated_digest", ""),
        "original_proven": bool(original_proof.get("proven")),
        "replay_proven": bool(replay_proof.get("proven")),
    }
    comparison["replay_verified"] = bool(
        comparison["same_receipt_digest"]
        and comparison["same_exact_digest"]
        and comparison["same_navigated_digest"]
        and comparison["original_proven"]
        and comparison["replay_proven"]
    )
    return {
        "schema": SCHEMA,
        "kind": "receipt_replay",
        "status": "modeled" if comparison["replay_verified"] else "failed",
        "comparison": comparison,
        "original": jsonable(original),
        "replay": jsonable(replay),
        "replay_digest": digest_payload({"original": original, "replay_receipt": replay_receipt_payload, "comparison": comparison}),
    }


def compare_receipts(receipt_root: str | Path, receipt_digests: Sequence[str]) -> dict[str, Any]:
    # Math: comparison folds receipt set {R_i} into equivalence classes over
    # capability id, exact digest, navigated digest, proof kind, and proven bit.
    receipts = [load_receipt(receipt_root, digest) for digest in receipt_digests]
    rows: list[dict[str, Any]] = []
    for receipt in receipts:
        proof = receipt.get("proof", {}) if isinstance(receipt.get("proof"), Mapping) else {}
        rows.append(
            {
                "receipt_digest": receipt.get("receipt_digest", ""),
                "capability_id": receipt.get("capability_id", ""),
                "proof_kind": receipt.get("proof_kind", ""),
                "exact_digest": proof.get("exact_digest", ""),
                "navigated_digest": proof.get("navigated_digest", ""),
                "proven": bool(proof.get("proven")),
                "digest_match": bool(proof.get("digest_match")),
                "payload_digest": digest_payload(receipt.get("payload", {})),
            }
        )
    capability_set = sorted({str(row["capability_id"]) for row in rows})
    exact_set = sorted({str(row["exact_digest"]) for row in rows})
    navigated_set = sorted({str(row["navigated_digest"]) for row in rows})
    payload_set = sorted({str(row["payload_digest"]) for row in rows})
    equivalent = bool(
        rows
        and len(capability_set) == 1
        and len(exact_set) == 1
        and len(navigated_set) == 1
        and len(payload_set) == 1
        and all(row["proven"] and row["digest_match"] for row in rows)
    )
    result = {
        "schema": SCHEMA,
        "kind": "receipt_compare",
        "status": "modeled",
        "receipt_count": len(rows),
        "equivalent": equivalent,
        "capability_set": capability_set,
        "exact_digest_set": exact_set,
        "navigated_digest_set": navigated_set,
        "payload_digest_set": payload_set,
        "rows": rows,
    }
    result["comparison_digest"] = digest_payload(result)
    return result
