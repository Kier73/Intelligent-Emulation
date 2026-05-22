"""
CP7 — Internet-scale translation (experimental, explicitly gated).

This is not an autonomous web crawler. It is a **receipted gate** that:
- ingests **declared** local byte corpora (manifest + span files; HTTP fetch is out of scope),
- enforces a **scarcity budget** on bytes and span count,
- runs **consensus** between model-trusted and reference-only routing where applicable,
- records **external verifier** attestations (pluggable; default symmetric stub).

Enable with ``RAI_CP7_EXPERIMENTAL=1`` and optionally require readiness with
``RAI_CP7_REQUIRED=1`` (then missing/invalid corpus blocks the suite).
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from rai.byte_codec import LANE, ROW_BYTES, pad_lane, parse_training_row
from rai.registry import Registry
from rai.router import emulate


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _blake2b16_hex(data: bytes) -> str:
    return hashlib.blake2b(data, digest_size=16).hexdigest()


@dataclass(frozen=True)
class CP7ScarcityBudget:
    """Upper bounds so CP7 cannot exhaust host RAM on accidental huge corpora."""

    max_spans: int = 16
    max_total_bytes: int = 1 << 20  # 1 MiB


@dataclass(frozen=True)
class ConsensusParams:
    """Multi-observation consensus: outputs must agree; optional model-lane pressure."""

    require_model_lane: bool = False
    min_model_agreement_rate: float = 0.0


@runtime_checkable
class ExternalVerifier(Protocol):
    """Third-party or HSM-backed attestation hook (stub allowed for development)."""

    def attest(
        self,
        *,
        span_id: str,
        content_sha256: str,
        encoding: str,
        consensus_digest: str,
        row_stats: dict[str, Any],
    ) -> dict[str, Any]:
        ...


@dataclass
class SymmetricStubVerifier:
    """Development verifier: records symmetric digest only (not a security boundary)."""

    verifier_id: str = "symmetric_stub_v1"

    def attest(
        self,
        *,
        span_id: str,
        content_sha256: str,
        encoding: str,
        consensus_digest: str,
        row_stats: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "schema": "rai.cp7.attestation.v1",
            "verifier_id": self.verifier_id,
            "span_id": span_id,
            "content_sha256": content_sha256,
            "encoding": encoding,
            "consensus_digest": consensus_digest,
            "verified": True,
            "note": "stub — replace with real external verifier for production receipts",
        }


def _op_id_for_index(reg: Registry, op_index: int) -> str:
    for op in reg:
        if op.index == op_index:
            return op.op_id
    raise ValueError(f"unknown op_index {op_index}")


def _verify_training_rows_span(
    reg: Registry,
    table: Any,
    data: bytes,
    *,
    consensus: ConsensusParams,
) -> dict[str, Any]:
    """Corpus bytes are concatenated ROW_BYTES training rows (same framing as shards)."""
    if len(data) % ROW_BYTES != 0:
        return {"ok": False, "reason": "byte_len not multiple of ROW_BYTES", "row_bytes": ROW_BYTES}
    n = len(data) // ROW_BYTES
    mismatches = 0
    model_hits = 0
    checked = 0
    for i in range(n):
        row = data[i * ROW_BYTES : (i + 1) * ROW_BYTES]
        op_index, sample_index, inp, expected_out = parse_training_row(row)
        op_id = _op_id_for_index(reg, op_index)
        r_model = emulate(reg, table, op_id=op_id, sample_index=sample_index, input_bytes=inp, trust_model=True)
        r_ref = emulate(reg, table, op_id=op_id, sample_index=sample_index, input_bytes=inp, trust_model=False)
        checked += 1
        if r_model.output != expected_out or r_ref.output != expected_out or r_model.output != r_ref.output:
            mismatches += 1
        if r_model.used_model and r_model.output == expected_out:
            model_hits += 1
    rate = float(model_hits) / float(checked) if checked else 0.0
    ok = mismatches == 0
    if consensus.require_model_lane and rate < consensus.min_model_agreement_rate:
        ok = False
    return {
        "ok": ok,
        "rows_verified": n,
        "mismatch_events": mismatches,
        "model_agreement_rate": rate,
        "require_model_lane": consensus.require_model_lane,
        "min_model_agreement_rate": consensus.min_model_agreement_rate,
    }


def _verify_raw_lanes_span(
    reg: Registry,
    table: Any,
    data: bytes,
    *,
    op_id: str,
    consensus: ConsensusParams,
) -> dict[str, Any]:
    """Walk 16-byte lanes with a single op_id (default identity); checks reference correctness."""
    op = reg.get(op_id)
    mismatches = 0
    model_hits = 0
    checked = 0
    for i in range(0, len(data), LANE):
        chunk = pad_lane(data[i : i + LANE])
        sample_index = min(i // LANE, 65535)
        r_model = emulate(reg, table, op_id=op_id, sample_index=sample_index, input_bytes=chunk, trust_model=True)
        r_ref = emulate(reg, table, op_id=op_id, sample_index=sample_index, input_bytes=chunk, trust_model=False)
        expected = pad_lane(op.ref(chunk))
        checked += 1
        if r_model.output != expected or r_ref.output != expected or r_model.output != r_ref.output:
            mismatches += 1
        if r_model.used_model and r_model.output == expected:
            model_hits += 1
    rate = float(model_hits) / float(checked) if checked else 0.0
    ok = mismatches == 0
    if consensus.require_model_lane and rate < consensus.min_model_agreement_rate:
        ok = False
    return {
        "ok": ok,
        "lanes_checked": checked,
        "mismatch_events": mismatches,
        "model_agreement_rate": rate,
        "op_id": op_id,
    }


def load_manifest(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("schema") != "rai.cp7.corpus_manifest.v1":
        raise ValueError("corpus manifest schema must be rai.cp7.corpus_manifest.v1")
    return raw


def run_cp7_internet_translation_gate(
    state_root: Path,
    *,
    registry: Registry,
    context_table: Any,
    budget: CP7ScarcityBudget | None = None,
    verifier: ExternalVerifier | None = None,
    experimental: bool | None = None,
) -> dict[str, Any]:
    """
    Execute CP7 when ``experimental`` is true (or ``RAI_CP7_EXPERIMENTAL=1`` when experimental is None).

    Returns a receipt dict with ``status`` in
    ``passed | failed | not_ready | skipped_experimental_off``.
    """
    state_root = Path(state_root).resolve()
    cp7_root = state_root / "cp7"
    manifest_path = cp7_root / "corpus_manifest.json"
    if experimental is True:
        exp = True
    elif experimental is False:
        exp = False
    else:
        exp = str(os.environ.get("RAI_CP7_EXPERIMENTAL", "")).strip() == "1"
    if not exp:
        return {
            "schema": "rai.checkpoint.cp7_internet_translation.v1",
            "status": "skipped_experimental_off",
            "reason": "cp7 experimental off (pass experimental=True or set RAI_CP7_EXPERIMENTAL=1)",
        }
    if not manifest_path.is_file():
        return {
            "schema": "rai.checkpoint.cp7_internet_translation.v1",
            "status": "not_ready",
            "reason": f"missing {manifest_path}",
        }

    budget = budget or CP7ScarcityBudget()
    verifier = verifier or SymmetricStubVerifier()
    try:
        manifest = load_manifest(manifest_path)
    except (json.JSONDecodeError, ValueError, OSError) as e:
        return {
            "schema": "rai.checkpoint.cp7_internet_translation.v1",
            "status": "failed",
            "reason": f"manifest_invalid: {e}",
            "passed": False,
        }

    encoding = str(manifest.get("encoding", "rai_training_rows_v1"))
    consensus = ConsensusParams(
        require_model_lane=bool(manifest.get("require_model_lane", False)),
        min_model_agreement_rate=float(manifest.get("min_model_agreement_rate", 0.0)),
    )
    raw_op = str(manifest.get("raw_lane_op_id", "identity"))
    spans_in = manifest.get("spans")
    if not isinstance(spans_in, list) or not spans_in:
        return {
            "schema": "rai.checkpoint.cp7_internet_translation.v1",
            "status": "failed",
            "reason": "manifest has no spans",
            "passed": False,
        }

    spans = spans_in[: budget.max_spans]
    span_results: list[dict[str, Any]] = []
    attestations: list[dict[str, Any]] = []
    total_bytes = 0
    all_ok = True

    for spec in spans:
        if not isinstance(spec, dict):
            all_ok = False
            span_results.append({"ok": False, "reason": "span spec not an object"})
            continue
        span_id = str(spec.get("span_id", ""))
        sha256_hex = str(spec.get("sha256_hex", "")).lower()
        byte_len = int(spec.get("byte_len", 0))
        path = cp7_root / "spans" / f"{span_id}.bin"
        if not span_id or not sha256_hex:
            all_ok = False
            span_results.append({"span_id": span_id, "ok": False, "reason": "missing span_id or sha256_hex"})
            continue
        if total_bytes + byte_len > budget.max_total_bytes:
            span_results.append(
                {
                    "span_id": span_id,
                    "ok": False,
                    "reason": "scarcity_budget_total_bytes",
                    "max_total_bytes": budget.max_total_bytes,
                }
            )
            all_ok = False
            break
        if not path.is_file():
            all_ok = False
            span_results.append({"span_id": span_id, "ok": False, "reason": f"missing span file {path}"})
            continue
        data = path.read_bytes()
        if len(data) != byte_len:
            all_ok = False
            span_results.append(
                {"span_id": span_id, "ok": False, "reason": f"byte_len mismatch want={byte_len} got={len(data)}"}
            )
            continue
        if _sha256_hex(data) != sha256_hex:
            all_ok = False
            span_results.append({"span_id": span_id, "ok": False, "reason": "sha256 mismatch"})
            continue

        total_bytes += len(data)
        if encoding == "rai_training_rows_v1":
            stats = _verify_training_rows_span(registry, context_table, data, consensus=consensus)
        elif encoding == "raw_lanes_v1":
            stats = _verify_raw_lanes_span(registry, context_table, data, op_id=raw_op, consensus=consensus)
        else:
            all_ok = False
            span_results.append({"span_id": span_id, "ok": False, "reason": f"unknown encoding {encoding}"})
            continue

        stats["span_id"] = span_id
        span_results.append(stats)
        if not stats.get("ok", False):
            all_ok = False

        digest_body = json.dumps(
            {"span_id": span_id, "sha256": sha256_hex, "encoding": encoding, "stats": stats},
            sort_keys=True,
        ).encode("utf-8")
        consensus_digest = _blake2b16_hex(digest_body)
        attestations.append(
            verifier.attest(
                span_id=span_id,
                content_sha256=sha256_hex,
                encoding=encoding,
                consensus_digest=consensus_digest,
                row_stats=dict(stats),
            )
        )

    out: dict[str, Any] = {
        "schema": "rai.checkpoint.cp7_internet_translation.v1",
        "encoding": encoding,
        "budget": {"max_spans": budget.max_spans, "max_total_bytes": budget.max_total_bytes, "bytes_used": total_bytes},
        "spans": span_results,
        "attestations": attestations,
        "passed": bool(all_ok),
        "status": "passed" if all_ok else "failed",
    }
    return out


def cp7_should_block_suite(cp7_receipt: dict[str, Any]) -> bool:
    """When RAI_CP7_REQUIRED=1, a non-passing CP7 blocks the evolution suite."""
    if str(os.environ.get("RAI_CP7_REQUIRED", "")).strip() != "1":
        return False
    st = cp7_receipt.get("status")
    if st in ("skipped_experimental_off",):
        return True
    if st == "not_ready":
        return True
    if not cp7_receipt.get("passed", False):
        return True
    return False
