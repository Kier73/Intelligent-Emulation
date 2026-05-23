"""Pretrained-model ingestion into VL passive memory and layer graphs.

The ingestion path reads local or downloaded model directories without loading
full tensors into RAM. Config files define the model shape; safetensors headers
define tensor names, dtypes, shapes, and byte spans; file chunks become passive
VL memory blocks addressed by digest. The result is a layer-operation graph that
the model/VL compression engine can compile and cache.
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .types import canonical_json, jsonable, stable_id, utc_now


SCHEMA = "c_agi.pretrained_model_ingestion.v1"
PRETRAINED_MODEL_INGESTION_DIR = "pretrained_model_ingestion"
PRETRAINED_MODEL_INGESTION_MANIFEST = "pretrained_model_ingestion_manifest.jsonl"
CAPABILITY_MANIFEST = "capability_manifest.jsonl"
SAFETENSORS_HEADER_BYTES = 8
DEFAULT_CHUNK_SIZE = 1_048_576
DTYPE_BYTES = {
    "F64": 8,
    "F32": 4,
    "F16": 2,
    "BF16": 2,
    "I64": 8,
    "I32": 4,
    "I16": 2,
    "I8": 1,
    "U8": 1,
    "BOOL": 1,
}


def _canonical_bytes(value: Any) -> bytes:
    # Math: canonical JSON sigma(x) is the normal form used for all model,
    # tensor, block, and layer graph coordinates.
    return canonical_json(value).encode("utf-8")


def _blake_hex(value: bytes, *, digest_size: int = 32) -> str:
    # Math: BLAKE2b compresses arbitrary finite bytes to a fixed coordinate.
    return hashlib.blake2b(bytes(value), digest_size=int(digest_size)).hexdigest()


def _load_json(path: Path) -> Mapping[str, Any]:
    # Math: config JSON is one finite model descriptor; malformed or absent
    # files project to the empty descriptor.
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, Mapping) else {}


def _load_jsonl(path: Path) -> tuple[Mapping[str, Any], ...]:
    # Math: JSONL manifest rows form a finite ordered support set; invalid rows
    # contribute no support.
    if not path.exists():
        return ()
    rows: list[Mapping[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(raw, Mapping):
            rows.append(raw)
    return tuple(rows)


def _hash_file(path: Path) -> str:
    # Math: file digest is the streaming hash H(chunk_0||...||chunk_n), so
    # large tensor files become one content address without full memory load.
    digest = hashlib.blake2b(digest_size=32)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_int(value: Any, default: int = 0) -> int:
    # Math: numeric config values are projected into integer coordinates; bad
    # or missing entries fall back to a neutral default.
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _product(values: Sequence[Any]) -> int:
    # Math: tensor element count is product(shape_i), with empty shape treated
    # as scalar size 1.
    total = 1
    for value in values:
        total *= max(0, _safe_int(value, 0))
    return int(total)


def _infer_layer_index(name: str) -> int:
    # Math: layer index extraction maps common parameter namespaces onto the
    # nonnegative layer coordinate; non-layer tensors use -1 as global scope.
    patterns = (
        r"(?:layers|layer|h|blocks|block)\.(\d+)",
        r"encoder\.layer\.(\d+)",
        r"decoder\.layer\.(\d+)",
        r"transformer\.h\.(\d+)",
    )
    for pattern in patterns:
        match = re.search(pattern, name)
        if match:
            return int(match.group(1))
    return -1


def _infer_operation_kind(name: str) -> str:
    # Math: tensor-name classification maps parameter tensors onto VL primitive
    # operation classes used by the compression basis.
    lower = name.lower()
    if any(term in lower for term in ("q_proj", "k_proj", "v_proj", "query", "key", "value", "c_attn")):
        return "attention_projection"
    if any(term in lower for term in ("o_proj", "out_proj", "c_proj")) and "mlp" not in lower:
        return "attention_output"
    if any(term in lower for term in ("mlp", "gate_proj", "up_proj", "down_proj", "fc1", "fc2", "feed_forward")):
        return "mlp_projection"
    if any(term in lower for term in ("norm", "ln_", "layernorm", "rms")):
        return "normalization"
    if any(term in lower for term in ("embed", "tok_embeddings", "wte", "wpe")):
        return "embedding"
    if "lm_head" in lower or "classifier" in lower:
        return "readout"
    if "conv" in lower:
        return "convolution"
    return "parameter"


def _architecture_terms(config: Mapping[str, Any], operations: Sequence[Mapping[str, Any]]) -> tuple[str, ...]:
    # Math: architecture terms are a sorted finite basis from config identity
    # and observed operation kinds.
    terms: set[str] = set()
    for key in ("model_type", "architectures"):
        value = config.get(key)
        if isinstance(value, (list, tuple)):
            terms.update(str(item).lower() for item in value if str(item))
        elif value:
            terms.update(str(value).lower().replace(",", " ").split())
    for row in operations:
        kind = str(row.get("operation_kind", ""))
        if kind:
            terms.add(kind)
    if any("attention" in term for term in terms):
        terms.add("attention")
        terms.add("transformer")
    if any("mlp" in term for term in terms):
        terms.add("mlp")
    return tuple(sorted(terms))


@dataclass(frozen=True)
class PassiveTensorBlock:
    """One digest-addressed file chunk."""

    file_path: str
    offset: int
    size: int
    digest: str
    block_id: str | None = None

    def __post_init__(self) -> None:
        # Math: block id hashes file path, offset, byte length, and digest; it
        # is the passive-memory address for this chunk.
        if self.block_id is None:
            object.__setattr__(
                self,
                "block_id",
                stable_id("tensorblock", {"file_path": self.file_path, "offset": self.offset, "size": self.size, "digest": self.digest}),
            )

    def summary(self) -> dict[str, Any]:
        # Math: summary is the reopen coordinate for one passive tensor block.
        return {
            "block_id": self.block_id,
            "file_path": self.file_path,
            "offset": int(self.offset),
            "size": int(self.size),
            "digest": self.digest,
        }


@dataclass(frozen=True)
class TensorDescriptor:
    """One tensor entry from a safetensors header."""

    name: str
    dtype: str
    shape: tuple[int, ...]
    data_offsets: tuple[int, int]
    element_count: int
    byte_count: int
    layer_index: int
    operation_kind: str

    def summary(self) -> dict[str, Any]:
        # Math: tensor summary maps header metadata to operation coordinates:
        # dtype and shape define element space, name defines graph placement.
        return {
            "name": self.name,
            "dtype": self.dtype,
            "shape": list(self.shape),
            "data_offsets": list(self.data_offsets),
            "element_count": int(self.element_count),
            "byte_count": int(self.byte_count),
            "layer_index": int(self.layer_index),
            "operation_kind": self.operation_kind,
        }


@dataclass(frozen=True)
class TensorFileManifest:
    """One tensor file plus parsed tensor/header and passive block metadata."""

    path: str
    relative_path: str
    byte_size: int
    digest: str
    format: str
    tensors: tuple[TensorDescriptor, ...]
    metadata: Mapping[str, Any]
    blocks: tuple[PassiveTensorBlock, ...]

    def summary(self) -> dict[str, Any]:
        # Math: file manifest binds content address, tensor header graph, and
        # passive chunk coordinates into one reopenable packet.
        return {
            "path": self.path,
            "relative_path": self.relative_path,
            "byte_size": int(self.byte_size),
            "digest": self.digest,
            "format": self.format,
            "tensor_count": len(self.tensors),
            "tensors": [tensor.summary() for tensor in self.tensors],
            "metadata": jsonable(self.metadata),
            "block_count": len(self.blocks),
            "blocks": [block.summary() for block in self.blocks],
        }


@dataclass(frozen=True)
class LayerOperationNode:
    """One layer-level operation group inferred from tensors."""

    layer_index: int
    operation_kind: str
    tensor_names: tuple[str, ...]
    tensor_count: int
    parameter_count: int
    byte_count: int
    op_id: str | None = None

    def __post_init__(self) -> None:
        # Math: op id hashes layer index, operation kind, and tensor names; it
        # is the stable coordinate of this inferred layer operation.
        if self.op_id is None:
            object.__setattr__(
                self,
                "op_id",
                stable_id(
                    "layerop",
                    {
                        "layer_index": self.layer_index,
                        "operation_kind": self.operation_kind,
                        "tensor_names": list(self.tensor_names),
                        "parameter_count": self.parameter_count,
                        "byte_count": self.byte_count,
                    },
                ),
            )

    def summary(self) -> dict[str, Any]:
        # Math: operation summary is the layer graph node consumed by model/VL
        # compression to select reusable kernels and passive memory reads.
        return {
            "op_id": self.op_id,
            "layer_index": int(self.layer_index),
            "operation_kind": self.operation_kind,
            "tensor_names": list(self.tensor_names),
            "tensor_count": int(self.tensor_count),
            "parameter_count": int(self.parameter_count),
            "byte_count": int(self.byte_count),
        }


@dataclass(frozen=True)
class PretrainedModelIngestionArtifact:
    """Machine-readable ingestion artifact for a pretrained model directory."""

    model_root: str
    config: Mapping[str, Any]
    tensor_files: tuple[TensorFileManifest, ...]
    layer_graph: tuple[LayerOperationNode, ...]
    architecture_terms: tuple[str, ...]
    metrics: Mapping[str, Any]
    created_at: str = field(default_factory=utc_now)
    artifact_id: str | None = None

    def __post_init__(self) -> None:
        # Math: ingestion id hashes model root, config, tensor manifests, layer
        # graph, and metrics while excluding chronology and id.
        if self.artifact_id is None:
            payload = self.summary(include_id=False)
            payload.pop("created_at", None)
            object.__setattr__(self, "artifact_id", stable_id("modelingest", payload))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: artifact summary is the finite model ingestion coordinate.
        data = {
            "schema": SCHEMA,
            "model_root": self.model_root,
            "config": jsonable(self.config),
            "tensor_files": [item.summary() for item in self.tensor_files],
            "layer_graph": [node.summary() for node in self.layer_graph],
            "architecture_terms": list(self.architecture_terms),
            "metrics": jsonable(self.metrics),
            "created_at": self.created_at,
        }
        if include_id:
            data["artifact_id"] = self.artifact_id
        return data


class PretrainedModelIngestionEngine:
    """Ingest local/downloaded model folders into passive VL memory packets."""

    def __init__(self, state_root: str | Path, *, workspace: str | Path | None = None) -> None:
        # Math: state_root stores ingestion artifacts; workspace resolves
        # relative model paths produced by download or local cache steps.
        self.state_root = Path(state_root).resolve()
        self.workspace = Path(workspace).resolve() if workspace is not None else self.state_root.parent.parent
        self.root = self.state_root / PRETRAINED_MODEL_INGESTION_DIR
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve_model_path(self, model_path: str | Path) -> Path:
        # Math: path resolution maps relative names into the workspace
        # coordinate frame; absolute paths remain fixed.
        path = Path(model_path)
        return path if path.is_absolute() else self.workspace / path

    def _chunk_file(self, path: Path, *, chunk_size: int, max_blocks: int) -> tuple[PassiveTensorBlock, ...]:
        # Math: chunking partitions file bytes into contiguous intervals
        # [offset, offset+size); each interval receives a passive digest address.
        blocks: list[PassiveTensorBlock] = []
        offset = 0
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(max(1, int(chunk_size))), b""):
                if len(blocks) >= max(0, int(max_blocks)):
                    break
                digest = _blake_hex(chunk)
                blocks.append(PassiveTensorBlock(file_path=str(path), offset=offset, size=len(chunk), digest=digest))
                offset += len(chunk)
        return tuple(blocks)

    def _parse_safetensors(self, path: Path) -> tuple[tuple[TensorDescriptor, ...], Mapping[str, Any]]:
        # Math: safetensors header parsing reads only the first length-prefixed
        # JSON header; tensor payload bytes remain passive and unopened.
        with path.open("rb") as handle:
            header_len_bytes = handle.read(SAFETENSORS_HEADER_BYTES)
            if len(header_len_bytes) != SAFETENSORS_HEADER_BYTES:
                return (), {"error": "truncated safetensors header"}
            header_len = struct.unpack("<Q", header_len_bytes)[0]
            if header_len <= 0 or header_len > max(path.stat().st_size, SAFETENSORS_HEADER_BYTES):
                return (), {"error": "invalid safetensors header length", "header_len": int(header_len)}
            header = handle.read(int(header_len))
        try:
            raw = json.loads(header.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            return (), {"error": repr(exc)}
        if not isinstance(raw, Mapping):
            return (), {"error": "header is not a mapping"}
        metadata = raw.get("__metadata__", {})
        tensors: list[TensorDescriptor] = []
        for name, info in sorted(raw.items()):
            if name == "__metadata__" or not isinstance(info, Mapping):
                continue
            dtype = str(info.get("dtype", ""))
            shape = tuple(_safe_int(item) for item in info.get("shape", ()))
            offsets = info.get("data_offsets", (0, 0))
            if not isinstance(offsets, Sequence) or isinstance(offsets, (str, bytes)) or len(offsets) < 2:
                offsets = (0, 0)
            start, end = _safe_int(offsets[0]), _safe_int(offsets[1])
            element_count = _product(shape)
            byte_count = max(0, int(end) - int(start))
            if byte_count == 0 and dtype in DTYPE_BYTES:
                byte_count = element_count * DTYPE_BYTES[dtype]
            tensors.append(
                TensorDescriptor(
                    name=str(name),
                    dtype=dtype,
                    shape=shape,
                    data_offsets=(int(start), int(end)),
                    element_count=element_count,
                    byte_count=byte_count,
                    layer_index=_infer_layer_index(str(name)),
                    operation_kind=_infer_operation_kind(str(name)),
                )
            )
        return tuple(tensors), metadata if isinstance(metadata, Mapping) else {}

    def _tensor_files(
        self,
        model_root: Path,
        *,
        chunk_size: int,
        max_blocks_per_file: int,
    ) -> tuple[TensorFileManifest, ...]:
        # Math: tensor-file ingestion maps each safetensors file to
        # (digest, header tensors, passive blocks). Non-safetensor files stay
        # available through config/model file digests in the compression stage.
        files = sorted(model_root.glob("*.safetensors"))
        manifests: list[TensorFileManifest] = []
        for path in files:
            tensors, metadata = self._parse_safetensors(path)
            digest = _hash_file(path)
            blocks = self._chunk_file(path, chunk_size=chunk_size, max_blocks=max_blocks_per_file)
            manifests.append(
                TensorFileManifest(
                    path=str(path),
                    relative_path=str(path.relative_to(model_root)),
                    byte_size=path.stat().st_size,
                    digest=digest,
                    format="safetensors",
                    tensors=tensors,
                    metadata=metadata,
                    blocks=blocks,
                )
            )
        return tuple(manifests)

    def _layer_graph(self, tensor_files: Sequence[TensorFileManifest]) -> tuple[LayerOperationNode, ...]:
        # Math: layer graph groups tensors by (layer_index, operation_kind),
        # summing parameter and byte mass into operation nodes.
        groups: dict[tuple[int, str], list[TensorDescriptor]] = {}
        for file_manifest in tensor_files:
            for tensor in file_manifest.tensors:
                groups.setdefault((tensor.layer_index, tensor.operation_kind), []).append(tensor)
        nodes: list[LayerOperationNode] = []
        for (layer_index, operation_kind), tensors in sorted(groups.items(), key=lambda item: (item[0][0], item[0][1])):
            nodes.append(
                LayerOperationNode(
                    layer_index=layer_index,
                    operation_kind=operation_kind,
                    tensor_names=tuple(tensor.name for tensor in tensors),
                    tensor_count=len(tensors),
                    parameter_count=sum(tensor.element_count for tensor in tensors),
                    byte_count=sum(tensor.byte_count for tensor in tensors),
                )
            )
        return tuple(nodes)

    def build(
        self,
        *,
        model_path: str | Path,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        max_blocks_per_file: int = 4096,
    ) -> PretrainedModelIngestionArtifact:
        # Math: build maps model folder M to passive packet A=(C,T,B,G): config
        # C, tensor headers T, byte blocks B, and inferred layer graph G.
        model_root = self._resolve_model_path(model_path).resolve()
        config = _load_json(model_root / "config.json") if model_root.exists() and model_root.is_dir() else {}
        tensor_files = self._tensor_files(model_root, chunk_size=chunk_size, max_blocks_per_file=max_blocks_per_file) if model_root.exists() and model_root.is_dir() else ()
        layer_graph = self._layer_graph(tensor_files)
        tensor_count = sum(len(item.tensors) for item in tensor_files)
        block_count = sum(len(item.blocks) for item in tensor_files)
        parameter_count = sum(node.parameter_count for node in layer_graph)
        byte_count = sum(item.byte_size for item in tensor_files)
        architecture_terms = _architecture_terms(config, tuple(node.summary() for node in layer_graph))
        metrics = {
            "model_exists": int(model_root.exists()),
            "config_present": int(bool(config)),
            "tensor_file_count": len(tensor_files),
            "tensor_count": tensor_count,
            "passive_block_count": block_count,
            "layer_operation_count": len(layer_graph),
            "parameter_count_estimate": parameter_count,
            "tensor_file_bytes": byte_count,
            "chunk_size": int(chunk_size),
            "bounded": int(model_root.exists() and bool(config) and tensor_count > 0),
        }
        return PretrainedModelIngestionArtifact(
            model_root=str(model_root),
            config=config,
            tensor_files=tensor_files,
            layer_graph=layer_graph,
            architecture_terms=architecture_terms,
            metrics=metrics,
        )

    def write_artifact(self, artifact: PretrainedModelIngestionArtifact) -> Path:
        # Math: artifact path is keyed by ingestion id, so the same model bytes
        # and layer graph reopen the same passive memory coordinate.
        path = self.root / f"{artifact.artifact_id}.pretrained_model_ingestion.json"
        path.write_text(canonical_json(artifact.summary()) + "\n", encoding="utf-8")
        return path

    def append_manifest_once(self, artifact: PretrainedModelIngestionArtifact, artifact_path: str | Path) -> Path:
        # Math: manifest append is idempotent by artifact id and records the
        # latest model-root -> passive-memory packet coordinate.
        path = self.state_root / PRETRAINED_MODEL_INGESTION_MANIFEST
        existing = _load_jsonl(path)
        row = {
            "schema": SCHEMA,
            "artifact_id": artifact.artifact_id,
            "model_root": artifact.model_root,
            "tensor_count": artifact.metrics.get("tensor_count", 0),
            "passive_block_count": artifact.metrics.get("passive_block_count", 0),
            "layer_operation_count": artifact.metrics.get("layer_operation_count", 0),
            "path": str(artifact_path),
            "created_at": artifact.created_at,
        }
        if not any(str(item.get("artifact_id", "")) == str(artifact.artifact_id) for item in existing):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def append_capability_manifest_once(self, artifact: PretrainedModelIngestionArtifact, artifact_path: str | Path) -> Path:
        # Math: capability manifest row gives self-model a durable support atom
        # for this ingestion route.
        path = self.state_root / CAPABILITY_MANIFEST
        existing = _load_jsonl(path)
        row = {
            "module": "pretrained_model_ingestion",
            "capability": "model_config_tensor_header_passive_block_ingestion",
            "schema": SCHEMA,
            "artifact_id": artifact.artifact_id,
            "path": str(artifact_path),
            "status": "bounded" if artifact.metrics.get("bounded", 0) else "heuristic",
            "tensor_count": artifact.metrics.get("tensor_count", 0),
            "passive_block_count": artifact.metrics.get("passive_block_count", 0),
            "created_at": artifact.created_at,
        }
        if not any(str(item.get("module", "")) == "pretrained_model_ingestion" for item in existing):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def build_and_write(self, **kwargs: Any) -> tuple[PretrainedModelIngestionArtifact, Path, Path]:
        # Math: build_and_write composes model folder open, passive block graph
        # construction, artifact write, and manifest indexing.
        artifact = self.build(**kwargs)
        artifact_path = self.write_artifact(artifact)
        manifest_path = self.append_manifest_once(artifact, artifact_path)
        self.append_capability_manifest_once(artifact, artifact_path)
        return artifact, artifact_path, manifest_path


def load_ingestion_artifact(path: str | Path) -> Mapping[str, Any]:
    # Math: loading an ingestion artifact is the reopen map used by later
    # model/VL compression to consume layer graph and passive block evidence.
    data = _load_json(Path(path))
    return data if isinstance(data, Mapping) else {}


__all__ = [
    "PRETRAINED_MODEL_INGESTION_DIR",
    "PRETRAINED_MODEL_INGESTION_MANIFEST",
    "LayerOperationNode",
    "PassiveTensorBlock",
    "PretrainedModelIngestionArtifact",
    "PretrainedModelIngestionEngine",
    "TensorDescriptor",
    "TensorFileManifest",
    "load_ingestion_artifact",
]
