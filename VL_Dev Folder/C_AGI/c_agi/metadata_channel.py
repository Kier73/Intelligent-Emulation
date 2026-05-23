"""Metadata and header persistence channels for compressed C_AGI state.

The goal is to make operator continuity portable through existing Virtual
Layer channels: JSON metadata, binary headers, Channel macro packets, CPU
seeds, and GPU spatial addresses.
"""

from __future__ import annotations

import base64
import hashlib
import json
import struct
import sys
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .compression import aggregate_tokens, cluster_by_simhash, compression_pressure
from .types import TaskNode, canonical_json, jsonable, stable_id, utc_now


SCHEMA = "c_agi.metadata_channel.v1"
METADATA_CHANNEL_DIR = "metadata_channel"
METADATA_CHANNEL_MANIFEST = "metadata_channel_manifest.jsonl"
HEADER_MAGIC = b"CAGI"
HEADER_VERSION = 1
FLAG_ZLIB = 1
HEADER_STRUCT = struct.Struct("<4sHHQQQ16s")
HEADER_SIZE = HEADER_STRUCT.size


def _system_root() -> Path:
    # Math: metadata-channel binding uses the codebase root as the coordinate
    # origin, so Channel, VL CPU, and VL GPU paths are resolved consistently.
    return Path(__file__).resolve().parents[2]


def _canonical_bytes(value: Any) -> bytes:
    # Math: canonical JSON sigma(x) is the normal form before hashing and
    # compression, making equal finite datasets map to equal byte strings.
    return canonical_json(value).encode("utf-8")


def _blake_hex(value: bytes, *, digest_size: int = 32) -> str:
    # Math: BLAKE2b compresses arbitrary bytes into a fixed-width coordinate;
    # digest_size selects the address-space width.
    return hashlib.blake2b(bytes(value), digest_size=int(digest_size)).hexdigest()


def _hash64(value: Any) -> int:
    # Math: H64(sigma(x)) embeds one finite packet into a 64-bit lane used by
    # VL CPU/GPU address compilers.
    return int.from_bytes(hashlib.blake2b(_canonical_bytes(value), digest_size=8).digest(), "big")


def _row_summary(row: TaskNode | Mapping[str, Any]) -> Mapping[str, Any]:
    # Math: row projection maps live TaskNode objects and persisted mappings
    # into the same finite JSON algebra.
    if isinstance(row, TaskNode):
        return row.summary()
    return row


def _bounded_rows(rows: Sequence[Any], *, limit: int, right_edge: bool = False) -> tuple[Any, ...]:
    # Math: bounded projection selects a finite prefix or suffix of a sequence;
    # this preserves deterministic order while capping metadata payload mass.
    active_limit = max(0, int(limit))
    if active_limit == 0:
        return ()
    return tuple(rows[-active_limit:] if right_edge else rows[:active_limit])


def _status_counts(rows: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    # Math: statuses form a categorical histogram H[s] = |{row: status=s}|,
    # giving the capsule a compact evidence-tier projection.
    counts: dict[str, int] = {}
    for row in rows:
        status = str(row.get("status", "unknown"))
        counts[status] = counts.get(status, 0) + 1
    return dict(sorted(counts.items()))


def _manifest_rows(path: Path, *, limit: int = 128) -> tuple[Mapping[str, Any], ...]:
    # Math: a manifest is an append-only sequence; reading the right edge gives
    # the latest support set without scanning unrelated artifact bodies.
    if not path.exists():
        return ()
    rows: list[Mapping[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines()[-max(1, int(limit)) :]:
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(raw, Mapping):
            rows.append(raw)
    return tuple(rows)


@dataclass(frozen=True)
class MetadataHeader:
    """Fixed-width binary header for one compressed metadata capsule."""

    metadata_size: int
    raw_size: int
    compressed_size: int
    digest16: bytes
    version: int = HEADER_VERSION
    flags: int = FLAG_ZLIB

    def pack(self) -> bytes:
        # Math: header packing is a bijection from fixed-width fields into one
        # byte vector; the payload digest ties the header to the compressed body.
        return HEADER_STRUCT.pack(
            HEADER_MAGIC,
            int(self.version),
            int(self.flags),
            int(self.metadata_size),
            int(self.raw_size),
            int(self.compressed_size),
            bytes(self.digest16)[:16].ljust(16, b"\0"),
        )

    @classmethod
    def unpack(cls, data: bytes | bytearray) -> "MetadataHeader":
        # Math: unpacking is the inverse field projection from the first
        # HEADER_SIZE bytes back to the header coordinate tuple.
        if len(data) < HEADER_SIZE:
            raise ValueError("metadata capsule header is truncated")
        magic, version, flags, metadata_size, raw_size, compressed_size, digest16 = HEADER_STRUCT.unpack(bytes(data[:HEADER_SIZE]))
        if magic != HEADER_MAGIC:
            raise ValueError("metadata capsule magic mismatch")
        return cls(
            version=int(version),
            flags=int(flags),
            metadata_size=int(metadata_size),
            raw_size=int(raw_size),
            compressed_size=int(compressed_size),
            digest16=bytes(digest16),
        )

    def summary(self) -> dict[str, Any]:
        # Math: header summary exposes the binary coordinate without changing
        # its packed bytes.
        return {
            "magic": HEADER_MAGIC.decode("ascii"),
            "version": int(self.version),
            "flags": int(self.flags),
            "metadata_size": int(self.metadata_size),
            "raw_size": int(self.raw_size),
            "compressed_size": int(self.compressed_size),
            "digest16": bytes(self.digest16).hex(),
            "header_size": HEADER_SIZE,
        }


@dataclass
class MetadataChannelCapsule:
    """Compressed dataset plus metadata channels that can reopen it."""

    capsule_id: str
    dataset_digest: str
    compressed_digest: str
    raw_size: int
    compressed_size: int
    compression_ratio: float
    dataset_summary: Mapping[str, Any]
    metadata: dict[str, Any]
    compressed_payload: bytes
    codec: str = "zlib"
    schema: str = SCHEMA
    created_at: str = field(default_factory=utc_now)

    @property
    def header(self) -> MetadataHeader:
        # Math: metadata_size is computed from the final metadata block, so the
        # header remains a direct offset map over the binary capsule.
        metadata_bytes = _canonical_bytes(self.metadata)
        return MetadataHeader(
            metadata_size=len(metadata_bytes),
            raw_size=int(self.raw_size),
            compressed_size=int(self.compressed_size),
            digest16=hashlib.blake2b(self.compressed_payload, digest_size=16).digest(),
        )

    def summary(self, *, include_payload: bool = False) -> dict[str, Any]:
        # Math: the summary is the reopen vector; optional payload embedding
        # places compressed bytes directly into JSON metadata as base64.
        data = {
            "schema": self.schema,
            "capsule_id": self.capsule_id,
            "dataset_digest": self.dataset_digest,
            "compressed_digest": self.compressed_digest,
            "codec": self.codec,
            "raw_size": int(self.raw_size),
            "compressed_size": int(self.compressed_size),
            "compression_ratio": float(self.compression_ratio),
            "dataset_summary": jsonable(self.dataset_summary),
            "metadata": jsonable(self.metadata),
            "header": self.header.summary(),
            "created_at": self.created_at,
        }
        if include_payload:
            data["compressed_payload_b64"] = base64.b64encode(self.compressed_payload).decode("ascii")
        return data


class MetadataChannelPersister:
    """Build metadata/header capsules and bind them to VL substrates."""

    def __init__(self, state_root: str | Path, *, workspace: str | Path | None = None) -> None:
        # Math: state_root fixes the artifact coordinate, while workspace fixes
        # the source-ledger coordinate for relative references.
        self.state_root = Path(state_root).resolve()
        self.workspace = Path(workspace).resolve() if workspace is not None else _system_root()
        self.root = self.state_root / METADATA_CHANNEL_DIR
        self.root.mkdir(parents=True, exist_ok=True)

    def build_dataset(
        self,
        *,
        tasks: Sequence[TaskNode | Mapping[str, Any]],
        observations: Sequence[Mapping[str, Any]],
        actions: Sequence[Mapping[str, Any]],
        cycles: Sequence[Mapping[str, Any]],
        max_tasks: int = 512,
        max_observations: int = 1024,
        max_actions: int = 512,
        max_cycles: int = 256,
    ) -> Mapping[str, Any]:
        # Math: dataset construction is a lossy-but-reopenable projection D of
        # the ledgers: bounded ledger rows plus shape statistics and manifest
        # rows. The full capsule stores zlib(D), so the projection itself is the
        # dataset being compressed into metadata channels.
        task_rows = tuple(_row_summary(row) for row in _bounded_rows(tasks, limit=max_tasks, right_edge=True))
        observation_rows = _bounded_rows(observations, limit=max_observations, right_edge=True)
        action_rows = _bounded_rows(actions, limit=max_actions, right_edge=True)
        cycle_rows = _bounded_rows(cycles, limit=max_cycles, right_edge=True)
        clusters = cluster_by_simhash(observation_rows)
        cluster_anchors = []
        for cluster in clusters[:64]:
            anchor = cluster[0] if cluster else {}
            cluster_anchors.append(
                {
                    "support": len(cluster),
                    "source": str(anchor.get("source", "")),
                    "kind": str(anchor.get("kind", "")),
                    "simhash64": str(anchor.get("signature", {}).get("simhash64", "")),
                }
            )
        return {
            "schema": f"{SCHEMA}.dataset",
            "workspace": str(self.workspace),
            "ledger_counts": {
                "tasks": len(tasks),
                "observations": len(observations),
                "actions": len(actions),
                "cycles": len(cycles),
            },
            "bounded_counts": {
                "tasks": len(task_rows),
                "observations": len(observation_rows),
                "actions": len(action_rows),
                "cycles": len(cycle_rows),
            },
            "seed_basis": {
                "observation_count": len(observations),
                "action_count": len(actions),
                "cycle_count": len(cycles),
                "task_count": len(tasks),
                "action_status_counts": _status_counts(action_rows),
                "latest_action_kind": str(action_rows[-1].get("kind", "")) if action_rows else "",
                "latest_action_status": str(action_rows[-1].get("status", "")) if action_rows else "",
                "compression_pressure": compression_pressure(observation_rows),
            },
            "shape": {
                "compression_pressure": compression_pressure(observation_rows),
                "dominant_tokens": aggregate_tokens(observation_rows, limit=48),
                "cluster_count": len(clusters),
                "cluster_anchors": cluster_anchors,
            },
            "manifests": {
                "capability": list(_manifest_rows(self.state_root / "capability_manifest.jsonl")),
                "shape_laws": list(_manifest_rows(self.state_root / "shape_laws_manifest.jsonl")),
                "external_research": list(_manifest_rows(self.state_root / "external_research_manifest.jsonl")),
            },
            "ledgers": {
                "tasks": list(task_rows),
                "observations": list(observation_rows),
                "actions": list(action_rows),
                "cycles": list(cycle_rows),
            },
        }

    def _bind_vl_coordinates(self, *, capsule_id: str, dataset_digest: str, raw_size: int, compressed_size: int, counts: Mapping[str, Any]) -> dict[str, Any]:
        # Math: VL binding maps capsule identity to seed/address coordinates:
        # input_x = H64(dataset), state_id = H64(capsule), and time/depth lanes
        # carry cycle count and compressed size. CPU and GPU thus receive the
        # same dataset as navigable coordinates, not as a UI-facing artifact.
        root = _system_root()
        for path in (root / "vl_CPU Full", root / "vl_GPU Full", root):
            text = str(path)
            if path.exists() and text not in sys.path:
                sys.path.insert(0, text)
        input_x = _hash64({"dataset_digest": dataset_digest})
        state_id = _hash64({"capsule_id": capsule_id})
        cycle_count = int(counts.get("cycles", 0))
        action_count = int(counts.get("actions", 0))
        observation_count = int(counts.get("observations", 0))
        nonce = _hash64({"compressed_size": compressed_size, "raw_size": raw_size}) & ((1 << 32) - 1)
        chain = ("h2", "zl", "st", "id")
        result: dict[str, Any] = {
            "status": "heuristic",
            "input_x": f"{input_x:016x}",
            "state_id": f"{state_id:016x}",
            "chain": list(chain),
        }
        try:
            from vl_cpu_full.codonic import compile_codon_address
            from vl_cpu_full.seed import verify_seed

            cpu_address = compile_codon_address(
                chain,
                input_x=input_x,
                state_id=state_id,
                time_t=cycle_count,
                depth=compressed_size,
                flags=FLAG_ZLIB,
                nonce=nonce,
            )
            cpu_summary = cpu_address.summary()
            result["vl_cpu"] = {
                "address": cpu_summary["address"],
                "nav_seed": cpu_summary["nav_seed"],
                "seed": cpu_summary["seed"],
                "seed_hex": cpu_summary["seed"]["hex"],
                "seed_valid": bool(verify_seed(bytes.fromhex(cpu_summary["seed"]["hex"]))),
            }
            result["status"] = "bounded"
        except Exception as exc:  # pragma: no cover - optional substrate fallback
            result["vl_cpu_error"] = repr(exc)
        try:
            from vl_gpu_full.gpu_codonic import compile_spatial_codon_address

            gpu_address = compile_spatial_codon_address(
                chain,
                input_x=input_x,
                thread_index=(observation_count % 256, action_count % 256, cycle_count % 256),
                block_index=(0, 0, 0),
                state_id=state_id,
                time_t=cycle_count,
                depth=compressed_size,
                flags=FLAG_ZLIB,
                nonce=nonce,
            )
            gpu_summary = gpu_address.summary()
            result["vl_gpu"] = {
                "spatial_hash": gpu_summary["spatial_hash"],
                "thread_index": gpu_summary["thread_index"],
                "block_index": gpu_summary["block_index"],
                "base_address": gpu_summary["base"]["address"],
                "seed_hex": gpu_summary["base"]["seed"]["hex"],
                "seed_valid": bool(gpu_summary["base"]["seed"]["valid"]),
            }
        except Exception as exc:  # pragma: no cover - optional substrate fallback
            result["vl_gpu_error"] = repr(exc)
        return result

    def build_capsule(
        self,
        *,
        tasks: Sequence[TaskNode | Mapping[str, Any]],
        observations: Sequence[Mapping[str, Any]],
        actions: Sequence[Mapping[str, Any]],
        cycles: Sequence[Mapping[str, Any]],
        compression_level: int = 9,
        max_tasks: int = 512,
        max_observations: int = 1024,
        max_actions: int = 512,
        max_cycles: int = 256,
    ) -> MetadataChannelCapsule:
        # Math: capsule build computes raw bytes R = sigma(D), compressed bytes
        # C = zlib(R), and identity H(R), H(C). The pair (H(R), H(C)) proves the
        # metadata capsule is a deterministic compression of one ledger dataset.
        dataset = self.build_dataset(
            tasks=tasks,
            observations=observations,
            actions=actions,
            cycles=cycles,
            max_tasks=max_tasks,
            max_observations=max_observations,
            max_actions=max_actions,
            max_cycles=max_cycles,
        )
        raw = _canonical_bytes(dataset)
        level = min(max(int(compression_level), 0), 9)
        compressed = zlib.compress(raw, level)
        dataset_digest = _blake_hex(raw)
        compressed_digest = _blake_hex(compressed)
        capsule_id = stable_id(
            "metacapsule",
            {
                "schema": SCHEMA,
                "dataset_digest": dataset_digest,
                "compressed_digest": compressed_digest,
                "raw_size": len(raw),
                "compressed_size": len(compressed),
            },
        )
        counts = dict(dataset.get("ledger_counts", {}))
        vl_coordinates = self._bind_vl_coordinates(
            capsule_id=capsule_id,
            dataset_digest=dataset_digest,
            raw_size=len(raw),
            compressed_size=len(compressed),
            counts=counts,
        )
        dataset_summary = {
            "ledger_counts": counts,
            "bounded_counts": dataset.get("bounded_counts", {}),
            "seed_basis": dataset.get("seed_basis", {}),
            "shape": dataset.get("shape", {}),
        }
        metadata = {
            "schema": SCHEMA,
            "capsule_id": capsule_id,
            "dataset_digest": dataset_digest,
            "compressed_digest": compressed_digest,
            "codec": "zlib",
            "compression_level": level,
            "raw_size": len(raw),
            "compressed_size": len(compressed),
            "compression_ratio": float(len(compressed) / max(len(raw), 1)),
            "dataset_summary": jsonable(dataset_summary),
            "vl_coordinates": jsonable(vl_coordinates),
            "reopen": {
                "algorithm": "zlib.decompress(compressed_payload) -> canonical JSON dataset",
                "header_magic": HEADER_MAGIC.decode("ascii"),
                "header_version": HEADER_VERSION,
            },
        }
        return MetadataChannelCapsule(
            capsule_id=capsule_id,
            dataset_digest=dataset_digest,
            compressed_digest=compressed_digest,
            raw_size=len(raw),
            compressed_size=len(compressed),
            compression_ratio=float(len(compressed) / max(len(raw), 1)),
            dataset_summary=dataset_summary,
            metadata=metadata,
            compressed_payload=compressed,
        )

    def pack_capsule(self, capsule: MetadataChannelCapsule) -> bytes:
        # Math: binary capsule = header || metadata || compressed_payload; the
        # header sizes are offsets for splitting the concatenated byte stream.
        metadata_bytes = _canonical_bytes(capsule.metadata)
        header = MetadataHeader(
            metadata_size=len(metadata_bytes),
            raw_size=capsule.raw_size,
            compressed_size=capsule.compressed_size,
            digest16=hashlib.blake2b(capsule.compressed_payload, digest_size=16).digest(),
        )
        return header.pack() + metadata_bytes + bytes(capsule.compressed_payload)

    def unpack_capsule(self, data: bytes | bytearray) -> Mapping[str, Any]:
        # Math: unpacking inverts header || metadata || payload, verifies the
        # compressed digest lane, then decompresses back to the dataset D.
        blob = bytes(data)
        header = MetadataHeader.unpack(blob)
        start = HEADER_SIZE
        mid = start + int(header.metadata_size)
        end = mid + int(header.compressed_size)
        if len(blob) < end:
            raise ValueError("metadata capsule payload is truncated")
        metadata = json.loads(blob[start:mid].decode("utf-8"))
        compressed = blob[mid:end]
        digest16 = bytes.fromhex(_blake_hex(compressed, digest_size=16))
        if digest16 != header.digest16:
            raise ValueError("metadata capsule compressed digest mismatch")
        raw = zlib.decompress(compressed)
        if len(raw) != int(header.raw_size):
            raise ValueError("metadata capsule raw size mismatch")
        dataset = json.loads(raw.decode("utf-8"))
        return {
            "header": header.summary(),
            "metadata": metadata,
            "dataset": dataset,
            "raw_size": len(raw),
            "compressed_size": len(compressed),
        }

    def write_capsule(self, capsule: MetadataChannelCapsule) -> dict[str, str]:
        # Math: writing materializes two equivalent channels: a binary
        # header/payload capsule and a JSON metadata capsule with base64 payload.
        bin_path = self.root / f"{capsule.capsule_id}.capsule.bin"
        json_path = self.root / f"{capsule.capsule_id}.metadata.json"
        bin_path.write_bytes(self.pack_capsule(capsule))
        json_path.write_text(json.dumps(capsule.summary(include_payload=True), indent=2, sort_keys=True), encoding="utf-8")
        return {"capsule": str(bin_path), "metadata": str(json_path)}

    def write_channel_artifacts(self, capsule: MetadataChannelCapsule) -> dict[str, Any]:
        # Math: Channel artifacts project the same capsule into trace, macro,
        # receipt, and seed spaces so other hosts can reopen the compressed
        # dataset through metadata alone.
        root = _system_root()
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        output: dict[str, Any] = {}
        try:
            from Channel.codonic_runtime import CodonicRuntime
            from Channel.macro_virtual_layer import MacroEncodedVirtualLayer
            from Channel.vl_log_seed import VLLogSeed, VLTandemCollection

            runtime = CodonicRuntime(min_support=1, min_success_rate=0.5, min_chain_length=2)
            trace = runtime.begin_trace("c_agi_metadata_channel_persistence", constraints={"c_agi", "metadata", "compression", "seed"})
            runtime.add_event(
                trace,
                "observe",
                channel="metadata",
                content=capsule.dataset_digest,
                tags=("ledger", "dataset"),
                metadata={"dataset_summary": capsule.dataset_summary, "capsule_id": capsule.capsule_id},
            )
            runtime.add_event(
                trace,
                "compress",
                channel="dataset",
                content=capsule.compressed_digest,
                tags=("zlib", "compressed_dataset"),
                metadata={
                    "raw_size": capsule.raw_size,
                    "compressed_size": capsule.compressed_size,
                    "compression_ratio": capsule.compression_ratio,
                },
            )
            runtime.add_event(
                trace,
                "seed",
                channel="header",
                content=capsule.capsule_id,
                tags=("vl_cpu", "vl_gpu", "seed"),
                metadata=capsule.metadata.get("vl_coordinates", {}),
            )
            runtime.add_event(
                trace,
                "persist",
                channel="metadata",
                content=SCHEMA,
                tags=("channel", "packet"),
                metadata={"header": capsule.header.summary(), "compressed_digest": capsule.compressed_digest},
            )
            runtime.end_trace(
                trace,
                status="bounded",
                reason="compressed C_AGI ledgers persisted through metadata/header channels",
                metrics={
                    "raw_size": capsule.raw_size,
                    "compressed_size": capsule.compressed_size,
                    "compression_ratio": capsule.compression_ratio,
                },
            )
            runtime_path = self.root / f"{capsule.capsule_id}.channel_runtime.json"
            runtime.save(runtime_path)

            seed = VLLogSeed(
                seed_id=capsule.capsule_id.replace("metacapsule_", "seed_")[:32],
                title="c_agi_metadata_channel_seed",
                purpose="persist compressed C_AGI dataset and VL seed coordinates in Channel metadata",
                canon=dict(runtime.canon),
                provenance={"schema": SCHEMA, "capsule_id": capsule.capsule_id},
                tags=["c_agi", "metadata", "compressed_dataset", "vl_seed"],
            )
            seed.add_entry(
                "c_agi_seed",
                capsule.capsule_id,
                {
                    "dataset_digest": capsule.dataset_digest,
                    "compressed_digest": capsule.compressed_digest,
                    "dataset_summary": capsule.dataset_summary,
                    "vl_coordinates": capsule.metadata.get("vl_coordinates", {}),
                    "header": capsule.header.summary(),
                },
                source="C_AGI",
            )
            seed_path = self.root / f"{capsule.capsule_id}.vl_log_seed.json"
            seed.save(seed_path)

            collection = VLTandemCollection(
                collection_id=stable_id("tandem", {"capsule_id": capsule.capsule_id}, size=8),
                title="c_agi_metadata_channel_tandem",
                notes=["single C_AGI compressed dataset seed for cross-host metadata persistence"],
            )
            collection.add_seed(seed)
            collection_path = self.root / f"{capsule.capsule_id}.tandem_collection.json"
            collection.save(collection_path)

            layer = MacroEncodedVirtualLayer.from_runtime(
                runtime,
                layer_name=f"c_agi_metadata_{capsule.capsule_id[-12:]}",
                include_seed=True,
                max_receipts=8,
            )
            layer.metadata.update(
                {
                    "schema": SCHEMA,
                    "capsule_id": capsule.capsule_id,
                    "dataset_digest": capsule.dataset_digest,
                    "compressed_digest": capsule.compressed_digest,
                    "vl_coordinates": capsule.metadata.get("vl_coordinates", {}),
                }
            )
            packet = layer.as_dict()
            packet_path = self.root / f"{capsule.capsule_id}.macro_packet.json"
            packet_path.write_text(json.dumps(packet, indent=2, ensure_ascii=False), encoding="utf-8")
            output = {
                "runtime_path": str(runtime_path),
                "seed_path": str(seed_path),
                "collection_path": str(collection_path),
                "packet_path": str(packet_path),
                "packet_id": packet.get("packet_id", ""),
                "packet_signature": packet.get("signature", ""),
                "layer_address": packet.get("metadata", {}).get("layer_address", ""),
                "trace_count": packet.get("runtime", {}).get("config", {}).get("trace_count", 0),
                "receipt_count": packet.get("runtime", {}).get("config", {}).get("receipt_count", 0),
            }
        except Exception as exc:  # pragma: no cover - optional Channel fallback
            output = {"channel_error": repr(exc)}
        return output

    def append_manifest_once(self, row: Mapping[str, Any]) -> Path:
        # Math: manifest append is idempotent by capsule id, so replaying a
        # persistence action preserves one manifest coordinate per capsule.
        path = self.state_root / METADATA_CHANNEL_MANIFEST
        existing: list[Mapping[str, Any]] = []
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    raw = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(raw, Mapping):
                    existing.append(raw)
        if not any(str(item.get("capsule_id", "")) == str(row.get("capsule_id", "")) for item in existing):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def build_and_write(
        self,
        *,
        tasks: Sequence[TaskNode | Mapping[str, Any]],
        observations: Sequence[Mapping[str, Any]],
        actions: Sequence[Mapping[str, Any]],
        cycles: Sequence[Mapping[str, Any]],
        compression_level: int = 9,
        max_tasks: int = 512,
        max_observations: int = 1024,
        max_actions: int = 512,
        max_cycles: int = 256,
    ) -> tuple[MetadataChannelCapsule, dict[str, Any], Path]:
        # Math: build_and_write composes D -> zlib(D) -> Channel/seed/header
        # materialization into one bounded transition.
        capsule = self.build_capsule(
            tasks=tasks,
            observations=observations,
            actions=actions,
            cycles=cycles,
            compression_level=compression_level,
            max_tasks=max_tasks,
            max_observations=max_observations,
            max_actions=max_actions,
            max_cycles=max_cycles,
        )
        channel_refs = self.write_channel_artifacts(capsule)
        capsule.metadata["channel"] = jsonable(channel_refs)
        paths = self.write_capsule(capsule)
        row = {
            "schema": SCHEMA,
            "capsule_id": capsule.capsule_id,
            "dataset_digest": capsule.dataset_digest,
            "compressed_digest": capsule.compressed_digest,
            "raw_size": capsule.raw_size,
            "compressed_size": capsule.compressed_size,
            "compression_ratio": capsule.compression_ratio,
            "path": paths["capsule"],
            "metadata_path": paths["metadata"],
            "channel": jsonable(channel_refs),
            "created_at": capsule.created_at,
        }
        manifest_path = self.append_manifest_once(row)
        all_paths: dict[str, Any] = {**paths, "manifest": str(manifest_path), "channel": channel_refs}
        return capsule, all_paths, manifest_path


__all__ = [
    "METADATA_CHANNEL_DIR",
    "METADATA_CHANNEL_MANIFEST",
    "MetadataChannelCapsule",
    "MetadataChannelPersister",
    "MetadataHeader",
]
