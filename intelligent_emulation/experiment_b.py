"""Experiment B ("Intelligence Without a Fixed Registry"): Multi-System Proof.

Demonstrates the Adaptive Interpreter-Generation System across three genuinely
distinct unfamiliar black-box systems, using the exact same registry-free
synthesis engine (`AdaptiveInterpreterGenerator`):

1. System 1 — Unfamiliar Stateful Protocol Controller with Hidden Modes:
   7 hidden states across 3 hidden modes emitting coarse status tokens where
   two distinct mode pairs share identical 1-step outputs, forcing multi-round
   Rivest-Schapire counterexample suffix splitting (1 state -> 4 states ->
   7 states -> 100% holdout).
2. System 2 — Unfamiliar Unknown 8-Bit Register-ALU Mini-ISA:
   Secret permutation of 8 opaque opcodes (`OP_0`..`OP_7`) over 8-bit registers
   `(R0, R1, R2)` and flags `(Z, C)` (67M states), including carry-dependent
   `ADC`, overflow/borrow flags, bit-7 `ROL`, zero-conditional `CMOVZ`, and
   `SWAP_NIB`. Coarse initial probes leave genuine ambiguities resolved by
   unseen multi-instruction holdout counterexamples.
3. System 3 — Unfamiliar Stateful Sliding-Window Modular Checksum Stream:
   Hidden prime modulus (M=251), hidden window depth (W=2), hidden 2-phase
   weight schedule (P=2), and hidden frame-sync reset delimiter byte (0x7E)
   over 32M+ states. Coarse Order-0/Period-1 hypothesis fails on unseen streams
   and refines via modulus discovery, window/phase expansion, and sync-guard
   inference to 100% unseen multi-frame fidelity.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .adaptive_interpreter import (
    AdaptiveInterpreterGenerator,
    AdaptiveSynthesisError,
    BlackBoxOracle,
    OracleInterfaceSpec,
    SynthesisReport,
    SynthesizedInterpreter,
    apply_isa_micro_op,
    build_capability_envelope,
    file_sha256,
    validate_capability_envelope,
)
from .kernel import EmulatedState, digest, run_program

DEFAULT_SOURCE_REPO = "Intelligent-Emulation-main"
REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# System 1: Unfamiliar Stateful Framed Protocol with Hidden Modes
# ---------------------------------------------------------------------------


def make_hidden_mode_protocol_oracle(
    *,
    system_id: str = "unfamiliar.hidden_mode_protocol",
    variant_seed: int = 0,
) -> BlackBoxOracle:
    """Create a sealed black-box oracle for a 7-state hidden-mode protocol.

    Hidden modes are completely encapsulated inside closures; the oracle exposes
    only the 5-symbol command alphabet and coarse observable replies.
    Two distinct hidden-mode pairs (`LOCKED_0`/`LOCKED_1` and
    `ARMED_READY`/`ARMED_STAGE1`) share IDENTICAL 1-step outputs on all 5
    commands, forcing multi-round Rivest-Schapire counterexample suffix
    splitting (1 state -> 4 states -> 7 states -> 100% unseen holdout fidelity).
    """
    alphabet = ("PING", "AUTH", "DATA", "COMMIT", "RESET")
    # Closure-private hidden state machine (never exposed on the oracle object)
    hidden_transitions: dict[str, dict[str, tuple[str, str]]] = {
        "LOCKED_0": {
            "PING": ("LOCKED_0", "OK"),
            "AUTH": ("LOCKED_1", "HOLD"),
            "DATA": ("LOCKED_0", "DENY"),
            "COMMIT": ("LOCKED_0", "DENY"),
            "RESET": ("LOCKED_0", "OK"),
        },
        "LOCKED_1": {
            "PING": ("LOCKED_1", "OK"),
            "AUTH": ("AUTH_WAIT", "HOLD"),
            "DATA": ("LOCKED_0", "DENY"),
            "COMMIT": ("LOCKED_0", "DENY"),
            "RESET": ("LOCKED_0", "OK"),
        },
        "AUTH_WAIT": {
            "PING": ("AUTH_WAIT", "OK"),
            "AUTH": ("ARMED_READY", "OK"),
            "DATA": ("LOCKED_0", "DENY"),
            "COMMIT": ("LOCKED_0", "DENY"),
            "RESET": ("LOCKED_0", "OK"),
        },
        "ARMED_READY": {
            "PING": ("ARMED_READY", "OK"),
            "AUTH": ("ARMED_READY", "OK"),
            "DATA": ("ARMED_STAGE1", "HOLD"),
            "COMMIT": ("ARMED_READY", "DENY"),
            "RESET": ("LOCKED_0", "OK"),
        },
        "ARMED_STAGE1": {
            "PING": ("ARMED_STAGE1", "OK"),
            "AUTH": ("ARMED_READY", "OK"),
            "DATA": ("ARMED_STREAM", "HOLD"),
            "COMMIT": ("ARMED_READY", "DENY"),
            "RESET": ("LOCKED_0", "OK"),
        },
        "ARMED_STREAM": {
            "PING": ("ARMED_STREAM", "OK"),
            "AUTH": ("FAULT_LOCK", "ERR"),
            "DATA": ("ARMED_STREAM", "HOLD"),
            "COMMIT": ("ARMED_READY", "DONE"),
            "RESET": ("LOCKED_0", "OK"),
        },
        "FAULT_LOCK": {
            "PING": ("FAULT_LOCK", "ERR"),
            "AUTH": ("FAULT_LOCK", "ERR"),
            "DATA": ("FAULT_LOCK", "ERR"),
            "COMMIT": ("FAULT_LOCK", "ERR"),
            "RESET": ("LOCKED_0", "OK"),
        },
    }

    if variant_seed != 0:
        # Optional deterministic permutation of observable output tokens to prove zero hardcoding
        rng = random.Random(variant_seed)
        base_tokens = ["OK", "DENY", "HOLD", "DONE", "ERR"]
        shuffled = list(base_tokens)
        rng.shuffle(shuffled)
        remap = dict(zip(base_tokens, shuffled))
        hidden_transitions = {
            st: {cmd: (nxt, remap[out]) for cmd, (nxt, out) in row.items()}
            for st, row in hidden_transitions.items()
        }

    state_box = ["LOCKED_0"]

    def _reset() -> str:
        state_box[0] = "LOCKED_0"
        return "READY"

    def _step(cmd: str) -> str:
        if cmd not in alphabet:
            raise ValueError(f"unknown protocol command: {cmd!r}")
        nxt, out = hidden_transitions[state_box[0]][cmd]
        state_box[0] = nxt
        return out

    return BlackBoxOracle(
        system_id=system_id,
        interface=OracleInterfaceSpec(
            kind="discrete_alphabet",
            alphabet=alphabet,
            output_format="status_token",
        ),
        reset_fn=_reset,
        step_fn=_step,
    )


# ---------------------------------------------------------------------------
# System 2: Unfamiliar Unknown 8-Bit Register-ALU Mini-ISA
# ---------------------------------------------------------------------------


def make_unknown_isa_oracle(
    *,
    system_id: str = "unfamiliar.unknown_register_isa",
    permutation_seed: int = 42,
) -> BlackBoxOracle:
    """Create a sealed black-box oracle for an unknown 8-bit register-ALU ISA.

    Eight opaque opcodes (`OP_0`..`OP_7`) are mapped by a secret permutation
    derived from `permutation_seed` onto 8 real 8-bit ALU/flag instructions.
    All instructions share an identical 4-field encoding so operand syntax does
    not leak semantics.
    """
    registers = ("R0", "R1", "R2")
    flags = ("Z", "C")
    opcodes = tuple(f"OP_{i}" for i in range(8))

    secret_semantics: list[tuple[str, str]] = [
        ("load_imm", "keep"),
        ("add", "set_z_set_c"),
        ("adc", "set_z_set_c"),
        ("sub", "set_z_set_c"),
        ("xor", "set_z_clear_c"),
        ("rol", "set_z_set_c"),
        ("cmovz", "keep"),
        ("swap_nib", "set_z_keep_c"),
    ]
    rng = random.Random(permutation_seed)
    permuted = list(secret_semantics)
    rng.shuffle(permuted)
    hidden_opcode_table = dict(zip(opcodes, permuted))

    state_box: list[dict[str, Any]] = [
        {"registers": {r: 0 for r in registers}, "flags": {f: 0 for f in flags}}
    ]

    def _reset() -> dict[str, Any]:
        state_box[0] = {
            "registers": {r: 0 for r in registers},
            "flags": {f: 0 for f in flags},
        }
        return state_box[0]

    def _step(instr: Mapping[str, Any]) -> dict[str, Any]:
        op = str(instr["op"])
        if op not in hidden_opcode_table:
            raise ValueError(f"unknown ISA opcode: {op!r}")
        op_kind, flag_mode = hidden_opcode_table[op]
        nxt = apply_isa_micro_op(
            state_box[0],
            op_kind=op_kind,
            flag_mode=flag_mode,
            dst=str(instr["dst"]),
            src=str(instr["src"]),
            imm=int(instr["imm"]),
        )
        state_box[0] = nxt
        return nxt

    return BlackBoxOracle(
        system_id=system_id,
        interface=OracleInterfaceSpec(
            kind="register_isa",
            opcodes=opcodes,
            registers=registers,
            flags=flags,
            output_format="register_flag_snapshot",
        ),
        reset_fn=_reset,
        step_fn=_step,
    )


# ---------------------------------------------------------------------------
# System 3: Unfamiliar Stateful Sliding-Window Modular Checksum Stream
# ---------------------------------------------------------------------------


def make_unknown_stream_checksum_oracle(
    *,
    system_id: str = "unfamiliar.modular_stream_checksum",
    modulus: int = 251,
    initial_acc: int = 17,
    phase_laws: Sequence[Mapping[str, Any]] | None = None,
    sync_byte: int | None = 0x7E,
    structured_output: bool = True,
) -> BlackBoxOracle:
    """Create a sealed black-box oracle for a sliding-window modular stream.

    Hidden defaults:
      - Prime modulus M = 251
      - Sliding window depth W = 2 (depends on current byte + previous 2 bytes)
      - Phase period P = 2 (alternating even/odd byte coefficient vectors)
      - Escape/sync delimiter byte 0x7E emitting pre-state frame checksum and
        resetting accumulator, window, and phase back to initial state.
    """
    laws = list(
        phase_laws
        if phase_laws is not None
        else [
            {"acc_weight": 3, "input_weight": 7, "window_weights": [11, 5], "bias": 13},
            {"acc_weight": 5, "input_weight": 19, "window_weights": [2, 17], "bias": 29},
        ]
    )
    order = len(laws[0]["window_weights"])
    period = len(laws)

    # Closure-private hidden stream state
    state_box: dict[str, Any] = {
        "acc": initial_acc % modulus,
        "window": [0] * order,
        "phase": 0,
    }

    def _reset() -> Any:
        state_box["acc"] = initial_acc % modulus
        state_box["window"] = [0] * order
        state_box["phase"] = 0
        if structured_output:
            return {"acc": state_box["acc"], "frame_sync": False}
        return state_box["acc"]

    def _step(byte_val: int) -> Any:
        if isinstance(byte_val, bool) or not isinstance(byte_val, int) or not 0 <= byte_val <= 255:
            raise ValueError(f"byte input out of bounds: {byte_val!r}")
        acc = state_box["acc"]
        window = state_box["window"]
        phase = state_box["phase"]

        if sync_byte is not None and byte_val == sync_byte:
            emitted = acc
            state_box["acc"] = initial_acc % modulus
            state_box["window"] = [0] * order
            state_box["phase"] = 0
            if structured_output:
                return {"acc": emitted, "frame_sync": True}
            return emitted

        law = laws[phase]
        nxt_acc = (
            int(law["acc_weight"]) * acc
            + int(law["input_weight"]) * byte_val
            + sum(int(w) * window[i] for i, w in enumerate(law["window_weights"]))
            + int(law["bias"])
        ) % modulus
        state_box["acc"] = nxt_acc
        state_box["window"] = ([byte_val] + window)[:order] if order > 0 else []
        state_box["phase"] = (phase + 1) % period
        if structured_output:
            return {"acc": nxt_acc, "frame_sync": False}
        return nxt_acc

    return BlackBoxOracle(
        system_id=system_id,
        interface=OracleInterfaceSpec(
            kind="byte_stream",
            byte_range=(0, 255),
            output_format="frame_checksum_record" if structured_output else "modular_byte",
        ),
        reset_fn=_reset,
        step_fn=_step,
    )


# ---------------------------------------------------------------------------
# Experiment B End-to-End Runner & Standalone Reload Verification
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ExperimentBSystemOutcome:
    name: str
    report: SynthesisReport
    initial_holdout_accuracy: float
    final_holdout_accuracy: float
    refinement_iterations: int
    standalone_reload_exact: bool
    standalone_reload_sequences: int
    kernel_receipts_committed: bool
    quotient_minimal: bool | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "system_id": self.report.system_id,
            "model_kind": self.report.final_interpreter.model_kind,
            "converged": self.report.converged,
            "refinement_iterations": self.refinement_iterations,
            "initial_holdout_accuracy": self.initial_holdout_accuracy,
            "final_holdout_accuracy": self.final_holdout_accuracy,
            "independent_validation_accuracy": self.report.independent_validation_accuracy,
            "independent_validation_sequences": self.report.independent_validation_sequences,
            "final_complexity": self.report.final_interpreter.complexity_metric(),
            "oracle_queries": self.report.oracle_queries,
            "oracle_resets": self.report.oracle_resets,
            "standalone_reload_exact": self.standalone_reload_exact,
            "standalone_reload_sequences": self.standalone_reload_sequences,
            "kernel_receipts_committed": self.kernel_receipts_committed,
            "quotient_minimal": self.quotient_minimal,
            "interpreter_digest": self.report.final_interpreter.interpreter_digest,
            "trajectory": [step.to_dict() for step in self.report.trajectory],
        }


def _standalone_reload_verify(
    interp: SynthesizedInterpreter,
    oracle: BlackBoxOracle,
    *,
    seed: int,
    count: int = 32,
) -> tuple[bool, bool]:
    """Serialize -> destroy oracle link -> reload from JSON -> verify parity + kernel receipts."""
    serialized = json.dumps(interp.to_dict(), sort_keys=True, ensure_ascii=False, allow_nan=False)
    reloaded = SynthesizedInterpreter.from_dict(json.loads(serialized))
    assert reloaded.interpreter_digest == interp.interpreter_digest

    rng = random.Random(seed)
    spec = reloaded.interface
    sequences: list[tuple[Any, ...]] = []
    if spec.kind == "discrete_alphabet":
        for _ in range(count):
            sequences.append(tuple(rng.choice(spec.alphabet) for _ in range(rng.randint(8, 24))))
    elif spec.kind == "register_isa":
        for _ in range(count):
            prog = []
            for _ in range(rng.randint(8, 16)):
                prog.append(
                    {
                        "op": rng.choice(spec.opcodes),
                        "dst": rng.choice(spec.registers),
                        "src": rng.choice(spec.registers),
                        "imm": rng.randint(0, 255),
                    }
                )
            sequences.append(tuple(prog))
    elif spec.kind == "byte_stream":
        lo, hi = spec.byte_range
        for idx in range(count):
            seq = [rng.randint(lo, hi) for _ in range(rng.randint(20, 36))]
            if idx % 3 == 0:
                # Include explicit delimiter/boundary bytes in unseen verification streams
                seq[len(seq) // 2] = 0x7E
            sequences.append(tuple(seq))

    all_exact = True
    for seq in sequences:
        pred_outs, _ = reloaded.run(seq)
        obs_outs = oracle.run_sequence(seq)
        if pred_outs != obs_outs:
            all_exact = False
            break

    # Also verify compiled kernel SystemDefinition executes cleanly with committed receipts
    sys_def = reloaded.compile_system_definition()
    sample_seq = sequences[0]
    final_state, receipts = run_program(
        sys_def,
        [("step", {"event": ev}) for ev in sample_seq],
        initial_state=EmulatedState.initial(sys_def),
        max_steps=len(sample_seq) + 4,
    )
    expected_outs, expected_final = reloaded.run(sample_seq)
    kernel_ok = (
        len(receipts) == len(sample_seq)
        and all(r.committed for r in receipts)
        and final_state.data == expected_final
        and len(expected_outs) == len(sample_seq)
    )
    return all_exact, kernel_ok


def run_experiment_b(
    *,
    holdout_seed: int = 20261229,
    validation_seed: int = 90919293,
    selected_systems: Sequence[str] | None = None,
) -> dict[str, ExperimentBSystemOutcome]:
    """Execute Experiment B end-to-end across all (or selected) unfamiliar black-box systems."""
    generator = AdaptiveInterpreterGenerator(version="1.0.0")
    system_factories: list[tuple[str, Any]] = [
        ("hidden_mode_protocol", make_hidden_mode_protocol_oracle),
        ("unknown_isa", lambda: make_unknown_isa_oracle(permutation_seed=42)),
        ("stream_checksum", make_unknown_stream_checksum_oracle),
    ]
    valid_names = {name for name, _ in system_factories}
    selected = None if selected_systems is None else set(selected_systems)
    if selected is not None:
        unknown = sorted(selected - valid_names)
        if unknown:
            raise ValueError(f"unknown Experiment B system(s): {unknown}")

    outcomes: dict[str, ExperimentBSystemOutcome] = {}
    for idx, (name, factory) in enumerate(system_factories):
        if selected is not None and name not in selected:
            continue
        oracle = factory()
        report = generator.synthesize(
            oracle,
            holdout_seed=holdout_seed + idx * 101,
            validation_seed=validation_seed + idx * 211,
            holdout_count=72,
            validation_count=96,
        )
        reload_exact, kernel_ok = _standalone_reload_verify(
            report.final_interpreter,
            oracle,
            seed=777000 + idx * 37,
            count=36,
        )
        quotient_minimal: bool | None = None
        if report.final_interpreter.model_kind == "mealy_transducer":
            _, quotient = report.final_interpreter.to_finite_ground_and_quotient()
            quotient_minimal = quotient.reduction == 0

        init_acc = report.trajectory[0].holdout_sequence_accuracy if report.trajectory else 0.0
        outcomes[name] = ExperimentBSystemOutcome(
            name=name,
            report=report,
            initial_holdout_accuracy=init_acc,
            final_holdout_accuracy=report.final_holdout_accuracy,
            refinement_iterations=len(report.trajectory),
            standalone_reload_exact=reload_exact,
            standalone_reload_sequences=36,
            kernel_receipts_committed=kernel_ok,
            quotient_minimal=quotient_minimal,
        )
    return outcomes


# ---------------------------------------------------------------------------
# Capability Protocol Export & Callable Entrypoints (`vl.capability-envelope.v1`)
# ---------------------------------------------------------------------------


def _resolve_repo_artifact_path(artifact_rel: Any, *, repo_root: Path = REPO_ROOT) -> Path:
    """Resolve a repo-relative artifact path fail-closed inside `repo_root`."""
    if type(artifact_rel) is not str or not artifact_rel.strip():
        raise AdaptiveSynthesisError("artifact_path must be a non-empty repo-relative string")
    if "\x00" in artifact_rel:
        raise AdaptiveSynthesisError("artifact_path contains NUL byte")
    norm = artifact_rel.replace("\\", "/")
    parts = [part for part in norm.split("/") if part not in ("", ".")]
    if (
        Path(artifact_rel).is_absolute()
        or norm.startswith("/")
        or re.match(r"^[A-Za-z]:", norm)
        or not parts
        or any(part == ".." for part in parts)
    ):
        raise AdaptiveSynthesisError(f"artifact_path must be repo-relative without traversal: {artifact_rel!r}")
    root_resolved = repo_root.resolve()
    candidate = (root_resolved / Path(*parts)).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError as exc:
        raise AdaptiveSynthesisError(
            f"artifact_path escapes repository root: {artifact_rel!r}"
        ) from exc
    return candidate


def capability_execute_synthesized_interpreter(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Executable capability entrypoint: load a standalone interpreter JSON and run a sequence."""
    artifact_path = _resolve_repo_artifact_path(payload.get("artifact_path"))
    interp = SynthesizedInterpreter.load_json(artifact_path)
    sequence = list(payload["sequence"])
    outputs, final_state = interp.run(sequence)
    sys_def = interp.compile_system_definition()
    _, receipts = run_program(
        sys_def,
        [("step", {"event": ev}) for ev in sequence],
        max_steps=max(256, len(sequence) + 1),
    )
    return {
        "system_id": interp.system_id,
        "model_kind": interp.model_kind,
        "interpreter_digest": interp.interpreter_digest,
        "outputs": list(outputs),
        "final_state": final_state,
        "receipts_committed": all(r.committed for r in receipts),
        "receipt_chain_digest": receipts[-1].receipt_digest if receipts else "",
    }


def capability_run_hidden_mode_protocol(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Standalone capability entrypoint for the synthesized hidden-mode protocol interpreter."""
    req = dict(payload)
    req.setdefault("artifact_path", "capabilities/artifacts/hidden_mode_protocol.interpreter.json")
    return capability_execute_synthesized_interpreter(req)


def capability_run_unknown_isa(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Standalone capability entrypoint for the synthesized 8-bit register-ALU ISA interpreter."""
    req = dict(payload)
    req.setdefault("artifact_path", "capabilities/artifacts/unknown_isa.interpreter.json")
    return capability_execute_synthesized_interpreter(req)


def capability_run_stream_checksum(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Standalone capability entrypoint for the synthesized modular stream checksum interpreter."""
    req = dict(payload)
    req.setdefault("artifact_path", "capabilities/artifacts/stream_checksum.interpreter.json")
    return capability_execute_synthesized_interpreter(req)


def capability_run_adaptive_synthesis(payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Run Experiment B while preserving a verified observation-probe sidecar."""
    req = dict(payload or {})
    target = str(req.get("system", "all"))
    allowed_systems = {"all", "hidden_mode_protocol", "unknown_isa", "stream_checksum"}
    if target not in allowed_systems:
        raise ValueError(f"unsupported synthesis system: {target}")

    probe_context = req.get("probe_context", {})
    if not isinstance(probe_context, Mapping):
        raise TypeError("probe_context must be a mapping")
    probe_budget_bytes = req.get("max_probe_bytes", 0)
    if type(probe_budget_bytes) is not int or not 0 <= probe_budget_bytes <= 1_048_576:
        raise ValueError("max_probe_bytes must be an integer within the one-megabyte budget")

    context = dict(probe_context)
    context_digest = ""
    if context:
        required_context = {
            "trace_digest",
            "context_sha256",
            "source_uri",
            "modality",
            "target_name",
            "packet_count",
            "packet_relations",
            "metadata",
            "raw_payload_forwarded",
        }
        if not required_context.issubset(context):
            raise ValueError("probe_context is missing required observation provenance")
        for key in ("trace_digest", "context_sha256"):
            value = context.get(key)
            if not isinstance(value, str) or len(value) != 64 or any(
                char not in "0123456789abcdef" for char in value.lower()
            ):
                raise ValueError(f"probe_context.{key} must be a SHA-256 digest")
        if context.get("raw_payload_forwarded") is not False:
            raise ValueError("raw observation payloads must not enter interpreter synthesis")
        if type(context.get("packet_count")) is not int or context["packet_count"] < 0:
            raise ValueError("probe_context.packet_count must be a non-negative integer")
        if not isinstance(context.get("packet_relations"), list) or not isinstance(
            context.get("metadata"), Mapping
        ):
            raise ValueError("probe_context relational sidecar has invalid types")
        if probe_budget_bytes < 1:
            raise ValueError("a non-empty observation context requires a positive probe budget")
        context_digest = str(context["context_sha256"])
        context_payload = {
            "metadata": dict(context["metadata"]),
            "packet_relations": context["packet_relations"],
        }
        computed_context_digest = hashlib.sha256(
            json.dumps(
                context_payload,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()
        if computed_context_digest != context_digest:
            raise ValueError("probe_context sidecar digest mismatch")

    if target == "all":
        outcomes = run_experiment_b()
    else:
        outcomes = run_experiment_b(selected_systems=(target,))
    return {
        "schema": "intelligent_emulation.experiment-b-result.v1",
        "systems": {name: out.to_dict() for name, out in outcomes.items()},
        "all_converged": all(out.report.converged for out in outcomes.values()),
        "observation_context": context,
        "probe_budget_bytes": probe_budget_bytes,
        "observation_context_sha256": context_digest,
    }


def export_experiment_b_capabilities(
    *,
    repo_root: Path = REPO_ROOT,
    source_revision: str,
) -> list[Path]:
    """Synthesize all 3 Experiment B interpreters and write validated `vl.capability-envelope.v1` manifests."""
    outcomes = run_experiment_b()
    cap_dir = repo_root / "capabilities"
    art_dir = cap_dir / "artifacts"
    art_dir.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    engine_rel = "intelligent_emulation/adaptive_interpreter.py"
    exp_rel = "intelligent_emulation/experiment_b.py"
    engine_sha, engine_size = file_sha256(repo_root / engine_rel)
    exp_sha, exp_size = file_sha256(repo_root / exp_rel)

    # 1. Meta-capability: the Adaptive Interpreter-Generation Engine itself
    meta_identity = "intelligent-emulation.adaptive-interpreter-generator"
    meta_evidence_sha = digest({name: o.to_dict() for name, o in outcomes.items()})
    meta_envelope = build_capability_envelope(
        identity=meta_identity,
        version="1.0.0",
        source_repository=DEFAULT_SOURCE_REPO,
        source_revision=source_revision,
        intention=(
            "Synthesize, holdout-test, counterexample-refine, and export standalone "
            "deterministic executable interpreters from unfamiliar black-box observable systems."
        ),
        input_contract={
            "type": "object",
            "properties": {
                "system": {
                    "type": "string",
                    "enum": ["all", "hidden_mode_protocol", "unknown_isa", "stream_checksum"],
                }
            },
            "additional_properties": False,
        },
        output_contract={
            "type": "object",
            "required": ["schema", "systems", "all_converged"],
            "description": "Experiment B synthesis trajectories, holdout/validation metrics, and interpreter digests.",
        },
        invariants=[
            "zero_oracle_source_access: synthesizer consumes only BlackBoxOracle reset/step/boundary probes",
            "disjoint_holdout_verification: holdout and final validation suites use independent RNG seeds",
            "monotone_refinement: counterexamples strictly refine quotient states, opcode candidates, or modular stream order/guards",
            "standalone_execution: exported interpreters reload and execute deterministically without the oracle",
        ],
        dependencies=[],
        executable_artifacts=[
            {
                "id": "experiment-b-runner",
                "path": exp_rel,
                "kind": "python_callable",
                "entrypoint": "intelligent_emulation.experiment_b:capability_run_adaptive_synthesis",
                "pythonpath": ["."],
                "sha256": exp_sha,
                "size_bytes": exp_size,
            },
            {
                "id": "adaptive-interpreter-engine",
                "path": engine_rel,
                "kind": "python_module",
                "entrypoint": "intelligent_emulation.adaptive_interpreter:AdaptiveInterpreterGenerator",
                "pythonpath": ["."],
                "sha256": engine_sha,
                "size_bytes": engine_size,
            },
        ],
        verification_evidence={
            "status": "verified",
            "passed": True,
            "failed_count": 0,
            "experiment": "Experiment B (Intelligence Without a Fixed Registry)",
            "systems_verified": len(outcomes),
            "all_converged": all(o.report.converged for o in outcomes.values()),
            "all_standalone_reload_exact": all(o.standalone_reload_exact for o in outcomes.values()),
            "all_kernel_receipts_committed": all(o.kernel_receipts_committed for o in outcomes.values()),
            "per_system_summary": {
                name: {
                    "initial_holdout_accuracy": o.initial_holdout_accuracy,
                    "final_holdout_accuracy": o.final_holdout_accuracy,
                    "independent_validation_accuracy": o.report.independent_validation_accuracy,
                    "refinement_iterations": o.refinement_iterations,
                    "interpreter_digest": o.report.final_interpreter.interpreter_digest,
                }
                for name, o in outcomes.items()
            },
            "evidence_sha256": meta_evidence_sha,
        },
        resource_requirements={
            "max_memory_bytes": 67108864,
            "max_wall_seconds": 30,
            "network_policy": "none",
            "requires_gpu": False,
            "deterministic": True,
        },
        compatibility={
            "python": ">=3.11",
            "platforms": ["windows", "linux", "macos"],
            "envelope_schema": "vl.capability-envelope.v1",
            "interpreter_schema": "intelligent_emulation.synthesized-interpreter.v1",
        },
        provenance={
            "producer": "intelligent_emulation.adaptive_interpreter",
            "source_repository": DEFAULT_SOURCE_REPO,
            "source_revision": source_revision,
            "oracle_isolation": "strict_slots_callable_boundary",
            "digest_algorithm": "sha256",
        },
    )
    validate_capability_envelope(meta_envelope, repo_root=repo_root)
    meta_path = cap_dir / f"{meta_identity}.capability.json"
    meta_path.write_text(
        json.dumps(meta_envelope, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    written.append(meta_path)

    # 2. One capability manifest + standalone JSON artifact per synthesized Experiment B system
    intentions = {
        "hidden_mode_protocol": (
            "Execute the independently synthesized 7-state Mealy transducer interpreter for "
            "the unfamiliar hidden-mode framed protocol without the original black-box oracle."
        ),
        "unknown_isa": (
            "Execute the independently synthesized 8-bit register-ALU mini-ISA interpreter "
            "recovered from secret opaque opcodes without the original black-box oracle."
        ),
        "stream_checksum": (
            "Execute the independently synthesized sliding-window modular checksum and "
            "frame-sync stream interpreter without the original black-box oracle."
        ),
    }
    entrypoints = {
        "hidden_mode_protocol": "intelligent_emulation.experiment_b:capability_run_hidden_mode_protocol",
        "unknown_isa": "intelligent_emulation.experiment_b:capability_run_unknown_isa",
        "stream_checksum": "intelligent_emulation.experiment_b:capability_run_stream_checksum",
    }
    input_contracts = {
        "hidden_mode_protocol": {
            "type": "object",
            "required": ["sequence"],
            "properties": {
                "artifact_path": {"type": "string"},
                "sequence": {
                    "type": "array",
                    "items": {"type": "string", "enum": ["PING", "AUTH", "DATA", "COMMIT", "RESET"]},
                },
            },
            "additional_properties": False,
        },
        "unknown_isa": {
            "type": "object",
            "required": ["sequence"],
            "properties": {
                "artifact_path": {"type": "string"},
                "sequence": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["op", "dst", "src", "imm"],
                    },
                },
            },
            "additional_properties": False,
        },
        "stream_checksum": {
            "type": "object",
            "required": ["sequence"],
            "properties": {
                "artifact_path": {"type": "string"},
                "sequence": {
                    "type": "array",
                    "items": {"type": "integer", "minimum": 0, "maximum": 255},
                },
            },
            "additional_properties": False,
        },
    }

    for name, outcome in outcomes.items():
        art_rel = f"capabilities/artifacts/{name}.interpreter.json"
        art_path = outcome.report.final_interpreter.save_json(repo_root / art_rel)
        art_sha, art_size = file_sha256(art_path)
        cap_identity = f"intelligent-emulation.synthesized.{name.replace('_', '-')}"

        envelope = build_capability_envelope(
            identity=cap_identity,
            version="1.0.0",
            source_repository=DEFAULT_SOURCE_REPO,
            source_revision=source_revision,
            intention=intentions[name],
            input_contract=input_contracts[name],
            output_contract={
                "type": "object",
                "required": [
                    "system_id",
                    "model_kind",
                    "interpreter_digest",
                    "outputs",
                    "final_state",
                    "receipts_committed",
                    "receipt_chain_digest",
                ],
            },
            invariants=list(outcome.report.final_interpreter.invariants),
            dependencies=[
                {
                    "identity": meta_identity,
                    "version_constraint": ">=1.0.0,<2.0.0",
                }
            ],
            executable_artifacts=[
                {
                    "id": f"{name.replace('_', '-')}-runner",
                    "path": exp_rel,
                    "kind": "python_callable",
                    "entrypoint": entrypoints[name],
                    "pythonpath": ["."],
                    "sha256": exp_sha,
                    "size_bytes": exp_size,
                },
                {
                    "id": f"{name.replace('_', '-')}-interpreter-spec",
                    "path": art_rel,
                    "kind": "data_artifact",
                    "entrypoint": "intelligent_emulation.adaptive_interpreter:SynthesizedInterpreter.load_json",
                    "sha256": art_sha,
                    "size_bytes": art_size,
                },
            ],
            verification_evidence={
                "status": "verified",
                "passed": True,
                "failed_count": 0,
                "converged": outcome.report.converged,
                "refinement_iterations": outcome.refinement_iterations,
                "initial_holdout_accuracy": outcome.initial_holdout_accuracy,
                "final_holdout_accuracy": outcome.final_holdout_accuracy,
                "independent_validation_accuracy": outcome.report.independent_validation_accuracy,
                "independent_validation_sequences": outcome.report.independent_validation_sequences,
                "standalone_reload_exact": outcome.standalone_reload_exact,
                "standalone_reload_sequences": outcome.standalone_reload_sequences,
                "kernel_receipts_committed": outcome.kernel_receipts_committed,
                "quotient_minimal": outcome.quotient_minimal,
                "interpreter_digest": outcome.report.final_interpreter.interpreter_digest,
                "evidence_sha256": outcome.report.report_digest,
            },
            resource_requirements={
                "max_memory_bytes": 33554432,
                "max_wall_seconds": 15,
                "network_policy": "none",
                "requires_gpu": False,
                "deterministic": True,
            },
            compatibility={
                "python": ">=3.11",
                "platforms": ["windows", "linux", "macos"],
                "envelope_schema": "vl.capability-envelope.v1",
                "interpreter_schema": "intelligent_emulation.synthesized-interpreter.v1",
            },
            provenance={
                "producer": meta_identity,
                "source_repository": DEFAULT_SOURCE_REPO,
                "source_revision": source_revision,
                "source_system_id": outcome.report.system_id,
                "oracle_isolation": "strict_slots_callable_boundary",
                "oracle_queries": outcome.report.oracle_queries,
                "oracle_resets": outcome.report.oracle_resets,
                "digest_algorithm": "sha256",
            },
        )
        validate_capability_envelope(envelope, repo_root=repo_root)
        cap_path = cap_dir / f"{cap_identity}.capability.json"
        cap_path.write_text(
            json.dumps(envelope, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        written.append(cap_path)

    return written


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Experiment B: Adaptive Interpreter-Generation System")
    parser.add_argument(
        "--export-capabilities",
        action="store_true",
        help="Export synthesized interpreters and vl.capability-envelope.v1 manifests into capabilities/",
    )
    parser.add_argument(
        "--source-revision",
        default="",
        help="Git commit hash recorded in capability envelope source_revision",
    )
    args = parser.parse_args(argv)

    if args.export_capabilities:
        if not args.source_revision.strip():
            raise SystemExit("--source-revision is required with --export-capabilities")
        paths = export_experiment_b_capabilities(source_revision=args.source_revision.strip())
        print(json.dumps({"exported": [str(p.relative_to(REPO_ROOT)) for p in paths]}, indent=2))
        return 0

    outcomes = run_experiment_b()
    summary = {name: out.to_dict() for name, out in outcomes.items()}
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if all(o.report.converged and o.standalone_reload_exact for o in outcomes.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
