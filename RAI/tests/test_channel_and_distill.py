from __future__ import annotations

import hashlib
import json
from pathlib import Path

from rai.agent_geometry import append_channel_packet
from rai.channel_commands import process_channel_inbox
from rai.distill_external import distill_external_receipt


def test_process_channel_merge_plan(tmp_path: Path) -> None:
    append_channel_packet(
        tmp_path,
        agent_id="agent",
        kind="merge_plan",
        payload_json={"training_distribution": {"samples_multiplier": 1.33}},
    )
    r = process_channel_inbox(tmp_path)
    assert r["merge_plan"] == 1
    g = json.loads((tmp_path / "guidance" / "instructions.json").read_text(encoding="utf-8"))
    assert g["merge_into_plan"]["training_distribution"]["samples_multiplier"] == 1.33
    assert not (tmp_path / "channel_plane" / "inbox.jsonl").read_text().strip()


def test_distill_identity_lanes(tmp_path: Path) -> None:
    body = bytes(range(160))
    h = hashlib.sha256(body).hexdigest()
    stem = h[:16]
    ext = tmp_path / "external_bytes"
    ext.mkdir(parents=True, exist_ok=True)
    (ext / f"{stem}.bin").write_bytes(body)
    (ext / f"{stem}.receipt.json").write_text(
        json.dumps({"schema": "rai.external_fetch.v1", "sha256_hex": h, "byte_len": len(body)}),
        encoding="utf-8",
    )
    r = distill_external_receipt(tmp_path, receipt_prefix=stem[:8], codec="identity_lanes_v1")
    assert r["status"] == "ok"
    assert r["aggregate_passed"] is True
    assert r["row_count"] == 10
