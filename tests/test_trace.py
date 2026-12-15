from __future__ import annotations

import base64
import json

from intelligent_emulation.byte_language import infer_byte_trace
from intelligent_emulation.cpu6502_adapter import run_cpu6502_program
from intelligent_emulation.kernel import EmulationFault, digest
from intelligent_emulation.trace import compare_trace_bundles, load_trace_jsonl, trace_to_jsonl
from intelligent_emulation.microvm import Instruction, run_microvm


def _captured_run():
    # LDA #$05; ADC #$03; STA $10
    return run_cpu6502_program(
        bytes([0xA9, 0x05, 0x69, 0x03, 0x85, 0x10]),
        max_steps=3,
        capture_observations=True,
    )


def test_trace_jsonl_round_trip_verifies_receipts_and_snapshots() -> None:
    run = _captured_run()
    serialized = trace_to_jsonl(run)
    bundle = load_trace_jsonl(serialized)

    assert bundle.header["schema"] == "intelligent_emulation.trace.v1"
    assert bundle.header["frame_count"] == 3
    assert bundle.header["observation_width"] == 65560
    assert bundle.header["system_id"] == "intelligent_emulation.mos6502"
    assert bundle.snapshots == run.observations


def test_trace_loader_rejects_receipt_tampering() -> None:
    lines = trace_to_jsonl(_captured_run()).splitlines()
    frame = json.loads(lines[1])
    frame["receipt"]["inputs_digest"] = "0" * 64
    lines[1] = json.dumps(frame)
    try:
        load_trace_jsonl("\n".join(lines))
    except EmulationFault as exc:
        assert "receipt digest verification failed" in str(exc)
    else:
        raise AssertionError("tampered receipt must not verify")


def test_trace_export_requires_complete_observation_alignment() -> None:
    run = run_cpu6502_program(bytes([0xA9, 0x05]), max_steps=1)
    try:
        trace_to_jsonl(run)
    except EmulationFault as exc:
        assert "one observation for every receipt" in str(exc)
    else:
        raise AssertionError("trace export must require captured observations")


def test_6502_trace_snapshots_feed_byte_language_discovery() -> None:
    bundle = load_trace_jsonl(trace_to_jsonl(_captured_run()))
    model = infer_byte_trace(bundle.snapshots, holdout=1, max_recurrence_lanes=0)
    modeled = sum(lane is not None for lane in model.lanes)
    assert len(model.lanes) == 65560
    assert modeled > 65000


def test_trace_loader_rejects_observation_tampering() -> None:
    lines = trace_to_jsonl(_captured_run()).splitlines()
    frame = json.loads(lines[1])
    frame["observation_b64"] = base64.b64encode(bytes([0]) * 65560).decode("ascii")
    lines[1] = json.dumps(frame)
    try:
        load_trace_jsonl("\n".join(lines))
    except EmulationFault as exc:
        assert "observation digest verification failed" in str(exc)
    else:
        raise AssertionError("tampered observation must not verify")


def test_microvm_trace_capture_is_fixed_width_and_exportable() -> None:
    result = run_microvm(
        [
            Instruction("load_imm", {"dst": "A", "value": 9}),
            Instruction("halt", {}),
        ],
        capture_observations=True,
    )
    assert len(result.observations) == 2
    assert {len(frame) for frame in result.observations} == {117}
    bundle = load_trace_jsonl(trace_to_jsonl(result))
    assert bundle.snapshots == result.observations
    assert bundle.header["system_id"] == "intelligent_emulation.microvm8"


def _microvm_bundle(value: int):
    run = run_microvm(
        [
            Instruction("load_imm", {"dst": "A", "value": value}),
            Instruction("halt", {}),
        ],
        capture_observations=True,
    )
    return load_trace_jsonl(trace_to_jsonl(run))


def test_trace_comparison_confirms_deterministic_replay() -> None:
    left = _microvm_bundle(9)
    right = _microvm_bundle(9)
    comparison = compare_trace_bundles(left, right)
    assert comparison.compatible is True
    assert comparison.equivalent is True
    assert comparison.first_divergence is None


def test_trace_comparison_locates_first_divergent_transition() -> None:
    left = _microvm_bundle(9)
    right = _microvm_bundle(10)
    comparison = compare_trace_bundles(left, right, max_offsets=4)
    assert comparison.compatible is True
    assert comparison.equivalent is False
    assert comparison.first_divergence == 0
    assert "inputs_digest" in comparison.divergent_receipt_fields
    assert comparison.differing_observation_offsets
    assert len(comparison.differing_observation_offsets) <= 4


def test_trace_comparison_rejects_incompatible_system_contracts() -> None:
    left = load_trace_jsonl(trace_to_jsonl(_captured_run()))
    right = load_trace_jsonl(trace_to_jsonl(run_cpu6502_program(
        bytes([0xA9, 0x06, 0x69, 0x03, 0x85, 0x10]),
        max_steps=3,
        capture_observations=True,
    )))
    comparison = compare_trace_bundles(left, right)
    assert comparison.compatible is False
    assert comparison.equivalent is False
    assert "contract_digest" in comparison.divergent_receipt_fields


def test_large_6502_trace_uses_page_deltas_and_round_trips() -> None:
    run = _captured_run()
    serialized = trace_to_jsonl(run)
    bundle = load_trace_jsonl(serialized)
    assert bundle.header["observation_encoding"] == "page-delta-v1"
    assert bundle.header["page_size"] == 256
    assert "observation_b64" in bundle.frames[0]
    assert "page_deltas" in bundle.frames[1]
    assert bundle.snapshots == run.observations
    assert len(serialized) < 120000


def test_trace_loader_rejects_tampered_page_delta() -> None:
    lines = trace_to_jsonl(_captured_run()).splitlines()
    frame = json.loads(lines[2])
    frame["page_deltas"][0]["data_b64"] = base64.b64encode(bytes([0]) * 256).decode("ascii")
    lines[2] = json.dumps(frame)
    try:
        load_trace_jsonl("\n".join(lines))
    except EmulationFault as exc:
        assert "observation digest verification failed" in str(exc)
    else:
        raise AssertionError("tampered page delta must not verify")


def test_trace_comparison_ignores_full_vs_delta_storage_choice() -> None:
    run = _captured_run()
    compact = load_trace_jsonl(trace_to_jsonl(run))
    full = load_trace_jsonl(trace_to_jsonl(run, page_size=65536))
    assert compact.header["observation_encoding"] == "page-delta-v1"
    assert full.header["observation_encoding"] == "base64"
    comparison = compare_trace_bundles(compact, full)
    assert comparison.compatible is True
    assert comparison.equivalent is True


def test_trace_loader_requires_boolean_commit_status() -> None:
    lines = trace_to_jsonl(_captured_run()).splitlines()
    frame = json.loads(lines[1])
    receipt = frame["receipt"]
    receipt["committed"] = "true"
    payload = {key: value for key, value in receipt.items() if key != "receipt_digest"}
    receipt["receipt_digest"] = digest(payload)
    lines[1] = json.dumps(frame)
    try:
        load_trace_jsonl("\n".join(lines))
    except EmulationFault as exc:
        assert "committed flag must be boolean" in str(exc)
    else:
        raise AssertionError("non-boolean commit status must be rejected")


def test_verified_trace_bundle_is_deeply_immutable() -> None:
    bundle = load_trace_jsonl(trace_to_jsonl(_captured_run()))
    try:
        bundle.header["trace_digest"] = "0" * 64
    except TypeError:
        pass
    else:
        raise AssertionError("trace header must be immutable")

    try:
        bundle.frames[0]["receipt"]["operation_id"] = "tampered"
    except TypeError:
        pass
    else:
        raise AssertionError("nested receipt data must be immutable")
