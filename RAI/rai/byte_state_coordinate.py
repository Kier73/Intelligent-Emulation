"""Recoverable ByteStateCoordinate receipts for byte-model emulation.

The coordinate formalizes a small but important bridge:

    byte lane law + recovery state at timestamp g -> resumable state at t.

For recurrence lanes, the law is a companion matrix over Z/mZ. For cycle
lanes, the law is a finite orbit. Fallback lanes are carried honestly but are
not marked as proven navigable laws.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.byte_state_coordinate.v1"


def canonical_json(value: Any) -> str:
    """Return the canonical byte grammar used for coordinate digests."""
    # Math: J(x)=JSON(pi(x), sorted keys, compact separators). Digest(J(x))
    # is invariant under dict insertion order.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_bytes(value: bytes, *, size: int = 24) -> str:
    """Digest a concrete byte state."""
    # Math: BLAKE2b(b) maps b in {0..255}^n to a compact address.
    return hashlib.blake2b(bytes(value), digest_size=size).hexdigest()


def _matrix_multiply(left: list[list[int]], right: list[list[int]], modulus: int) -> list[list[int]]:
    """Multiply two square matrices over Z/modulusZ."""
    # Math: (AB)_{ij}=sum_k A_{ik}B_{kj} mod m.
    n = len(left)
    result = [[0] * n for _ in range(n)]
    for i in range(n):
        for k in range(n):
            if left[i][k]:
                for j in range(n):
                    result[i][j] = (result[i][j] + left[i][k] * right[k][j]) % modulus
    return result


def _matrix_power(matrix: list[list[int]], exponent: int, modulus: int) -> list[list[int]]:
    """Raise a matrix to a nonnegative power over Z/modulusZ."""
    # Math: binary exponentiation computes A^n in O(log n) matrix products.
    n = int(exponent)
    if n < 0:
        raise ValueError("matrix exponent must be nonnegative")
    dim = len(matrix)
    result = [[1 if i == j else 0 for j in range(dim)] for i in range(dim)]
    base = [row[:] for row in matrix]
    while n:
        if n & 1:
            result = _matrix_multiply(result, base, modulus)
        n >>= 1
        if n:
            base = _matrix_multiply(base, base, modulus)
    return result


def _word_bytes_for_modulus(modulus: int) -> int:
    """Return the minimum byte width needed to serialize a residue."""
    # Math: residues in Z/mZ require ceil(log_2(m)/8) bytes.
    m = int(modulus)
    if m <= 1:
        raise ValueError("modulus must be > 1")
    return max(1, ((m - 1).bit_length() + 7) // 8)


def _state_bytes(values: Sequence[int], laws: Sequence["ByteLaneLaw"]) -> bytes:
    """Serialize lane residues into a little-endian byte vector."""
    # Math: direct product of rings prod_i Z/m_iZ is serialized lane-wise.
    chunks = []
    for value, law in zip(values, laws):
        chunks.append((int(value) % int(law.modulus)).to_bytes(_word_bytes_for_modulus(law.modulus), "little"))
    return b"".join(chunks)


@dataclass(frozen=True)
class ByteLaneLaw:
    """One recoverable byte/word lane law."""

    lane_index: int
    modulus: int
    model_kind: str
    coefficients: tuple[int, ...] = ()
    initial_conditions: tuple[int, ...] = ()
    cycle_mu: int = 0
    cycle_lambda: int = 0
    observed_values: tuple[int, ...] = ()
    match_rate: float = 0.0

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "ByteLaneLaw":
        """Create a lane law from a JSON-like coordinate."""
        # Math: deserialization projects a finite law coordinate back into its
        # ring, recurrence, or finite-cycle parameters.
        return cls(
            lane_index=int(value.get("lane_index", 0)),
            modulus=int(value.get("modulus", 256)),
            model_kind=str(value.get("model_kind", "recurrence")),
            coefficients=tuple(int(item) for item in value.get("coefficients", ())),
            initial_conditions=tuple(int(item) for item in value.get("initial_conditions", ())),
            cycle_mu=int(value.get("cycle_mu", 0)),
            cycle_lambda=int(value.get("cycle_lambda", 0)),
            observed_values=tuple(int(item) for item in value.get("observed_values", ())),
            match_rate=float(value.get("match_rate", 0.0)),
        ).normalized()

    def normalized(self) -> "ByteLaneLaw":
        """Return the lane law reduced to its finite algebra."""
        # Math: coefficients and observations are residues modulo m; reducing
        # them chooses canonical representatives in Z/mZ.
        m = int(self.modulus)
        if m <= 1:
            raise ValueError("modulus must be > 1")
        kind = str(self.model_kind)
        coeffs = tuple(int(item) % m for item in self.coefficients)
        initials = tuple(int(item) % m for item in self.initial_conditions)
        observed = tuple(int(item) % m for item in self.observed_values)
        if kind == "constant" and not coeffs:
            coeffs = (1,)
            initials = initials or observed[:1]
        if kind in {"constant", "recurrence"} and not coeffs:
            raise ValueError("recurrence lanes require coefficients")
        if kind in {"constant", "recurrence"} and len(initials) < len(coeffs):
            raise ValueError("recurrence lanes require one initial condition per coefficient")
        if kind == "cycle" and self.cycle_lambda <= 0:
            raise ValueError("cycle lanes require cycle_lambda > 0")
        if kind == "cycle" and not observed:
            raise ValueError("cycle lanes require observed_values")
        return ByteLaneLaw(
            lane_index=int(self.lane_index),
            modulus=m,
            model_kind=kind,
            coefficients=coeffs,
            initial_conditions=initials,
            cycle_mu=int(self.cycle_mu),
            cycle_lambda=int(self.cycle_lambda),
            observed_values=observed,
            match_rate=float(self.match_rate),
        )

    @property
    def order(self) -> int:
        """Return recurrence order k."""
        # Math: k is the dimension of the companion matrix.
        return len(self.coefficients)

    @property
    def is_proven_law(self) -> bool:
        """Whether this lane has a law that can be navigated past observations."""
        # Math: recurrence and cycle laws define infinite timestamp reads;
        # fallback-last-observed does not.
        return self.model_kind in {"constant", "recurrence", "cycle"}

    def companion_matrix(self) -> list[list[int]]:
        """Return the recurrence companion matrix."""
        # Math: for x_n=sum_j c_j x_{n-1-j}, v_n=Cv_{n-1} with
        # C[0]=[c_1..c_k] and C[i,i-1]=1.
        if self.model_kind not in {"constant", "recurrence"}:
            raise ValueError("only recurrence lanes have a companion matrix")
        k = self.order
        matrix = [[0] * k for _ in range(k)]
        for j, coeff in enumerate(self.coefficients):
            matrix[0][j] = int(coeff) % int(self.modulus)
        for i in range(1, k):
            matrix[i][i - 1] = 1
        return matrix

    def predict(self, timestamp: int) -> int:
        """Predict this lane at an absolute timestamp."""
        # Math:
        # recurrence: x_t=e_0^T C^(t-k+1)[x_{k-1},...,x_0]^T mod m.
        # cycle: x_t=x_{mu+((t-mu) mod lambda)} after the preperiod.
        t = int(timestamp)
        if t < 0:
            raise ValueError("timestamp must be nonnegative")
        m = int(self.modulus)
        if self.model_kind in {"constant", "recurrence"}:
            if t < len(self.initial_conditions):
                return int(self.initial_conditions[t]) % m
            k = self.order
            powered = _matrix_power(self.companion_matrix(), t - k + 1, m)
            vector = list(reversed(self.initial_conditions[:k]))
            return sum(powered[0][j] * vector[j] for j in range(k)) % m
        if self.model_kind == "cycle":
            if t < len(self.observed_values) and t < self.cycle_mu:
                return int(self.observed_values[t]) % m
            idx = int(self.cycle_mu) + ((t - int(self.cycle_mu)) % int(self.cycle_lambda))
            return int(self.observed_values[idx]) % m
        if t < len(self.observed_values):
            return int(self.observed_values[t]) % m
        return int(self.observed_values[-1]) % m if self.observed_values else 0

    def recovery_vector(self, timestamp: int) -> tuple[int, ...]:
        """Return the recurrence state vector at timestamp g."""
        # Math: v_g=[x_g,x_{g-1},...,x_{g-k+1}] is sufficient to resume any
        # future coordinate by v_{g+d}=C^d v_g.
        if self.model_kind not in {"constant", "recurrence"}:
            return ()
        g = int(timestamp)
        if g < self.order - 1:
            raise ValueError("timestamp is too early to form a recurrence recovery vector")
        return tuple(self.predict(g - offset) for offset in range(self.order))

    def advance_from_recovery(self, recovery_vector: Sequence[int], delta: int) -> int:
        """Navigate forward from a saved recurrence state vector."""
        # Math: x_{g+d}=e_0^T C^d v_g for d>=0.
        d = int(delta)
        if d < 0:
            raise ValueError("negative deltas require an inverse law, not implemented")
        if self.model_kind not in {"constant", "recurrence"}:
            raise ValueError("only recurrence lanes advance from recovery vectors")
        vector = [int(item) % int(self.modulus) for item in recovery_vector]
        if len(vector) != self.order:
            raise ValueError("recovery vector length does not match recurrence order")
        if d == 0:
            return vector[0]
        powered = _matrix_power(self.companion_matrix(), d, int(self.modulus))
        return sum(powered[0][j] * vector[j] for j in range(self.order)) % int(self.modulus)

    def to_dict(self, *, include_observed: bool = True) -> dict[str, Any]:
        """Return the finite law coordinate for this lane."""
        # Math: this dictionary contains exactly the parameters needed to
        # evaluate the lane law, plus observed values for finite-cycle proof.
        out: dict[str, Any] = {
            "lane_index": int(self.lane_index),
            "modulus": int(self.modulus),
            "model_kind": self.model_kind,
            "coefficients": list(self.coefficients),
            "initial_conditions": list(self.initial_conditions),
            "cycle_mu": int(self.cycle_mu),
            "cycle_lambda": int(self.cycle_lambda),
            "match_rate": float(self.match_rate),
        }
        if include_observed or self.model_kind == "cycle":
            out["observed_values"] = list(self.observed_values)
        return out


def _normalize_laws(lane_laws: Sequence[ByteLaneLaw | Mapping[str, Any]]) -> tuple[ByteLaneLaw, ...]:
    """Normalize lane laws and sort them by lane index."""
    # Math: the direct-product state vector has a canonical lane ordering.
    laws: list[ByteLaneLaw] = []
    for law in lane_laws:
        if isinstance(law, ByteLaneLaw):
            laws.append(law.normalized())
        elif isinstance(law, Mapping):
            laws.append(ByteLaneLaw.from_mapping(law))
        else:
            raise TypeError(f"unsupported lane law type: {type(law).__name__}")
    if not laws:
        raise ValueError("at least one lane law is required")
    return tuple(sorted(laws, key=lambda item: item.lane_index))


def _coordinate_without_digest(coordinate: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the self-referential coordinate digest."""
    # Math: digest(x without digest(x)) avoids requiring a cryptographic fixed point.
    return {str(key): value for key, value in coordinate.items() if str(key) != "coordinate_digest"}


def _field(value: Any, name: str, default: Any = None) -> Any:
    """Read a field from either an object or a mapping."""
    # Math: object and dict carriers are both projected to one finite law schema.
    if isinstance(value, Mapping):
        return value.get(name, default)
    return getattr(value, name, default)


def byte_lane_laws_from_trace_model(trace_model: Any) -> tuple[ByteLaneLaw, ...]:
    """Convert an A_Infra-style ByteTraceModel into ByteLaneLaw coordinates."""
    # Math: a fitted trace model is a product of lane laws; each lane is
    # projected to the same recurrence/cycle/fallback coordinate grammar.
    word_bits = int(_field(trace_model, "word_bits", 8))
    modulus = 1 << word_bits
    raw_lanes = _field(trace_model, "lane_models", ())
    laws = []
    for lane in raw_lanes:
        laws.append(
            ByteLaneLaw(
                lane_index=int(_field(lane, "lane_index", len(laws))),
                modulus=int(_field(lane, "modulus", modulus)),
                model_kind=str(_field(lane, "model_kind", "fallback_last_observed")),
                coefficients=tuple(int(item) for item in _field(lane, "coefficients", ())),
                initial_conditions=tuple(int(item) for item in _field(lane, "initial_conditions", ())),
                cycle_mu=int(_field(lane, "cycle_mu", 0)),
                cycle_lambda=int(_field(lane, "cycle_lambda", 0)),
                observed_values=tuple(int(item) for item in _field(lane, "observed_values", ())),
                match_rate=float(_field(lane, "match_rate", 0.0)),
            )
        )
    return _normalize_laws(laws)


def build_byte_state_coordinate_from_trace_model(
    *,
    substrate_id: str,
    trace_model: Any,
    timestamp: int | None = None,
    source_digest: str = "",
    coherence: Mapping[str, Any] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a recoverable coordinate from a fitted byte-trace model."""
    # Math: trace model lanes L_i and timestamp g determine sigma_g; wrapping
    # the fitted model as a coordinate makes the daemon output reloadable.
    laws = byte_lane_laws_from_trace_model(trace_model)
    active_timestamp = int(
        _field(trace_model, "training_snapshots", 1) - 1
        if timestamp is None
        else timestamp
    )
    word_bits = int(_field(trace_model, "word_bits", 8))
    return build_byte_state_coordinate(
        substrate_id=substrate_id,
        lane_laws=laws,
        timestamp=active_timestamp,
        algebra_basis={"kind": "direct_product", "rings": f"Z/(2^{word_bits})Z lanes", "word_bits": word_bits},
        source_digest=source_digest,
        coherence=coherence,
        metadata={
            "trace_model_training_snapshots": int(_field(trace_model, "training_snapshots", 0)),
            "trace_model_original_length": int(_field(trace_model, "original_length", 0)),
            **dict(metadata or {}),
        },
    )


def build_byte_state_coordinate(
    *,
    substrate_id: str,
    lane_laws: Sequence[ByteLaneLaw | Mapping[str, Any]],
    timestamp: int,
    algebra_basis: Mapping[str, Any] | None = None,
    source_digest: str = "",
    coherence: Mapping[str, Any] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a recoverable byte-state coordinate from lane laws."""
    # Math: for laws L_i and timestamp g, the state is
    # sigma_g=(L_0(g),...,L_n(g)); recurrence recovery vectors v_{i,g}
    # allow future reads by C_i^(t-g)v_{i,g}.
    laws = _normalize_laws(lane_laws)
    g = int(timestamp)
    if g < 0:
        raise ValueError("timestamp must be nonnegative")
    states = [law.predict(g) for law in laws]
    state_bytes = _state_bytes(states, laws)
    law_dicts = [law.to_dict() for law in laws]
    recovery = []
    for law in laws:
        entry: dict[str, Any] = {"lane_index": int(law.lane_index), "model_kind": law.model_kind}
        if law.model_kind in {"constant", "recurrence"}:
            entry["recovery_vector"] = list(law.recovery_vector(g))
            entry["basis"] = "companion_matrix"
            entry["formula"] = "v_(g+d)=C^d*v_g over Z/mZ"
        elif law.model_kind == "cycle":
            entry["cycle_mu"] = int(law.cycle_mu)
            entry["cycle_lambda"] = int(law.cycle_lambda)
            entry["basis"] = "finite_cycle"
            entry["formula"] = "x_t=x_(mu+((t-mu) mod lambda))"
        else:
            entry["basis"] = "fallback"
            entry["formula"] = "x_t=last_observed for t beyond observations"
        recovery.append(entry)

    proven_lanes = sum(1 for law in laws if law.is_proven_law)
    operation_digest = digest_payload({"lane_laws": law_dicts}, size=24)
    ground_digest = digest_payload(
        {
            "substrate_id": substrate_id,
            "initial_conditions": [
                {
                    "lane_index": law.lane_index,
                    "initial_conditions": list(law.initial_conditions),
                    "observed_values": list(law.observed_values[: max(1, law.cycle_mu + law.cycle_lambda)]),
                }
                for law in laws
            ],
        },
        size=24,
    )
    state_digest = digest_payload({"timestamp": g, "state_vector": states, "state_hex": state_bytes.hex()}, size=24)
    coordinate: dict[str, Any] = {
        "schema": SCHEMA,
        "substrate_id": str(substrate_id),
        "coordinate_type": "timestamp",
        "timestamp": g,
        "algebra_basis": dict(algebra_basis or {"kind": "direct_product", "rings": "Z/mZ lanes"}),
        "source_digest": str(source_digest),
        "lane_count": len(laws),
        "proven_lane_count": proven_lanes,
        "state_vector": states,
        "state_hex": state_bytes.hex(),
        "state_digest": state_digest,
        "byte_signature": digest_bytes(state_bytes, size=16),
        "ground_digest": ground_digest,
        "operation_digest": operation_digest,
        "orbit_signature": digest_payload(
            {"lane_signatures": [digest_payload(law.to_dict(include_observed=False), size=16) for law in laws]},
            size=24,
        ),
        "lane_laws": law_dicts,
        "recovery": recovery,
        "coherence": {
            "exact_law_lane_ratio": proven_lanes / len(laws),
            "all_lanes_recoverable": proven_lanes == len(laws),
            **dict(coherence or {}),
        },
        "recoverability": {
            "can_resume_same_coordinate": True,
            "can_resume_forward": proven_lanes == len(laws),
            "can_resume_backward": False,
            "reason": "recurrence and cycle laws are exact; inverse recurrence navigation is not implemented",
        },
        "metadata": dict(metadata or {}),
        "procedural_memory": {
            "definition": "M(G,L)={sigma_t | t in N and lane laws L_i are defined}",
            "stored_as": "lane laws + timestamp recovery vectors + byte signature",
        },
        "proof": {
            "identity": "recurrence: e0^T*C^(t-g)*v_g = x_t; cycle: x_(mu+((t-mu) mod lambda))",
            "proven": proven_lanes == len(laws),
        },
    }
    coordinate["coordinate_digest"] = digest_payload(_coordinate_without_digest(coordinate), size=32)
    return coordinate


def verify_byte_state_coordinate(coordinate: Mapping[str, Any]) -> dict[str, Any]:
    """Verify that a coordinate can recover its saved timestamp state."""
    # Math: verification recomputes sigma_g from each law, recovery vector
    # consistency, state digests, and coordinate digest.
    active = dict(coordinate)
    laws = _normalize_laws(active.get("lane_laws", ()))
    g = int(active.get("timestamp", 0))
    states = [law.predict(g) for law in laws]
    state_bytes = _state_bytes(states, laws)
    recovery_by_lane = {
        int(item.get("lane_index", -1)): item
        for item in active.get("recovery", [])
        if isinstance(item, Mapping)
    }
    recovery_match = True
    for law in laws:
        entry = recovery_by_lane.get(int(law.lane_index), {})
        if law.model_kind in {"constant", "recurrence"}:
            expected = list(law.recovery_vector(g))
            recovery_match = recovery_match and list(entry.get("recovery_vector", [])) == expected
        elif law.model_kind == "cycle":
            recovery_match = recovery_match and int(entry.get("cycle_lambda", 0)) == int(law.cycle_lambda)

    expected_state_digest = digest_payload({"timestamp": g, "state_vector": states, "state_hex": state_bytes.hex()}, size=24)
    expected_coordinate_digest = digest_payload(_coordinate_without_digest(active), size=32)
    state_match = list(active.get("state_vector", [])) == states and str(active.get("state_hex", "")) == state_bytes.hex()
    verified = (
        active.get("schema") == SCHEMA
        and state_match
        and recovery_match
        and active.get("state_digest") == expected_state_digest
        and active.get("byte_signature") == digest_bytes(state_bytes, size=16)
        and active.get("coordinate_digest") == expected_coordinate_digest
    )
    return {
        "schema": "rai.byte_state_coordinate.verify.v1",
        "verified": bool(verified),
        "schema_match": active.get("schema") == SCHEMA,
        "state_match": bool(state_match),
        "recovery_match": bool(recovery_match),
        "state_digest_match": active.get("state_digest") == expected_state_digest,
        "byte_signature_match": active.get("byte_signature") == digest_bytes(state_bytes, size=16),
        "coordinate_digest_match": active.get("coordinate_digest") == expected_coordinate_digest,
        "expected_state_vector": states,
        "expected_state_hex": state_bytes.hex(),
        "expected_state_digest": expected_state_digest,
        "expected_coordinate_digest": expected_coordinate_digest,
    }


def navigate_byte_state_coordinate(coordinate: Mapping[str, Any], *, target_timestamp: int) -> dict[str, Any]:
    """Navigate a saved coordinate to a future timestamp."""
    # Math: for recurrence lanes, use v_t=C^(t-g)v_g. For cycle lanes, use
    # the finite orbit law. The proof compares this resumed read to absolute
    # evaluation from the stored lane law.
    active = dict(coordinate)
    verification = verify_byte_state_coordinate(active)
    if not verification["verified"]:
        raise ValueError("cannot navigate an unverified byte-state coordinate")
    laws = _normalize_laws(active.get("lane_laws", ()))
    g = int(active.get("timestamp", 0))
    t = int(target_timestamp)
    if t < g:
        raise ValueError("target before coordinate requires inverse lane laws")
    delta = t - g
    recovery_by_lane = {
        int(item.get("lane_index", -1)): item
        for item in active.get("recovery", [])
        if isinstance(item, Mapping)
    }
    resumed_states = []
    absolute_states = []
    lane_proofs = []
    for law in laws:
        absolute = law.predict(t)
        if law.model_kind in {"constant", "recurrence"}:
            vector = recovery_by_lane[int(law.lane_index)]["recovery_vector"]
            resumed = law.advance_from_recovery(vector, delta)
            method = "companion_matrix_power"
            navigation_steps = int(delta).bit_length()
        elif law.model_kind == "cycle":
            resumed = law.predict(t)
            method = "finite_cycle"
            navigation_steps = 1
        else:
            resumed = law.predict(t)
            method = "fallback_last_observed"
            navigation_steps = 0
        resumed_states.append(resumed)
        absolute_states.append(absolute)
        lane_proofs.append(
            {
                "lane_index": int(law.lane_index),
                "model_kind": law.model_kind,
                "method": method,
                "navigation_steps": navigation_steps,
                "resumed_state": resumed,
                "absolute_state": absolute,
                "proven": resumed == absolute and law.is_proven_law,
            }
        )
    result_bytes = _state_bytes(resumed_states, laws)
    proven = all(item["proven"] for item in lane_proofs)
    result = {
        "schema": "rai.byte_state_coordinate.navigation.v1",
        "source_coordinate_digest": active.get("coordinate_digest"),
        "source_timestamp": g,
        "target_timestamp": t,
        "delta_from_coordinate": delta,
        "result_state_vector": resumed_states,
        "result_state_hex": result_bytes.hex(),
        "result_digest": digest_payload(
            {
                "source_coordinate_digest": active.get("coordinate_digest"),
                "target_timestamp": t,
                "result_state_vector": resumed_states,
                "result_state_hex": result_bytes.hex(),
            },
            size=24,
        ),
        "proof": {
            "identity": "resumed lane read equals absolute lane-law evaluation",
            "proven": bool(proven),
            "lane_proofs": lane_proofs,
        },
    }
    result["navigation_digest"] = digest_payload(result, size=32)
    return result


def save_byte_state_coordinate(path: Path, coordinate: Mapping[str, Any]) -> None:
    """Persist a coordinate as canonical JSON."""
    # Math: persistence writes the finite coordinate; verification later
    # recomputes all functional digests from the JSON alone.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(coordinate), indent=2, sort_keys=True), encoding="utf-8")


def load_byte_state_coordinate(path: Path) -> dict[str, Any]:
    """Load a coordinate from JSON."""
    # Math: JSON decoding restores the finite coordinate before digest replay.
    return json.loads(path.read_text(encoding="utf-8"))


__all__ = [
    "ByteLaneLaw",
    "SCHEMA",
    "build_byte_state_coordinate",
    "build_byte_state_coordinate_from_trace_model",
    "byte_lane_laws_from_trace_model",
    "load_byte_state_coordinate",
    "navigate_byte_state_coordinate",
    "save_byte_state_coordinate",
    "verify_byte_state_coordinate",
]
