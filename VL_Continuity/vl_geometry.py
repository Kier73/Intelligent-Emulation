"""
vl_geometry.py

Quaternion S3 geometry, chiral byte Feistel navigation, and the O(1)
temporal daemon used by VL_Continuity.

The persistent ground coordinate used by this layer is:

    (branch_id, q0, rotor_axis, theta, chirality, t, payload_digest)

That tuple is enough to resume a background process after the code stops
running: the state at any timestamp is recomputed by q_t = r(t) * q0 or
q_t = q0 * r(t), with no iterative replay.
"""

from __future__ import annotations

import hashlib
import math
import struct
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np


EPSILON = 1.0e-12
CHIRAL_LEFT = "left"
CHIRAL_RIGHT = "right"


def _clamp(value: float, low: float = -1.0, high: float = 1.0) -> float:
    """Clamp a scalar before inverse trig so roundoff cannot leave [-1, 1]."""
    return max(low, min(high, value))


def _sha256(data: bytes) -> bytes:
    """Hash bytes into a stable coordinate seed."""
    return hashlib.sha256(data).digest()


def _stable_json_bytes(parts: Sequence[object]) -> bytes:
    """
    Build a deterministic byte seed without depending on Python object ids.

    Math note: every seed is just concatenation in byte space; the geometry
    begins after SHA-256 maps that byte string to a fixed 256-bit point.
    """
    out = bytearray()
    for part in parts:
        encoded = str(part).encode("utf-8")
        # Math: prefix length makes concatenation injective for these fields.
        out.extend(struct.pack(">I", len(encoded)))
        out.extend(encoded)
    return bytes(out)


@dataclass(frozen=True)
class Quaternion:
    """
    Unit-capable quaternion q = w + x*i + y*j + z*k.

    S3 is represented as the unit quaternions:

        ||q||^2 = w^2 + x^2 + y^2 + z^2 = 1

    Hamilton multiplication is non-commutative, giving the left/right
    handedness used throughout the continuity engine.
    """

    w: float
    x: float
    y: float
    z: float

    def __post_init__(self) -> None:
        for value in (self.w, self.x, self.y, self.z):
            if not math.isfinite(value):
                raise ValueError("Quaternion coordinates must be finite")

    @classmethod
    def identity(cls) -> "Quaternion":
        """Return the multiplicative identity 1 + 0i + 0j + 0k."""
        return cls(1.0, 0.0, 0.0, 0.0)

    @classmethod
    def from_iterable(cls, values: Iterable[float]) -> "Quaternion":
        vals = tuple(float(v) for v in values)
        if len(vals) != 4:
            raise ValueError("S3 coordinates require exactly 4 components")
        return cls(vals[0], vals[1], vals[2], vals[3])

    @classmethod
    def from_seed(cls, seed: bytes) -> "Quaternion":
        """
        Deterministically sample a unit quaternion from a byte seed.

        Math: SHA-256 gives four 64-bit lanes. Each lane is mapped from
        [0, 2^64-1] to [-1, 1], then normalized onto S3.
        """
        digest = _sha256(seed)
        lanes = struct.unpack(">QQQQ", digest)
        scale = float((1 << 64) - 1)
        raw = [2.0 * (lane / scale) - 1.0 for lane in lanes]
        return cls.from_iterable(raw).normalized()

    @classmethod
    def from_bytes_coordinate(cls, data: bytes) -> "Quaternion":
        """Coordinate any byte string as a stable point on S3."""
        return cls.from_seed(b"vl-coordinate:" + data)

    def as_np(self) -> np.ndarray:
        """Return q as a 4-vector [w, x, y, z]."""
        return np.array([self.w, self.x, self.y, self.z], dtype=float)

    def as_tuple(self) -> Tuple[float, float, float, float]:
        """Return q as a JSON-friendly tuple."""
        return (float(self.w), float(self.x), float(self.y), float(self.z))

    @property
    def vector_norm(self) -> float:
        """Math: ||Im(q)|| = sqrt(x^2 + y^2 + z^2)."""
        return math.sqrt(self.x * self.x + self.y * self.y + self.z * self.z)

    @property
    def norm_squared(self) -> float:
        """Math: ||q||^2 = w^2 + x^2 + y^2 + z^2."""
        return self.w * self.w + self.x * self.x + self.y * self.y + self.z * self.z

    @property
    def norm(self) -> float:
        """Math: ||q|| = sqrt(||q||^2)."""
        return math.sqrt(self.norm_squared)

    def normalized(self) -> "Quaternion":
        """
        Project q onto S3 by q_hat = q / ||q||.

        If q has no direction, the canonical identity coordinate is used.
        """
        n = self.norm
        if n < EPSILON:
            return Quaternion.identity()
        return Quaternion(self.w / n, self.x / n, self.y / n, self.z / n)

    def conjugate(self) -> "Quaternion":
        """Math: conjugate(q) = w - x*i - y*j - z*k."""
        return Quaternion(self.w, -self.x, -self.y, -self.z)

    def antipodal(self) -> "Quaternion":
        """Math: antipode(q) = -q; same axis tension, opposite pole."""
        return Quaternion(-self.w, -self.x, -self.y, -self.z)

    def inverse(self) -> "Quaternion":
        """
        Math: q^-1 = conjugate(q) / ||q||^2.

        On S3, ||q|| = 1, so inverse(q) is exactly conjugate(q).
        """
        n2 = self.norm_squared
        if n2 < EPSILON:
            raise ZeroDivisionError("Zero quaternion has no inverse")
        c = self.conjugate()
        return Quaternion(c.w / n2, c.x / n2, c.y / n2, c.z / n2)

    def multiply(self, other: "Quaternion") -> "Quaternion":
        """
        Hamilton product q * r.

        Math:
            scalar = w1*w2 - x1*x2 - y1*y2 - z1*z2
            i      = w1*x2 + x1*w2 + y1*z2 - z1*y2
            j      = w1*y2 - x1*z2 + y1*w2 + z1*x2
            k      = w1*z2 + x1*y2 - y1*x2 + z1*w2

        The sign pattern is what makes q*r != r*q in general.
        """
        a = self
        b = other
        return Quaternion(
            a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z,
            a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
            a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
            a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w,
        )

    def __mul__(self, other: "Quaternion") -> "Quaternion":
        return self.multiply(other)

    def dot4(self, other: "Quaternion") -> float:
        """Math: Euclidean S3 inner product <q,r> = wv + xx + yy + zz."""
        return self.w * other.w + self.x * other.x + self.y * other.y + self.z * other.z

    def scalar_alignment(self, other: "Quaternion") -> float:
        """
        Alignment from quaternion multiplication rather than a raw dot call.

        Math: scalar(q * conjugate(r)) = <q, r> for unit quaternions.
        That scalar is cos(theta), where theta is the S3 geodesic angle.
        """
        product = self.normalized() * other.normalized().conjugate()
        return _clamp(product.w)

    def geodesic_distance(self, other: "Quaternion") -> float:
        """Math: d_S3(q,r) = arccos(<q,r>) in [0, pi]."""
        return math.acos(self.scalar_alignment(other))

    def axis_angle(self) -> Tuple[Tuple[float, float, float], float]:
        """
        Recover q = cos(theta) + u*sin(theta).

        Math: theta = atan2(||Im(q)||, Re(q)); u = Im(q) / ||Im(q)||.
        """
        q = self.normalized()
        imag = q.vector_norm
        theta = math.atan2(imag, q.w)
        if imag < EPSILON:
            return (1.0, 0.0, 0.0), 0.0
        return (q.x / imag, q.y / imag, q.z / imag), theta


def normalize_axis(axis: Sequence[float]) -> Tuple[float, float, float]:
    """Math: u_hat = u / ||u|| for a 3-vector rotation axis."""
    if len(axis) != 3:
        raise ValueError("Rotor axis requires exactly 3 components")
    x, y, z = (float(axis[0]), float(axis[1]), float(axis[2]))
    n = math.sqrt(x * x + y * y + z * z)
    if n < EPSILON:
        return (1.0, 0.0, 0.0)
    return (x / n, y / n, z / n)


def axis_from_seed(seed: bytes) -> Tuple[float, float, float]:
    """
    Deterministically sample a unit 3-axis from bytes.

    Math: use three 64-bit lanes mapped into [-1,1], then normalize.
    """
    digest = _sha256(b"vl-axis:" + seed)
    lanes = struct.unpack(">QQQ", digest[:24])
    scale = float((1 << 64) - 1)
    raw = [2.0 * (lane / scale) - 1.0 for lane in lanes]
    return normalize_axis(raw)


def rotor(axis: Sequence[float], theta: float) -> Quaternion:
    """
    Build the unit rotor r = cos(theta) + u*sin(theta).

    Math: ||r||^2 = cos^2(theta) + ||u||^2*sin^2(theta) = 1.
    """
    ux, uy, uz = normalize_axis(axis)
    s = math.sin(theta)
    return Quaternion(math.cos(theta), ux * s, uy * s, uz * s).normalized()


def quaternion_slerp(a: Quaternion, b: Quaternion, tau: float, shortest: bool = False) -> Quaternion:
    """
    Spherical linear interpolation on S3.

    Math:
        slerp(a,b,t) =
            sin((1-t)*theta)/sin(theta) * a +
            sin(t*theta)/sin(theta)     * b

    If shortest is true, b may be sign-flipped so the interpolation takes the
    shorter projective path. VL keeps antipodes distinct by default.
    """
    q0 = a.normalized()
    q1 = b.normalized()
    dot = q0.dot4(q1)
    if shortest and dot < 0.0:
        q1 = q1.antipodal()
        dot = -dot
    dot = _clamp(dot)
    theta = math.acos(dot)
    if theta < 1.0e-9:
        return q0
    sin_theta = math.sin(theta)
    if abs(sin_theta) < EPSILON:
        # Math: at antipodes there are infinitely many great circles.
        axis = axis_from_seed(struct.pack(">dddd", *q0.as_tuple()))
        return (rotor(axis, math.pi * tau) * q0).normalized()
    a_weight = math.sin((1.0 - tau) * theta) / sin_theta
    b_weight = math.sin(tau * theta) / sin_theta
    return Quaternion(
        a_weight * q0.w + b_weight * q1.w,
        a_weight * q0.x + b_weight * q1.x,
        a_weight * q0.y + b_weight * q1.y,
        a_weight * q0.z + b_weight * q1.z,
    ).normalized()


class QuaternionSemanticSphere:
    """
    S3 replacement for the real-valued SemanticSphere.

    The dimension is fixed at 4, and pair interaction is quaternion
    multiplication instead of a commutative dot-product pipeline.
    """

    d = 4

    def __init__(self, d: int = 4) -> None:
        if int(d) != 4:
            raise ValueError("QuaternionSemanticSphere is constrained to d=4")

    def project(self, values: Sequence[float] | Quaternion) -> Quaternion:
        """Math: q_hat = q / ||q|| maps any 4-vector to S3."""
        if isinstance(values, Quaternion):
            return values.normalized()
        return Quaternion.from_iterable(values).normalized()

    def chiral_product(
        self,
        left: Sequence[float] | Quaternion,
        right: Sequence[float] | Quaternion,
        chirality: str = CHIRAL_LEFT,
    ) -> Quaternion:
        """
        Multiply in a chosen handedness.

        Math:
            left chirality  = q_left * q_right
            right chirality = q_right * q_left

        Because Hamilton multiplication is non-commutative, these are
        generally different reachable states.
        """
        q_left = self.project(left)
        q_right = self.project(right)
        if chirality == CHIRAL_RIGHT:
            return (q_right * q_left).normalized()
        return (q_left * q_right).normalized()

    def antipodal_tension(
        self,
        query: Sequence[float] | Quaternion,
        pole: Sequence[float] | Quaternion,
    ) -> float:
        """
        Symmetric tension around the axis {q, -q}.

        Math:
            alignment = |scalar(query * conjugate(pole))|
            tension   = 1 - alignment

        Since scalar(query * conjugate(-pole)) = -alignment_before_abs,
        q and -q share the exact same structural tension axis.
        """
        q = self.project(query)
        p = self.project(pole)
        alignment = abs(q.scalar_alignment(p))
        return 1.0 - _clamp(alignment, 0.0, 1.0)

    def antipodal_pair(self, pole: Sequence[float] | Quaternion) -> Tuple[Quaternion, Quaternion]:
        """Return the distinct want/worry pair (q, -q)."""
        q = self.project(pole)
        return q, q.antipodal()

    def transform_space(self, start: Quaternion, end: Quaternion, steps: int = 8) -> List[Quaternion]:
        """Sample a geodesic path between two S3 coordinates."""
        if steps <= 1:
            return [self.project(start)]
        return [quaternion_slerp(start, end, i / float(steps - 1)) for i in range(steps)]


SemanticSphere = QuaternionSemanticSphere


@dataclass
class TemporalDaemon:
    """
    O(1) temporal daemon with conservation law c2 = -1.

    The scalar recurrence behind the rotor has characteristic law:

        a(n+2) = c1*a(n+1) + c2*a(n)
        c1 = 2*cos(theta), c2 = -1

    Those roots lie on the unit circle, so time is reversible and bounded.
    """

    q0: Quaternion
    axis: Tuple[float, float, float]
    theta: float
    chirality: str = CHIRAL_LEFT
    c2: float = -1.0

    def __post_init__(self) -> None:
        self.q0 = self.q0.normalized()
        self.axis = normalize_axis(self.axis)
        self.theta = float(self.theta)
        self.c2 = -1.0
        if self.chirality not in {CHIRAL_LEFT, CHIRAL_RIGHT}:
            raise ValueError("chirality must be 'left' or 'right'")

    @classmethod
    def from_seed(
        cls,
        seed: bytes,
        theta: Optional[float] = None,
        chirality: str = CHIRAL_LEFT,
    ) -> "TemporalDaemon":
        """
        Create a persistent daemon from bytes.

        Math: q0 and axis are deterministic hash coordinates; theta is a
        deterministic angle in (0, pi) unless supplied.
        """
        q0 = Quaternion.from_seed(b"vl-q0:" + seed)
        axis = axis_from_seed(seed)
        if theta is None:
            lane = struct.unpack(">Q", _sha256(b"vl-theta:" + seed)[:8])[0]
            # Math: map lane to [pi/32, 31*pi/32] to avoid a frozen rotor.
            theta = (math.pi / 32.0) + (lane / float((1 << 64) - 1)) * (30.0 * math.pi / 32.0)
        return cls(q0=q0, axis=axis, theta=theta, chirality=chirality)

    @property
    def c1(self) -> float:
        """Math: c1 = 2*cos(theta) when c2 is fixed at -1."""
        return 2.0 * math.cos(self.theta)

    @property
    def orbit_key(self) -> Tuple[float, float]:
        """Return the conservative orbit key (c1, c2)."""
        return (round(self.c1, 12), -1.0)

    def rotor_at(self, timestamp: float) -> Quaternion:
        """
        Jump directly to r^t.

        Math: r^t = cos(t*theta) + u*sin(t*theta), so evaluation is O(1)
        in the timestamp value and does not replay intermediate ticks.
        """
        return rotor(self.axis, float(timestamp) * self.theta)

    def state_at(self, timestamp: float) -> Quaternion:
        """
        Compute q_t at any positive or negative timestamp.

        Math:
            left  chirality: q_t = r(t) * q0
            right chirality: q_t = q0 * r(t)
        """
        r_t = self.rotor_at(timestamp)
        if self.chirality == CHIRAL_RIGHT:
            return (self.q0 * r_t).normalized()
        return (r_t * self.q0).normalized()

    def descriptor(self) -> Dict[str, object]:
        """Persist every value needed to resume the daemon later."""
        return {
            "q0": self.q0.as_tuple(),
            "axis": self.axis,
            "theta": self.theta,
            "chirality": self.chirality,
            "c1": self.c1,
            "c2": -1.0,
        }


def byte_parity_flip(data: bytes) -> bytes:
    """
    Byte-level parity flip used for enantiomorphic retrieval.

    Math: bitwise conjugation maps each byte b to 255-b in XOR space:
        b' = b XOR 0xFF
    """
    return bytes((b ^ 0xFF) for b in data)


class QuaternionRoundFunction:
    """
    Differentiable-style numeric Feistel round block.

    The block is intentionally small and deterministic. It treats byte values
    as samples in [-1, 1], mixes them with quaternion key components, then
    quantizes back to bytes. Feistel reversibility does not require F itself
    to be invertible.
    """

    def __call__(
        self,
        half_block: bytes,
        key: Quaternion,
        round_index: int,
        out_len: int,
    ) -> bytes:
        if out_len <= 0:
            return b""
        if not half_block:
            half_block = b"\x00"
        key_vec = key.normalized().as_np()
        xs = np.frombuffer(half_block, dtype=np.uint8).astype(float)
        # Math: map byte b in [0,255] to x in [-1,1] by affine scaling.
        xs = (xs / 127.5) - 1.0
        out = bytearray()
        for j in range(out_len):
            x0 = float(xs[j % len(xs)])
            x1 = float(xs[(j + 1) % len(xs)])
            kw = float(key_vec[j % 4])
            kv = float(key_vec[(j + round_index + 1) % 4])
            # Math: a small neural pre-activation, affine in inputs and key.
            phase = (round_index + 1.0) * kw + (j + 1.0) * 0.017
            # Math: tanh bounds the activation; sin/cos add orientation phase.
            y = math.tanh((x0 * kw) + (x1 * kv) + math.sin(phase) - math.cos(x0 + kv))
            # Math: map y in [-1,1] back to byte space [0,255].
            out.append(int(round((y + 1.0) * 127.5)) & 0xFF)
        return bytes(out)

    def tangent(self, source: bytes, target: bytes) -> Quaternion:
        """
        Estimate a navigational tangent from byte error.

        Math: XOR error is a byte-space displacement; hashing that
        displacement gives a stable S3 direction for key rotation.
        """
        n = max(len(source), len(target), 1)
        padded_source = source.ljust(n, b"\x00")
        padded_target = target.ljust(n, b"\x00")
        error = bytes(a ^ b for a, b in zip(padded_source, padded_target))
        return Quaternion.from_seed(b"vl-gradient:" + error)


class Feistel4:
    """
    Four-round Feistel encoder/decoder with S3 quaternion round keys.

    Forward pass is encoding. Reverse pass is decoding. Round keys are unit
    quaternions, so each round also contributes an orientation on S3.
    """

    MAGIC = b"VLQ1"

    def __init__(self, round_keys: Sequence[Quaternion], chirality: str = CHIRAL_LEFT) -> None:
        if len(round_keys) != 4:
            raise ValueError("Feistel4 requires exactly four round keys")
        self.round_keys = [key.normalized() for key in round_keys]
        self.chirality = chirality
        self.round_function = QuaternionRoundFunction()
        self.sphere = QuaternionSemanticSphere()

    @classmethod
    def from_seed(cls, seed: bytes | str, chirality: str = CHIRAL_LEFT) -> "Feistel4":
        """Sample four S3 round keys from a deterministic seed."""
        if isinstance(seed, str):
            seed = seed.encode("utf-8")
        keys = [Quaternion.from_seed(b"vl-feistel-key:" + seed + bytes([i])) for i in range(4)]
        return cls(keys, chirality=chirality)

    def _split(self, block: bytes) -> Tuple[bytes, bytes]:
        """Math: Feistel state is a product space L x R with equal halves."""
        mid = len(block) // 2
        return block[:mid], block[mid:]

    def _xor(self, a: bytes, b: bytes) -> bytes:
        """Math: Feistel addition is XOR in byte vector space GF(2)^n."""
        if len(a) != len(b):
            raise ValueError("XOR operands must have equal length")
        return bytes(x ^ y for x, y in zip(a, b))

    def _prepare_plaintext(self, data: bytes) -> bytes:
        """
        Prefix original length and pad to an even Feistel block length.

        Math: length prefix makes padding reversible; even length allows
        block = L || R with |L| = |R|.
        """
        block = struct.pack(">I", len(data)) + data
        if len(block) % 2:
            block += b"\x00"
        return block

    def _rounds(self, block: bytes, forward: bool) -> bytes:
        """Run Feistel rounds in either direction."""
        left, right = self._split(block)
        if forward:
            for index, key in enumerate(self.round_keys):
                # Math: (L,R) -> (R, L XOR F(R,K_i)).
                f_val = self.round_function(right, key, index, len(left))
                left, right = right, self._xor(left, f_val)
        else:
            for index in reversed(range(4)):
                key = self.round_keys[index]
                # Math inverse: given (L',R'), R=L' and L=R' XOR F(L',K_i).
                f_val = self.round_function(left, key, index, len(right))
                left, right = self._xor(right, f_val), left
        return left + right

    def encode_bytes(self, data: bytes) -> bytes:
        """Encode flat bytes through the 4-round Feistel network."""
        block = self._prepare_plaintext(data)
        return self.MAGIC + self._rounds(block, forward=True)

    def decode_bytes(self, packet: bytes) -> bytes:
        """Decode bytes by running the Feistel rounds backward."""
        if not packet.startswith(self.MAGIC):
            raise ValueError("Not a VLQ1 Feistel packet")
        plain = self._rounds(packet[len(self.MAGIC):], forward=False)
        original_len = struct.unpack(">I", plain[:4])[0]
        return plain[4:4 + original_len]

    def orientation_for_bytes(self, data: bytes, forward: bool = True) -> Quaternion:
        """
        Map bytes and round keys to an S3 orientation.

        Math: q starts as the byte coordinate, then each round key is applied
        by left or right chiral Hamilton multiplication.
        """
        q = Quaternion.from_bytes_coordinate(data)
        keys = self.round_keys if forward else list(reversed([k.conjugate() for k in self.round_keys]))
        for key in keys:
            q = self.sphere.chiral_product(q, key, self.chirality)
        return q.normalized()

    def training_step(self, source: bytes, target: bytes, learning_rate: float = 0.05) -> Dict[str, object]:
        """
        Rotate the final round key toward a byte-space target.

        Math: the tangent quaternion is converted to axis-angle; the update
        rotor uses learning_rate * theta, so small rates take a short S3 step.
        """
        encoded = self.encode_bytes(source)
        tangent = self.round_function.tangent(encoded, target)
        axis, theta = tangent.axis_angle()
        update = rotor(axis, learning_rate * theta)
        self.round_keys[-1] = (update * self.round_keys[-1]).normalized()
        return {
            "encoded_digest": hashlib.sha256(encoded).hexdigest(),
            "target_digest": hashlib.sha256(target).hexdigest(),
            "tangent": tangent.as_tuple(),
            "learning_rate": learning_rate,
        }


def continuity_coordinate(
    payload: bytes,
    timestamp: float,
    feistel: Feistel4,
    daemon: TemporalDaemon,
    chirality: str = CHIRAL_LEFT,
) -> Quaternion:
    """
    Combine payload orientation with temporal daemon state.

    Math:
        q_payload = FeistelOrientation(payload)
        q_time    = r(timestamp) * q0
        q_ground  = q_time * q_payload       for left chirality
                 or q_payload * q_time       for right chirality
    """
    q_payload = feistel.orientation_for_bytes(payload, forward=True)
    q_time = daemon.state_at(timestamp)
    sphere = QuaternionSemanticSphere()
    return sphere.chiral_product(q_time, q_payload, chirality)


def branch_id_from_parts(*parts: object) -> str:
    """Create a stable branch id from coordinate-bearing parts."""
    digest = hashlib.sha256(_stable_json_bytes(parts)).hexdigest()
    return "branch_" + digest[:24]
