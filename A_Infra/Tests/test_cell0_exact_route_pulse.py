from __future__ import annotations

"""Tests for Cell-0 exact route pulse generation.

Math: a pulse is valid when AgentMachineAPI output matches the independent
ring law c_i=(a_i+b_i) mod 2^bits and no local receipt path is published.
"""

import json
from pathlib import Path

from cell0_exact_route_pulse import (
    byte_task_shadow_profile,
    expected_mod_vector,
    write_cell0_byte_task_runtime_pulse,
    write_cell0_exact_route_pulse,
)


def test_expected_mod_vector_uses_fixed_width_ring() -> None:
    """The shadow evaluator should wrap in Z/(2^bits)Z."""
    assert expected_mod_vector({"left": [255, 1], "right": [2, 255], "bits": 8}) == [1, 0]


def test_byte_task_shadow_profile_matches_canonical_object_bytes() -> None:
    """The byte-task shadow should be a digest of canonical JSON object bytes."""
    profile = byte_task_shadow_profile({"object": {"b": 2, "a": 1}})

    assert profile["byte_length"] == len(b'{"a":1,"b":2}')
    assert profile["sha256"]
    assert profile["blake2b24"]


def test_exact_route_pulse_writes_public_safe_receipt(tmp_path: Path) -> None:
    """The pulse should be exact_verified and omit local receipt paths."""
    output = tmp_path / "cell0_exact_route_pulse.json"
    pulse = write_cell0_exact_route_pulse(Path.cwd(), output_path=output)

    loaded = json.loads(output.read_text(encoding="utf-8"))
    combined = json.dumps(loaded, sort_keys=True)
    assert pulse["claim_class"] == loaded["claim_class"] == "exact_verified"
    assert loaded["expected_result"] == [1, 0, 1130]
    assert loaded["public_response"]["result"]["result"] == [1, 0, 1130]
    assert loaded["public_response"]["receipt"]["proof"]["proven"] is True
    assert "receipt_path" not in combined
    assert "C:\\\\" not in combined


def test_byte_task_runtime_pulse_writes_public_safe_receipt(tmp_path: Path) -> None:
    """The byte-task pulse should verify byte-canvas shape and omit paths."""
    output = tmp_path / "cell0_byte_task_runtime_pulse.json"
    pulse = write_cell0_byte_task_runtime_pulse(Path.cwd(), output_path=output)

    loaded = json.loads(output.read_text(encoding="utf-8"))
    combined = json.dumps(loaded, sort_keys=True)
    assert pulse["claim_class"] == loaded["claim_class"] == "exact_verified"
    assert loaded["exact_shadow_match"] is True
    assert loaded["projection_match"] is True
    assert loaded["frontier_executable"] is True
    assert loaded["public_response"]["receipt"]["proof"]["proven"] is True
    assert "receipt_path" not in combined
    assert "C:\\\\" not in combined
