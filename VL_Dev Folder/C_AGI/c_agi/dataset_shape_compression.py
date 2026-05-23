"""Dataset acquisition artifacts compressed into reusable shape coordinates.

This module turns dataset acquisition receipts into a smaller transform basis:
schema atoms, sample-row prototypes, passive footer/block atoms, compression
laws, and an optional machine-readable information-splat basis. It does not
render a UI. The splat basis is a spatial density encoding over information
atoms so later operators can navigate dataset structure without materializing
full rows or shards.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .dataset_acquisition import DATASET_ACQUISITION_MANIFEST
from .shape import shape_signature, signature_metrics
from .types import canonical_json, jsonable, stable_id, utc_now


SCHEMA = "c_agi.dataset_shape_compression.v1"
DATASET_SHAPE_COMPRESSION_DIR = "dataset_shape_compression"
DATASET_SHAPE_COMPRESSION_MANIFEST = "dataset_shape_compression_manifest.jsonl"
CAPABILITY_MANIFEST = "capability_manifest.jsonl"


def _canonical_bytes(value: Any) -> bytes:
    # Math: canonical JSON sigma(x) is the byte normal form for all shape
    # atoms, transform coordinates, splats, and artifact ids.
    return canonical_json(value).encode("utf-8")


def _blake_hex(value: bytes, *, digest_size: int = 32) -> str:
    # Math: BLAKE2b maps arbitrary finite information into a fixed-width
    # coordinate lane used by shape atoms and passive transforms.
    return hashlib.blake2b(bytes(value), digest_size=int(digest_size)).hexdigest()


def _load_json(path: Path) -> Mapping[str, Any]:
    # Math: artifact loading is a partial inverse from JSON bytes to a mapping;
    # malformed files contribute the empty descriptor.
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, Mapping) else {}


def _load_jsonl(path: Path) -> tuple[Mapping[str, Any], ...]:
    # Math: manifest rows are a finite ordered support set. Invalid rows have
    # zero measure and are skipped.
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


def _safe_int(value: Any, default: int = 0) -> int:
    # Math: byte counts, depths, and row counts live in N; malformed values map
    # to a neutral default.
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _safe_float(value: Any, default: float = 0.0) -> float:
    # Math: continuous metrics are projected into R with malformed values mapped
    # to a stable default.
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _sequence(value: Any) -> tuple[Any, ...]:
    # Math: many JSON fields are optional sequences; this projection gives a
    # finite tuple carrier while rejecting strings as scalar atoms.
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return tuple(value)
    return ()


def _digest_center(digest: str) -> tuple[float, float, float]:
    # Math: the first 48 digest bits are mapped from [0,65535] into [-1,1]^3.
    # This creates a deterministic spatial coordinate for nonvisual navigation.
    clean = (digest or _blake_hex(b"empty"))[:12].ljust(12, "0")
    coords: list[float] = []
    for index in range(0, 12, 4):
        raw = int(clean[index : index + 4], 16)
        coords.append(round((raw / 65535.0) * 2.0 - 1.0, 6))
    return tuple(coords)  # type: ignore[return-value]


def _byte_entropy(data: bytes) -> float:
    # Math: byte entropy H = -sum p_i log2(p_i), estimated over the acquired
    # metadata/footer bytes as a local shape-complexity measure.
    if not data:
        return 0.0
    counts: dict[int, int] = {}
    for byte in data:
        counts[byte] = counts.get(byte, 0) + 1
    total = float(len(data))
    return float(-sum((count / total) * math.log2(count / total) for count in counts.values()))


def _read_bounded_bytes(path: Path, limit: int = 262_144) -> bytes:
    # Math: bounded reads cap active-memory cost at limit bytes while retaining
    # enough signal to estimate entropy and digest local shape.
    try:
        with path.open("rb") as handle:
            return handle.read(max(0, int(limit)))
    except OSError:
        return b""


def load_dataset_acquisition_artifact(path: str | Path) -> Mapping[str, Any]:
    # Math: public loader reopens one dataset acquisition coordinate for the
    # compression engine and tests.
    return _load_json(Path(path))


def load_dataset_shape_compression_artifact(path: str | Path) -> Mapping[str, Any]:
    # Math: public loader reopens one compressed dataset shape coordinate for
    # downstream model/VL coupling without re-reading source dataset bytes.
    return _load_json(Path(path))


@dataclass(frozen=True)
class DatasetShapeAtom:
    """One compressed dataset shape atom."""

    atom_kind: str
    name: str
    digest: str
    metrics: Mapping[str, Any]
    payload: Mapping[str, Any]
    coordinate: str | None = None

    def __post_init__(self) -> None:
        # Math: atom coordinate hashes kind, name, digest, metrics, and payload;
        # equal shape atoms become identical navigation targets.
        if self.coordinate is None:
            object.__setattr__(
                self,
                "coordinate",
                stable_id(
                    "dshapeatom",
                    {
                        "atom_kind": self.atom_kind,
                        "name": self.name,
                        "digest": self.digest,
                        "metrics": self.metrics,
                        "payload": self.payload,
                    },
                ),
            )

    def summary(self) -> dict[str, Any]:
        # Math: summary is the finite vector for one dataset shape atom.
        return {
            "coordinate": self.coordinate,
            "atom_kind": self.atom_kind,
            "name": self.name,
            "digest": self.digest,
            "metrics": jsonable(self.metrics),
            "payload": jsonable(self.payload),
        }


@dataclass(frozen=True)
class DatasetTransformCoordinate:
    """A possible transform from dataset ground shape to a shape atom."""

    transform_kind: str
    input_coordinate: str
    output_coordinate: str
    inverse_constraint: Mapping[str, Any]
    depth: int
    iteration: int
    time_t: int
    metrics: Mapping[str, Any]
    reverse_coordinate: str | None = None
    transform_id: str | None = None

    def __post_init__(self) -> None:
        # Math: reverse_coordinate is the passive inverse lane. It is not a
        # guarantee that every payload byte can be reconstructed; it states the
        # exact constraint for navigating from output back to input.
        if self.reverse_coordinate is None:
            object.__setattr__(
                self,
                "reverse_coordinate",
                stable_id(
                    "dshapereverse",
                    {
                        "transform_kind": self.transform_kind,
                        "reverse_input": self.output_coordinate,
                        "reverse_output": self.input_coordinate,
                        "inverse_constraint": self.inverse_constraint,
                        "depth": max(0, int(self.depth) - 1),
                        "iteration": int(self.iteration),
                        "time_t": int(self.time_t),
                    },
                ),
            )
        # Math: transform id hashes source, destination, inverse constraint,
        # depth, iteration, time, and reverse coordinate so transforms carry
        # passive structural history and reversible navigation metadata.
        if self.transform_id is None:
            object.__setattr__(
                self,
                "transform_id",
                stable_id(
                    "dshapetransform",
                    {
                        "transform_kind": self.transform_kind,
                        "input_coordinate": self.input_coordinate,
                        "output_coordinate": self.output_coordinate,
                        "inverse_constraint": self.inverse_constraint,
                        "depth": self.depth,
                        "iteration": self.iteration,
                        "time_t": self.time_t,
                        "reverse_coordinate": self.reverse_coordinate,
                        "metrics": self.metrics,
                    },
                ),
            )

    def summary(self) -> dict[str, Any]:
        # Math: this is a bounded transform coordinate over dataset shape space.
        return {
            "transform_id": self.transform_id,
            "transform_kind": self.transform_kind,
            "input_coordinate": self.input_coordinate,
            "output_coordinate": self.output_coordinate,
            "inverse_constraint": jsonable(self.inverse_constraint),
            "depth": int(self.depth),
            "iteration": int(self.iteration),
            "time_t": int(self.time_t),
            "reverse_coordinate": self.reverse_coordinate,
            "metrics": jsonable(self.metrics),
        }


@dataclass(frozen=True)
class InformationSplat:
    """Machine-readable Gaussian-like density coordinate for one shape atom."""

    atom_coordinate: str
    center: tuple[float, float, float]
    covariance_diag: tuple[float, float, float]
    mass: float
    basis: Mapping[str, Any]
    splat_id: str | None = None

    def __post_init__(self) -> None:
        # Math: a splat is the tuple (center, diagonal covariance, mass). It is
        # a density approximation over information atoms, not a rendered image.
        if self.splat_id is None:
            object.__setattr__(
                self,
                "splat_id",
                stable_id(
                    "infosplat",
                    {
                        "atom_coordinate": self.atom_coordinate,
                        "center": self.center,
                        "covariance_diag": self.covariance_diag,
                        "mass": self.mass,
                        "basis": self.basis,
                    },
                ),
            )

    def summary(self) -> dict[str, Any]:
        # Math: summary is a passive density packet usable for spatial indexing.
        return {
            "splat_id": self.splat_id,
            "atom_coordinate": self.atom_coordinate,
            "center": list(self.center),
            "covariance_diag": list(self.covariance_diag),
            "mass": float(self.mass),
            "basis": jsonable(self.basis),
        }


@dataclass(frozen=True)
class DatasetShapeCompressionArtifact:
    """Dataset acquisition compressed into shape laws and transform coordinates."""

    source_artifact_id: str
    dataset_id: str
    config: str
    split: str
    schema_digest: str
    shape_atoms: tuple[DatasetShapeAtom, ...]
    transforms: tuple[DatasetTransformCoordinate, ...]
    compression_laws: tuple[Mapping[str, Any], ...]
    information_splats: tuple[InformationSplat, ...]
    metrics: Mapping[str, Any]
    created_at: str = field(default_factory=utc_now)
    artifact_id: str | None = None

    def __post_init__(self) -> None:
        # Math: artifact id hashes source, atom basis, transform set, law set,
        # splat basis, and metrics while excluding chronology.
        if self.artifact_id is None:
            payload = self.summary(include_id=False)
            payload.pop("created_at", None)
            object.__setattr__(self, "artifact_id", stable_id("datasetshape", payload))

    @property
    def transform_digest(self) -> str:
        # Math: transform digest is the compact address of all possible local
        # dataset-shape transforms emitted by this artifact.
        return _blake_hex(_canonical_bytes([transform.summary() for transform in self.transforms]))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: summary is the passive memory packet for dataset shape
        # compression: atoms A, transforms T, laws L, splat density S.
        data = {
            "schema": SCHEMA,
            "source_artifact_id": self.source_artifact_id,
            "dataset_id": self.dataset_id,
            "config": self.config,
            "split": self.split,
            "schema_digest": self.schema_digest,
            "transform_digest": self.transform_digest,
            "shape_atoms": [atom.summary() for atom in self.shape_atoms],
            "transforms": [transform.summary() for transform in self.transforms],
            "compression_laws": list(jsonable(self.compression_laws)),
            "information_splats": [splat.summary() for splat in self.information_splats],
            "metrics": jsonable(self.metrics),
            "created_at": self.created_at,
        }
        if include_id:
            data["artifact_id"] = self.artifact_id
        return data


class DatasetShapeCompressionEngine:
    """Build dataset-to-shape compression artifacts."""

    def __init__(self, state_root: str | Path, *, workspace: str | Path | None = None) -> None:
        # Math: state_root stores artifacts and manifests; workspace is retained
        # as the shared coordinate origin for local paths.
        self.state_root = Path(state_root).resolve()
        self.workspace = Path(workspace).resolve() if workspace is not None else self.state_root.parent.parent
        self.root = self.state_root / DATASET_SHAPE_COMPRESSION_DIR
        self.root.mkdir(parents=True, exist_ok=True)

    def latest_dataset_acquisition_path(self) -> Path:
        # Math: latest acquisition is the manifest row with maximal created_at,
        # a chronological selector over content-addressed dataset sources.
        rows = _load_jsonl(self.state_root / DATASET_ACQUISITION_MANIFEST)
        if not rows:
            raise FileNotFoundError("no dataset acquisition manifest rows found")
        latest = max(rows, key=lambda row: str(row.get("created_at", "")))
        path = Path(str(latest.get("path", "")))
        if not path.exists():
            raise FileNotFoundError(f"dataset acquisition artifact missing: {path}")
        return path

    def _column_atoms(self, artifact: Mapping[str, Any]) -> tuple[DatasetShapeAtom, ...]:
        # Math: each schema column becomes one atom in the dataset shape basis.
        atoms: list[DatasetShapeAtom] = []
        for index, column in enumerate(_sequence(artifact.get("schema_columns", ()))):
            if not isinstance(column, Mapping):
                continue
            name = str(column.get("name", f"column_{index}"))
            dtype = str(column.get("dtype", "unknown"))
            payload = {
                "name": name,
                "dtype": dtype,
                "nullable": bool(column.get("nullable", True)),
                "source": str(column.get("source", "")),
                "index": index,
            }
            digest = _blake_hex(_canonical_bytes(payload))
            atoms.append(
                DatasetShapeAtom(
                    atom_kind="schema_column",
                    name=name,
                    digest=digest,
                    metrics={"index": index, "name_length": len(name), "dtype_length": len(dtype)},
                    payload=payload,
                )
            )
        return tuple(atoms)

    def _sample_atoms(self, artifact: Mapping[str, Any], *, max_sample_rows: int) -> tuple[DatasetShapeAtom, ...]:
        # Math: bounded row samples are compressed into shape signatures rather
        # than stored as row payloads, preserving row-form evidence at low cost.
        atoms: list[DatasetShapeAtom] = []
        for file in _sequence(artifact.get("acquired_files", ())):
            if not isinstance(file, Mapping) or str(file.get("mode", "")) != "viewer_first_rows":
                continue
            payload = _load_json(Path(str(file.get("path", ""))))
            rows = _sequence(payload.get("rows", ()))
            for index, row in enumerate(rows[: max(0, int(max_sample_rows))]):
                if isinstance(row, Mapping) and isinstance(row.get("row"), Mapping):
                    values = row["row"]
                elif isinstance(row, Mapping):
                    values = row
                else:
                    continue
                row_json = canonical_json(values)
                signature = shape_signature(row_json)
                metrics = signature_metrics(signature)
                signature_digest = str(signature.get("shape_hash") or signature.get("simhash64") or _blake_hex(_canonical_bytes(signature)))
                atoms.append(
                    DatasetShapeAtom(
                        atom_kind="sample_row_shape",
                        name=f"row_{index}",
                        digest=signature_digest,
                        metrics={**metrics, "field_count": len(values), "row_index": index},
                        payload={"row_index": index, "signature": signature, "field_names": sorted(str(key) for key in values.keys())},
                    )
                )
        return tuple(atoms)

    def _file_atoms(self, artifact: Mapping[str, Any]) -> tuple[DatasetShapeAtom, ...]:
        # Math: acquired viewer JSON and parquet footers are compressed into
        # digest/entropy atoms, making passive bytes navigable by shape.
        atoms: list[DatasetShapeAtom] = []
        for index, file in enumerate(_sequence(artifact.get("acquired_files", ()))):
            if not isinstance(file, Mapping):
                continue
            path = Path(str(file.get("path", "")))
            data = _read_bounded_bytes(path)
            mode = str(file.get("mode", "file"))
            digest = str(file.get("digest") or _blake_hex(data))
            name = str(file.get("relative_path", path.name or f"file_{index}"))
            atoms.append(
                DatasetShapeAtom(
                    atom_kind="passive_file_shape",
                    name=name,
                    digest=digest,
                    metrics={
                        "index": index,
                        "bytes_written": _safe_int(file.get("bytes_written", len(data))),
                        "original_size": _safe_int(file.get("original_size", len(data))),
                        "byte_entropy": round(_byte_entropy(data), 6),
                        "is_footer": int(mode == "parquet_footer"),
                    },
                    payload={"mode": mode, "relative_path": name, "path": str(path), "config": file.get("config", ""), "split": file.get("split", "")},
                )
            )
        return tuple(atoms)

    def _passive_block_atoms(self, artifact: Mapping[str, Any]) -> tuple[DatasetShapeAtom, ...]:
        # Math: passive blocks are already digest-addressed; these atoms expose
        # block size and source path as shape coordinates.
        atoms: list[DatasetShapeAtom] = []
        for index, block in enumerate(_sequence(artifact.get("passive_blocks", ()))):
            if not isinstance(block, Mapping):
                continue
            digest = str(block.get("digest", ""))
            size = _safe_int(block.get("size", 0))
            atoms.append(
                DatasetShapeAtom(
                    atom_kind="passive_block_shape",
                    name=f"block_{index}",
                    digest=digest,
                    metrics={"index": index, "size": size, "offset": _safe_int(block.get("offset", 0))},
                    payload={"block_id": block.get("block_id", ""), "file_path": block.get("file_path", "")},
                )
            )
        return tuple(atoms)

    def _compression_laws(self, artifact: Mapping[str, Any], atoms: Sequence[DatasetShapeAtom]) -> tuple[Mapping[str, Any], ...]:
        # Math: laws summarize repeated atom families as reusable transform
        # rules. Estimated gain is source byte mass minus law byte mass.
        metrics = artifact.get("metrics", {}) if isinstance(artifact.get("metrics", {}), Mapping) else {}
        source_bytes = _safe_int(metrics.get("bytes_written", 0))
        grouped: dict[str, list[DatasetShapeAtom]] = {}
        for atom in atoms:
            grouped.setdefault(atom.atom_kind, []).append(atom)
        laws: list[Mapping[str, Any]] = []
        for kind, group in sorted(grouped.items()):
            law_payload = {
                "law_kind": f"{kind}_basis",
                "atom_kind": kind,
                "atom_count": len(group),
                "atom_digest": _blake_hex(_canonical_bytes([atom.digest for atom in group])),
            }
            law_bytes = len(_canonical_bytes(law_payload))
            laws.append(
                {
                    **law_payload,
                    "law_bytes": law_bytes,
                    "estimated_source_bytes": source_bytes,
                    "estimated_gain": max(0, source_bytes - law_bytes),
                    "proof_status": "bounded",
                }
            )
        return tuple(laws)

    def _information_splats(self, atoms: Sequence[DatasetShapeAtom], *, enabled: bool) -> tuple[InformationSplat, ...]:
        # Math: each atom becomes a Gaussian-like density packet. Center comes
        # from digest; covariance shrinks as byte/count evidence grows; mass is
        # log(1+evidence_mass). This is useful as navigable density, not UI.
        if not enabled:
            return ()
        splats: list[InformationSplat] = []
        for atom in atoms:
            metrics = dict(atom.metrics)
            size = max(1.0, _safe_float(metrics.get("bytes_written", metrics.get("byte_count", metrics.get("size", 1.0))), 1.0))
            count = max(1.0, _safe_float(metrics.get("field_count", metrics.get("index", 1.0)), 1.0))
            entropy = max(0.0, _safe_float(metrics.get("byte_entropy", 0.0)))
            radius = 1.0 / math.sqrt(size + count)
            covariance = (
                round(max(0.000001, radius), 8),
                round(max(0.000001, radius * (1.0 + entropy / 8.0)), 8),
                round(max(0.000001, radius * (1.0 + len(atom.atom_kind) / 32.0)), 8),
            )
            splats.append(
                InformationSplat(
                    atom_coordinate=str(atom.coordinate),
                    center=_digest_center(atom.digest),
                    covariance_diag=covariance,
                    mass=round(math.log1p(size + count), 8),
                    basis={"atom_kind": atom.atom_kind, "name": atom.name, "digest": atom.digest},
                )
            )
        return tuple(splats)

    def _transforms(
        self,
        *,
        artifact: Mapping[str, Any],
        atoms: Sequence[DatasetShapeAtom],
        splats: Sequence[InformationSplat],
    ) -> tuple[DatasetTransformCoordinate, ...]:
        # Math: transforms connect the confirmed dataset ground coordinate to
        # each atom/splat coordinate with inverse constraints from source digest.
        # time_t = depth * 1_000_000 + iteration is a monotone navigation clock:
        # depth dominates iteration, so all depth-1 atom transforms precede all
        # depth-2 density transforms without needing wall-clock time.
        source_id = str(artifact.get("artifact_id", ""))
        ground = stable_id(
            "datasetground",
            {
                "source_artifact_id": source_id,
                "dataset_id": artifact.get("dataset_id", ""),
                "config": artifact.get("config", ""),
                "split": artifact.get("split", ""),
                "schema_digest": artifact.get("schema_digest", ""),
            },
        )
        transforms: list[DatasetTransformCoordinate] = []
        for iteration, atom in enumerate(atoms):
            time_t = 1_000_000 + int(iteration)
            inverse_constraint = {
                "source_artifact_id": source_id,
                "required_digest": atom.digest,
                "atom_kind": atom.atom_kind,
                "reverse_input_coordinate": str(atom.coordinate),
                "reverse_output_coordinate": ground,
                "reverse_condition": "digest and atom_kind must match before returning to dataset ground",
                "depth": 1,
                "iteration": int(iteration),
                "time_t": time_t,
            }
            transforms.append(
                DatasetTransformCoordinate(
                    transform_kind=f"{atom.atom_kind}_transform",
                    input_coordinate=ground,
                    output_coordinate=str(atom.coordinate),
                    inverse_constraint=inverse_constraint,
                    depth=1,
                    iteration=iteration,
                    time_t=time_t,
                    metrics=atom.metrics,
                )
            )
        offset = len(transforms)
        for index, splat in enumerate(splats):
            iteration = offset + index
            time_t = 2_000_000 + int(index)
            inverse_constraint = {
                "atom_coordinate": splat.atom_coordinate,
                "mass": splat.mass,
                "reverse_input_coordinate": str(splat.splat_id),
                "reverse_output_coordinate": str(splat.atom_coordinate),
                "reverse_condition": "splat mass and atom coordinate must match before collapsing density to atom",
                "depth": 2,
                "iteration": int(iteration),
                "time_t": time_t,
            }
            transforms.append(
                DatasetTransformCoordinate(
                    transform_kind="information_splat_density_transform",
                    input_coordinate=str(splat.atom_coordinate),
                    output_coordinate=str(splat.splat_id),
                    inverse_constraint=inverse_constraint,
                    depth=2,
                    iteration=iteration,
                    time_t=time_t,
                    metrics={"mass": splat.mass, "covariance_trace": sum(splat.covariance_diag)},
                )
            )
        return tuple(transforms)

    def build(
        self,
        *,
        acquisition_artifact_path: str | Path | None = None,
        max_sample_rows: int = 8,
        include_information_splats: bool = True,
    ) -> DatasetShapeCompressionArtifact:
        # Math: build maps one dataset acquisition artifact A into compressed
        # shape atom basis S(A), transform coordinates T(A), and laws L(A).
        artifact_path = Path(acquisition_artifact_path) if acquisition_artifact_path else self.latest_dataset_acquisition_path()
        acquisition = load_dataset_acquisition_artifact(artifact_path)
        source_id = str(acquisition.get("artifact_id", ""))
        column_atoms = self._column_atoms(acquisition)
        sample_atoms = self._sample_atoms(acquisition, max_sample_rows=max_sample_rows)
        file_atoms = self._file_atoms(acquisition)
        block_atoms = self._passive_block_atoms(acquisition)
        atoms = tuple(column_atoms + sample_atoms + file_atoms + block_atoms)
        splats = self._information_splats(atoms, enabled=include_information_splats)
        transforms = self._transforms(artifact=acquisition, atoms=atoms, splats=splats)
        laws = self._compression_laws(acquisition, atoms)
        source_metrics = acquisition.get("metrics", {}) if isinstance(acquisition.get("metrics", {}), Mapping) else {}
        source_bytes = _safe_int(source_metrics.get("bytes_written", 0))
        basis_bytes = len(_canonical_bytes([atom.summary() for atom in atoms] + list(laws)))
        metrics = {
            "bounded": int(bool(atoms) and bool(column_atoms)),
            "source_bytes_written": source_bytes,
            "shape_basis_bytes": basis_bytes,
            "shape_to_source_ratio": float(basis_bytes / max(source_bytes, 1)),
            "shape_atom_count": len(atoms),
            "schema_column_count": len(column_atoms),
            "sample_shape_count": len(sample_atoms),
            "passive_file_shape_count": len(file_atoms),
            "passive_block_shape_count": len(block_atoms),
            "compression_law_count": len(laws),
            "transform_count": len(transforms),
            "information_splat_count": len(splats),
        }
        return DatasetShapeCompressionArtifact(
            source_artifact_id=source_id,
            dataset_id=str(acquisition.get("dataset_id", "")),
            config=str(acquisition.get("config", "")),
            split=str(acquisition.get("split", "")),
            schema_digest=str(acquisition.get("schema_digest", "")),
            shape_atoms=atoms,
            transforms=transforms,
            compression_laws=laws,
            information_splats=splats,
            metrics=metrics,
        )

    def write_artifact(self, artifact: DatasetShapeCompressionArtifact) -> Path:
        # Math: artifact path is keyed by shape-compression id, preserving a
        # stable reopen coordinate for equivalent source shape bases.
        path = self.root / f"{artifact.artifact_id}.dataset_shape_compression.json"
        path.write_text(canonical_json(artifact.summary()) + "\n", encoding="utf-8")
        return path

    def append_manifest_once(self, artifact: DatasetShapeCompressionArtifact, artifact_path: str | Path) -> Path:
        # Math: manifest append is idempotent by artifact id.
        path = self.state_root / DATASET_SHAPE_COMPRESSION_MANIFEST
        existing = _load_jsonl(path)
        row = {
            "schema": SCHEMA,
            "artifact_id": artifact.artifact_id,
            "source_artifact_id": artifact.source_artifact_id,
            "dataset_id": artifact.dataset_id,
            "config": artifact.config,
            "split": artifact.split,
            "schema_digest": artifact.schema_digest,
            "transform_digest": artifact.transform_digest,
            "path": str(artifact_path),
            "shape_atom_count": artifact.metrics.get("shape_atom_count", 0),
            "transform_count": artifact.metrics.get("transform_count", 0),
            "created_at": artifact.created_at,
        }
        if not any(str(item.get("artifact_id", "")) == str(artifact.artifact_id) for item in existing):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def append_capability_manifest_once(self, artifact: DatasetShapeCompressionArtifact, artifact_path: str | Path) -> Path:
        # Math: capability row exposes the compression transform to self-model.
        path = self.state_root / CAPABILITY_MANIFEST
        existing = _load_jsonl(path)
        row = {
            "module": "dataset_shape_compression",
            "capability": "dataset_schema_sample_footer_to_shape_transform_basis",
            "schema": SCHEMA,
            "artifact_id": artifact.artifact_id,
            "path": str(artifact_path),
            "status": "bounded" if artifact.metrics.get("bounded", 0) else "heuristic",
            "dataset_id": artifact.dataset_id,
            "transform_digest": artifact.transform_digest,
            "shape_atom_count": artifact.metrics.get("shape_atom_count", 0),
            "created_at": artifact.created_at,
        }
        if not any(
            str(item.get("module", "")) == "dataset_shape_compression"
            and str(item.get("artifact_id", "")) == str(artifact.artifact_id)
            for item in existing
        ):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def build_and_write(self, **kwargs: Any) -> tuple[DatasetShapeCompressionArtifact, Path, Path]:
        # Math: build_and_write composes shape compression, artifact
        # materialization, manifest support, and capability evidence.
        artifact = self.build(**kwargs)
        artifact_path = self.write_artifact(artifact)
        manifest_path = self.append_manifest_once(artifact, artifact_path)
        self.append_capability_manifest_once(artifact, artifact_path)
        return artifact, artifact_path, manifest_path


__all__ = [
    "DATASET_SHAPE_COMPRESSION_DIR",
    "DATASET_SHAPE_COMPRESSION_MANIFEST",
    "DatasetShapeAtom",
    "DatasetShapeCompressionArtifact",
    "DatasetShapeCompressionEngine",
    "DatasetTransformCoordinate",
    "InformationSplat",
    "load_dataset_acquisition_artifact",
    "load_dataset_shape_compression_artifact",
]
