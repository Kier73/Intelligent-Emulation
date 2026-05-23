"""
vl_map.py

Living S3 map, JSONL ground validator, S3 KD-tree retrieval, and chiral
lateral transfer for VL_Continuity.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

try:
    from .vl_geometry import (
        CHIRAL_LEFT,
        CHIRAL_RIGHT,
        Feistel4,
        Quaternion,
        TemporalDaemon,
        byte_parity_flip,
        branch_id_from_parts,
        continuity_coordinate,
    )
except ImportError:
    from vl_geometry import (
        CHIRAL_LEFT,
        CHIRAL_RIGHT,
        Feistel4,
        Quaternion,
        TemporalDaemon,
        byte_parity_flip,
        branch_id_from_parts,
        continuity_coordinate,
    )


def _now_unix() -> float:
    """Persist wall-clock creation time as seconds since Unix epoch."""
    return float(time.time())


def _payload_digest(payload: bytes) -> str:
    """Math: SHA-256 names byte payloads by a stable 256-bit digest."""
    return hashlib.sha256(payload).hexdigest()


def _clip_dot(value: float) -> float:
    """Clamp S3 dot products before arccos."""
    return max(-1.0, min(1.0, value))


def _evidence_digest(evidence: Dict[str, object]) -> str:
    """
    Hash a receipt after removing its self-hash slot.

    Math: canonical JSON turns the receipt into a byte string; SHA-256 maps
    that byte string to a stable 256-bit evidence coordinate.
    """
    stable = dict(evidence)
    stable.pop("evidence_digest", None)
    data = json.dumps(stable, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


@dataclass
class GroundEvidence:
    """
    Falsifiable receipt for one Living Map ground.

    The receipt stores enough structure to prove the row is not just a label:
    bytes round-trip through Feistel, the daemon law is conserved, nearest-map
    context is known at insertion time, and the dormant replay coordinate is
    explicit.
    """

    payload_digest: str
    payload_len: int
    encoded_digest: str
    decoded_digest: str
    feistel_roundtrip_ok: bool
    chirality: str
    daemon_descriptor: Dict[str, object]
    replay: Dict[str, object]
    nearest_before_id: Optional[str]
    nearest_before_distance: Optional[float]
    evidence_digest: str
    schema: str = "vl_continuity.ground_evidence.v1"


@dataclass
class GroundRecord:
    """
    One confirmed coordinate in the Living Map.

    q0, axis, theta, chirality, and timestamp are the dormant daemon state.
    They are enough to recompute q_t even if no background process is alive.
    """

    ground_id: str
    branch_id: str
    timestamp: float
    coordinate: Tuple[float, float, float, float]
    q0: Tuple[float, float, float, float]
    rotor_axis: Tuple[float, float, float]
    theta: float
    chirality: str
    orbit_key: Tuple[float, float]
    payload_digest: str
    encoded_hex: str
    payload_len: int
    created_at: float
    metadata: Dict[str, object] = field(default_factory=dict)
    evidence: Dict[str, object] = field(default_factory=dict)
    schema: str = "vl_continuity.ground.v2"

    @property
    def q(self) -> Quaternion:
        """Return the S3 coordinate as a normalized quaternion."""
        return Quaternion.from_iterable(self.coordinate).normalized()

    @property
    def encoded_bytes(self) -> bytes:
        """Return the Feistel packet stored as hex in JSONL."""
        return bytes.fromhex(self.encoded_hex)

    def to_json(self) -> str:
        """Serialize as one JSONL row."""
        return json.dumps(self.__dict__, sort_keys=True, separators=(",", ":"))

    @classmethod
    def from_dict(cls, row: Dict[str, object]) -> "GroundRecord":
        """Rehydrate a JSON object from the Living Map."""
        return cls(
            ground_id=str(row["ground_id"]),
            branch_id=str(row["branch_id"]),
            timestamp=float(row["timestamp"]),
            coordinate=tuple(float(v) for v in row["coordinate"]),  # type: ignore[arg-type]
            q0=tuple(float(v) for v in row["q0"]),  # type: ignore[arg-type]
            rotor_axis=tuple(float(v) for v in row["rotor_axis"]),  # type: ignore[arg-type]
            theta=float(row["theta"]),
            chirality=str(row["chirality"]),
            orbit_key=tuple(float(v) for v in row["orbit_key"]),  # type: ignore[arg-type]
            payload_digest=str(row["payload_digest"]),
            encoded_hex=str(row["encoded_hex"]),
            payload_len=int(row["payload_len"]),
            created_at=float(row.get("created_at", 0.0)),
            metadata=dict(row.get("metadata", {})),
            evidence=dict(row.get("evidence", {})),
            schema=str(row.get("schema", "vl_continuity.ground.v1")),
        )


@dataclass
class _KDNode:
    """Node for a tiny KD-tree over normalized 4D S3 coordinates."""

    index: int
    axis: int
    left: Optional["_KDNode"]
    right: Optional["_KDNode"]


class S3KDTree:
    """
    KD-tree over embedded S3 points.

    Retrieval uses chord distance in R4 as the branch bound:

        chord^2(q,p) = ||q-p||^2 = 2 - 2*<q,p>

    For angular distance theta = arccos(<q,p>) on [0, pi], chord distance is
    monotone in theta, so nearest chord is nearest geodesic.
    """

    def __init__(self, points: Sequence[Quaternion]) -> None:
        self.points = [p.normalized() for p in points]
        self._vectors = [p.as_np() for p in self.points]
        self.root = self._build(list(range(len(self.points))), depth=0)

    def _build(self, indices: List[int], depth: int) -> Optional[_KDNode]:
        if not indices:
            return None
        axis = depth % 4
        # Math: median split along one coordinate approximates a BVH slab.
        indices.sort(key=lambda idx: float(self._vectors[idx][axis]))
        median = len(indices) // 2
        return _KDNode(
            index=indices[median],
            axis=axis,
            left=self._build(indices[:median], depth + 1),
            right=self._build(indices[median + 1:], depth + 1),
        )

    def _chord2(self, q: np.ndarray, p: np.ndarray) -> float:
        """Math: squared Euclidean chord in R4."""
        delta = q - p
        return float(np.dot(delta, delta))

    def nearest(self, query: Quaternion, limit: int = 1) -> List[Tuple[int, float]]:
        """
        Return nearest point indices with S3 geodesic distances.

        The tree keeps a small candidate list and prunes when the splitting
        plane is farther than the current worst chord distance.
        """
        if not self.points or limit <= 0:
            return []
        q_vec = query.normalized().as_np()
        best: List[Tuple[float, int]] = []

        def push(index: int) -> None:
            dist2 = self._chord2(q_vec, self._vectors[index])
            best.append((dist2, index))
            best.sort(key=lambda pair: pair[0])
            del best[limit:]

        def visit(node: Optional[_KDNode]) -> None:
            if node is None:
                return
            axis = node.axis
            plane_delta = float(q_vec[axis] - self._vectors[node.index][axis])
            near = node.left if plane_delta < 0 else node.right
            far = node.right if plane_delta < 0 else node.left
            visit(near)
            push(node.index)
            worst = best[-1][0] if len(best) == limit else float("inf")
            # Math: if plane_delta^2 is smaller than worst, far slab may win.
            if plane_delta * plane_delta <= worst:
                visit(far)

        visit(self.root)
        out: List[Tuple[int, float]] = []
        for _, index in best:
            dot = _clip_dot(query.normalized().dot4(self.points[index]))
            # Math: geodesic angle theta = arccos(<q,p>).
            out.append((index, math.acos(dot)))
        return out


class LivingMap:
    """
    Append-only JSONL map of confirmed S3 byte grounds.

    The file is deliberately boring: if the process dies, the next process
    reads the JSONL and rebuilds the KD-tree.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.records: List[GroundRecord] = []
        self._tree: Optional[S3KDTree] = None
        self.load()

    def load(self) -> None:
        """Load every valid JSONL row and rebuild the S3 index."""
        self.records = []
        seen_ids = set()
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                record = GroundRecord.from_dict(json.loads(line))
                if record.ground_id in seen_ids:
                    continue
                seen_ids.add(record.ground_id)
                self.records.append(record)
        self._rebuild_tree()

    def _rebuild_tree(self) -> None:
        self._tree = S3KDTree([record.q for record in self.records]) if self.records else None

    def _append(self, record: GroundRecord) -> None:
        if any(existing.ground_id == record.ground_id for existing in self.records):
            return
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(record.to_json() + "\n")
        self.records.append(record)
        self._rebuild_tree()

    def _build_evidence(
        self,
        payload: bytes,
        encoded: bytes,
        decoded: bytes,
        daemon: TemporalDaemon,
        timestamp: float,
        chirality: str,
        coordinate: Quaternion,
        nearest_before: Optional[Tuple[GroundRecord, float]],
        ground_id: str,
    ) -> GroundEvidence:
        """
        Construct the proof receipt before appending the new ground.

        Math:
            encoded_digest = H(Feistel(payload))
            decoded_digest = H(Feistel^-1(Feistel(payload)))
            roundtrip_ok   = decoded_digest == payload_digest
            q_t is replayed from q0, axis, theta, chirality, and timestamp.
        """
        payload_digest = _payload_digest(payload)
        daemon_descriptor = daemon.descriptor()
        replay = {
            "operation": "TemporalDaemon.state_at",
            "formula": "q_t = rotor(axis, timestamp * theta) * q0 for left; q0 * rotor(...) for right",
            "timestamp": float(timestamp),
            "coordinate": coordinate.as_tuple(),
            "replay_command": f"python vl_replay.py --ground-id {ground_id} --map {self.path}",
        }
        receipt = GroundEvidence(
            payload_digest=payload_digest,
            payload_len=len(payload),
            encoded_digest=hashlib.sha256(encoded).hexdigest(),
            decoded_digest=hashlib.sha256(decoded).hexdigest(),
            feistel_roundtrip_ok=decoded == payload,
            chirality=chirality,
            daemon_descriptor=daemon_descriptor,
            replay=replay,
            nearest_before_id=None if nearest_before is None else nearest_before[0].ground_id,
            nearest_before_distance=None if nearest_before is None else nearest_before[1],
            evidence_digest="",
        )
        evidence = receipt.__dict__
        # Math: self-hash is computed over all receipt fields except itself.
        evidence["evidence_digest"] = _evidence_digest(evidence)
        return GroundEvidence(**{k: evidence[k] for k in GroundEvidence.__dataclass_fields__})

    def register_ground(
        self,
        payload: bytes,
        feistel: Feistel4,
        daemon: TemporalDaemon,
        timestamp: float = 0.0,
        branch_id: Optional[str] = None,
        chirality: Optional[str] = None,
        metadata: Optional[Dict[str, object]] = None,
    ) -> GroundRecord:
        """
        Encode and register a confirmed byte payload.

        Math: coordinate = chiral_product(q_time, q_payload), where q_time
        is the O(1) daemon state and q_payload is the Feistel orientation.
        """
        chirality = chirality or daemon.chirality
        encoded = feistel.encode_bytes(payload)
        decoded = feistel.decode_bytes(encoded)
        coordinate = continuity_coordinate(payload, timestamp, feistel, daemon, chirality)
        nearest_before_hits = self.nearest(coordinate, limit=1)
        nearest_before = nearest_before_hits[0] if nearest_before_hits else None
        digest = _payload_digest(payload)
        branch = branch_id or branch_id_from_parts(digest, timestamp, daemon.descriptor())
        ground_seed = f"{branch}:{timestamp}:{digest}".encode("utf-8")
        ground_id = "ground_" + hashlib.sha256(ground_seed).hexdigest()[:24]
        evidence = self._build_evidence(
            payload=payload,
            encoded=encoded,
            decoded=decoded,
            daemon=daemon,
            timestamp=timestamp,
            chirality=chirality,
            coordinate=coordinate,
            nearest_before=nearest_before,
            ground_id=ground_id,
        )
        record = GroundRecord(
            ground_id=ground_id,
            branch_id=branch,
            timestamp=float(timestamp),
            coordinate=coordinate.as_tuple(),
            q0=daemon.q0.as_tuple(),
            rotor_axis=daemon.axis,
            theta=daemon.theta,
            chirality=chirality,
            orbit_key=daemon.orbit_key,
            payload_digest=digest,
            encoded_hex=encoded.hex(),
            payload_len=len(payload),
            created_at=_now_unix(),
            metadata=metadata or {},
            evidence=evidence.__dict__,
        )
        self._append(record)
        return record

    def nearest(self, coordinate: Quaternion, limit: int = 1) -> List[Tuple[GroundRecord, float]]:
        """Find nearest confirmed grounds by S3 geodesic distance."""
        if self._tree is None:
            return []
        hits = self._tree.nearest(coordinate, limit=limit)
        return [(self.records[index], distance) for index, distance in hits]

    def by_digest(self, digest: str) -> Optional[GroundRecord]:
        """Return the first ground with the given payload digest."""
        for record in self.records:
            if record.payload_digest == digest:
                return record
        return None

    def by_ground_id(self, ground_id: str) -> Optional[GroundRecord]:
        """Return one ground by stable ground id."""
        for record in self.records:
            if record.ground_id == ground_id:
                return record
        return None


def replay_ground_coordinate(record: GroundRecord, feistel: Optional[Feistel4] = None) -> Quaternion:
    """
    Recompute the dormant coordinate using only record fields.

    Math:
        r(t) = cos(t*theta) + axis*sin(t*theta)
        q_t  = r(t) * q0 for left chirality, q0 * r(t) for right chirality.
        If Feistel is supplied, payload bytes are decoded and the full stored
        coordinate q_ground = chiral_product(q_t, q_payload) is replayed.
    """
    daemon = TemporalDaemon(
        q0=Quaternion.from_iterable(record.q0),
        axis=record.rotor_axis,
        theta=record.theta,
        chirality=record.chirality,
    )
    if feistel is None:
        return daemon.state_at(record.timestamp)
    payload = feistel.decode_bytes(record.encoded_bytes)
    return continuity_coordinate(payload, record.timestamp, feistel, daemon, record.chirality)


def verify_ground_record(record: GroundRecord, feistel: Optional[Feistel4] = None) -> Dict[str, object]:
    """
    Verify a Living Map record as far as local evidence allows.

    Math: the daemon replay checks the time coordinate. If a Feistel instance
    is supplied, decode(encode(payload)) evidence is checked by digest equality.
    """
    evidence = dict(record.evidence)
    stored_q = record.q
    evidence_digest = evidence.get("evidence_digest", "")
    evidence_hash_ok = _evidence_digest(evidence) == evidence_digest if evidence else False
    feistel_ok: Optional[bool] = None
    decoded_digest: Optional[str] = None
    replay_distance: Optional[float] = None
    if feistel is not None:
        try:
            decoded = feistel.decode_bytes(record.encoded_bytes)
            decoded_digest = hashlib.sha256(decoded).hexdigest()
            feistel_ok = decoded_digest == record.payload_digest
            replay_q = replay_ground_coordinate(record, feistel=feistel)
            # Math: distance zero means the full byte+time coordinate replays.
            replay_distance = replay_q.geodesic_distance(stored_q)
        except Exception:
            feistel_ok = False
    return {
        "ground_id": record.ground_id,
        "replay_distance": replay_distance,
        "replay_ok": None if replay_distance is None else replay_distance < 1.0e-9,
        "evidence_hash_ok": evidence_hash_ok,
        "feistel_ok": feistel_ok,
        "decoded_digest": decoded_digest,
        "payload_digest": record.payload_digest,
    }


@dataclass
class TransferRecord:
    """Stored lateral result keyed by orbit law and parity."""

    orbit_key: Tuple[float, float]
    parity: int
    chirality: str
    task_id: str
    result: bytes
    metadata: Dict[str, object] = field(default_factory=dict)


@dataclass
class TransferMatch:
    """Result of direct or enantiomorphic retrieval."""

    task_id: str
    mode: str
    result: bytes
    source_chirality: str
    query_chirality: str
    distance: float


class LateralTransferIndex:
    """
    Orbit index with chirality-aware enantiomorphic retrieval.

    A direct match returns stored bytes. A conjugate match returns the byte
    parity flip b XOR 0xFF, giving an O(1) lateral result without recomputing
    the original task.
    """

    def __init__(self, c1_tol: float = 1.0e-9, c2_tol: float = 1.0e-9) -> None:
        self.c1_tol = float(c1_tol)
        self.c2_tol = float(c2_tol)
        self._records: List[TransferRecord] = []

    def _parity(self, chirality: str) -> int:
        """Math: left = +1, right = -1; conjugates have opposite sign."""
        return 1 if chirality == CHIRAL_LEFT else -1

    def register(
        self,
        task_id: str,
        orbit_key: Tuple[float, float],
        chirality: str,
        result: bytes,
        metadata: Optional[Dict[str, object]] = None,
    ) -> None:
        self._records.append(
            TransferRecord(
                orbit_key=(float(orbit_key[0]), float(orbit_key[1])),
                parity=self._parity(chirality),
                chirality=chirality,
                task_id=task_id,
                result=result,
                metadata=metadata or {},
            )
        )

    def lookup(self, orbit_key: Tuple[float, float], chirality: str) -> Optional[TransferMatch]:
        """
        Return the nearest direct or conjugate orbit result.

        Math: orbit distance is Euclidean distance in (c1,c2); chirality
        parity decides whether the output bytes are direct or bitwise flipped.
        """
        query_parity = self._parity(chirality)
        best: Optional[Tuple[float, TransferRecord]] = None
        for record in self._records:
            dc1 = abs(record.orbit_key[0] - float(orbit_key[0]))
            dc2 = abs(record.orbit_key[1] - float(orbit_key[1]))
            if dc1 <= self.c1_tol and dc2 <= self.c2_tol:
                dist = math.hypot(dc1, dc2)
                if best is None or dist < best[0]:
                    best = (dist, record)
        if best is None:
            return None
        distance, record = best
        if record.parity == query_parity:
            return TransferMatch(
                task_id=record.task_id,
                mode="direct",
                result=record.result,
                source_chirality=record.chirality,
                query_chirality=chirality,
                distance=distance,
            )
        return TransferMatch(
            task_id=record.task_id,
            mode="enantiomorphic",
            result=byte_parity_flip(record.result),
            source_chirality=record.chirality,
            query_chirality=chirality,
            distance=distance,
        )

    def orbit_key_space(self) -> np.ndarray:
        """Return stored orbit keys plus parity as an (N,3) numeric table."""
        return np.array(
            [(r.orbit_key[0], r.orbit_key[1], float(r.parity)) for r in self._records],
            dtype=float,
        )


class JSONLGroundValidator:
    """
    Ingest consensus ground-truth bytes from JSONL and register coherent states.

    Each input row may contain one of:
        {"hex": "..."}
        {"text": "..."}
        {"bytes": [0, 1, 2]}
        {"bytes": "literal string"}
    """

    def __init__(self, living_map: LivingMap, feistel: Feistel4) -> None:
        self.living_map = living_map
        self.feistel = feistel

    def _row_to_bytes(self, row: Dict[str, object]) -> bytes:
        if "hex" in row:
            return bytes.fromhex(str(row["hex"]))
        if "text" in row:
            return str(row["text"]).encode("utf-8")
        if "bytes" in row:
            value = row["bytes"]
            if isinstance(value, str):
                return value.encode("utf-8")
            if isinstance(value, list):
                return bytes(int(v) & 0xFF for v in value)
        # Math: canonical JSON bytes are the fallback coordinate substrate.
        return json.dumps(row, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def ingest(
        self,
        jsonl_path: str | Path,
        base_seed: bytes = b"vl-jsonl-ground",
        chirality: str = CHIRAL_LEFT,
    ) -> Dict[str, object]:
        """
        Validate each row by Feistel round-trip before it enters the map.

        Math: coherence means decode(encode(bytes)) == bytes exactly.
        """
        path = Path(jsonl_path)
        accepted = 0
        rejected = 0
        records: List[str] = []
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                payload = self._row_to_bytes(row)
                packet = self.feistel.encode_bytes(payload)
                decoded = self.feistel.decode_bytes(packet)
                if decoded != payload:
                    rejected += 1
                    continue
                daemon = TemporalDaemon.from_seed(base_seed + struct_line_seed(line_no, payload), chirality=chirality)
                record = self.living_map.register_ground(
                    payload=payload,
                    feistel=self.feistel,
                    daemon=daemon,
                    timestamp=float(line_no),
                    metadata={"source": str(path), "line": line_no},
                )
                records.append(record.ground_id)
                accepted += 1
            except Exception:
                rejected += 1
        return {"accepted": accepted, "rejected": rejected, "ground_ids": records}


def struct_line_seed(line_no: int, payload: bytes) -> bytes:
    """
    Seed helper for validator daemons.

    Math: line number and digest form a deterministic local time coordinate.
    """
    digest = hashlib.sha256(payload).digest()
    return line_no.to_bytes(8, "big", signed=False) + digest
