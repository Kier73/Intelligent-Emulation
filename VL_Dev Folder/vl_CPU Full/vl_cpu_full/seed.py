from __future__ import annotations

"""256-bit seed packing for Virtual Layer CPU execution coordinates."""

from dataclasses import dataclass
from typing import Any


PROTOCOL_VERSION = 0x0300
MASK8 = (1 << 8) - 1
MASK16 = (1 << 16) - 1
MASK32 = (1 << 32) - 1
MASK64 = (1 << 64) - 1
MASK256 = (1 << 256) - 1


@dataclass
class Seed256:
    """Concrete 256-bit seed layout for one codonic machine coordinate."""

    chain_field: int
    state_register: int
    run_counter: int = 0
    nonce: int = 0
    quaternion_k: int = 0
    version: int = PROTOCOL_VERSION
    flags: int = 0
    checksum: int = 0

    def to_int(self) -> int:
        # Math: the seed integer is the concatenation of its eight fixed-width
        # fields, so bit shifts reconstruct one point in [0, 2^256).
        value = 0
        value |= (int(self.chain_field) & MASK64) << 192
        value |= (int(self.state_register) & MASK64) << 128
        value |= (int(self.run_counter) & MASK32) << 96
        value |= (int(self.nonce) & MASK32) << 64
        value |= (int(self.quaternion_k) & MASK32) << 32
        value |= (int(self.version) & MASK16) << 16
        value |= (int(self.flags) & MASK8) << 8
        value |= int(self.checksum) & MASK8
        return value & MASK256

    def to_bytes(self) -> bytes:
        # Math: a 256-bit integer serializes to exactly 32 bytes in big-endian
        # order, preserving the most-significant-field-first layout.
        return self.to_int().to_bytes(32, "big")

    @classmethod
    def from_int(cls, value: int) -> "Seed256":
        # Math: parsing is the inverse projection of fixed field ranges out of
        # one 256-bit integer coordinate.
        data = int(value) & MASK256
        return cls(
            chain_field=(data >> 192) & MASK64,
            state_register=(data >> 128) & MASK64,
            run_counter=(data >> 96) & MASK32,
            nonce=(data >> 64) & MASK32,
            quaternion_k=(data >> 32) & MASK32,
            version=(data >> 16) & MASK16,
            flags=(data >> 8) & MASK8,
            checksum=data & MASK8,
        )

    @classmethod
    def from_bytes(cls, data: bytes | bytearray) -> "Seed256":
        # Math: 32 bytes are one base-256 expansion of the same 256-bit seed
        # integer, so parsing is int-from-bytes followed by field slicing.
        raw = bytes(data)
        if len(raw) != 32:
            raise ValueError("seed must be exactly 32 bytes")
        return cls.from_int(int.from_bytes(raw, "big"))

    def compute_checksum(self) -> int:
        # Math: checksum = xor(bytes[255..8]) collapses the first 31 bytes into
        # one parity byte that detects any odd-byte corruption pattern.
        checksum = 0
        for byte in self.to_bytes()[:-1]:
            checksum ^= byte
        return checksum & MASK8

    def valid(self) -> bool:
        # Math: a seed is valid exactly when the stored checksum equals the xor
        # reduction of the preceding 31 bytes.
        return int(self.checksum) == int(self.compute_checksum())

    def summary(self) -> dict[str, Any]:
        # Math: the summary exposes the seed fields without altering the 256-bit
        # coordinate they encode.
        return {
            "chain_field": f"{int(self.chain_field) & MASK64:016x}",
            "state_register": f"{int(self.state_register) & MASK64:016x}",
            "run_counter": int(self.run_counter),
            "nonce": int(self.nonce),
            "quaternion_k": int(self.quaternion_k),
            "version": int(self.version),
            "flags": int(self.flags),
            "checksum": int(self.checksum),
            "valid": bool(self.valid()),
            "hex": f"{self.to_int():064x}",
        }


def build_seed(
    chain_field: int,
    state_register: int,
    *,
    run_counter: int = 0,
    nonce: int = 0,
    quaternion_k: int = 0,
    version: int = PROTOCOL_VERSION,
    flags: int = 0,
) -> Seed256:
    # Math: seed construction is field projection modulo each field width,
    # followed by checksum completion over the resulting 31 leading bytes.
    seed = Seed256(
        chain_field=int(chain_field) & MASK64,
        state_register=int(state_register) & MASK64,
        run_counter=int(run_counter) & MASK32,
        nonce=int(nonce) & MASK32,
        quaternion_k=int(quaternion_k) & MASK32,
        version=int(version) & MASK16,
        flags=int(flags) & MASK8,
        checksum=0,
    )
    seed.checksum = seed.compute_checksum()
    return seed


def parse_seed(value: bytes | bytearray | int | Seed256) -> Seed256:
    # Math: parsing is the identity on Seed256, inverse field extraction on an
    # integer, or inverse byte expansion on a 32-byte payload.
    if isinstance(value, Seed256):
        return value
    if isinstance(value, (bytes, bytearray)):
        return Seed256.from_bytes(value)
    return Seed256.from_int(int(value))


def verify_seed(value: bytes | bytearray | int | Seed256) -> bool:
    # Math: verification is the Boolean predicate checksum(seed) = stored_byte.
    return bool(parse_seed(value).valid())
