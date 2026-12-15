from __future__ import annotations

import base64
import json

from intelligent_emulation.byte_language import infer_byte_trace
from intelligent_emulation.cpu6502_adapter import run_cpu6502_program
from intelligent_emulation.kernel import EmulationFault
from intelligent_emulation.trace import load_trace_jsonl, trace_to_jsonl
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
        load_trace_jsonl("\\n".join(lines))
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
