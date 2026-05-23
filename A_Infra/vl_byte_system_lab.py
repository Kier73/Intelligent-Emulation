from __future__ import annotations

"""Byte System Lab.

The lab collects byte-encodable systems, trains/reuses ByteModel adapters for
their packet languages, persists byte-agent samples over the GPU fabric, and
writes proof-bearing lab summaries for replay and extension.
"""

import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from mathbyte_500b_model import architecture_summary, build_10t_mathbyte_model, commit_model_state
from vl_byte_agent_fabric import TEN_TRILLION_AGENTS, run_byte_agent_fabric
from vl_fabric_byte_model import (
    OP_CODES,
    SYSTEM_IDS,
    SYSTEM_MODEL_NAMES,
    decode_packet,
    digest_bytes,
    generate_system_packets,
    validate_packets,
)


SCHEMA = "intelligent_emulation.vl_byte_system_lab.v1"
LAB_SYSTEMS = (
    "vlgpu",
    "vlcpu",
    "vlram",
    "network_http",
    "sqlite_page",
    "wasm_call",
    "filesystem_event",
    "process_syscall",
    "game_state_frame",
    "sensor_packet",
)

SYSTEM_USE_CASES = {
    "vlgpu": "hardware trace distillation for vector, matrix, transform, and attention-like kernels",
    "vlcpu": "CPU instruction/syscall/control-flow emulator traces for host behavior learning",
    "vlram": "memory-page, compression, copy, and cache-line transition modeling",
    "network_http": "protocol emulator for request/response logs, routing, replay, and fault injection",
    "sqlite_page": "database page surrogate for storage tests, lookup replay, and corruption studies",
    "wasm_call": "portable VM call emulator for browser/server function traces and memory invariants",
    "filesystem_event": "file sync, backup, forensic, and path-event transition modeling",
    "process_syscall": "process boundary emulator for syscall, signal, and sandbox behavior traces",
    "game_state_frame": "frame-state surrogate for simulation replay, testing, and learned game dynamics",
    "sensor_packet": "IoT/scientific sensor stream learner for alerting, compression, and anomaly probes",
}


def jsonable(value: Any) -> Any:
    # Math: JSON projection turns byte payloads and paths into finite receipt
    # coordinates so lab summaries have stable digests.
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
    # Math: canonical JSON J(x) is the deterministic byte form used for lab
    # index, event, and evidence digests.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: BLAKE2b(J(x)) maps every finite lab object into a compact address.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    # Math: wall time is label metadata; replay equality is controlled by the
    # evidence and lab digests.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _run_id(profile: str) -> str:
    # Math: run id selects a filesystem coordinate while content digests select
    # proof identity.
    return f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{digest_payload({'profile': profile, 't': time.time_ns()}, size=4)}"


def _normalize_systems(systems: Sequence[str] | str | None) -> tuple[str, ...]:
    # Math: the lab system vector is an ordered finite subset of known codecs.
    if systems is None:
        raw = LAB_SYSTEMS
    elif isinstance(systems, str):
        raw = tuple(item.strip() for item in systems.split(",") if item.strip())
    else:
        raw = tuple(str(item).strip() for item in systems if str(item).strip())
    active: list[str] = []
    for item in raw:
        system = item.lower()
        if system not in SYSTEM_IDS:
            raise ValueError(f"unknown Byte System Lab system: {item}")
        if system not in active:
            active.append(system)
    if not active:
        raise ValueError("Byte System Lab requires at least one system")
    return tuple(active)


def _ops_for_system(system: str) -> list[str]:
    # Math: op-code high nibble equals system id, so op families are recovered
    # from the finite opcode ledger without a second mapping table.
    system_id = int(SYSTEM_IDS[system])
    return [op for op, code in sorted(OP_CODES.items(), key=lambda item: item[1]) if int(code) >> 4 == system_id]


def _compact_decoded(decoded: Mapping[str, Any]) -> dict[str, Any]:
    # Math: payload bytes are summarized by length and digest to keep lab cards
    # readable while preserving equality checks.
    payload = bytes(decoded.get("payload", b""))
    result = {key: value for key, value in decoded.items() if key != "payload"}
    result["payload_digest"] = digest_bytes(payload, size=16)
    return result


def build_system_card(system: str, *, traces_per_system: int = 8) -> dict[str, Any]:
    # Math: a system card is one lab specimen: codec id, ops, checksum-valid
    # packet corpus, byte size, and inspectable first/last decoded packets.
    active_system = str(system).lower()
    packets = generate_system_packets(active_system, count=max(4, int(traces_per_system)))
    validation = validate_packets(packets)
    first = decode_packet(packets[0])
    last = decode_packet(packets[-1])
    card = {
        "schema": SCHEMA,
        "kind": "byte_system_lab_card",
        "system": active_system,
        "system_id": int(SYSTEM_IDS[active_system]),
        "model_name": SYSTEM_MODEL_NAMES.get(active_system, f"{active_system}-ByteModel"),
        "use_case": SYSTEM_USE_CASES.get(active_system, "byte-encodable system emulator"),
        "codec": {
            "packet_magic": "VLBM",
            "transport": "dense_binary_io_packets",
            "ops": _ops_for_system(active_system),
            "contract": "encode(system, op, sequence, payload) -> packet; decode(packet) -> validated operation bytes",
        },
        "corpus": validation,
        "first_packet": _compact_decoded(first),
        "last_packet": _compact_decoded(last),
        "sample_packet_digest": digest_bytes(packets[0], size=16),
    }
    card["card_digest"] = digest_payload(card, size=24)
    return card


def _profile_defaults(profile: str, system_count: int) -> dict[str, int]:
    # Math: profile defaults choose finite sample sizes; the virtual agent
    # coordinate remains at least 10T in both smoke and proof modes.
    if str(profile).lower() == "smoke":
        return {
            "gpu_count": 256,
            "actual_agent_count": max(system_count, system_count + 4),
            "traces_per_system": 8,
            "super_shards": 1,
        }
    return {
        "gpu_count": 4096,
        "actual_agent_count": max(system_count * 4, 32),
        "traces_per_system": 32,
        "super_shards": 3,
    }


def run_byte_system_lab(
    workspace: str | Path | None = None,
    *,
    state_root: str | Path | None = None,
    output_root: str | Path | None = None,
    profile: str = "proof",
    systems: Sequence[str] | str | None = None,
    gpu_count: int | None = None,
    actual_agent_count: int | None = None,
    traces_per_system: int | None = None,
    super_shards: int | None = None,
) -> dict[str, Any]:
    # Math: the lab run maps a finite system vector into cards, trained byte
    # agents, a 10T virtual schedule, and a lab state journal commit.
    root = Path(workspace or Path.cwd()).resolve()
    active_profile = str(profile or "proof").lower()
    active_systems = _normalize_systems(systems)
    defaults = _profile_defaults(active_profile, len(active_systems))
    active_gpu_count = int(gpu_count if gpu_count is not None else defaults["gpu_count"])
    active_actual_agent_count = int(actual_agent_count if actual_agent_count is not None else defaults["actual_agent_count"])
    active_traces = int(traces_per_system if traces_per_system is not None else defaults["traces_per_system"])
    active_super_shards = int(super_shards if super_shards is not None else defaults["super_shards"])

    run_id = _run_id(active_profile)
    out_root = Path(output_root or (root / ".." / ".benchmarks" / "vl_byte_system_lab")).resolve()
    run_dir = out_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    active_state_root = Path(state_root or (run_dir / "state")).resolve()
    active_state_root.mkdir(parents=True, exist_ok=True)
    event_log_path = run_dir / "events.jsonl"

    system_cards = [build_system_card(system, traces_per_system=active_traces) for system in active_systems]
    card_events = [
        {
            "event": f"{card['system']}_lab_card",
            "passed": bool(card.get("corpus", {}).get("all_checksums_valid")) and bool(card.get("codec", {}).get("ops")),
            "system": card["system"],
            "card_digest": card["card_digest"],
            "ops": card["codec"]["ops"],
        }
        for card in system_cards
    ]

    fabric_summary = run_byte_agent_fabric(
        root,
        profile="smoke" if active_profile == "smoke" else "proof",
        systems=active_systems,
        gpu_count=active_gpu_count,
        virtual_agent_count=TEN_TRILLION_AGENTS,
        actual_agent_count=active_actual_agent_count,
        traces_per_system=active_traces,
        super_shards=active_super_shards,
        output_root=run_dir / "baf",
        state_root=active_state_root / "baf",
    )

    model_by_system = {str(item.get("system", "")): item for item in fabric_summary.get("models", []) if isinstance(item, Mapping)}
    lab_index = {
        "schema": SCHEMA,
        "kind": "byte_system_lab_index",
        "run_id": run_id,
        "profile": active_profile,
        "system_count": len(active_systems),
        "systems": list(active_systems),
        "system_cards": system_cards,
        "byte_agent_fabric_summary_path": fabric_summary.get("summary_path", ""),
        "byte_agent_manifest_path": fabric_summary.get("manifest_path", ""),
        "agent_field_digest": fabric_summary.get("agent_field_state", {}).get("agent_field_digest", ""),
        "virtual_agent_count": fabric_summary.get("evidence", {}).get("virtual_agent_count", 0),
        "actual_agent_count": fabric_summary.get("evidence", {}).get("actual_agent_count", 0),
        "models": [
            {
                "system": system,
                "model_digest": model_by_system.get(system, {}).get("model_digest", ""),
                "adapter_digest": model_by_system.get(system, {}).get("adapter", {}).get("adapter_digest", ""),
                "model_path": model_by_system.get(system, {}).get("artifact", {}).get("model_path", ""),
                "bits_per_byte": model_by_system.get(system, {}).get("adapter", {}).get("trained_bits_per_byte", 0),
            }
            for system in active_systems
        ],
    }
    lab_index["lab_index_digest"] = digest_payload(lab_index, size=24)
    lab_index_path = run_dir / "byte_system_lab_index.json"
    lab_index_path.write_text(json.dumps(lab_index, indent=2, sort_keys=True), encoding="utf-8")

    base_model = build_10t_mathbyte_model({"shard_size_params": 1_000_000_000})
    model_summary = architecture_summary(base_model)
    lab_state = {
        "schema": SCHEMA,
        "kind": "byte_system_lab_state",
        "run_id": run_id,
        "profile": active_profile,
        "systems": list(active_systems),
        "lab_index_digest": lab_index["lab_index_digest"],
        "agent_field_digest": lab_index["agent_field_digest"],
        "manifest_path": str(fabric_summary.get("manifest_path", "")),
        "virtual_agent_count": lab_index["virtual_agent_count"],
        "base_model_digest": model_summary["model_digest"],
        "total_virtual_parameters": model_summary["total_parameters"],
    }
    lab_state["lab_state_digest"] = digest_payload(lab_state, size=24)
    commit = commit_model_state(
        active_state_root,
        model=base_model,
        state=lab_state,
        label="vl-byte-system-lab",
    )

    fabric_event = {
        "event": "byte_agent_fabric_run",
        "passed": int(fabric_summary.get("failed_count", 1)) == 0,
        "summary_path": fabric_summary.get("summary_path", ""),
        "agent_field_digest": lab_index["agent_field_digest"],
        "virtual_agent_count": lab_index["virtual_agent_count"],
    }
    index_event = {
        "event": "byte_system_lab_index",
        "passed": lab_index_path.exists() and len(system_cards) == len(active_systems) and bool(lab_index["lab_index_digest"]),
        "lab_index_path": str(lab_index_path),
        "lab_index_digest": lab_index["lab_index_digest"],
    }
    commit_event = {
        "event": "byte_system_lab_mathbyte_commit",
        "passed": bool(commit.get("commit", {}).get("entry_digest", "")) and int(model_summary["total_parameters"]) >= 10_000_000_000_000,
        "commit": {
            "entry_digest": commit.get("commit", {}).get("entry_digest", ""),
            "journal_path": commit.get("journal_path", ""),
            "journal_length": commit.get("journal_length", 0),
        },
    }
    events = [*card_events, fabric_event, index_event, commit_event]
    with event_log_path.open("w", encoding="utf-8") as handle:
        for event in events:
            handle.write(canonical_json(event) + "\n")

    passed_count = sum(1 for event in events if event.get("passed"))
    failed_count = len(events) - passed_count
    evidence = {
        "systems": list(active_systems),
        "card_digests": [card["card_digest"] for card in system_cards],
        "lab_index_digest": lab_index["lab_index_digest"],
        "lab_state_digest": lab_state["lab_state_digest"],
        "agent_field_digest": lab_index["agent_field_digest"],
        "byte_agent_fabric_evidence_digest": fabric_summary.get("evidence_digest", ""),
        "commit_entry_digest": commit_event["commit"]["entry_digest"],
        "virtual_agent_count": lab_index["virtual_agent_count"],
        "actual_agent_count": lab_index["actual_agent_count"],
        "total_virtual_parameters": model_summary["total_parameters"],
    }
    summary = {
        "schema": SCHEMA,
        "run_id": run_id,
        "status": "passed" if failed_count == 0 else "failed",
        "profile": active_profile,
        "workspace": str(root),
        "run_dir": str(run_dir),
        "summary_path": str(run_dir / "summary.json"),
        "event_log_path": str(event_log_path),
        "lab_index_path": str(lab_index_path),
        "systems": list(active_systems),
        "system_cards": system_cards,
        "byte_agent_fabric": {
            "summary_path": fabric_summary.get("summary_path", ""),
            "manifest_path": fabric_summary.get("manifest_path", ""),
            "agent_field_digest": lab_index["agent_field_digest"],
            "evidence_digest": fabric_summary.get("evidence_digest", ""),
            "failed_count": fabric_summary.get("failed_count", 0),
        },
        "lab_index": lab_index,
        "lab_state": lab_state,
        "commit": commit_event["commit"],
        "events": events,
        "passed_count": passed_count,
        "failed_count": failed_count,
        "evidence": evidence,
        "evidence_digest": digest_payload(evidence, size=32),
    }
    summary_text = json.dumps(summary, indent=2, sort_keys=True)
    (run_dir / "summary.json").write_text(summary_text, encoding="utf-8")
    (out_root / "latest_summary.json").write_text(summary_text, encoding="utf-8")
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI arguments select one lab run over a finite system vector.
    parser = argparse.ArgumentParser(description="Build the Byte System Lab")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parent))
    parser.add_argument("--profile", default="proof", choices=("proof", "smoke"))
    parser.add_argument("--output-root", default=None)
    parser.add_argument("--state-root", default=None)
    parser.add_argument("--systems", default=",".join(LAB_SYSTEMS))
    parser.add_argument("--gpu-count", default=None, type=int)
    parser.add_argument("--actual-agent-count", default=None, type=int)
    parser.add_argument("--traces-per-system", default=None, type=int)
    parser.add_argument("--super-shards", default=None, type=int)
    args = parser.parse_args(argv)
    summary = run_byte_system_lab(
        args.workspace,
        profile=args.profile,
        output_root=args.output_root,
        state_root=args.state_root,
        systems=args.systems,
        gpu_count=args.gpu_count,
        actual_agent_count=args.actual_agent_count,
        traces_per_system=args.traces_per_system,
        super_shards=args.super_shards,
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if int(summary.get("failed_count", 1)) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
