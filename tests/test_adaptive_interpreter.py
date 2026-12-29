"""Tests for Milestone 4 (Adaptive Interpreter-Generation System) & Experiment B."""
from __future__ import annotations

import copy
import itertools
import json
import random
from pathlib import Path

import pytest

from intelligent_emulation.adaptive_interpreter import (
    CAPABILITY_ENVELOPE_SCHEMA,
    REQUIRED_CAPABILITY_FIELDS,
    AdaptiveInterpreterGenerator,
    AdaptiveSynthesisError,
    BlackBoxOracle,
    OracleInterfaceSpec,
    SynthesizedInterpreter,
    compute_capability_envelope_sha256,
    solve_linear_mod,
    validate_capability_envelope,
)
from intelligent_emulation.experiment_b import (
    capability_execute_synthesized_interpreter,
    capability_run_adaptive_synthesis,
    capability_run_hidden_mode_protocol,
    capability_run_stream_checksum,
    capability_run_unknown_isa,
    make_hidden_mode_protocol_oracle,
    make_unknown_isa_oracle,
    make_unknown_stream_checksum_oracle,
    run_experiment_b,
)
from intelligent_emulation.kernel import EmulatedState, run_program

REPO_ROOT = Path(__file__).resolve().parent.parent
CAPABILITIES_DIR = REPO_ROOT / "capabilities"


def _seal_opaque_oracle(inner: BlackBoxOracle) -> BlackBoxOracle:
    """Wrap an oracle in a fresh closure-only proxy to guarantee zero attribute inspection."""
    return BlackBoxOracle(
        system_id=f"sealed.{inner.system_id}",
        interface=inner.interface_spec(),
        reset_fn=lambda: inner.reset(),
        step_fn=lambda ev: inner.step(ev),
    )


def test_black_box_oracle_strict_slots_and_zero_leakage() -> None:
    oracle = make_hidden_mode_protocol_oracle()
    assert not hasattr(oracle, "__dict__")
    public_attrs = {a for a in dir(oracle) if not a.startswith("_")}
    assert public_attrs == {
        "interface_spec",
        "query_count",
        "reset",
        "reset_count",
        "run_sequence",
        "step",
        "system_id",
    }
    assert oracle.query_count == 0
    assert oracle.reset_count == 0
    outs = oracle.run_sequence(("AUTH", "AUTH", "AUTH"))
    assert outs == ("HOLD", "HOLD", "OK")
    assert oracle.reset_count == 1
    assert oracle.query_count == 3


def test_nondeterministic_oracle_rejected_fail_closed() -> None:
    counter = [0]

    def bad_step(sym: str) -> str:
        counter[0] += 1
        return f"VAL_{counter[0]}"

    oracle = BlackBoxOracle(
        system_id="adversarial.nondeterministic",
        interface=OracleInterfaceSpec(kind="discrete_alphabet", alphabet=("A", "B")),
        reset_fn=lambda: "INIT",
        step_fn=bad_step,
    )
    gen = AdaptiveInterpreterGenerator()
    with pytest.raises(AdaptiveSynthesisError, match="determinism"):
        gen.synthesize(oracle)


def test_solve_linear_mod_prime_and_composite() -> None:
    # Prime modulus M = 251
    true_x = [3, 7, 11, 5, 13]
    rng = random.Random(101)
    mat = [[rng.randint(0, 250) for _ in range(4)] + [1] for _ in range(12)]
    rhs = [sum(a * b for a, b in zip(row, true_x)) % 251 for row in mat]
    assert solve_linear_mod(mat, rhs, 251) == true_x

    # Prime-power modulus M = 256 (Hensel lifting over 2^8)
    true_x2 = [5, 11, 3, 7, 19]
    mat2 = [[rng.randint(0, 255) for _ in range(4)] + [1] for _ in range(16)]
    rhs2 = [sum(a * b for a, b in zip(row, true_x2)) % 256 for row in mat2]
    assert solve_linear_mod(mat2, rhs2, 256) == true_x2

    # Mixed composite modulus M = 210 = 2 * 3 * 5 * 7 (CRT)
    true_x3 = [17, 43, 19, 101]
    mat3 = [[rng.randint(0, 209) for _ in range(3)] + [1] for _ in range(14)]
    rhs3 = [sum(a * b for a, b in zip(row, true_x3)) % 210 for row in mat3]
    assert solve_linear_mod(mat3, rhs3, 210) == true_x3

    # Inconsistent system returns None
    assert solve_linear_mod([[1, 0], [1, 0]], [1, 2], 251) is None


def test_system1_hidden_mode_protocol_refinement_and_minimality() -> None:
    inner = make_hidden_mode_protocol_oracle()
    oracle = _seal_opaque_oracle(inner)
    gen = AdaptiveInterpreterGenerator()
    report = gen.synthesize(oracle, holdout_seed=20261229, validation_seed=90919293)

    assert report.converged is True
    assert report.boundary_profile.determinism_verified is True
    assert report.boundary_profile.stateful_verified is True

    # Naive 1-step provisional model collapses hidden modes to 1 state and fails holdout
    assert len(report.trajectory) >= 3
    iter0 = report.trajectory[0]
    assert iter0.model_complexity["states"] == 1
    assert iter0.holdout_sequence_accuracy < 1.0
    assert iter0.counterexample is not None
    assert iter0.counterexample.predicted_output != iter0.counterexample.observed_output
    assert len(iter0.counterexample.distinguishing_suffix) >= 2

    # Monotone state splitting up to exact 7 minimal states
    state_counts = [step.model_complexity["states"] for step in report.trajectory]
    assert state_counts[0] < state_counts[-1] == 7
    assert all(a <= b for a, b in itertools.pairwise(state_counts))
    assert report.final_holdout_accuracy == 1.0
    assert report.independent_validation_accuracy == 1.0

    # Verify exact Myhill-Nerode minimality via Intelligent Emulation's observer_quotient
    ground, quotient = report.final_interpreter.to_finite_ground_and_quotient()
    assert quotient.state_count == 7
    assert quotient.reduction == 0
    assert quotient.correspondence.status == "equivalent"
    assert quotient.verify(ground) is True

    # Variant with permuted observable output tokens proves zero hardcoding
    variant_oracle = make_hidden_mode_protocol_oracle(variant_seed=99)
    variant_report = gen.synthesize(variant_oracle, holdout_seed=1111, validation_seed=2222)
    assert variant_report.converged is True
    assert variant_report.final_interpreter.complexity_metric()["states"] == 7
    assert variant_report.independent_validation_accuracy == 1.0


def test_system2_unknown_isa_refinement_and_permutation_invariance() -> None:
    inner = make_unknown_isa_oracle(permutation_seed=42)
    oracle = _seal_opaque_oracle(inner)
    gen = AdaptiveInterpreterGenerator()
    report = gen.synthesize(oracle, holdout_seed=20261330, validation_seed=90919504)

    assert report.converged is True
    assert len(report.trajectory) >= 4
    # Coarse initial provisional model has genuine discrepancies on unseen programs
    assert report.trajectory[0].holdout_sequence_accuracy < 0.6
    assert report.trajectory[0].counterexample is not None
    assert report.final_holdout_accuracy == 1.0
    assert report.independent_validation_accuracy == 1.0

    # Monotone shrinkage of candidate hypothesis space
    cand_counts = [step.model_complexity["remaining_candidates"] for step in report.trajectory]
    assert cand_counts[0] > cand_counts[-1]
    assert all(a >= b for a, b in itertools.pairwise(cand_counts))

    # Check every recovered op executes edge-case carry, bit-7 rotate, and zero-conditional move
    interp = report.final_interpreter
    rules = interp.model_spec["opcode_rules"]
    op_by_kind = {rule["op_kind"]: op_tok for op_tok, rule in rules.items()}
    assert set(op_by_kind) == {"load_imm", "add", "adc", "sub", "xor", "rol", "cmovz", "swap_nib"}

    edge_program = [
        {"op": op_by_kind["load_imm"], "dst": "R0", "src": "R0", "imm": 0xFF},
        {"op": op_by_kind["load_imm"], "dst": "R1", "src": "R0", "imm": 0x02},
        {"op": op_by_kind["add"], "dst": "R0", "src": "R1", "imm": 0},       # 0xFF + 2 -> 1, C=1, Z=0
        {"op": op_by_kind["adc"], "dst": "R1", "src": "R0", "imm": 0},       # 2 + 1 + C(1) -> 4, C=0
        {"op": op_by_kind["load_imm"], "dst": "R2", "src": "R0", "imm": 0x81},
        {"op": op_by_kind["rol"], "dst": "R2", "src": "R0", "imm": 0},       # ROL(0x81) -> 0x03, C=1
        {"op": op_by_kind["xor"], "dst": "R0", "src": "R0", "imm": 0},       # 0 -> Z=1, C=0
        {"op": op_by_kind["cmovz"], "dst": "R0", "src": "R2", "imm": 0},     # Z==1 -> R0 = 0x03
        {"op": op_by_kind["swap_nib"], "dst": "R0", "src": "R0", "imm": 0},  # swap(0x03) -> 0x30
    ]
    pred_outs, final_st = interp.run(edge_program)
    obs_outs = oracle.run_sequence(edge_program)
    assert pred_outs == obs_outs
    assert final_st["registers"] == {"R0": 0x30, "R1": 0x04, "R2": 0x03}

    # Completely different secret opcode permutation proves zero hardcoding
    alt_oracle = make_unknown_isa_oracle(permutation_seed=999)
    alt_report = gen.synthesize(alt_oracle, holdout_seed=3030, validation_seed=4040)
    assert alt_report.converged is True
    assert alt_report.independent_validation_accuracy == 1.0
    alt_rules = alt_report.final_interpreter.model_spec["opcode_rules"]
    assert {r["op_kind"] for r in alt_rules.values()} == set(op_by_kind)
    assert dict(alt_rules) != dict(rules)


def test_system3_stream_checksum_refinement_and_variant_generalization() -> None:
    inner = make_unknown_stream_checksum_oracle()
    oracle = _seal_opaque_oracle(inner)
    gen = AdaptiveInterpreterGenerator()
    report = gen.synthesize(oracle, holdout_seed=20261431, validation_seed=90919715)

    assert report.converged is True
    assert report.boundary_profile.discovered_modulus == 251
    assert len(report.trajectory) >= 2
    assert report.trajectory[0].model_complexity["window_order"] == 0
    assert report.trajectory[0].model_complexity["phase_period"] == 1
    assert report.trajectory[0].holdout_sequence_accuracy == 0.0
    assert report.final_holdout_accuracy == 1.0
    assert report.independent_validation_accuracy == 1.0

    spec = report.final_interpreter.model_spec
    assert spec["modulus"] == 251
    assert spec["window_order"] == 2
    assert spec["phase_period"] == 2
    assert "126" in spec["sync_guards"]
    assert spec["sync_guards"]["126"]["resets_state"] is True

    # Variant A: unstructured plain-integer output, prime M=199, W=1, P=3, hidden sync=0xAA
    unstruct_oracle = make_unknown_stream_checksum_oracle(
        system_id="unfamiliar.unstructured_stream_199",
        modulus=199,
        initial_acc=5,
        phase_laws=[
            {"acc_weight": 2, "input_weight": 9, "window_weights": [4], "bias": 1},
            {"acc_weight": 7, "input_weight": 3, "window_weights": [11], "bias": 8},
            {"acc_weight": 13, "input_weight": 5, "window_weights": [2], "bias": 19},
        ],
        sync_byte=0xAA,
        structured_output=False,
    )
    r_unstruct = gen.synthesize(unstruct_oracle, holdout_seed=5151, validation_seed=6161)
    assert r_unstruct.converged is True
    assert r_unstruct.independent_validation_accuracy == 1.0
    assert r_unstruct.final_interpreter.complexity_metric() == {
        "modulus": 199,
        "window_order": 1,
        "phase_period": 3,
        "sync_guards": 1,
    }

    # Variant B: composite modulus M=256 (2^8 via Hensel lifting), W=2, P=1, no sync
    comp_oracle = make_unknown_stream_checksum_oracle(
        system_id="unfamiliar.composite_stream_256",
        modulus=256,
        initial_acc=42,
        phase_laws=[
            {"acc_weight": 5, "input_weight": 11, "window_weights": [3, 7], "bias": 19},
        ],
        sync_byte=None,
        structured_output=False,
    )
    r_comp = gen.synthesize(comp_oracle, holdout_seed=7171, validation_seed=8181)
    assert r_comp.converged is True
    assert r_comp.independent_validation_accuracy == 1.0
    assert r_comp.final_interpreter.complexity_metric() == {
        "modulus": 256,
        "window_order": 2,
        "phase_period": 1,
        "sync_guards": 0,
    }


def test_standalone_json_reload_executes_without_oracle_and_rejects_tamper(tmp_path: Path) -> None:
    gen = AdaptiveInterpreterGenerator()
    for name, oracle, sample_seq in (
        (
            "protocol",
            make_hidden_mode_protocol_oracle(),
            ("AUTH", "AUTH", "AUTH", "DATA", "DATA", "COMMIT", "AUTH", "RESET"),
        ),
        (
            "stream",
            make_unknown_stream_checksum_oracle(),
            (10, 20, 30, 0x7E, 5, 6, 7, 250, 0x7E, 1),
        ),
    ):
        report = gen.synthesize(oracle)
        expected_outputs = oracle.run_sequence(sample_seq)
        out_path = report.final_interpreter.save_json(tmp_path / f"{name}.interpreter.json")

        # Destroy oracle reference and reload purely from serialized JSON
        del oracle
        reloaded = SynthesizedInterpreter.load_json(out_path)
        assert reloaded.interpreter_digest == report.final_interpreter.interpreter_digest
        outs, final_state = reloaded.run(sample_seq)
        assert outs == expected_outputs

        # Execute through Intelligent Emulation's invariant-gated kernel with receipts
        sys_def = reloaded.compile_system_definition()
        kernel_state, receipts = run_program(
            sys_def,
            [("step", {"event": ev}) for ev in sample_seq],
            initial_state=EmulatedState.initial(sys_def),
        )
        assert len(receipts) == len(sample_seq)
        assert all(r.committed for r in receipts)
        assert kernel_state.data == final_state

        # Interchange ModelEnvelope export works cleanly
        model_env = reloaded.to_interchange_model_envelope()
        assert model_env.status == "fitted"
        assert model_env.model_class == f"synthesized.{reloaded.model_kind}"

        # Tampering serialized JSON fails closed on digest verification
        tampered = json.loads(out_path.read_text(encoding="utf-8"))
        tampered["version"] = "9.9.9"
        with pytest.raises(AdaptiveSynthesisError, match="digest mismatch"):
            SynthesizedInterpreter.from_dict(tampered)


def test_experiment_b_end_to_end_and_exported_capabilities() -> None:
    outcomes = run_experiment_b()
    assert set(outcomes) == {"hidden_mode_protocol", "unknown_isa", "stream_checksum"}
    for name, outcome in outcomes.items():
        assert outcome.report.converged is True, f"{name} failed to converge"
        assert outcome.initial_holdout_accuracy < 1.0, f"{name} showed no initial discrepancy"
        assert outcome.final_holdout_accuracy == 1.0
        assert outcome.report.independent_validation_accuracy == 1.0
        assert outcome.standalone_reload_exact is True
        assert outcome.kernel_receipts_committed is True
        assert outcome.refinement_iterations >= 2
    assert outcomes["hidden_mode_protocol"].quotient_minimal is True

    # Verify all 4 committed vl.capability-envelope.v1 manifests in capabilities/
    expected_manifests = [
        "intelligent-emulation.adaptive-interpreter-generator.capability.json",
        "intelligent-emulation.synthesized.hidden-mode-protocol.capability.json",
        "intelligent-emulation.synthesized.unknown-isa.capability.json",
        "intelligent-emulation.synthesized.stream-checksum.capability.json",
    ]
    for filename in expected_manifests:
        manifest_path = CAPABILITIES_DIR / filename
        assert manifest_path.is_file(), f"missing exported capability manifest: {manifest_path}"
        env = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert env["schema"] == CAPABILITY_ENVELOPE_SCHEMA
        assert set(env.keys()) == set(REQUIRED_CAPABILITY_FIELDS) | {"schema"}
        check = validate_capability_envelope(env, repo_root=REPO_ROOT)
        assert check["valid"] is True
        assert env["provenance"]["envelope_sha256"] == compute_capability_envelope_sha256(env)

    # Execute standalone capability entrypoints directly (without oracle) and cross-check
    proto_seq = ["AUTH", "AUTH", "AUTH", "DATA", "DATA", "COMMIT", "AUTH", "PING", "RESET"]
    proto_res = capability_run_hidden_mode_protocol({"sequence": proto_seq})
    assert proto_res["receipts_committed"] is True
    assert tuple(proto_res["outputs"]) == make_hidden_mode_protocol_oracle().run_sequence(proto_seq)

    isa_seq = [
        {"op": "OP_6", "dst": "R0", "src": "R1", "imm": 200},
        {"op": "OP_6", "dst": "R1", "src": "R0", "imm": 100},
        {"op": "OP_7", "dst": "R0", "src": "R1", "imm": 0},
        {"op": "OP_4", "dst": "R1", "src": "R0", "imm": 0},
        {"op": "OP_5", "dst": "R0", "src": "R0", "imm": 0},
    ]
    isa_res = capability_run_unknown_isa({"sequence": isa_seq})
    assert isa_res["receipts_committed"] is True
    assert tuple(isa_res["outputs"]) == make_unknown_isa_oracle(permutation_seed=42).run_sequence(isa_seq)

    stream_seq = [1, 42, 99, 255, 0x7E, 17, 18, 19, 0x7E, 0]
    stream_res = capability_run_stream_checksum({"sequence": stream_seq})
    assert stream_res["receipts_committed"] is True
    assert tuple(stream_res["outputs"]) == make_unknown_stream_checksum_oracle().run_sequence(stream_seq)


def test_capability_envelope_fail_closed_adversarial_rejections() -> None:
    manifest_path = CAPABILITIES_DIR / "intelligent-emulation.adaptive-interpreter-generator.capability.json"
    valid = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert validate_capability_envelope(valid, repo_root=REPO_ROOT)["valid"] is True

    # 1. Missing any of the 14 required fields must fail
    for field in REQUIRED_CAPABILITY_FIELDS:
        broken = copy.deepcopy(valid)
        del broken[field]
        with pytest.raises(AdaptiveSynthesisError, match="missing required"):
            validate_capability_envelope(broken)

    # 2. Extra unexpected top-level key must fail
    extra = copy.deepcopy(valid)
    extra["sneaky_key"] = 123
    with pytest.raises(AdaptiveSynthesisError, match="unexpected top-level"):
        validate_capability_envelope(extra)

    # 3. Wrong schema must fail
    bad_schema = copy.deepcopy(valid)
    bad_schema["schema"] = "vl.capability-envelope.v999"
    with pytest.raises(AdaptiveSynthesisError, match="unsupported capability schema"):
        validate_capability_envelope(bad_schema)

    # 4. Non-SemVer version must fail
    bad_ver = copy.deepcopy(valid)
    bad_ver["version"] = "v1.0"
    bad_ver["provenance"]["envelope_sha256"] = compute_capability_envelope_sha256(bad_ver)
    with pytest.raises(AdaptiveSynthesisError, match="SemVer"):
        validate_capability_envelope(bad_ver)

    # 5. Tampered intention without resealing digest must fail
    tampered = copy.deepcopy(valid)
    tampered["intention"] = "tampered intention text"
    with pytest.raises(AdaptiveSynthesisError, match="envelope_sha256 mismatch"):
        validate_capability_envelope(tampered)

    # 6. Tampered artifact hash must fail against repo_root
    bad_art = copy.deepcopy(valid)
    bad_art["executable_artifacts"][0]["sha256"] = "0" * 64
    bad_art["provenance"]["envelope_sha256"] = compute_capability_envelope_sha256(bad_art)
    with pytest.raises(AdaptiveSynthesisError, match="artifact digest mismatch"):
        validate_capability_envelope(bad_art, repo_root=REPO_ROOT)

    # 7. Absolute and traversal artifact paths must fail
    for bad_path in ("/etc/passwd", "C:/Windows/win.ini", "../outside.py"):
        abs_art = copy.deepcopy(valid)
        abs_art["executable_artifacts"][0]["path"] = bad_path
        abs_art["provenance"]["envelope_sha256"] = compute_capability_envelope_sha256(abs_art)
        with pytest.raises(AdaptiveSynthesisError, match="repo-relative"):
            validate_capability_envelope(abs_art)


def test_capability_entrypoints_contract_and_path_confinement() -> None:
    # Single-system and 'all' calls must both conform to output_contract:
    # required = ["schema", "systems", "all_converged"]
    res_all = capability_run_adaptive_synthesis({"system": "all"})
    assert res_all["schema"] == "intelligent_emulation.experiment-b-result.v1"
    assert res_all["all_converged"] is True
    assert set(res_all["systems"]) == {"hidden_mode_protocol", "unknown_isa", "stream_checksum"}

    for target in ("hidden_mode_protocol", "unknown_isa", "stream_checksum"):
        res_single = capability_run_adaptive_synthesis({"system": target})
        assert res_single["schema"] == "intelligent_emulation.experiment-b-result.v1"
        assert res_single["all_converged"] is True
        assert set(res_single["systems"]) == {target}
        assert res_single["systems"][target]["interpreter_digest"] == res_all["systems"][target]["interpreter_digest"]

    with pytest.raises(ValueError, match="unknown Experiment B system"):
        capability_run_adaptive_synthesis({"system": "nonexistent"})

    # Path confinement: refuse absolute paths, traversal, empty strings, and NUL bytes
    for bad_artifact in (
        "",
        "/etc/passwd",
        "C:/Windows/win.ini",
        "../outside.json",
        "capabilities/../../outside.json",
        "capabilities/artifacts/hidden_mode_protocol.interpreter.json\x00.txt",
    ):
        with pytest.raises(AdaptiveSynthesisError):
            capability_execute_synthesized_interpreter(
                {"artifact_path": bad_artifact, "sequence": ["PING"]}
            )
        with pytest.raises(AdaptiveSynthesisError):
            capability_run_hidden_mode_protocol(
                {"artifact_path": bad_artifact, "sequence": ["PING"]}
            )
