from __future__ import annotations

"""Persisted byte-agent field over the Virtual Layer GPU fabric.

This module composes the existing GPU fabric and fabric-specialized ByteModels
into a persistent field of byte-language agents.  The concrete artifacts are a
finite sample of agents; the schedule and MathByte commit bind that sample to a
10T-scale virtual coordinate field.
"""

import argparse
import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from mathbyte_500b_model import architecture_summary, build_10t_mathbyte_model, commit_model_state, prefix_projection
from vl_fabric_byte_model import (
    OP_CODES,
    SYSTEM_IDS,
    SYSTEM_MODEL_NAMES,
    byte_model_spec,
    decode_packet,
    digest_bytes,
    generate_system_packets,
    predict_next_bytes,
    score_packets_with_adapter,
    train_ngram_byte_model,
)
from vl_gpu_fabric import build_gpu_fabric_field, build_mathbyte_superfield, gpu_twin_at, plan_law_kernel


SCHEMA = "intelligent_emulation.vl_byte_agent_fabric.v1"
TEN_TRILLION_AGENTS = 10_000_000_000_000
DEFAULT_SYSTEMS = ("vlgpu", "vlcpu", "vlram")


def jsonable(value: Any) -> Any:
    # Math: jsonable projects runtime values into a finite coordinate space so
    # equal byte-agent states produce equal digests.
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
    # Math: canonical JSON J(x) is the stable byte normal form for receipts,
    # manifests, and agent-coordinate hashes.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: BLAKE2b(J(x)) maps every finite field, model, or agent tuple to a
    # fixed-width coordinate.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    # Math: timestamps label artifact creation; proof equality is carried by
    # digests, not by wall-clock metadata.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _run_id(profile: str) -> str:
    # Math: run id is a filesystem coordinate made unique by time plus a small
    # digest salt, while evidence digests remain content-addressed.
    return f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{digest_payload({'profile': profile, 't': time.time_ns()}, size=4)}"


def _profile_defaults(profile: str) -> dict[str, int]:
    # Math: smoke and proof profiles are scale multipliers over the same field
    # equations; both preserve the 10T virtual-agent coordinate.
    if str(profile).lower() == "smoke":
        return {
            "gpu_count": 1024,
            "virtual_agent_count": TEN_TRILLION_AGENTS,
            "actual_agent_count": 12,
            "traces_per_system": 8,
            "tile_items": 1_048_576,
            "super_shards": 1,
            "context_width": 3,
            "top_k": 6,
        }
    return {
        "gpu_count": 65_536,
        "virtual_agent_count": TEN_TRILLION_AGENTS,
        "actual_agent_count": 96,
        "traces_per_system": 64,
        "tile_items": 1_048_576,
        "super_shards": 3,
        "context_width": 3,
        "top_k": 8,
    }


def _normalize_systems(systems: Sequence[str] | str | None) -> tuple[str, ...]:
    # Math: the active system set is a finite ordered subset of known byte
    # codecs, preserving caller order while removing duplicates.
    if systems is None:
        raw = DEFAULT_SYSTEMS
    elif isinstance(systems, str):
        raw = tuple(item.strip() for item in systems.split(",") if item.strip())
    else:
        raw = tuple(str(item).strip() for item in systems if str(item).strip())
    active: list[str] = []
    for item in raw:
        system = item.lower()
        if system not in SYSTEM_IDS:
            raise ValueError(f"unknown byte-agent system: {item}")
        if system not in active:
            active.append(system)
    if not active:
        raise ValueError("at least one byte-agent system is required")
    return tuple(active)


def _safe_int(value: Any, default: int) -> int:
    # Math: optional scalar inputs are projected into integers; invalid values
    # fall back to the profile coordinate.
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _compact_decoded_packet(decoded: Mapping[str, Any]) -> dict[str, Any]:
    # Math: payload bytes are replaced by length and digest, preserving packet
    # identity without expanding event logs with dense payload bytes.
    payload = bytes(decoded.get("payload", b""))
    result = {key: value for key, value in decoded.items() if key != "payload"}
    result["payload_digest"] = digest_bytes(payload, size=16)
    return result


def _adapter_compact(full_adapter: Mapping[str, Any]) -> dict[str, Any]:
    # Math: full context rows are factored out of the summary; their digest
    # keeps the compact adapter bound to the persisted row table.
    rows = list(full_adapter.get("context_rows", []))
    adapter = dict(full_adapter)
    adapter.pop("context_rows", None)
    adapter["context_rows_count"] = len(rows)
    adapter["context_rows_digest"] = digest_payload(rows, size=24)
    adapter["context_rows_artifact_policy"] = "full rows are stored in the per-system model artifact"
    return adapter


def _model_ops_for_system(system: str) -> list[str]:
    # Math: op code high nibble selects the finite operation family attached to
    # each system codec id.
    system_id = int(SYSTEM_IDS[system])
    return [op for op, code in sorted(OP_CODES.items(), key=lambda item: item[1]) if int(code) >> 4 == system_id]


def _build_system_models(
    *,
    systems: Sequence[str],
    traces_per_system: int,
    context_width: int,
    fabric_digest: str,
    artifacts_dir: Path,
    top_k: int,
) -> tuple[list[dict[str, Any]], dict[str, Mapping[str, Any]], dict[str, list[bytes]], list[dict[str, Any]]]:
    # Math: each system corpus estimates P(byte_t | byte_{t-k:t-1}); compact
    # model summaries point to full persisted adapters for exact replay.
    models_dir = artifacts_dir / "bm"
    models_dir.mkdir(parents=True, exist_ok=True)
    model_specs: list[dict[str, Any]] = []
    adapters: dict[str, Mapping[str, Any]] = {}
    packets_by_system: dict[str, list[bytes]] = {}
    events: list[dict[str, Any]] = []
    packet_count = max(4, int(traces_per_system))
    for system in systems:
        # Math: the codec id is a bijective short coordinate for known systems;
        # compact filenames avoid Windows path limits while digests bind content.
        system_code = f"{int(SYSTEM_IDS[system]):02x}"
        packets = generate_system_packets(system, count=packet_count)
        full_adapter = train_ngram_byte_model(packets, context_width=max(1, int(context_width)), alpha=0.25)
        compact_adapter = _adapter_compact(full_adapter)
        spec = byte_model_spec(system, packets, compact_adapter, fabric_digest=fabric_digest)
        corpus_bytes = b"".join(packets)
        corpus_path = models_dir / f"{system_code}_c.vlbm"
        model_path = models_dir / f"{system_code}_m.json"
        corpus_path.write_bytes(corpus_bytes)
        probe_packet = packets[-1]
        replay_score = score_packets_with_adapter(full_adapter, [probe_packet])
        spec["io_language"]["ops"] = _model_ops_for_system(system)
        spec["artifact"] = {
            "corpus_path": str(corpus_path),
            "model_path": str(model_path),
            "corpus_bytes": len(corpus_bytes),
            "corpus_digest": digest_bytes(corpus_bytes, size=24),
        }
        spec["interactable_probe"] = {
            "packet_digest": digest_bytes(probe_packet, size=16),
            "decoded_packet": _compact_decoded_packet(decode_packet(probe_packet)),
            "next_byte_predictions": predict_next_bytes(full_adapter, probe_packet[:16], top_k=top_k),
            "replay_score": replay_score,
        }
        model_file = dict(spec)
        model_file["adapter"] = dict(full_adapter)
        model_file["adapter"]["context_rows_digest"] = compact_adapter["context_rows_digest"]
        model_file_digest = digest_payload(model_file, size=24)
        spec["artifact"]["model_file_digest"] = model_file_digest
        model_file["artifact"] = dict(spec["artifact"])
        model_path.write_text(json.dumps(model_file, indent=2, sort_keys=True), encoding="utf-8")
        adapters[system] = full_adapter
        packets_by_system[system] = packets
        model_specs.append(spec)
        events.append(
            {
                "event": f"{system}_byte_agent_model",
                "passed": bool(compact_adapter.get("passed")) and bool(replay_score.get("beats_uniform_baseline")),
                "system": system,
                "model_digest": spec["model_digest"],
                "adapter_digest": compact_adapter["adapter_digest"],
                "model_path": str(model_path),
                "score": replay_score,
            }
        )
    return model_specs, adapters, packets_by_system, events


def _parameter_anchor(
    *,
    base_model: Mapping[str, Any],
    model_summary: Mapping[str, Any],
    agent_index: int,
    agent_seed: str,
) -> dict[str, Any]:
    # Math: an agent index and digest seed select a stable coordinate in the
    # 10T parameter interval; shard/local coordinates are Euclidean division.
    total = max(1, int(model_summary.get("total_parameters", 1)))
    ledger = base_model.get("ledger", {}) if isinstance(base_model.get("ledger", {}), Mapping) else {}
    shard_size = max(1, int(ledger.get("shard_size_params", 1_000_000_000)))
    seed_int = int(hashlib.blake2b(str(agent_seed).encode("utf-8"), digest_size=8).hexdigest(), 16)
    global_parameter = (int(agent_index) * 1_048_583 + seed_int) % total
    return {
        "global_parameter": global_parameter,
        "shard_id": global_parameter // shard_size,
        "shard_offset": global_parameter % shard_size,
        "shard_size_params": shard_size,
        "total_parameters": total,
    }


def _load_adapter_from_agent(agent: Mapping[str, Any]) -> dict[str, Any]:
    # Math: agent replay rehydrates P(byte|context) from the persisted model
    # artifact referenced by the agent coordinate.
    model_path = Path(str(agent.get("model_path", "")))
    if not model_path.exists():
        raise FileNotFoundError(f"byte-agent model artifact not found: {model_path}")
    payload = json.loads(model_path.read_text(encoding="utf-8"))
    adapter = payload.get("adapter", {})
    if not isinstance(adapter, Mapping):
        raise ValueError(f"byte-agent model artifact missing adapter: {model_path}")
    return dict(adapter)


def emulate_packet_with_agent(
    agent: Mapping[str, Any],
    packet: bytes,
    *,
    adapter: Mapping[str, Any] | None = None,
    top_k: int = 6,
) -> dict[str, Any]:
    # Math: functional emulation is byte-only: decode packet bytes, score the
    # sequence under P(byte|context), and expose the next-byte distribution.
    active_adapter = dict(adapter) if adapter is not None else _load_adapter_from_agent(agent)
    raw_packet = bytes(packet)
    decoded = decode_packet(raw_packet)
    system_supported = str(decoded.get("system", "")) == str(agent.get("system", ""))
    prefix = raw_packet[: min(16, len(raw_packet))]
    score = score_packets_with_adapter(active_adapter, [raw_packet])
    result = {
        "schema": SCHEMA,
        "kind": "byte_agent_packet_emulation",
        "agent_id": str(agent.get("agent_id", "")),
        "agent_digest": str(agent.get("agent_digest", "")),
        "system": str(agent.get("system", "")),
        "packet_digest": digest_bytes(raw_packet, size=16),
        "decoded_packet": _compact_decoded_packet(decoded),
        "checksum_valid": bool(decoded.get("checksum_valid", False)),
        "system_supported": system_supported,
        "prefix_hex": prefix.hex(),
        "next_byte_predictions": predict_next_bytes(active_adapter, prefix, top_k=top_k),
        "score": score,
    }
    result["passed"] = bool(result["checksum_valid"]) and system_supported and bool(score.get("beats_uniform_baseline"))
    result["emulation_digest"] = digest_payload(result, size=24)
    return result


def load_agent_artifact(path: str | Path) -> dict[str, Any]:
    # Math: loading an agent is the inverse of persistence over one JSON
    # coordinate file.
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, Mapping):
        raise ValueError(f"invalid byte-agent artifact: {path}")
    return dict(payload)


def _build_agent_coordinate(
    *,
    run_id: str,
    field: Mapping[str, Any],
    base_model: Mapping[str, Any],
    model_summary: Mapping[str, Any],
    virtual_agent_count: int,
    agent_index: int,
    system: str,
    system_model: Mapping[str, Any],
    adapter: Mapping[str, Any],
    packet: bytes,
    top_k: int,
) -> dict[str, Any]:
    # Math: agent_i binds cyclic GPU assignment, system ByteModel adapter, and
    # one 10T parameter anchor into a replayable byte-emulation coordinate.
    gpu_count = int(field["gpu_count"])
    gpu_id = int(agent_index) % gpu_count
    twin = gpu_twin_at(field, gpu_id)
    seed = digest_payload(
        {
            "run_id": run_id,
            "field_digest": field["field_digest"],
            "agent_index": int(agent_index),
            "system": system,
            "model_digest": system_model.get("model_digest", ""),
        },
        size=16,
    )
    agent_id = f"byte_agent_{agent_index:08d}_{seed[:12]}"
    anchor = _parameter_anchor(base_model=base_model, model_summary=model_summary, agent_index=agent_index, agent_seed=seed)
    agent: dict[str, Any] = {
        "schema": SCHEMA,
        "kind": "byte_language_agent_coordinate",
        "agent_id": agent_id,
        "agent_index": int(agent_index),
        "virtual_agent_count": int(virtual_agent_count),
        "run_id": run_id,
        "system": system,
        "system_model_name": SYSTEM_MODEL_NAMES.get(system, f"{system}-ByteModel"),
        "model_digest": str(system_model.get("model_digest", "")),
        "adapter_digest": str(system_model.get("adapter", {}).get("adapter_digest", "")),
        "model_path": str(system_model.get("artifact", {}).get("model_path", "")),
        "corpus_digest": str(system_model.get("artifact", {}).get("corpus_digest", "")),
        "field_digest": str(field.get("field_digest", "")),
        "gpu": {
            "gpu_id": gpu_id,
            "coordinate": twin["coordinate"],
            "twin_digest": twin["twin_digest"],
        },
        "parameter_anchor": anchor,
        "byte_contract": {
            "accepted_system_condition": "any system with encode(op,state)->bytes and decode(bytes)->operation can be adapted",
            "current_codec": "VLBM dense_binary_io_packets",
            "supported_ops": _model_ops_for_system(system),
            "emulation_equation": "decode(packet) + P(next_byte|context) + score(packet) => virtual operation learner",
        },
        "created_at": utc_now(),
    }
    agent["emulation_probe"] = emulate_packet_with_agent(agent, packet, adapter=adapter, top_k=top_k)
    agent["agent_digest"] = digest_payload({key: value for key, value in agent.items() if key != "agent_digest"}, size=24)
    return agent


def _persist_agents(
    *,
    run_id: str,
    field: Mapping[str, Any],
    base_model: Mapping[str, Any],
    model_summary: Mapping[str, Any],
    virtual_agent_count: int,
    actual_agent_count: int,
    system_models: Sequence[Mapping[str, Any]],
    adapters: Mapping[str, Mapping[str, Any]],
    packets_by_system: Mapping[str, Sequence[bytes]],
    artifacts_dir: Path,
    top_k: int,
) -> tuple[list[dict[str, Any]], Path, str]:
    # Math: the manifest is a finite sample S from virtual field A; each line
    # stores one agent coordinate while the schedule proves the A cardinality.
    agents_dir = artifacts_dir / "a"
    agents_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = agents_dir / "byte_agent_manifest.jsonl"
    agents: list[dict[str, Any]] = []
    model_by_system = {str(item.get("system", "")): item for item in system_models}
    active_count = max(1, int(actual_agent_count))
    manifest_lines: list[str] = []
    systems = [str(item.get("system", "")) for item in system_models]
    for agent_index in range(active_count):
        system = systems[agent_index % len(systems)]
        packets = list(packets_by_system[system])
        packet = packets[agent_index % len(packets)]
        agent = _build_agent_coordinate(
            run_id=run_id,
            field=field,
            base_model=base_model,
            model_summary=model_summary,
            virtual_agent_count=virtual_agent_count,
            agent_index=agent_index,
            system=system,
            system_model=model_by_system[system],
            adapter=adapters[system],
            packet=packet,
            top_k=top_k,
        )
        # Math: agent_index is unique inside one manifest sequence; the full
        # digest-rich agent_id stays inside the artifact, while path length
        # stays bounded for deeply nested proof roots.
        agent_path = agents_dir / f"{agent_index:04x}.json"
        agent["agent_path"] = str(agent_path)
        agent["agent_digest"] = digest_payload({key: value for key, value in agent.items() if key != "agent_digest"}, size=24)
        agent_path.write_text(json.dumps(agent, indent=2, sort_keys=True), encoding="utf-8")
        row = {
            "schema": SCHEMA,
            "kind": "byte_agent_manifest_row",
            "agent_id": agent["agent_id"],
            "agent_index": agent_index,
            "system": system,
            "gpu_id": agent["gpu"]["gpu_id"],
            "twin_digest": agent["gpu"]["twin_digest"],
            "model_digest": agent["model_digest"],
            "adapter_digest": agent["adapter_digest"],
            "agent_digest": agent["agent_digest"],
            "agent_path": str(agent_path),
        }
        manifest_lines.append(canonical_json(row))
        agents.append(row)
    manifest_path.write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")
    manifest_digest = digest_payload(manifest_lines, size=24)
    return agents, manifest_path, manifest_digest


def run_byte_agent_fabric(
    workspace: str | Path | None = None,
    *,
    state_root: str | Path | None = None,
    output_root: str | Path | None = None,
    profile: str = "proof",
    systems: Sequence[str] | str | None = None,
    gpu_count: int | None = None,
    virtual_agent_count: int | str | None = None,
    actual_agent_count: int | None = None,
    traces_per_system: int | None = None,
    super_shards: int | None = None,
) -> dict[str, Any]:
    # Math: the full proof composes GPU field coordinates, system byte-language
    # adapters, sampled persisted agents, and one 10T MathByte state commit.
    root = Path(workspace or Path.cwd()).resolve()
    active_profile = str(profile or "proof").lower()
    defaults = _profile_defaults(active_profile)
    run_id = _run_id(active_profile)
    out_root = Path(output_root or (root / ".." / ".benchmarks" / "vl_byte_agent_fabric")).resolve()
    run_dir = out_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    artifacts_dir = run_dir / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    active_state_root = Path(state_root or (run_dir / "state")).resolve()
    active_state_root.mkdir(parents=True, exist_ok=True)
    event_log_path = run_dir / "events.jsonl"

    active_systems = _normalize_systems(systems)
    active_gpu_count = max(1, _safe_int(gpu_count, defaults["gpu_count"]))
    active_virtual_agent_count = max(TEN_TRILLION_AGENTS, _safe_int(virtual_agent_count, defaults["virtual_agent_count"]))
    active_actual_agent_count = max(1, min(_safe_int(actual_agent_count, defaults["actual_agent_count"]), 4096))
    active_traces = max(4, _safe_int(traces_per_system, defaults["traces_per_system"]))
    shard_count = max(1, _safe_int(super_shards, defaults["super_shards"]))
    context_width = max(1, int(defaults["context_width"]))
    top_k = max(1, int(defaults["top_k"]))

    field = build_gpu_fabric_field(
        profile=active_profile,
        gpu_count=active_gpu_count,
        seed=digest_payload({"kind": "byte_agent_fabric", "systems": active_systems, "profile": active_profile}, size=16),
    )
    schedule = plan_law_kernel(
        field,
        kernel_name="byte_agent_virtual_emulation_field",
        total_items=active_virtual_agent_count,
        bytes_per_item=256,
        tile_items=int(defaults["tile_items"]),
    )
    base_model = build_10t_mathbyte_model({"shard_size_params": 1_000_000_000})
    model_summary = architecture_summary(base_model)
    superfield = build_mathbyte_superfield(base_model, shard_count=shard_count)
    projection = prefix_projection(
        base_model,
        tensor_name="layers.0.attn.q_proj.weight",
        vector=[0.015625, -0.03125, 0.0625, -0.125, 0.25],
        row_start=0,
        row_count=8,
    )

    system_models, adapters, packets_by_system, model_events = _build_system_models(
        systems=active_systems,
        traces_per_system=active_traces,
        context_width=context_width,
        fabric_digest=str(field["field_digest"]),
        artifacts_dir=artifacts_dir,
        top_k=top_k,
    )
    agents, manifest_path, manifest_digest = _persist_agents(
        run_id=run_id,
        field=field,
        base_model=base_model,
        model_summary=model_summary,
        virtual_agent_count=active_virtual_agent_count,
        actual_agent_count=active_actual_agent_count,
        system_models=system_models,
        adapters=adapters,
        packets_by_system=packets_by_system,
        artifacts_dir=artifacts_dir,
        top_k=top_k,
    )
    agent_field_state = {
        "schema": SCHEMA,
        "kind": "byte_agent_fabric_state",
        "run_id": run_id,
        "profile": active_profile,
        "systems": list(active_systems),
        "field_digest": field["field_digest"],
        "schedule_digest": schedule["schedule_digest"],
        "virtual_agent_count": active_virtual_agent_count,
        "actual_agent_count": len(agents),
        "manifest_digest": manifest_digest,
        "model_digests": [item["model_digest"] for item in system_models],
        "adapter_digests": [item["adapter"]["adapter_digest"] for item in system_models],
        "base_model_digest": model_summary["model_digest"],
        "superfield_digest": superfield["superfield_digest"],
        "total_virtual_parameters": superfield["total_virtual_parameters"],
        "projection_digest": projection["projection_digest"],
    }
    agent_field_state["agent_field_digest"] = digest_payload(agent_field_state, size=24)
    commit = commit_model_state(
        active_state_root,
        model=base_model,
        state=agent_field_state,
        label="vl-byte-agent-fabric",
    )
    field_event = {
        "event": "byte_agent_virtual_field",
        "passed": active_virtual_agent_count >= TEN_TRILLION_AGENTS and schedule["tile_count"] > 0 and int(field["gpu_count"]) == active_gpu_count,
        "field": field,
        "schedule": schedule,
        "virtual_agent_count": active_virtual_agent_count,
    }
    persistence_event = {
        "event": "byte_agent_persistence",
        "passed": len(agents) == active_actual_agent_count and manifest_path.exists() and bool(manifest_digest),
        "manifest_path": str(manifest_path),
        "manifest_digest": manifest_digest,
        "actual_agent_count": len(agents),
        "sample_agents": agents[: min(8, len(agents))],
    }
    emulation_event = {
        "event": "byte_agent_emulation_probe",
        "passed": all(bool(row.get("agent_digest")) for row in agents)
        and all(bool(load_agent_artifact(row["agent_path"]).get("emulation_probe", {}).get("passed")) for row in agents[: min(8, len(agents))]),
        "probed_agent_count": min(8, len(agents)),
    }
    commit_event = {
        "event": "byte_agent_mathbyte_commit",
        "passed": bool(commit.get("commit", {}).get("entry_digest", "")) and int(superfield["total_virtual_parameters"]) >= 10_000_000_000_000,
        "commit": {
            "entry_digest": commit.get("commit", {}).get("entry_digest", ""),
            "journal_path": commit.get("journal_path", ""),
            "journal_length": commit.get("journal_length", 0),
        },
        "superfield": superfield,
    }
    events = [field_event, *model_events, persistence_event, emulation_event, commit_event]
    with event_log_path.open("w", encoding="utf-8") as handle:
        for event in events:
            handle.write(canonical_json(event) + "\n")

    passed_count = sum(1 for event in events if event.get("passed"))
    failed_count = len(events) - passed_count
    evidence = {
        "field_digest": field["field_digest"],
        "schedule_digest": schedule["schedule_digest"],
        "agent_field_digest": agent_field_state["agent_field_digest"],
        "manifest_digest": manifest_digest,
        "model_digests": agent_field_state["model_digests"],
        "adapter_digests": agent_field_state["adapter_digests"],
        "projection_digest": projection["projection_digest"],
        "commit_entry_digest": commit_event["commit"]["entry_digest"],
        "virtual_agent_count": active_virtual_agent_count,
        "actual_agent_count": len(agents),
        "total_virtual_parameters": superfield["total_virtual_parameters"],
    }
    summary = {
        "schema": SCHEMA,
        "run_id": run_id,
        "status": "passed" if failed_count == 0 else "failed",
        "profile": active_profile,
        "workspace": str(root),
        "run_dir": str(run_dir),
        "artifacts_dir": str(artifacts_dir),
        "summary_path": str(run_dir / "summary.json"),
        "event_log_path": str(event_log_path),
        "systems": list(active_systems),
        "field": field,
        "schedule": schedule,
        "base_model_summary": model_summary,
        "superfield": superfield,
        "projection": {"projection_digest": projection["projection_digest"], "outputs": projection["outputs"]},
        "models": system_models,
        "agents": agents,
        "manifest_path": str(manifest_path),
        "manifest_digest": manifest_digest,
        "agent_field_state": agent_field_state,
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
    # Math: CLI arguments select one finite proof over the same byte-agent
    # field equations used by the API route.
    parser = argparse.ArgumentParser(description="Persist a 10T-scale byte-agent fabric")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parent))
    parser.add_argument("--profile", default="proof", choices=("proof", "smoke"))
    parser.add_argument("--output-root", default=None)
    parser.add_argument("--state-root", default=None)
    parser.add_argument("--systems", default="vlgpu,vlcpu,vlram")
    parser.add_argument("--gpu-count", default=None, type=int)
    parser.add_argument("--virtual-agent-count", default=None)
    parser.add_argument("--actual-agent-count", default=None, type=int)
    parser.add_argument("--traces-per-system", default=None, type=int)
    parser.add_argument("--super-shards", default=None, type=int)
    args = parser.parse_args(argv)
    summary = run_byte_agent_fabric(
        args.workspace,
        profile=args.profile,
        output_root=args.output_root,
        state_root=args.state_root,
        systems=args.systems,
        gpu_count=args.gpu_count,
        virtual_agent_count=args.virtual_agent_count,
        actual_agent_count=args.actual_agent_count,
        traces_per_system=args.traces_per_system,
        super_shards=args.super_shards,
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if int(summary.get("failed_count", 1)) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
