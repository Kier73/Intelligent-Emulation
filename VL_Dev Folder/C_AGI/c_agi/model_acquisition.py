"""Byte-budgeted model acquisition for VL ingestion.

The acquisition layer opens model sources cautiously. Hugging Face mode reads
repo metadata first, downloads small metadata files second, and reads
safetensors headers through HTTP range requests instead of pulling full shards.
Local-cache mode records an existing directory as an ingestible source.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .types import canonical_json, jsonable, stable_id, utc_now


SCHEMA = "c_agi.model_acquisition.v1"
MODEL_ACQUISITION_DIR = "model_acquisition"
MODEL_ACQUISITION_MANIFEST = "model_acquisition_manifest.jsonl"
CAPABILITY_MANIFEST = "capability_manifest.jsonl"
HF_ENDPOINT = "https://huggingface.co"
DEFAULT_METADATA_NAMES = {
    "config.json",
    "generation_config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "vocab.json",
    "merges.txt",
    "model.safetensors.index.json",
    "pytorch_model.bin.index.json",
    "README.md",
}


def _canonical_bytes(value: Any) -> bytes:
    # Math: canonical JSON sigma(x) is the normal form before acquisition and
    # cache identities are hashed.
    return canonical_json(value).encode("utf-8")


def _blake_hex(value: bytes, *, digest_size: int = 32) -> str:
    # Math: BLAKE2b maps finite byte streams to fixed-width cache coordinates.
    return hashlib.blake2b(bytes(value), digest_size=int(digest_size)).hexdigest()


def _load_jsonl(path: Path) -> tuple[Mapping[str, Any], ...]:
    # Math: manifest rows are an append-only finite sequence; invalid rows are
    # ignored as zero support.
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


def _repo_slug(value: str) -> str:
    # Math: repo id is projected to a filesystem-safe coordinate while keeping
    # namespace/model separators visible.
    return re.sub(r"[^A-Za-z0-9._-]+", "__", str(value).strip())


def _safe_int(value: Any, default: int = 0) -> int:
    # Math: byte counts and limits live in N; malformed values project to a
    # default integer coordinate.
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _sibling_size(row: Mapping[str, Any]) -> int:
    # Math: file size can appear directly or through Git-LFS metadata; this is
    # the total byte mass before budget decisions.
    direct = _safe_int(row.get("size", 0))
    if direct:
        return direct
    lfs = row.get("lfs", {})
    if isinstance(lfs, Mapping):
        return _safe_int(lfs.get("size", 0))
    return 0


def _headers() -> dict[str, str]:
    # Math: optional token header adds authorization without changing the
    # acquisition identity; the artifact records source bytes, not secrets.
    headers = {"User-Agent": "C_AGI-model-acquisition/1.0"}
    token = os.environ.get("HF_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _header_only_safetensors_bytes(header: Mapping[str, Any], *, source_file: str, original_size: int) -> bytes:
    # Math: a header-only safetensors shell keeps tensor metadata and offsets
    # while omitting payload bytes; ingestion recovers the operation graph but
    # not full parameter payload.
    data = dict(header)
    metadata = dict(data.get("__metadata__", {})) if isinstance(data.get("__metadata__", {}), Mapping) else {}
    metadata.update(
        {
            "c_agi_header_only": "true",
            "source_file": str(source_file),
            "original_size": str(int(original_size)),
        }
    )
    data["__metadata__"] = metadata
    header_bytes = json.dumps(data, separators=(",", ":")).encode("utf-8")
    return struct.pack("<Q", len(header_bytes)) + header_bytes


@dataclass(frozen=True)
class AcquiredModelFile:
    """One file or header shell acquired under the byte budget."""

    relative_path: str
    path: str
    source_url: str
    mode: str
    original_size: int
    bytes_written: int
    digest: str
    status: str = "bounded"

    def summary(self) -> dict[str, Any]:
        # Math: file summary binds source URL, cache path, acquisition mode,
        # and digest into a passive source coordinate.
        return {
            "relative_path": self.relative_path,
            "path": self.path,
            "source_url": self.source_url,
            "mode": self.mode,
            "original_size": int(self.original_size),
            "bytes_written": int(self.bytes_written),
            "digest": self.digest,
            "status": self.status,
        }


@dataclass(frozen=True)
class ModelAcquisitionArtifact:
    """Byte-budgeted source acquisition result."""

    source_kind: str
    repo_id: str
    revision: str
    cache_dir: str
    metadata: Mapping[str, Any]
    acquired_files: tuple[AcquiredModelFile, ...]
    skipped_files: tuple[Mapping[str, Any], ...]
    metrics: Mapping[str, Any]
    created_at: str = field(default_factory=utc_now)
    artifact_id: str | None = None

    def __post_init__(self) -> None:
        # Math: artifact id hashes source, metadata projection, file support,
        # skips, and metrics, excluding chronology and id.
        if self.artifact_id is None:
            payload = self.summary(include_id=False)
            payload.pop("created_at", None)
            object.__setattr__(self, "artifact_id", stable_id("modelacq", payload))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: summary is the finite acquisition receipt consumed by ingestion.
        data = {
            "schema": SCHEMA,
            "source_kind": self.source_kind,
            "repo_id": self.repo_id,
            "revision": self.revision,
            "cache_dir": self.cache_dir,
            "metadata": jsonable(self.metadata),
            "acquired_files": [item.summary() for item in self.acquired_files],
            "skipped_files": list(jsonable(self.skipped_files)),
            "metrics": jsonable(self.metrics),
            "created_at": self.created_at,
        }
        if include_id:
            data["artifact_id"] = self.artifact_id
        return data


class ModelAcquisitionEngine:
    """Acquire model metadata and small/header files for ingestion."""

    def __init__(self, state_root: str | Path, *, workspace: str | Path | None = None, endpoint: str = HF_ENDPOINT) -> None:
        # Math: state_root stores acquisition receipts; workspace resolves
        # local-cache paths and endpoint fixes the remote source coordinate.
        self.state_root = Path(state_root).resolve()
        self.workspace = Path(workspace).resolve() if workspace is not None else self.state_root.parent.parent
        self.endpoint = str(endpoint).rstrip("/")
        self.root = self.state_root / MODEL_ACQUISITION_DIR
        self.root.mkdir(parents=True, exist_ok=True)

    def _api_url(self, repo_id: str, revision: str) -> str:
        # Math: model info URL is the repository metadata coordinate.
        query = urllib.parse.urlencode({"revision": revision}) if revision else ""
        return f"{self.endpoint}/api/models/{repo_id}" + (f"?{query}" if query else "")

    def _resolve_url(self, repo_id: str, filename: str, revision: str) -> str:
        # Math: resolve URL maps (repo, revision, file) to a raw file source.
        encoded = "/".join(urllib.parse.quote(part) for part in str(filename).split("/"))
        return f"{self.endpoint}/{repo_id}/resolve/{urllib.parse.quote(revision or 'main')}/{encoded}"

    def _request_bytes(self, url: str, *, byte_range: tuple[int, int] | None = None, timeout: int = 30) -> bytes:
        # Math: byte-range request selects a closed interval [a,b] from the
        # remote file; absent range requests the whole finite object.
        headers = _headers()
        if byte_range is not None:
            start, end = byte_range
            headers["Range"] = f"bytes={int(start)}-{int(end)}"
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()

    def _request_json(self, url: str) -> Mapping[str, Any]:
        # Math: JSON request maps remote API bytes to the metadata algebra.
        data = self._request_bytes(url)
        raw = json.loads(data.decode("utf-8"))
        return raw if isinstance(raw, Mapping) else {}

    def _download_regular_file(
        self,
        *,
        repo_id: str,
        revision: str,
        filename: str,
        size: int,
        cache_dir: Path,
    ) -> AcquiredModelFile:
        # Math: full-file acquisition writes bytes iff selected size is already
        # within the global byte-budget decision.
        url = self._resolve_url(repo_id, filename, revision)
        data = self._request_bytes(url)
        path = cache_dir / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return AcquiredModelFile(
            relative_path=filename,
            path=str(path),
            source_url=url,
            mode="full",
            original_size=int(size or len(data)),
            bytes_written=len(data),
            digest=_blake_hex(data),
        )

    def _download_safetensors_header(
        self,
        *,
        repo_id: str,
        revision: str,
        filename: str,
        size: int,
        cache_dir: Path,
        max_header_bytes: int,
    ) -> AcquiredModelFile:
        # Math: safetensors header acquisition downloads only bytes 0..7 and
        # 8..(8+h-1), reconstructing a header-only shell for layer graph ingest.
        url = self._resolve_url(repo_id, filename, revision)
        length_bytes = self._request_bytes(url, byte_range=(0, 7))
        if len(length_bytes) != 8:
            raise ValueError("could not read safetensors header length")
        header_len = struct.unpack("<Q", length_bytes)[0]
        if header_len <= 0 or header_len > int(max_header_bytes):
            raise ValueError(f"safetensors header length outside budget: {header_len}")
        header_bytes = self._request_bytes(url, byte_range=(8, 8 + int(header_len) - 1))
        header = json.loads(header_bytes.decode("utf-8"))
        if not isinstance(header, Mapping):
            raise ValueError("safetensors header is not a mapping")
        shell = _header_only_safetensors_bytes(header, source_file=filename, original_size=int(size))
        path = cache_dir / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(shell)
        return AcquiredModelFile(
            relative_path=filename,
            path=str(path),
            source_url=url,
            mode="safetensors_header",
            original_size=int(size),
            bytes_written=len(shell),
            digest=_blake_hex(shell),
        )

    def acquire_local_cache(self, *, model_path: str | Path) -> ModelAcquisitionArtifact:
        # Math: local-cache acquisition records an existing path as the cache
        # coordinate without copying bytes; ingestion can consume it directly.
        path = Path(model_path)
        if not path.is_absolute():
            path = self.workspace / path
        files = sorted(item for item in path.rglob("*") if item.is_file()) if path.exists() and path.is_dir() else []
        metadata = {
            "model_path": str(path),
            "exists": path.exists(),
            "file_count": len(files),
            "byte_count": sum(item.stat().st_size for item in files),
        }
        metrics = {
            "source_available": int(path.exists()),
            "acquired_file_count": 0,
            "skipped_file_count": 0,
            "bytes_written": 0,
            "local_file_count": len(files),
            "local_byte_count": metadata["byte_count"],
            "bounded": int(path.exists() and path.is_dir()),
        }
        return ModelAcquisitionArtifact(
            source_kind="local_cache",
            repo_id=str(path.name),
            revision="local",
            cache_dir=str(path),
            metadata=metadata,
            acquired_files=(),
            skipped_files=(),
            metrics=metrics,
        )

    def acquire_hf(
        self,
        *,
        repo_id: str,
        revision: str = "main",
        byte_budget: int = 2_000_000,
        max_file_bytes: int = 1_000_000,
        max_safetensor_headers: int = 2,
        max_header_bytes: int = 1_000_000,
        download_small_safetensors: bool = False,
    ) -> ModelAcquisitionArtifact:
        # Math: acquisition is a constrained selection problem over sibling
        # files S. Metadata files are selected when size <= budget, while
        # safetensors shards contribute only header shells unless explicitly
        # small and permitted.
        metadata = self._request_json(self._api_url(repo_id, revision))
        siblings = metadata.get("siblings", ())
        if not isinstance(siblings, Sequence) or isinstance(siblings, (str, bytes)):
            siblings = ()
        cache_dir = self.root / _repo_slug(repo_id) / _repo_slug(revision or "main")
        cache_dir.mkdir(parents=True, exist_ok=True)
        acquired: list[AcquiredModelFile] = []
        skipped: list[Mapping[str, Any]] = []
        remaining = max(0, int(byte_budget))

        regular_candidates: list[Mapping[str, Any]] = []
        safetensor_candidates: list[Mapping[str, Any]] = []
        for raw in siblings:
            if not isinstance(raw, Mapping):
                continue
            name = str(raw.get("rfilename", raw.get("path", "")))
            size = _sibling_size(raw)
            if name in DEFAULT_METADATA_NAMES or name.endswith(".json") and ("index" in name or name == "config.json"):
                regular_candidates.append({"name": name, "size": size})
            elif name.endswith(".safetensors"):
                safetensor_candidates.append({"name": name, "size": size})

        for item in sorted(regular_candidates, key=lambda row: (row["name"] != "config.json", row["size"], row["name"])):
            size = int(item["size"])
            name = str(item["name"])
            if size > int(max_file_bytes) or size > remaining:
                skipped.append({"name": name, "size": size, "reason": "metadata file exceeds budget"})
                continue
            try:
                row = self._download_regular_file(repo_id=repo_id, revision=revision, filename=name, size=size, cache_dir=cache_dir)
                acquired.append(row)
                remaining -= row.bytes_written
            except Exception as exc:
                skipped.append({"name": name, "size": size, "reason": repr(exc)})

        headers_done = 0
        for item in sorted(safetensor_candidates, key=lambda row: (row["size"], row["name"])):
            if headers_done >= max(0, int(max_safetensor_headers)):
                skipped.append({"name": item["name"], "size": item["size"], "reason": "safetensors header limit reached"})
                continue
            name = str(item["name"])
            size = int(item["size"])
            try:
                if download_small_safetensors and size <= int(max_file_bytes) and size <= remaining:
                    row = self._download_regular_file(repo_id=repo_id, revision=revision, filename=name, size=size, cache_dir=cache_dir)
                else:
                    row = self._download_safetensors_header(
                        repo_id=repo_id,
                        revision=revision,
                        filename=name,
                        size=size,
                        cache_dir=cache_dir,
                        max_header_bytes=max_header_bytes,
                    )
                if row.bytes_written > remaining:
                    path = Path(row.path)
                    if path.exists():
                        path.unlink()
                    skipped.append({"name": name, "size": size, "reason": "header/full file exceeds remaining budget"})
                    continue
                acquired.append(row)
                remaining -= row.bytes_written
                headers_done += 1
            except Exception as exc:
                skipped.append({"name": name, "size": size, "reason": repr(exc)})

        metrics = {
            "source_available": 1,
            "sibling_count": len(siblings),
            "acquired_file_count": len(acquired),
            "skipped_file_count": len(skipped),
            "safetensors_header_count": sum(1 for row in acquired if row.mode == "safetensors_header"),
            "full_file_count": sum(1 for row in acquired if row.mode == "full"),
            "bytes_written": sum(row.bytes_written for row in acquired),
            "byte_budget": int(byte_budget),
            "budget_remaining": int(remaining),
            "bounded": int(bool(acquired)),
        }
        return ModelAcquisitionArtifact(
            source_kind="hf",
            repo_id=str(repo_id),
            revision=str(revision),
            cache_dir=str(cache_dir),
            metadata={
                "id": metadata.get("id", repo_id),
                "sha": metadata.get("sha", ""),
                "pipeline_tag": metadata.get("pipeline_tag", ""),
                "tags": metadata.get("tags", ()),
                "siblings": [{"rfilename": str(row.get("rfilename", "")), "size": _sibling_size(row)} for row in siblings if isinstance(row, Mapping)],
            },
            acquired_files=tuple(acquired),
            skipped_files=tuple(skipped),
            metrics=metrics,
        )

    def build(
        self,
        *,
        repo_id: str = "",
        model_path: str | Path | None = None,
        revision: str = "main",
        source_kind: str = "hf",
        byte_budget: int = 2_000_000,
        max_file_bytes: int = 1_000_000,
        max_safetensor_headers: int = 2,
        max_header_bytes: int = 1_000_000,
        download_small_safetensors: bool = False,
    ) -> ModelAcquisitionArtifact:
        # Math: build dispatches by source kind. Local cache is identity over a
        # path; HF acquisition is byte-budgeted remote source projection.
        if source_kind == "local_cache" or (model_path and not repo_id):
            return self.acquire_local_cache(model_path=model_path or "")
        return self.acquire_hf(
            repo_id=repo_id,
            revision=revision,
            byte_budget=byte_budget,
            max_file_bytes=max_file_bytes,
            max_safetensor_headers=max_safetensor_headers,
            max_header_bytes=max_header_bytes,
            download_small_safetensors=download_small_safetensors,
        )

    def write_artifact(self, artifact: ModelAcquisitionArtifact) -> Path:
        # Math: artifact path is keyed by acquisition id so the same bounded
        # source projection reopens the same cache receipt.
        path = self.root / f"{artifact.artifact_id}.model_acquisition.json"
        path.write_text(canonical_json(artifact.summary()) + "\n", encoding="utf-8")
        return path

    def append_manifest_once(self, artifact: ModelAcquisitionArtifact, artifact_path: str | Path) -> Path:
        # Math: acquisition manifest append is idempotent by artifact id.
        path = self.state_root / MODEL_ACQUISITION_MANIFEST
        existing = _load_jsonl(path)
        row = {
            "schema": SCHEMA,
            "artifact_id": artifact.artifact_id,
            "source_kind": artifact.source_kind,
            "repo_id": artifact.repo_id,
            "revision": artifact.revision,
            "cache_dir": artifact.cache_dir,
            "path": str(artifact_path),
            "bytes_written": artifact.metrics.get("bytes_written", 0),
            "created_at": artifact.created_at,
        }
        if not any(str(item.get("artifact_id", "")) == str(artifact.artifact_id) for item in existing):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def append_capability_manifest_once(self, artifact: ModelAcquisitionArtifact, artifact_path: str | Path) -> Path:
        # Math: capability support makes acquisition visible to self-model.
        path = self.state_root / CAPABILITY_MANIFEST
        existing = _load_jsonl(path)
        row = {
            "module": "model_acquisition",
            "capability": "byte_budgeted_hf_or_local_model_acquisition",
            "schema": SCHEMA,
            "artifact_id": artifact.artifact_id,
            "path": str(artifact_path),
            "status": "bounded" if artifact.metrics.get("bounded", 0) else "heuristic",
            "source_kind": artifact.source_kind,
            "bytes_written": artifact.metrics.get("bytes_written", 0),
            "created_at": artifact.created_at,
        }
        if not any(str(item.get("module", "")) == "model_acquisition" for item in existing):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def build_and_write(self, **kwargs: Any) -> tuple[ModelAcquisitionArtifact, Path, Path]:
        # Math: build_and_write composes source acquisition, cache receipt
        # materialization, acquisition manifest, and capability support row.
        artifact = self.build(**kwargs)
        artifact_path = self.write_artifact(artifact)
        manifest_path = self.append_manifest_once(artifact, artifact_path)
        self.append_capability_manifest_once(artifact, artifact_path)
        return artifact, artifact_path, manifest_path


__all__ = [
    "MODEL_ACQUISITION_DIR",
    "MODEL_ACQUISITION_MANIFEST",
    "AcquiredModelFile",
    "ModelAcquisitionArtifact",
    "ModelAcquisitionEngine",
]
