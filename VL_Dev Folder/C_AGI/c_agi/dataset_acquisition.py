"""Byte-budgeted dataset acquisition for VL passive memory.

The dataset path mirrors model acquisition but uses the Hugging Face Dataset
Viewer API: validate the dataset, resolve config/split, cache small JSON
metadata, and read parquet footer ranges instead of full shards. The result is
a schema/sample/packet artifact that can persist in metadata channels while
payload rows remain passive.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import struct
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .types import canonical_json, jsonable, stable_id, utc_now


SCHEMA = "c_agi.dataset_acquisition.v1"
DATASET_ACQUISITION_DIR = "dataset_acquisition"
DATASET_ACQUISITION_MANIFEST = "dataset_acquisition_manifest.jsonl"
CAPABILITY_MANIFEST = "capability_manifest.jsonl"
DATASETS_ENDPOINT = "https://datasets-server.huggingface.co"
DEFAULT_DATASET_SUFFIXES = {".json", ".jsonl", ".csv", ".tsv", ".parquet", ".txt"}


def _canonical_bytes(value: Any) -> bytes:
    # Math: canonical JSON sigma(x) is the byte normal form before hashing
    # dataset metadata, schema vectors, and manifest rows.
    return canonical_json(value).encode("utf-8")


def _blake_hex(value: bytes, *, digest_size: int = 32) -> str:
    # Math: BLAKE2b compresses any finite byte string into a fixed-width VL
    # coordinate used by cache files and passive blocks.
    return hashlib.blake2b(bytes(value), digest_size=int(digest_size)).hexdigest()


def _load_jsonl(path: Path) -> tuple[Mapping[str, Any], ...]:
    # Math: manifest rows form an append-only finite sequence; malformed rows
    # have zero support and are skipped.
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
    # Math: a dataset id is projected into a filesystem-safe coordinate while
    # preserving visible namespace separators.
    return re.sub(r"[^A-Za-z0-9._-]+", "__", str(value).strip())


def _safe_int(value: Any, default: int = 0) -> int:
    # Math: byte and row counts live in N; malformed coordinates project to the
    # supplied default.
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _headers() -> dict[str, str]:
    # Math: authorization is an optional transport coordinate. It is never part
    # of the persisted content identity.
    headers = {"User-Agent": "C_AGI-dataset-acquisition/1.0"}
    token = os.environ.get("HF_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _infer_value_type(value: Any) -> str:
    # Math: row samples are projected to a small type alphabet so schema can be
    # inferred without loading a full dataset distribution.
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int) and not isinstance(value, bool):
        return "int64"
    if isinstance(value, float):
        return "float64"
    if isinstance(value, str):
        return "string"
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return "list"
    if isinstance(value, Mapping):
        return "object"
    return type(value).__name__


def _feature_dtype(feature: Mapping[str, Any]) -> str:
    # Math: Dataset Viewer feature descriptors may be nested. Canonical JSON
    # keeps the full descriptor when a simple dtype is not available.
    raw_type = feature.get("type", feature.get("dtype", "unknown"))
    if isinstance(raw_type, Mapping):
        dtype = raw_type.get("dtype") or raw_type.get("_type")
        if dtype:
            return str(dtype)
        return canonical_json(raw_type)
    return str(raw_type or "unknown")


def _dataset_row_count(size_payload: Mapping[str, Any], *, config: str, split: str) -> tuple[int, int]:
    # Math: row totals are selected from the global dataset count and the
    # current split count, giving both corpus and entry-coordinate mass.
    size = size_payload.get("size", {})
    if not isinstance(size, Mapping):
        return 0, 0
    dataset = size.get("dataset", {})
    dataset_rows = _safe_int(dataset.get("num_rows", 0)) if isinstance(dataset, Mapping) else 0
    split_rows = 0
    splits = size.get("splits", ())
    if isinstance(splits, Sequence) and not isinstance(splits, (str, bytes)):
        for row in splits:
            if not isinstance(row, Mapping):
                continue
            if str(row.get("config", "")) == str(config) and str(row.get("split", "")) == str(split):
                split_rows = _safe_int(row.get("num_rows", 0))
                break
    return dataset_rows, split_rows


def _hash_file(path: Path) -> str:
    # Math: file digest is the streaming fold H(chunk_0 || ... || chunk_n), so
    # local datasets are addressable without full active-memory load.
    digest = hashlib.blake2b(digest_size=32)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class AcquiredDatasetFile:
    """One metadata file, parquet footer, or local reference."""

    relative_path: str
    path: str
    source_url: str
    mode: str
    original_size: int
    bytes_written: int
    digest: str
    config: str = ""
    split: str = ""
    status: str = "bounded"

    def summary(self) -> dict[str, Any]:
        # Math: file summary binds source, cache coordinate, byte mass, and
        # digest into one passive dataset support point.
        return {
            "relative_path": self.relative_path,
            "path": self.path,
            "source_url": self.source_url,
            "mode": self.mode,
            "original_size": int(self.original_size),
            "bytes_written": int(self.bytes_written),
            "digest": self.digest,
            "config": self.config,
            "split": self.split,
            "status": self.status,
        }


@dataclass(frozen=True)
class DatasetPassiveBlock:
    """One digest-addressed block from an acquired dataset metadata file."""

    file_path: str
    offset: int
    size: int
    digest: str
    block_id: str | None = None

    def __post_init__(self) -> None:
        # Math: block id hashes path, offset, length, and digest so repeated
        # cache blocks reopen at the same VL address.
        if self.block_id is None:
            object.__setattr__(
                self,
                "block_id",
                stable_id(
                    "datasetblock",
                    {"file_path": self.file_path, "offset": self.offset, "size": self.size, "digest": self.digest},
                ),
            )

    def summary(self) -> dict[str, Any]:
        # Math: summary is the finite coordinate needed to reopen this passive
        # block without scanning the whole artifact.
        return {
            "block_id": self.block_id,
            "file_path": self.file_path,
            "offset": int(self.offset),
            "size": int(self.size),
            "digest": self.digest,
        }


@dataclass(frozen=True)
class DatasetSchemaColumn:
    """One inferred dataset column coordinate."""

    name: str
    dtype: str
    source: str
    nullable: bool = True

    def summary(self) -> dict[str, Any]:
        # Math: a schema column is the coordinate pair (name, dtype) plus
        # provenance. The set of these columns is the dataset shape basis.
        return {
            "name": self.name,
            "dtype": self.dtype,
            "source": self.source,
            "nullable": bool(self.nullable),
        }


@dataclass(frozen=True)
class DatasetAcquisitionArtifact:
    """Byte-budgeted dataset acquisition result."""

    source_kind: str
    dataset_id: str
    config: str
    split: str
    cache_dir: str
    metadata: Mapping[str, Any]
    acquired_files: tuple[AcquiredDatasetFile, ...]
    passive_blocks: tuple[DatasetPassiveBlock, ...]
    schema_columns: tuple[DatasetSchemaColumn, ...]
    skipped_files: tuple[Mapping[str, Any], ...]
    metrics: Mapping[str, Any]
    created_at: str = field(default_factory=utc_now)
    artifact_id: str | None = None

    def __post_init__(self) -> None:
        # Math: artifact id hashes source identity, schema, acquired support,
        # passive blocks, skips, and metrics while excluding chronology.
        if self.artifact_id is None:
            payload = self.summary(include_id=False)
            payload.pop("created_at", None)
            object.__setattr__(self, "artifact_id", stable_id("datasetacq", payload))

    @property
    def schema_digest(self) -> str:
        # Math: schema digest is a compact coordinate for the ordered column
        # basis used by later transform-space navigation.
        return _blake_hex(_canonical_bytes([column.summary() for column in self.schema_columns]))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: summary is the machine-consumable receipt for dataset entry,
        # schema, acquired metadata, and passive footer/header blocks.
        data = {
            "schema": SCHEMA,
            "source_kind": self.source_kind,
            "dataset_id": self.dataset_id,
            "config": self.config,
            "split": self.split,
            "cache_dir": self.cache_dir,
            "metadata": jsonable(self.metadata),
            "acquired_files": [item.summary() for item in self.acquired_files],
            "passive_blocks": [block.summary() for block in self.passive_blocks],
            "schema_columns": [column.summary() for column in self.schema_columns],
            "schema_digest": self.schema_digest,
            "skipped_files": list(jsonable(self.skipped_files)),
            "metrics": jsonable(self.metrics),
            "created_at": self.created_at,
        }
        if include_id:
            data["artifact_id"] = self.artifact_id
        return data


class DatasetAcquisitionEngine:
    """Acquire dataset metadata, schema, samples, and parquet footers."""

    def __init__(self, state_root: str | Path, *, workspace: str | Path | None = None, endpoint: str = DATASETS_ENDPOINT) -> None:
        # Math: state_root stores receipts; workspace resolves local datasets;
        # endpoint fixes the Dataset Viewer API source coordinate.
        self.state_root = Path(state_root).resolve()
        self.workspace = Path(workspace).resolve() if workspace is not None else self.state_root.parent.parent
        self.endpoint = str(endpoint).rstrip("/")
        self.root = self.state_root / DATASET_ACQUISITION_DIR
        self.root.mkdir(parents=True, exist_ok=True)

    def _endpoint_url(self, route: str, params: Mapping[str, Any]) -> str:
        # Math: API coordinate = endpoint/route plus URL-encoded parameter map.
        query = urllib.parse.urlencode({str(key): str(value) for key, value in params.items() if value is not None})
        return f"{self.endpoint}/{route.strip('/')}" + (f"?{query}" if query else "")

    def _request_bytes(self, url: str, *, byte_range: tuple[int, int] | None = None, timeout: int = 30) -> bytes:
        # Math: a range request selects a closed byte interval [a,b]; absent
        # range requests the full finite API response.
        headers = _headers()
        if byte_range is not None:
            start, end = byte_range
            headers["Range"] = f"bytes={int(start)}-{int(end)}"
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()

    def _request_json(self, url: str) -> Mapping[str, Any]:
        # Math: JSON API bytes project into the dataset metadata algebra.
        raw = json.loads(self._request_bytes(url).decode("utf-8"))
        return raw if isinstance(raw, Mapping) else {}

    def _request_head_size(self, url: str, timeout: int = 30) -> int:
        # Math: HEAD maps a shard URL to its byte mass without transferring
        # payload; missing content length contributes zero.
        request = urllib.request.Request(url, headers=_headers(), method="HEAD")
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return _safe_int(response.headers.get("Content-Length", 0))

    def _try_json(self, route: str, params: Mapping[str, Any]) -> tuple[Mapping[str, Any], str, str]:
        # Math: endpoint failures are preserved as skip/error evidence instead
        # of making acquisition a partial undefined function.
        url = self._endpoint_url(route, params)
        try:
            return self._request_json(url), url, ""
        except Exception as exc:
            return {}, url, repr(exc)

    def _select_split(self, splits_payload: Mapping[str, Any], *, config: str = "", split: str = "") -> tuple[str, str]:
        # Math: split selection maps a possibly many-split dataset to one entry
        # coordinate. Explicit config/split is preferred, then train, then first.
        rows = splits_payload.get("splits", ())
        candidates = [row for row in rows if isinstance(row, Mapping)] if isinstance(rows, Sequence) and not isinstance(rows, (str, bytes)) else []
        if not candidates:
            return config or "default", split or "train"
        if config and split:
            for row in candidates:
                if str(row.get("config", "")) == config and str(row.get("split", "")) == split:
                    return config, split
        if config:
            config_matches = [row for row in candidates if str(row.get("config", "")) == config]
            train_matches = [row for row in config_matches if str(row.get("split", "")) == (split or "train")]
            chosen = (train_matches or config_matches)
            if chosen:
                return str(chosen[0].get("config", config)), str(chosen[0].get("split", split or "train"))
        train = [row for row in candidates if str(row.get("split", "")) == (split or "train")]
        chosen = (train or candidates)[0]
        return str(chosen.get("config", config or "default")), str(chosen.get("split", split or "train"))

    def _schema_from_viewer(self, first_rows: Mapping[str, Any]) -> tuple[DatasetSchemaColumn, ...]:
        # Math: schema inference first uses declared Dataset Viewer features;
        # if absent, it infers column types from the bounded row sample.
        columns: list[DatasetSchemaColumn] = []
        features = first_rows.get("features", ())
        if isinstance(features, Sequence) and not isinstance(features, (str, bytes)):
            for feature in features:
                if not isinstance(feature, Mapping):
                    continue
                name = str(feature.get("name", ""))
                if name:
                    columns.append(DatasetSchemaColumn(name=name, dtype=_feature_dtype(feature), source="viewer_features"))
        if columns:
            return tuple(columns)
        by_name: dict[str, str] = {}
        rows = first_rows.get("rows", ())
        if isinstance(rows, Sequence) and not isinstance(rows, (str, bytes)):
            for row in rows:
                if isinstance(row, Mapping) and isinstance(row.get("row"), Mapping):
                    values = row["row"]
                elif isinstance(row, Mapping):
                    values = row
                else:
                    continue
                for key, value in values.items():
                    by_name.setdefault(str(key), _infer_value_type(value))
        return tuple(DatasetSchemaColumn(name=name, dtype=dtype, source="sample_rows") for name, dtype in sorted(by_name.items()))

    def _schema_from_local_file(self, path: Path, *, max_rows: int = 8) -> tuple[DatasetSchemaColumn, ...]:
        # Math: local schema inference samples a bounded prefix of rows and maps
        # each observed column to its first non-null type coordinate.
        if path.suffix.lower() in {".csv", ".tsv"}:
            delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
            with path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle, delimiter=delimiter)
                observed: dict[str, str] = {str(name): "unknown" for name in (reader.fieldnames or ())}
                for index, row in enumerate(reader):
                    if index >= max_rows:
                        break
                    for key, value in row.items():
                        if observed.get(str(key), "unknown") == "unknown":
                            observed[str(key)] = _infer_value_type(value)
            return tuple(DatasetSchemaColumn(name=name, dtype=dtype, source="local_csv") for name, dtype in sorted(observed.items()))
        if path.suffix.lower() in {".jsonl", ".json"}:
            rows: list[Mapping[str, Any]] = []
            if path.suffix.lower() == ".jsonl":
                for line in path.read_text(encoding="utf-8").splitlines()[:max_rows]:
                    try:
                        raw = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(raw, Mapping):
                        rows.append(raw)
            else:
                try:
                    raw_json = json.loads(path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    raw_json = []
                if isinstance(raw_json, Mapping):
                    rows = [raw_json]
                elif isinstance(raw_json, list):
                    rows = [row for row in raw_json[:max_rows] if isinstance(row, Mapping)]
            observed: dict[str, str] = {}
            for row in rows:
                for key, value in row.items():
                    observed.setdefault(str(key), _infer_value_type(value))
            return tuple(DatasetSchemaColumn(name=name, dtype=dtype, source="local_json") for name, dtype in sorted(observed.items()))
        return ()

    def _write_json_payload(
        self,
        *,
        cache_dir: Path,
        relative_path: str,
        source_url: str,
        payload: Mapping[str, Any],
        mode: str,
        config: str = "",
        split: str = "",
    ) -> AcquiredDatasetFile:
        # Math: JSON payloads are canonicalized before storage, so equal API
        # metadata produces equal byte/digest coordinates.
        data = _canonical_bytes(payload)
        path = cache_dir / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return AcquiredDatasetFile(
            relative_path=relative_path,
            path=str(path),
            source_url=source_url,
            mode=mode,
            original_size=len(data),
            bytes_written=len(data),
            digest=_blake_hex(data),
            config=config,
            split=split,
        )

    def _download_parquet_footer(
        self,
        *,
        source_url: str,
        cache_dir: Path,
        relative_path: str,
        original_size: int,
        max_footer_bytes: int,
        config: str,
        split: str,
    ) -> AcquiredDatasetFile:
        # Math: parquet schema/row-group metadata lives in the footer. Reading
        # the final 8 bytes gives footer length L; reading [N-L-8,N-1] avoids
        # downloading the full shard while preserving passive structural memory.
        size = int(original_size or self._request_head_size(source_url))
        if size <= 8:
            raise ValueError("parquet file too small for footer")
        tail = self._request_bytes(source_url, byte_range=(size - 8, size - 1))
        if len(tail) >= 8:
            tail = tail[-8:]
        if len(tail) != 8 or tail[-4:] != b"PAR1":
            raise ValueError("parquet footer magic missing")
        footer_len = struct.unpack("<I", tail[:4])[0]
        span = int(footer_len) + 8
        if span <= 8 or span > int(max_footer_bytes):
            raise ValueError(f"parquet footer span outside budget: {span}")
        footer = self._request_bytes(source_url, byte_range=(size - span, size - 1))
        if len(footer) > span:
            footer = footer[-span:]
        path = cache_dir / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(footer)
        return AcquiredDatasetFile(
            relative_path=relative_path,
            path=str(path),
            source_url=source_url,
            mode="parquet_footer",
            original_size=size,
            bytes_written=len(footer),
            digest=_blake_hex(footer),
            config=config,
            split=split,
        )

    def _passive_blocks_for_files(self, files: Sequence[AcquiredDatasetFile], *, chunk_size: int) -> tuple[DatasetPassiveBlock, ...]:
        # Math: every acquired metadata/footer file is partitioned into fixed
        # byte windows, giving passive memory coordinates B_i over the cache.
        blocks: list[DatasetPassiveBlock] = []
        width = max(1, int(chunk_size))
        for file in files:
            path = Path(file.path)
            if not path.exists() or not path.is_file():
                continue
            offset = 0
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(width), b""):
                    blocks.append(DatasetPassiveBlock(file_path=str(path), offset=offset, size=len(chunk), digest=_blake_hex(chunk)))
                    offset += len(chunk)
        return tuple(blocks)

    def acquire_local_cache(
        self,
        *,
        dataset_path: str | Path,
        max_local_files: int = 8,
        max_local_bytes: int = 2_000_000,
        passive_chunk_size: int = 65_536,
    ) -> DatasetAcquisitionArtifact:
        # Math: local-cache acquisition records existing files as passive
        # supports without copying bytes into the acquisition cache.
        path = Path(dataset_path)
        if not path.is_absolute():
            path = self.workspace / path
        files = sorted(item for item in path.rglob("*") if item.is_file() and item.suffix.lower() in DEFAULT_DATASET_SUFFIXES) if path.exists() and path.is_dir() else []
        acquired: list[AcquiredDatasetFile] = []
        skipped: list[Mapping[str, Any]] = []
        remaining = max(0, int(max_local_bytes))
        schema_columns: tuple[DatasetSchemaColumn, ...] = ()
        for file_path in files[: max(0, int(max_local_files))]:
            size = file_path.stat().st_size
            if size > remaining:
                skipped.append({"path": str(file_path), "size": size, "reason": "local file exceeds index budget"})
                continue
            if not schema_columns:
                schema_columns = self._schema_from_local_file(file_path)
            acquired.append(
                AcquiredDatasetFile(
                    relative_path=str(file_path.relative_to(path)),
                    path=str(file_path),
                    source_url=f"file://{file_path}",
                    mode="local_reference",
                    original_size=size,
                    bytes_written=0,
                    digest=_hash_file(file_path),
                )
            )
            remaining -= size
        blocks = self._passive_blocks_for_files(acquired, chunk_size=passive_chunk_size)
        metadata = {
            "dataset_path": str(path),
            "exists": path.exists(),
            "file_count": len(files),
            "byte_count": sum(item.stat().st_size for item in files),
        }
        metrics = {
            "source_available": int(path.exists() and path.is_dir()),
            "local_file_count": len(files),
            "indexed_file_count": len(acquired),
            "skipped_file_count": len(skipped),
            "bytes_written": 0,
            "bytes_indexed": sum(item.original_size for item in acquired),
            "passive_block_count": len(blocks),
            "schema_column_count": len(schema_columns),
            "bounded": int(path.exists() and path.is_dir() and bool(acquired)),
        }
        return DatasetAcquisitionArtifact(
            source_kind="local_cache",
            dataset_id=path.name,
            config="local",
            split="local",
            cache_dir=str(path),
            metadata=metadata,
            acquired_files=tuple(acquired),
            passive_blocks=blocks,
            schema_columns=schema_columns,
            skipped_files=tuple(skipped),
            metrics=metrics,
        )

    def acquire_hf_dataset(
        self,
        *,
        dataset_id: str,
        config: str = "",
        split: str = "",
        byte_budget: int = 500_000,
        max_json_bytes: int = 200_000,
        max_parquet_footers: int = 1,
        max_footer_bytes: int = 131_072,
        preview_rows: int = 10,
        passive_chunk_size: int = 65_536,
    ) -> DatasetAcquisitionArtifact:
        # Math: remote acquisition is a constrained selection over viewer JSON
        # metadata plus parquet footers, maximizing schema support under budget.
        dataset_id = str(dataset_id)
        cache_dir = self.root / _repo_slug(dataset_id)
        cache_dir.mkdir(parents=True, exist_ok=True)
        remaining = max(0, int(byte_budget))
        acquired: list[AcquiredDatasetFile] = []
        skipped: list[Mapping[str, Any]] = []

        validation, validation_url, validation_error = self._try_json("is-valid", {"dataset": dataset_id})
        splits_payload, splits_url, splits_error = self._try_json("splits", {"dataset": dataset_id})
        selected_config, selected_split = self._select_split(splits_payload, config=config, split=split)
        size_payload, size_url, size_error = self._try_json("size", {"dataset": dataset_id})
        parquet_payload, parquet_url, parquet_error = self._try_json("parquet", {"dataset": dataset_id})
        first_rows, first_rows_url, first_rows_error = self._try_json(
            "first-rows",
            {"dataset": dataset_id, "config": selected_config, "split": selected_split},
        )
        statistics, statistics_url, statistics_error = self._try_json(
            "statistics",
            {"dataset": dataset_id, "config": selected_config, "split": selected_split},
        )
        for label, error in (
            ("is-valid", validation_error),
            ("splits", splits_error),
            ("size", size_error),
            ("parquet", parquet_error),
            ("first-rows", first_rows_error),
            ("statistics", statistics_error),
        ):
            if error:
                skipped.append({"name": label, "reason": error})

        json_payloads = (
            ("viewer/is_valid.json", validation_url, validation, "viewer_is_valid", "", ""),
            ("viewer/splits.json", splits_url, splits_payload, "viewer_splits", "", ""),
            ("viewer/size.json", size_url, size_payload, "viewer_size", "", ""),
            ("viewer/parquet.json", parquet_url, parquet_payload, "viewer_parquet", "", ""),
            (f"viewer/{_repo_slug(selected_config)}/{_repo_slug(selected_split)}/first_rows.json", first_rows_url, first_rows, "viewer_first_rows", selected_config, selected_split),
            (f"viewer/{_repo_slug(selected_config)}/{_repo_slug(selected_split)}/statistics.json", statistics_url, statistics, "viewer_statistics", selected_config, selected_split),
        )
        for relative_path, url, payload, mode, row_config, row_split in json_payloads:
            if not payload:
                continue
            size = len(_canonical_bytes(payload))
            if size > int(max_json_bytes) or size > remaining:
                skipped.append({"name": relative_path, "size": size, "reason": "viewer JSON exceeds budget"})
                continue
            row = self._write_json_payload(
                cache_dir=cache_dir,
                relative_path=relative_path,
                source_url=url,
                payload=payload,
                mode=mode,
                config=row_config,
                split=row_split,
            )
            acquired.append(row)
            remaining -= row.bytes_written

        parquet_files = parquet_payload.get("parquet_files", ())
        parquet_rows = [row for row in parquet_files if isinstance(row, Mapping)] if isinstance(parquet_files, Sequence) and not isinstance(parquet_files, (str, bytes)) else []
        matching_parquet = [
            row
            for row in parquet_rows
            if str(row.get("config", "")) == selected_config and str(row.get("split", "")) == selected_split and str(row.get("url", ""))
        ]
        footer_count = 0
        for row in sorted(matching_parquet, key=lambda item: (_safe_int(item.get("size", 0)), str(item.get("filename", "")))):
            if footer_count >= max(0, int(max_parquet_footers)):
                skipped.append({"name": row.get("filename", ""), "reason": "parquet footer limit reached"})
                continue
            filename = str(row.get("filename", "shard.parquet"))
            relative_path = f"parquet_footer/{_repo_slug(selected_config)}/{_repo_slug(selected_split)}/{filename}.footer.bin"
            try:
                footer = self._download_parquet_footer(
                    source_url=str(row.get("url", "")),
                    cache_dir=cache_dir,
                    relative_path=relative_path,
                    original_size=_safe_int(row.get("size", 0)),
                    max_footer_bytes=max_footer_bytes,
                    config=selected_config,
                    split=selected_split,
                )
                if footer.bytes_written > remaining:
                    footer_path = Path(footer.path)
                    if footer_path.exists():
                        footer_path.unlink()
                    skipped.append({"name": filename, "size": footer.bytes_written, "reason": "parquet footer exceeds remaining budget"})
                    continue
                acquired.append(footer)
                remaining -= footer.bytes_written
                footer_count += 1
            except Exception as exc:
                skipped.append({"name": filename, "size": row.get("size", 0), "reason": repr(exc)})

        schema_columns = self._schema_from_viewer(first_rows)
        blocks = self._passive_blocks_for_files(acquired, chunk_size=passive_chunk_size)
        dataset_rows, split_rows = _dataset_row_count(size_payload, config=selected_config, split=selected_split)
        metadata = {
            "validation": validation,
            "selected_config": selected_config,
            "selected_split": selected_split,
            "split_count": len(splits_payload.get("splits", ())) if isinstance(splits_payload.get("splits", ()), Sequence) else 0,
            "parquet_file_count": len(parquet_rows),
            "matching_parquet_file_count": len(matching_parquet),
            "dataset_rows": dataset_rows,
            "split_rows": split_rows,
        }
        metrics = {
            "source_available": int(bool(validation) and not validation_error),
            "split_count": metadata["split_count"],
            "parquet_file_count": len(parquet_rows),
            "matching_parquet_file_count": len(matching_parquet),
            "preview_row_count": len(first_rows.get("rows", ())) if isinstance(first_rows.get("rows", ()), Sequence) else 0,
            "schema_column_count": len(schema_columns),
            "acquired_file_count": len(acquired),
            "parquet_footer_count": sum(1 for file in acquired if file.mode == "parquet_footer"),
            "viewer_json_count": sum(1 for file in acquired if file.mode.startswith("viewer_")),
            "passive_block_count": len(blocks),
            "skipped_file_count": len(skipped),
            "bytes_written": sum(file.bytes_written for file in acquired),
            "byte_budget": int(byte_budget),
            "budget_remaining": int(remaining),
            "dataset_row_count": dataset_rows,
            "split_row_count": split_rows,
            "bounded": int(bool(acquired) and bool(schema_columns)),
        }
        return DatasetAcquisitionArtifact(
            source_kind="hf_dataset_viewer",
            dataset_id=dataset_id,
            config=selected_config,
            split=selected_split,
            cache_dir=str(cache_dir),
            metadata=metadata,
            acquired_files=tuple(acquired),
            passive_blocks=blocks,
            schema_columns=schema_columns,
            skipped_files=tuple(skipped),
            metrics=metrics,
        )

    def build(
        self,
        *,
        dataset_id: str = "",
        dataset_path: str | Path | None = None,
        source_kind: str = "hf_dataset_viewer",
        config: str = "",
        split: str = "",
        byte_budget: int = 500_000,
        max_json_bytes: int = 200_000,
        max_parquet_footers: int = 1,
        max_footer_bytes: int = 131_072,
        preview_rows: int = 10,
        passive_chunk_size: int = 65_536,
        max_local_files: int = 8,
        max_local_bytes: int = 2_000_000,
    ) -> DatasetAcquisitionArtifact:
        # Math: build dispatches between identity-over-local-cache and bounded
        # remote Dataset Viewer acquisition.
        if source_kind == "local_cache" or (dataset_path and not dataset_id):
            return self.acquire_local_cache(
                dataset_path=dataset_path or "",
                max_local_files=max_local_files,
                max_local_bytes=max_local_bytes,
                passive_chunk_size=passive_chunk_size,
            )
        return self.acquire_hf_dataset(
            dataset_id=dataset_id,
            config=config,
            split=split,
            byte_budget=byte_budget,
            max_json_bytes=max_json_bytes,
            max_parquet_footers=max_parquet_footers,
            max_footer_bytes=max_footer_bytes,
            preview_rows=preview_rows,
            passive_chunk_size=passive_chunk_size,
        )

    def write_artifact(self, artifact: DatasetAcquisitionArtifact) -> Path:
        # Math: artifact path is keyed by content id, so equivalent acquisition
        # receipts converge to the same reopen coordinate.
        path = self.root / f"{artifact.artifact_id}.dataset_acquisition.json"
        path.write_text(canonical_json(artifact.summary()) + "\n", encoding="utf-8")
        return path

    def append_manifest_once(self, artifact: DatasetAcquisitionArtifact, artifact_path: str | Path) -> Path:
        # Math: acquisition manifest append is idempotent by artifact id.
        path = self.state_root / DATASET_ACQUISITION_MANIFEST
        existing = _load_jsonl(path)
        row = {
            "schema": SCHEMA,
            "artifact_id": artifact.artifact_id,
            "source_kind": artifact.source_kind,
            "dataset_id": artifact.dataset_id,
            "config": artifact.config,
            "split": artifact.split,
            "cache_dir": artifact.cache_dir,
            "path": str(artifact_path),
            "schema_digest": artifact.schema_digest,
            "bytes_written": artifact.metrics.get("bytes_written", 0),
            "created_at": artifact.created_at,
        }
        if not any(str(item.get("artifact_id", "")) == str(artifact.artifact_id) for item in existing):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def append_capability_manifest_once(self, artifact: DatasetAcquisitionArtifact, artifact_path: str | Path) -> Path:
        # Math: capability manifest row makes the dataset-acquisition action
        # visible to self-model and gap planning.
        path = self.state_root / CAPABILITY_MANIFEST
        existing = _load_jsonl(path)
        row = {
            "module": "dataset_acquisition",
            "capability": "dataset_viewer_schema_sample_parquet_footer_acquisition",
            "schema": SCHEMA,
            "artifact_id": artifact.artifact_id,
            "path": str(artifact_path),
            "status": "bounded" if artifact.metrics.get("bounded", 0) else "heuristic",
            "source_kind": artifact.source_kind,
            "dataset_id": artifact.dataset_id,
            "schema_digest": artifact.schema_digest,
            "bytes_written": artifact.metrics.get("bytes_written", 0),
            "created_at": artifact.created_at,
        }
        if not any(str(item.get("module", "")) == "dataset_acquisition" for item in existing):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def build_and_write(self, **kwargs: Any) -> tuple[DatasetAcquisitionArtifact, Path, Path]:
        # Math: build_and_write composes acquisition, artifact materialization,
        # manifest support, and capability evidence into one operator action.
        artifact = self.build(**kwargs)
        artifact_path = self.write_artifact(artifact)
        manifest_path = self.append_manifest_once(artifact, artifact_path)
        self.append_capability_manifest_once(artifact, artifact_path)
        return artifact, artifact_path, manifest_path


__all__ = [
    "DATASET_ACQUISITION_DIR",
    "DATASET_ACQUISITION_MANIFEST",
    "AcquiredDatasetFile",
    "DatasetAcquisitionArtifact",
    "DatasetAcquisitionEngine",
    "DatasetPassiveBlock",
    "DatasetSchemaColumn",
]
