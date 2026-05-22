from __future__ import annotations

import hashlib
import json
from pathlib import Path

from rai.coordinate_memory import load_coordinate_index, verify_coordinate_memory_index
from rai.external_grounding import OBSERVATION_SCHEMA, SCHEMA, write_external_observation_index


def test_external_observation_index_empty_aperture_is_consistent(tmp_path: Path) -> None:
    # Math: O={} is a consistent but ungrounded external aperture; it should
    # verify as no contradiction while still exposing grounded=false.
    index = write_external_observation_index(tmp_path)

    assert index["schema"] == SCHEMA
    assert index["passed"] is True
    assert index["grounded"] is False
    assert index["observation_count"] == 0
    assert index["world_aperture"]["status"] == "empty"

    memory = load_coordinate_index(tmp_path)
    assert memory["counts_by_schema"][SCHEMA] == 1
    assert verify_coordinate_memory_index(tmp_path)["verified"] is True


def test_external_observation_index_verifies_persisted_external_bytes(tmp_path: Path) -> None:
    # Math: an external observation verifies iff H(body) and |body| match the
    # declared fetch receipt fields.
    body = b"open recursive coordinate intelligence"
    sha256_hex = hashlib.sha256(body).hexdigest()
    stem = sha256_hex[:16]
    external_root = tmp_path / "external_bytes"
    external_root.mkdir(parents=True)
    (external_root / f"{stem}.bin").write_bytes(body)
    (external_root / f"{stem}.receipt.json").write_text(
        json.dumps(
            {
                "schema": "rai.external_fetch.v1",
                "url": "https://example.invalid/observation",
                "sha256_hex": sha256_hex,
                "byte_len": len(body),
            }
        ),
        encoding="utf-8",
    )

    index = write_external_observation_index(tmp_path)
    observation = index["observations"][0]

    assert index["passed"] is True
    assert index["grounded"] is True
    assert index["observation_count"] == 1
    assert index["verified_observation_count"] == 1
    assert index["world_aperture"]["status"] == "grounded"
    assert observation["schema"] == OBSERVATION_SCHEMA
    assert observation["verified"] is True
    assert observation["proof"]["sha256_match"] is True
    assert observation["proof"]["byte_len_match"] is True
