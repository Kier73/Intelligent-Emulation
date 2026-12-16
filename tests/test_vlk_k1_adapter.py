from __future__ import annotations

import copy

import pytest

from intelligent_emulation.interchange import VerificationOutcome
from intelligent_emulation.vlk_k1_adapter import (
    VLKK1AdapterError,
    VLKK1ResourceLimit,
    affine_ground_cost,
    evaluate_vlk_k1_reference,
    import_vlk_k1_request,
    verify_vlk_k1_result,
)


def request(program, *, seed=(1, 2, 3, 4), steps=3, budget=1000, mode="reference"):
    return {
        "seed": list(seed),
        "program": [list(item) for item in program],
        "steps": steps,
        "budget": budget,
        "mode": mode,
    }


def imported(program, **kwargs):
    return import_vlk_k1_request(
        request(program, **kwargs),
        source_revision="vlk-commit-abc",
    )


def test_import_vlk_k1_request_creates_hypothesis_model() -> None:
    result = imported([("add", 0, 5), ("addr", 1, 0)])
    assert result.model.status == "hypothesis"
    assert result.model.domain["register_width_bits"] == 32
    assert result.model.domain["arithmetic"] == "modulo-2^32"
    assert result.request.request_digest
    assert result.model.origin["revision"] == "vlk-commit-abc"


def test_reference_evaluator_executes_repeated_u32_instruction_blocks() -> None:
    result = evaluate_vlk_k1_reference(
        imported(
            [("add", 0, 5), ("mul", 1, 2), ("addr", 2, 0), ("copy", 3, 2)],
            seed=(1, 2, 3, 4),
            steps=3,
        ).request
    )
    assert result.status == 0
    assert result.method == "reference"
    assert result.work == 12
    assert result.registers == (16, 16, 36, 36)


def test_affine_ground_matches_iterative_reference_for_small_programs() -> None:
    programs = [
        [("add", 0, 1)],
        [("mul", 1, 3), ("add", 1, 7)],
        [("addr", 0, 0), ("add", 2, 5)],
        [("copy", 3, 0), ("mul", 3, 9), ("addr", 2, 3)],
        [("set", 0, 0xFFFFFFFF), ("add", 0, 2), ("mul", 1, 0)],
    ]
    for program in programs:
        for steps in range(0, 12):
            ref = imported(program, steps=steps, mode="reference")
            ground = imported(program, steps=steps, mode="ground")
            ref_result = evaluate_vlk_k1_reference(ref.request)
            ground_result = evaluate_vlk_k1_reference(ground.request)
            assert ground_result.registers == ref_result.registers
            if steps and program:
                assert ground_result.method == "ground"
                assert ground_result.work == affine_ground_cost(len(program), steps)


def test_affine_addr_self_reference_doubles_register() -> None:
    result = evaluate_vlk_k1_reference(
        imported([("addr", 0, 0)], seed=(7, 0, 0, 0), steps=3, mode="ground").request
    )
    assert result.registers == (56, 0, 0, 0)


def test_auto_mode_selects_ground_only_past_cost_threshold() -> None:
    program = [("add", 0, 1), ("mul", 1, 2)]
    length = len(program)
    for steps in (1, 10, 1000):
        cost = affine_ground_cost(length, steps)
        result = evaluate_vlk_k1_reference(
            imported(program, steps=steps, budget=10000, mode="auto").request
        )
        expected = "ground" if steps > cost // length else "reference"
        assert result.method == expected


def test_identity_path_has_zero_work() -> None:
    zero_steps = evaluate_vlk_k1_reference(
        imported([("mulr", 0, 1)], steps=0, mode="ground").request
    )
    empty_program = evaluate_vlk_k1_reference(
        imported([], steps=100, mode="ground").request
    )
    assert zero_steps.method == "identity"
    assert zero_steps.registers == (1, 2, 3, 4)
    assert zero_steps.work == 0
    assert empty_program.method == "identity"
    assert empty_program.registers == (1, 2, 3, 4)


def test_ground_mode_refuses_non_affine_mulr() -> None:
    result = evaluate_vlk_k1_reference(
        imported([("mulr", 0, 1)], mode="ground").request
    )
    assert result.status == -1
    assert result.registers is None
    assert result.method is None
    assert result.work == 0


def test_budget_exhaustion_matches_k1_status() -> None:
    reference = evaluate_vlk_k1_reference(
        imported([("add", 0, 1)], steps=10, budget=9, mode="reference").request
    )
    ground = evaluate_vlk_k1_reference(
        imported([("add", 0, 1)], steps=1000, budget=10, mode="ground").request
    )
    assert reference.status == -4
    assert ground.status == -4
    assert reference.work == 0
    assert ground.work == 0


def test_native_result_verification_supports_exact_match_and_refutes_mismatch() -> None:
    candidate = imported([("add", 0, 5), ("addr", 1, 0)], steps=8, mode="ground")
    expected = evaluate_vlk_k1_reference(candidate.request).to_dict()
    supported = verify_vlk_k1_result(candidate, expected)
    assert supported.outcome is VerificationOutcome.SUPPORTED

    changed = copy.deepcopy(expected)
    changed["registers"][0] ^= 1
    refuted = verify_vlk_k1_result(candidate, changed)
    assert refuted.outcome is VerificationOutcome.REFUTED
    assert refuted.scope["exact_match"] is False


def test_non_affine_reference_limit_returns_indeterminate_verification() -> None:
    candidate = imported(
        [("mulr", 0, 1)],
        seed=(3, 5, 0, 0),
        steps=500_000,
        budget=500_000,
        mode="reference",
    )
    with pytest.raises(VLKK1ResourceLimit):
        evaluate_vlk_k1_reference(candidate.request, max_non_affine_reference_work=1000)
    record = verify_vlk_k1_result(
        candidate,
        {"status": 0, "registers": [0, 0, 0, 0], "method": "reference", "work": 500_000},
        max_non_affine_reference_work=1000,
    )
    assert record.outcome is VerificationOutcome.INDETERMINATE


def test_request_validation_rejects_bad_register_and_immediate() -> None:
    with pytest.raises(VLKK1AdapterError, match="source register"):
        imported([("copy", 0, 4)])
    with pytest.raises(VLKK1AdapterError, match="immediate"):
        imported([("add", 0, 1 << 32)])


def test_request_validation_rejects_unknown_fields_and_invalid_mode() -> None:
    bad = request([("add", 0, 1)])
    bad["unexpected"] = True
    with pytest.raises(VLKK1AdapterError, match="fields mismatch"):
        import_vlk_k1_request(bad, source_revision="vlk-commit-abc")
    with pytest.raises(VLKK1AdapterError, match="mode"):
        imported([("add", 0, 1)], mode="automatic")


def test_affine_ground_cost_matches_documented_popcount_schedule() -> None:
    assert affine_ground_cost(2, 1) == 35
    assert affine_ground_cost(2, 2) == 160
    assert affine_ground_cost(2, 3) == 185


def test_u32_immediate_operations_wrap_exactly() -> None:
    result = evaluate_vlk_k1_reference(
        imported(
            [("set", 0, 0xFFFFFFFF), ("add", 0, 2)],
            seed=(0, 0, 0, 0),
            steps=1,
            mode="ground",
        ).request
    )
    assert result.registers == (1, 0, 0, 0)
