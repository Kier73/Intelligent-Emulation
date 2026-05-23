"""
vl_model_stage.py

Ground byte-model or hardware-emulation stages, then navigate between them as
S3 coordinates. This is the practical form of "bgpt as ground, navigate to a
better version": a better version is represented as a target byte structure
with explicit capability and system receipts, not as an unsupported claim.
"""

from __future__ import annotations

import json
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

try:
    from .vl_blm import CoordinateResolutionEngine
    from .vl_geometry import CHIRAL_LEFT, Quaternion, TemporalDaemon, continuity_coordinate, quaternion_slerp
    from .vl_map import GroundRecord
except ImportError:
    from vl_blm import CoordinateResolutionEngine
    from vl_geometry import CHIRAL_LEFT, Quaternion, TemporalDaemon, continuity_coordinate, quaternion_slerp
    from vl_map import GroundRecord


@dataclass
class ArtifactDigest:
    """
    Digest receipt for one file that participates in a model stage.

    For large weights, the digest is streamed in chunks so the file never has
    to be loaded into memory.
    """

    role: str
    path: str
    size_bytes: int
    sha256: str

    def to_dict(self) -> Dict[str, object]:
        """Return a JSON-safe artifact receipt."""
        return {
            "role": self.role,
            "path": self.path,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
        }


def digest_file(path: str | Path, role: str, chunk_size: int = 4 * 1024 * 1024) -> ArtifactDigest:
    """
    Stream a SHA-256 digest for a file artifact.

    Math: SHA-256 updates compose over byte chunks, so H(a||b||c) can be
    computed incrementally without changing the final digest.
    """
    file_path = Path(path)
    h = hashlib.sha256()
    with file_path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return ArtifactDigest(
        role=role,
        path=str(file_path),
        size_bytes=file_path.stat().st_size,
        sha256=h.hexdigest(),
    )


def combined_artifact_digest(artifacts: Sequence[ArtifactDigest]) -> str:
    """
    Hash an ordered artifact receipt list into one stage component digest.

    Math: each artifact digest is already a byte-coordinate summary; hashing
    their canonical JSON list gives the stage-level coordinate anchor.
    """
    rows = [artifact.to_dict() for artifact in artifacts]
    data = json.dumps(rows, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


@dataclass
class ModelStageSpec:
    """
    Canonical byte description of a model or emulated hardware stage.

    The digest fields may point to real weight/system bytes when available, or
    to synthetic/emulated receipts when exploring future stages.
    """

    name: str
    stage_label: str
    architecture_digest: str
    weights_digest: str
    hardware_profile: Dict[str, object] = field(default_factory=dict)
    capability_vector: Dict[str, float] = field(default_factory=dict)
    artifact_receipts: List[Dict[str, object]] = field(default_factory=list)
    notes: str = ""

    def to_bytes(self) -> bytes:
        """
        Encode the model stage as canonical bytes.

        Math: sorted JSON gives one stable byte point; equal specs produce
        equal coordinates and different specs produce different hash seeds.
        """
        row = {
            "name": self.name,
            "stage_label": self.stage_label,
            "architecture_digest": self.architecture_digest,
            "weights_digest": self.weights_digest,
            "hardware_profile": self.hardware_profile,
            "capability_vector": self.capability_vector,
            "artifact_receipts": self.artifact_receipts,
            "notes": self.notes,
        }
        return json.dumps(row, sort_keys=True, separators=(",", ":")).encode("utf-8")

    @classmethod
    def from_artifacts(
        cls,
        name: str,
        stage_label: str,
        architecture_artifacts: Sequence[ArtifactDigest],
        weight_artifacts: Sequence[ArtifactDigest] = (),
        hardware_profile: Optional[Dict[str, object]] = None,
        capability_vector: Optional[Dict[str, float]] = None,
        notes: str = "",
    ) -> "ModelStageSpec":
        """
        Build a model-stage spec from concrete file receipts.

        Math: architecture_digest and weights_digest are hashes of receipt
        lists, not claims about model quality.
        """
        receipts = [artifact.to_dict() for artifact in list(architecture_artifacts) + list(weight_artifacts)]
        return cls(
            name=name,
            stage_label=stage_label,
            architecture_digest=combined_artifact_digest(architecture_artifacts),
            weights_digest=combined_artifact_digest(weight_artifacts) if weight_artifacts else "no-weight-artifacts",
            hardware_profile=hardware_profile or {},
            capability_vector=capability_vector or {},
            artifact_receipts=receipts,
            notes=notes,
        )


@dataclass
class StageNavigation:
    """Geodesic navigation report between model-stage coordinates."""

    source_ground_id: Optional[str]
    source_label: str
    target_label: str
    timestamp: float
    source_coordinate: Tuple[float, float, float, float]
    target_coordinate: Tuple[float, float, float, float]
    distance: float
    samples: List[Tuple[float, float, float, float]]
    capability_delta: Dict[str, float]


class ModelStageNavigator:
    """
    Helper for grounding and navigating model-stage byte structures.

    It does not claim to recover hidden proprietary weights. It gives a
    falsifiable coordinate grammar for real or synthetic byte receipts.
    """

    def __init__(self, engine: CoordinateResolutionEngine) -> None:
        self.engine = engine

    def ground_stage(
        self,
        spec: ModelStageSpec,
        timestamp: float = 0.0,
        chirality: str = CHIRAL_LEFT,
    ) -> GroundRecord:
        """
        Register a model stage as earned structure in the Living Map.

        Math: the stage bytes seed the daemon and Feistel coordinate exactly
        like any other byte substrate.
        """
        return self.engine.ingest(
            spec.to_bytes(),
            timestamp=timestamp,
            chirality=chirality,
            metadata={"kind": "model_stage", "name": spec.name, "stage_label": spec.stage_label},
        )

    def coordinate_for_stage(
        self,
        spec: ModelStageSpec,
        timestamp: float,
        chirality: str = CHIRAL_LEFT,
    ) -> Quaternion:
        """
        Compute a stage coordinate without necessarily registering it.

        Math: q_stage = chiral_product(q_time, q_payload), where q_time is
        the daemon state seeded by the canonical stage bytes.
        """
        payload = spec.to_bytes()
        daemon = TemporalDaemon.from_seed(payload, chirality=chirality)
        return continuity_coordinate(payload, timestamp, self.engine.feistel, daemon, chirality)

    def navigate(
        self,
        source: ModelStageSpec,
        target: ModelStageSpec,
        timestamp: float,
        chirality: str = CHIRAL_LEFT,
        samples: int = 8,
    ) -> StageNavigation:
        """
        Generate the geodesic from grounded/source stage to target stage.

        Math: q(tau) = SLERP(q_source, q_target, tau), tau in [0,1].
        capability_delta[k] = target[k] - source[k] for declared metrics.
        """
        source_payload = source.to_bytes()
        source_digest = self.engine.resolve(source_payload, timestamp=timestamp, chirality=chirality).prompt_digest
        existing = self.engine.living_map.by_digest(source_digest)
        q_source = self.coordinate_for_stage(source, timestamp, chirality)
        q_target = self.coordinate_for_stage(target, timestamp, chirality)
        steps = max(2, int(samples))
        path = [
            quaternion_slerp(q_source, q_target, i / float(steps - 1)).as_tuple()
            for i in range(steps)
        ]
        keys = set(source.capability_vector) | set(target.capability_vector)
        # Math: deltas are vector subtraction in the declared capability basis.
        delta = {
            key: float(target.capability_vector.get(key, 0.0)) - float(source.capability_vector.get(key, 0.0))
            for key in sorted(keys)
        }
        return StageNavigation(
            source_ground_id=None if existing is None else existing.ground_id,
            source_label=source.stage_label,
            target_label=target.stage_label,
            timestamp=timestamp,
            source_coordinate=q_source.as_tuple(),
            target_coordinate=q_target.as_tuple(),
            distance=q_source.geodesic_distance(q_target),
            samples=path,
            capability_delta=delta,
        )
