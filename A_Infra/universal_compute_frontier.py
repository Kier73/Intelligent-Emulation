from __future__ import annotations

"""Universal-compute frontier assessment for the Virtual Layer.

This module turns the large claim into a falsifiable ladder.  It distinguishes
universal byte representation from universal speedup, then points agents toward
the theorem classes that can replace repeated hardware work.
"""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


SCHEMA = "intelligent_emulation.universal_compute_frontier.v1"


def jsonable(value: Any) -> Any:
    # Math: all frontier claims are projected into a stable JSON coordinate so
    # agents can compare reports by digest rather than prose identity.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, set):
        return [jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, Path):
        return str(value)
    return value


def canonical_json(value: Any) -> str:
    # Math: J(x) is the canonical serialization used by the digest-addressed
    # proof and roadmap artifacts.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 24) -> str:
    # Math: BLAKE2b(J(x)) maps a frontier report to a compact evidence address.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    # Math: timestamps order reports, while report_digest carries identity.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _int_or_none(value: Any) -> int | None:
    # Math: unknown coordinates stay None; known natural coordinates are
    # normalized to integers for route predicates.
    if value is None or value == "":
        return None
    n = int(value)
    return n if n >= 0 else None


def classify_operation(payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: classification maps an operation descriptor into the strongest
    # currently known proof class; unclassified tasks remain representable but
    # do not receive a speedup claim.
    operation = str(payload.get("operation", payload.get("kind", ""))).strip().lower()
    has_affine = operation in {"affine_mod", "repeated_add_mod", "lcg"} or "multiplier" in payload or "increment" in payload
    finite_states = _int_or_none(payload.get("finite_state_count"))
    transition_known = bool(payload.get("transition_known", payload.get("transition_table") is not None))
    target_timestamp = _int_or_none(payload.get("target_timestamp", payload.get("timestamp")))
    ground_timestamp = _int_or_none(payload.get("ground_timestamp"))

    if has_affine and target_timestamp is not None:
        route = "compute.post_ground_navigate"
        theorem_class = "affine_byte_ring_post_ground"
        proof_status = "executable"
        speedup_claim = "O(t-g) sequential ticks collapse to O(log(t-g)) affine composition after ground"
    elif finite_states is not None and transition_known and target_timestamp is not None:
        route = "bitpredict.byte_trace_expand"
        theorem_class = "bounded_finite_state_cycle"
        proof_status = "executable"
        speedup_claim = "after discovering prefix mu and period lambda, x_t = x_(mu + (t-mu) mod lambda)"
    elif operation in {"linear_recurrence", "matrix_power", "rnn_linear"}:
        route = "bitpredict.byte_trace_expand"
        theorem_class = "linear_recurrence_matrix_power"
        proof_status = "executable"
        speedup_claim = "state transition A^t can be powered by repeated squaring"
    elif operation in {"linear_regression", "ridge_regression", "linear_adapter"}:
        route = "training.closed_form_adapter"
        theorem_class = "closed_form_convex_training"
        proof_status = "executable"
        speedup_claim = "convex quadratic training can be solved by linear algebra instead of gradient replay"
    else:
        route = "representation_only"
        theorem_class = "byte_canvas_universal_representation"
        proof_status = "representable_not_accelerated"
        speedup_claim = "no speedup claim without a discovered law, invariant, cycle, or bridge theorem"

    return {
        "operation": operation or "unspecified",
        "theorem_class": theorem_class,
        "proof_status": proof_status,
        "recommended_route": route,
        "speedup_claim": speedup_claim,
        "coordinates": {
            "target_timestamp": target_timestamp,
            "ground_timestamp": ground_timestamp,
            "finite_state_count": finite_states,
            "transition_known": transition_known,
        },
    }


def frontier_report(payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    # Math: the report is a finite vector of claims C_i, each labelled by proof
    # status so universal representation is never confused with universal speed.
    active = dict(payload or {})
    classification = classify_operation(active.get("operation_descriptor", active) if isinstance(active.get("operation_descriptor", active), Mapping) else active)
    report = {
        "schema": SCHEMA,
        "kind": "universal_compute_frontier_report",
        "created_at": utc_now(),
        "core_boundary": {
            "universal_representation": (
                "Any finite computation state, program, trace, or operation graph can be encoded as bytes and treated as a Virtual Layer canvas."
            ),
            "not_claimed": (
                "No system can guarantee faster execution for every possible computation; halting, irreducibility, and no-free-lunch limits remain."
            ),
            "speedup_condition": (
                "VL claims replacement only when a law, invariant, cycle, symmetry, closed form, or bridge theorem is discovered and receipt-proven."
            ),
        },
        "current_executable_classes": [
            {
                "class_id": "affine_byte_ring_post_ground",
                "capability_id": "compute.post_ground_navigate",
                "law": "f(x)=a*x+b mod m",
                "proof": "f^(t-g)(f^g(x0)) = f^t(x0)",
                "cost_change": "O(t-g) sequential ticks -> O(log(t-g)) law composition",
                "status": "implemented",
            },
            {
                "class_id": "distributed_receipt_frame",
                "capability_id": "fabric.distributed_agent_frame",
                "law": "work DAG + deterministic node score + receipt reduction",
                "proof": "parent proof binds child receipt digests and reducer output",
                "cost_change": "parallel/distributed execution when subwork is shardable",
                "status": "implemented",
            },
            {
                "class_id": "closed_form_convex_training",
                "capability_id": "training.closed_form_adapter",
                "law": "ridge linear adapter objective",
                "proof": "(X^T X + lambda I)w = X^T y gives the convex optimum",
                "cost_change": "gradient replay steps -> one normal-equation solve for this class",
                "status": "implemented",
            },
            {
                "class_id": "byte_trace_recurrence_and_cycle",
                "capability_id": "bitpredict.byte_trace_expand",
                "law": "per-lane recurrence or finite cycle over byte/word snapshots",
                "proof": "lane_t is evaluated by A^t over Z/(2^w)Z or by mu+(t-mu) mod lambda",
                "cost_change": "sequential trace replay -> law evaluation at target cycle",
                "status": "implemented",
            },
            {
                "class_id": "byte_task_runtime",
                "capability_id": "compute.byte_task_runtime",
                "law": "finite task carrier -> byte canvas -> strongest available subproof",
                "proof": "runtime digest binds byte representation, frontier label, trace proof, and optional OS/app proof",
                "cost_change": "unified byte routing for arbitrary app/task payloads",
                "status": "implemented",
            },
        ],
        "next_theorem_classes": [
            {
                "class_id": "io_aware_attention_navigation",
                "proof": "reduce memory traffic using tiled exact attention and cache-law scheduling",
                "target_capability": "training.attention_io_navigate",
            },
        ],
        "industry_baselines": [
            {
                "baseline_id": "qemu_tcg",
                "role": "multi-architecture full/user emulation and instruction-level plugin observation",
                "comparison_axis": "coverage, correctness, instrumentation granularity, and speed on law-detectable traces",
                "source": "https://www.qemu.org/docs/master/about/emulation.html",
            },
            {
                "baseline_id": "gem5",
                "role": "architecture research simulator with CPU, memory, Ruby coherence, GPU, and full-system models",
                "comparison_axis": "timing-model fidelity, extensibility, and ability to skip structurally known regions",
                "source": "https://www.gem5.org/documentation/",
            },
            {
                "baseline_id": "unicorn",
                "role": "lightweight JIT CPU emulation framework across major architectures",
                "comparison_axis": "embedding simplicity, architecture coverage, and trace-to-law extraction",
                "source": "https://github.com/unicorn-engine/unicorn",
            },
            {
                "baseline_id": "mlperf_training",
                "role": "peer-reviewed industry training benchmark suite",
                "comparison_axis": "time-to-train, accuracy target, energy, and system scale",
                "source": "https://mlcommons.org/2025/11/training-v5-1-results/",
            },
            {
                "baseline_id": "flashattention",
                "role": "IO-aware exact attention training acceleration",
                "comparison_axis": "memory traffic, exactness, wall-clock speed, and long-context scaling",
                "source": "https://arxiv.org/abs/2205.14135",
            },
            {
                "baseline_id": "pytorch_fsdp",
                "role": "parameter, gradient, and optimizer-state sharding for distributed training",
                "comparison_axis": "memory footprint, communication, and state-dict movement",
                "source": "https://docs.pytorch.org/docs/main/distributed.fsdp.fully_shard.html",
            },
            {
                "baseline_id": "megatron_lm",
                "role": "tensor/data/pipeline-style large transformer training on GPU clusters",
                "comparison_axis": "scaling efficiency, sustained FLOPS, and model-size reach",
                "source": "https://research.nvidia.com/labs/adlr/MegatronLM/",
            },
        ],
        "operation_assessment": classification,
    }
    report["report_digest"] = digest_payload({key: value for key, value in report.items() if key != "report_digest"}, size=24)
    return report


__all__ = [name for name in globals() if not name.startswith("_")]
