from __future__ import annotations

"""Byte-addressed memory substrate for the 256-bit VL CPU."""

from dataclasses import dataclass, field
from typing import Any

from .codonic import hash64


@dataclass(frozen=True)
class MemoryReceipt:
    """One deterministic memory access receipt."""

    kind: str
    address: int
    size: int
    value: int

    def summary(self) -> dict[str, Any]:
        # Math: a memory receipt is the finite tuple (kind, address, size,
        # value mod 256^size) that proves one substrate transition.
        return {
            "kind": self.kind,
            "address": int(self.address),
            "size": int(self.size),
            "value_hex": f"{int(self.value):x}",
        }


@dataclass
class ByteMemory:
    """Flat byte memory with one deterministic console output lane."""

    size_bytes: int
    console_addr: int | None = None
    data: bytearray = field(default_factory=bytearray)
    receipts: list[MemoryReceipt] = field(default_factory=list)
    console_bytes: list[int] = field(default_factory=list)

    def __post_init__(self) -> None:
        # Math: the memory state is one byte vector in (Z/256Z)^N, so it must
        # have exactly size_bytes coordinates.
        if int(self.size_bytes) <= 0:
            raise ValueError("memory size must be positive")
        self.size_bytes = int(self.size_bytes)
        if not self.data:
            self.data = bytearray(self.size_bytes)
        if len(self.data) != self.size_bytes:
            raise ValueError("memory backing length must equal size_bytes")
        if self.console_addr is not None:
            if int(self.console_addr) < 0 or int(self.console_addr) >= self.size_bytes:
                raise ValueError("console address must sit inside memory")
            self.console_addr = int(self.console_addr)

    def _check_range(self, address: int, size: int) -> int:
        # Math: a valid access interval [a, a+n) must be contained in the
        # half-open memory interval [0, size_bytes).
        start = int(address)
        width = int(size)
        if width < 0:
            raise ValueError("size must be non-negative")
        if start < 0 or start + width > self.size_bytes:
            raise IndexError(f"memory access outside range: address={start} size={width}")
        return start

    def read_bytes(self, address: int, size: int) -> bytes:
        # Math: byte read is the coordinate slice M[a : a+n] of the underlying
        # byte vector, preserving order exactly.
        start = self._check_range(address, size)
        data = bytes(self.data[start : start + int(size)])
        self.receipts.append(MemoryReceipt("read", start, int(size), int.from_bytes(data, "little")))
        return data

    def read_u(self, address: int, size: int) -> int:
        # Math: integer read interprets the byte slice as one little-endian
        # residue in Z/(256^size Z).
        return int.from_bytes(self.read_bytes(int(address), int(size)), "little")

    def write_bytes(self, address: int, payload: bytes | bytearray) -> None:
        # Math: byte write replaces M[a+i] with payload[i] for i in [0, n),
        # which is vector assignment over a finite interval.
        raw = bytes(payload)
        start = self._check_range(address, len(raw))
        self.data[start : start + len(raw)] = raw
        if self.console_addr is not None and len(raw) == 1 and start == int(self.console_addr):
            self.console_bytes.append(raw[0])
        self.receipts.append(MemoryReceipt("write", start, len(raw), int.from_bytes(raw, "little")))

    def write_u(self, address: int, value: int, size: int) -> None:
        # Math: integer write projects value modulo 256^size and then expands it
        # into size little-endian bytes before interval replacement.
        width = int(size)
        modulo = 1 << (8 * width)
        self.write_bytes(int(address), (int(value) % modulo).to_bytes(width, "little"))

    def load_bytes(self, address: int, payload: bytes | bytearray) -> None:
        # Math: program/data loading is the same interval assignment as write,
        # but the semantic role is image placement instead of execution.
        self.write_bytes(int(address), payload)

    def digest(self) -> str:
        # Math: hashing the byte vector and console suffix gives one replay
        # address for the substrate state.
        return f"{hash64({'data_hex': self.data.hex(), 'console': self.console_bytes}):016x}"

    def console_text(self) -> str:
        # Math: console bytes decode the observed 8-bit output lane into an
        # ASCII-compatible text trace with replacement on invalid bytes.
        return bytes(self.console_bytes).decode("ascii", errors="replace")

    def summary(self) -> dict[str, Any]:
        # Math: the memory summary reports its finite size, the output lane, the
        # access count, and the replay digest of the full byte vector.
        return {
            "size_bytes": int(self.size_bytes),
            "console_addr": int(self.console_addr) if self.console_addr is not None else None,
            "receipt_count": len(self.receipts),
            "console_text": self.console_text(),
            "digest": self.digest(),
        }
