"""
vl_blm.py

Byte Language Model dual-engine architecture for VL_Continuity.

DenseEmpiricalMemory is the earned structure: confirmed byte payloads,
carry patterns, and coordinates. ProceduralGenerativeMap is the free
structure: algebraic laws that generate transforms without storing a
large parameter set.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    from .vl_geometry import (
        CHIRAL_LEFT,
        Feistel4,
        Quaternion,
        TemporalDaemon,
        branch_id_from_parts,
        continuity_coordinate,
        quaternion_slerp,
    )
    from .vl_map import GroundRecord, LateralTransferIndex, LivingMap, TransferMatch
except ImportError:
    from vl_geometry import (
        CHIRAL_LEFT,
        Feistel4,
        Quaternion,
        TemporalDaemon,
        branch_id_from_parts,
        continuity_coordinate,
        quaternion_slerp,
    )
    from vl_map import GroundRecord, LateralTransferIndex, LivingMap, TransferMatch


@dataclass
class DenseTrace:
    """
    Earned memory trace for one confirmed byte sequence.

    carry_pattern is the bytewise XOR between raw bytes and Feistel packet
    bytes, truncated to the raw payload length.
    """

    payload_digest: str
    coordinate: Tuple[float, float, float, float]
    carry_pattern_hex: str
    support: int = 1
    clarity: float = 1.0


class DenseEmpiricalMemory:
    """
    Accumulated perceptual weights of the Feistel quine's round function.

    This is a local, inspectable stand-in for "500B parameter-scale
    equivalent": it stores only earned traces, not synthetic claims.
    """

    def __init__(self) -> None:
        self.traces: Dict[str, DenseTrace] = {}

    def learn(self, payload: bytes, encoded_packet: bytes, coordinate: Quaternion) -> DenseTrace:
        """
        Store byte carry structure for a confirmed payload.

        Math: carry_i = payload_i XOR encoded_i. XOR is the additive
        displacement in GF(2)^8 for each byte lane.
        """
        digest = hashlib.sha256(payload).hexdigest()
        encoded_slice = encoded_packet[: len(payload)].ljust(len(payload), b"\x00")
        carry = bytes(a ^ b for a, b in zip(payload, encoded_slice))
        if digest in self.traces:
            trace = self.traces[digest]
            trace.support += 1
            # Math: clarity approaches 1 as repeated confirmations increase.
            trace.clarity = trace.support / (trace.support + 1.0)
            return trace
        trace = DenseTrace(
            payload_digest=digest,
            coordinate=coordinate.as_tuple(),
            carry_pattern_hex=carry.hex(),
            support=1,
            clarity=0.5,
        )
        self.traces[digest] = trace
        return trace

    def get(self, payload: bytes) -> Optional[DenseTrace]:
        """Return an earned trace by payload digest."""
        return self.traces.get(hashlib.sha256(payload).hexdigest())

    def digest(self) -> str:
        """Hash the dense trace table for reproducible receipts."""
        h = hashlib.sha256()
        for key in sorted(self.traces):
            trace = self.traces[key]
            h.update(key.encode("ascii"))
            h.update(trace.carry_pattern_hex.encode("ascii"))
            h.update(str(trace.support).encode("ascii"))
        return h.hexdigest()


@dataclass
class ProceduralPath:
    """Generated transform path from a query coordinate to a ground."""

    nearest_ground_id: str
    distance: float
    codonic_chain: List[str]
    samples: List[Tuple[float, float, float, float]]


class ProceduralGenerativeMap:
    """
    Free-structure engine: no giant parameter store, only codonic laws.

    Current codonic chain:
        daemon_time      -> q_t = r(t) * q0
        feistel_orient   -> bytes become an S3 orientation
        chiral_product   -> left/right quaternion multiplication
        slerp_bridge     -> geodesic transform generation
    """

    def __init__(self, living_map: LivingMap) -> None:
        self.living_map = living_map
        self.codonic_chain = ["daemon_time", "feistel_orient", "chiral_product", "slerp_bridge"]

    def geodesic_search(self, query: Quaternion, samples: int = 6) -> Optional[ProceduralPath]:
        """
        Find the nearest confirmed ground and generate a transform path.

        Math: samples are q(tau) = SLERP(query, nearest, tau), tau in [0,1].
        """
        hits = self.living_map.nearest(query, limit=1)
        if not hits:
            return None
        record, distance = hits[0]
        steps = max(2, int(samples))
        path = [
            quaternion_slerp(query, record.q, i / float(steps - 1)).as_tuple()
            for i in range(steps)
        ]
        return ProceduralPath(
            nearest_ground_id=record.ground_id,
            distance=distance,
            codonic_chain=list(self.codonic_chain),
            samples=path,
        )


@dataclass
class ResolutionResult:
    """One coordinate-resolution response."""

    prompt_digest: str
    coordinate: Tuple[float, float, float, float]
    dense_trace: Optional[DenseTrace]
    nearest_ground: Optional[str]
    nearest_distance: Optional[float]
    decoded_ground_bytes: Optional[bytes]
    transfer: Optional[TransferMatch]
    procedural_path: Optional[ProceduralPath]
    orbit_key: Tuple[float, float]
    branch_id: str

    def summary(self) -> Dict[str, object]:
        """Return a compact JSON-safe summary."""
        return {
            "prompt_digest": self.prompt_digest,
            "coordinate": self.coordinate,
            "dense_trace": None if self.dense_trace is None else self.dense_trace.__dict__,
            "nearest_ground": self.nearest_ground,
            "nearest_distance": self.nearest_distance,
            "decoded_ground_preview": None if self.decoded_ground_bytes is None else self.decoded_ground_bytes[:64].hex(),
            "transfer": None if self.transfer is None else self.transfer.__dict__,
            "procedural_path": None if self.procedural_path is None else self.procedural_path.__dict__,
            "orbit_key": self.orbit_key,
            "branch_id": self.branch_id,
        }


class CoordinateResolutionEngine:
    """
    BLM coordinate engine.

    Prompts become bytes, bytes become Feistel/S3 coordinates, and retrieval is
    nearest confirmed ground plus dense earned trace when available.
    """

    def __init__(
        self,
        living_map: LivingMap,
        feistel: Feistel4,
        dense_memory: Optional[DenseEmpiricalMemory] = None,
        transfer_index: Optional[LateralTransferIndex] = None,
    ) -> None:
        self.living_map = living_map
        self.feistel = feistel
        self.dense_memory = dense_memory or DenseEmpiricalMemory()
        self.transfer_index = transfer_index or LateralTransferIndex(c1_tol=1.0e-6, c2_tol=1.0e-9)
        self.procedural_map = ProceduralGenerativeMap(living_map)

    @classmethod
    def create_default(cls, root: str | Path, seed: bytes = b"vl-continuity") -> "CoordinateResolutionEngine":
        """Create a default engine rooted at a VL_Continuity directory."""
        root_path = Path(root)
        living_map = LivingMap(root_path / "data" / "living_map.jsonl")
        feistel = Feistel4.from_seed(seed, chirality=CHIRAL_LEFT)
        return cls(living_map=living_map, feistel=feistel)

    def ingest(
        self,
        payload: bytes,
        timestamp: float = 0.0,
        chirality: str = CHIRAL_LEFT,
        metadata: Optional[Dict[str, object]] = None,
    ) -> GroundRecord:
        """
        Confirm a payload as earned structure.

        Math: daemon seed is the payload digest, so q_t is reproducible from
        the payload and timestamp alone.
        """
        digest = hashlib.sha256(payload).digest()
        daemon = TemporalDaemon.from_seed(digest, chirality=chirality)
        branch = branch_id_from_parts(hashlib.sha256(payload).hexdigest(), timestamp, chirality)
        record = self.living_map.register_ground(
            payload=payload,
            feistel=self.feistel,
            daemon=daemon,
            timestamp=timestamp,
            branch_id=branch,
            chirality=chirality,
            metadata=metadata or {},
        )
        encoded = record.encoded_bytes
        self.dense_memory.learn(payload, encoded, record.q)
        self.transfer_index.register(record.ground_id, record.orbit_key, chirality, payload)
        return record

    def resolve(
        self,
        prompt: bytes | str,
        timestamp: float = 0.0,
        chirality: str = CHIRAL_LEFT,
    ) -> ResolutionResult:
        """
        Resolve a prompt through the S3 coordinate engine.

        Math: q_query = chiral_product(q_time, q_payload), matching the
        coordinate formula used at ingestion.
        """
        payload = prompt.encode("utf-8") if isinstance(prompt, str) else bytes(prompt)
        digest_bytes = hashlib.sha256(payload).digest()
        prompt_digest = hashlib.sha256(payload).hexdigest()
        daemon = TemporalDaemon.from_seed(digest_bytes, chirality=chirality)
        coordinate = continuity_coordinate(payload, timestamp, self.feistel, daemon, chirality)
        dense_trace = self.dense_memory.get(payload)
        procedural = self.procedural_map.geodesic_search(coordinate)
        nearest_ground = None
        nearest_distance = None
        decoded_ground_bytes = None
        hits = self.living_map.nearest(coordinate, limit=1)
        if hits:
            record, distance = hits[0]
            nearest_ground = record.ground_id
            nearest_distance = distance
            try:
                decoded_ground_bytes = self.feistel.decode_bytes(record.encoded_bytes)
            except Exception:
                decoded_ground_bytes = None
        transfer = self.transfer_index.lookup(daemon.orbit_key, chirality)
        branch = branch_id_from_parts(prompt_digest, timestamp, chirality)
        return ResolutionResult(
            prompt_digest=prompt_digest,
            coordinate=coordinate.as_tuple(),
            dense_trace=dense_trace,
            nearest_ground=nearest_ground,
            nearest_distance=nearest_distance,
            decoded_ground_bytes=decoded_ground_bytes,
            transfer=transfer,
            procedural_path=procedural,
            orbit_key=daemon.orbit_key,
            branch_id=branch,
        )
