"""Exact next-byte table for deterministic (prefix -> suffix) emulation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

from rai.byte_codec import LANE


def _contexts(seq: bytes, width: int) -> Iterator[tuple[tuple[int, ...], int]]:
    if len(seq) <= width:
        return
    for i in range(width, len(seq)):
        yield tuple(seq[i - width : i]), seq[i]


class ContextTable:
    """Memorize (context tuple) -> next byte for all positions in training rows."""

    def __init__(self, *, context_width: int = 20) -> None:
        self.context_width = int(context_width)
        self._next: dict[tuple[int, ...], int] = {}
        self._conflicts: int = 0

    def train(self, rows: list[bytes]) -> None:
        w = self.context_width
        for row in rows:
            for ctx, nxt in _contexts(row, w):
                if ctx in self._next and self._next[ctx] != nxt:
                    self._conflicts += 1
                self._next[ctx] = nxt

    def next_byte(self, ctx: tuple[int, ...]) -> int | None:
        return self._next.get(ctx)

    def greedy_extend(self, prefix: bytes, output_len: int) -> bytes:
        w = self.context_width
        buf = bytearray(prefix)
        for _ in range(output_len):
            if len(buf) < w:
                ctx = tuple(bytes(w - len(buf)) + bytes(buf))
            else:
                ctx = tuple(buf[-w:])
            nxt = self.next_byte(ctx)
            if nxt is None:
                return bytes()
            buf.append(nxt)
        return bytes(buf[len(prefix) :])

    @property
    def entry_count(self) -> int:
        return len(self._next)

    def to_dict(self) -> dict:
        pairs = [{"ctx": list(k), "next": int(v)} for k, v in self._next.items()]
        return {
            "schema": "rai.context_table.v1",
            "context_width": self.context_width,
            "conflicts": self._conflicts,
            "entries": pairs,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ContextTable":
        m = cls(context_width=int(data.get("context_width", 20)))
        m._conflicts = int(data.get("conflicts", 0))
        for item in data.get("entries", []):
            ctx = tuple(int(x) for x in item["ctx"])
            m._next[ctx] = int(item["next"])
        return m


def save_table(path: Path, model: ContextTable) -> None:
    path.write_text(json.dumps(model.to_dict(), indent=2), encoding="utf-8")


def load_table(path: Path) -> ContextTable:
    return ContextTable.from_dict(json.loads(path.read_text(encoding="utf-8")))
