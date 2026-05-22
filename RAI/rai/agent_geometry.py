"""
Invariant geometry: channel plane for agents (packets in, byte receipts out).

Any external agent (human, service, peer) can append structured packets; RAI
normalizes them into guidance merges and/or byte artifacts for the recursive loop.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

_SCHEMA = "rai.channel_packet.v1"


def channel_inbox_path(state_root: Path) -> Path:
    return Path(state_root).resolve() / "channel_plane" / "inbox.jsonl"


def append_channel_packet(
    state_root: Path,
    *,
    agent_id: str,
    kind: str,
    payload_text: str | None = None,
    payload_bytes: bytes | None = None,
    payload_json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Append one packet to the inbox (append-only geometry)."""
    root = Path(state_root).resolve() / "channel_plane"
    root.mkdir(parents=True, exist_ok=True)
    path = channel_inbox_path(state_root)
    packet: dict[str, Any] = {
        "schema": _SCHEMA,
        "agent_id": str(agent_id),
        "kind": str(kind),
    }
    if payload_text is not None:
        packet["payload_text"] = payload_text
    if payload_bytes is not None:
        packet["payload_b64"] = base64.b64encode(payload_bytes).decode("ascii")
    if payload_json is not None:
        packet["payload_json"] = payload_json
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(packet, sort_keys=True) + "\n")
    return packet


def sync_channel_to_guidance(state_root: Path) -> int:
    """Backward-compatible: run full structured inbox processor (returns total handled lines)."""
    from rai.channel_commands import process_channel_inbox

    r = process_channel_inbox(state_root)
    return int(r.get("lines", 0))
