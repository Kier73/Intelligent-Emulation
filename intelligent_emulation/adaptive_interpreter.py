"""Adaptive Interpreter-Generation System (Observation-to-Executable-Interpreter).

Synthesizes deterministic, standalone executable interpreters from unfamiliar
black-box observable systems exposing ONLY reset/step/interface-boundary probes
(zero access to source code, hidden transition tables, or opcode definitions).

Closed-loop synthesis operator:
    1. Inspect & Partition Boundaries (determinism, statefulness, domain/modulus,
       candidate structural invariants).
    2. Construct Provisional Executable Interpreter (coarse initial operational
       model across three distinct abstraction families: Mealy finite-state
       transducer, symbolic 8-bit register-ALU ISA, or modular sliding-window
       byte-stream transformer).
    3. Independent Holdout Testing & Discrepancy Detection (unseen randomized
       holdout suites yielding concrete DiscrepancyWitness counterexamples).
    4. Counterexample-Driven Iterative Refinement (Rivest-Schapire suffix
       splitting, symbolic ALU hypothesis narrowing, or modular window/phase/
       sync-guard refinement) until 100% holdout fidelity is achieved.
    5. Standalone Export & Unified Capability Protocol (`vl.capability-envelope.v1`)
       packaging so the verified interpreter reloads and executes independently
       WITHOUT the original black-box oracle.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import random
import re
from datetime import datetime, timezone
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .interchange import ModelEnvelope
from .kernel import (
    EmulationFault,
    Invariant,
    Operation,
    SystemDefinition,
    canonical_bytes,
    digest,
)
from .model import Evidence, FiniteSystemGround, TransitionEvidence
from .observer_quotient import ObserverGroundQuotient, minimize_observer_ground

INTERPRETER_SCHEMA = "intelligent_emulation.synthesized-interpreter.v1"
SYNTHESIS_REPORT_SCHEMA = "intelligent_emulation.adaptive-synthesis-report.v1"
CAPABILITY_ENVELOPE_SCHEMA = "vl.capability-envelope.v1"

REQUIRED_CAPABILITY_FIELDS: tuple[str, ...] = (
    "identity",
    "version",
    "source_repository",
    "source_revision",
    "intention",
    "input_contract",
    "output_contract",
    "invariants",
    "dependencies",
    "executable_artifacts",
    "verification_evidence",
    "resource_requirements",
    "compatibility",
    "provenance",
)

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
VALID_ARTIFACT_KINDS: frozenset[str] = frozenset({
    "python_callable",
    "python_module",
    "cli_command",
    "wasm_module",
    "shared_library",
    "lean_module",
    "data_artifact",
})


class AdaptiveSynthesisError(EmulationFault):
    """Raised when black-box synthesis, reload, or capability verification fails."""


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({str(k): _freeze(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    return copy.deepcopy(value)


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(k): _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    return copy.deepcopy(value)


def _normalize_json(value: Any) -> Any:
    return json.loads(canonical_bytes(value).decode("utf-8"))


# ---------------------------------------------------------------------------
# 1. Sealed Black-Box Oracle Interface (Zero-Cheating Structural Boundary)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class OracleInterfaceSpec:
    """Observable-only boundary specification of an unfamiliar black-box system.

    Declares ONLY input syntax/domains and observable output format — NEVER
    internal states, transition tables, opcode meanings, or hidden parameters.
    """

    kind: str  # "discrete_alphabet" | "register_isa" | "byte_stream"
    alphabet: tuple[str, ...] = ()
    opcodes: tuple[str, ...] = ()
    registers: tuple[str, ...] = ()
    flags: tuple[str, ...] = ()
    byte_range: tuple[int, int] = (0, 255)
    output_format: str = "scalar"

    def __post_init__(self) -> None:
        if self.kind not in {"discrete_alphabet", "register_isa", "byte_stream"}:
            raise AdaptiveSynthesisError(f"unsupported interface kind: {self.kind!r}")
        if self.kind == "discrete_alphabet":
            if not self.alphabet or len(set(self.alphabet)) != len(self.alphabet):
                raise AdaptiveSynthesisError("discrete_alphabet requires unique non-empty alphabet")
        elif self.kind == "register_isa":
            if not self.opcodes or len(set(self.opcodes)) != len(self.opcodes):
                raise AdaptiveSynthesisError("register_isa requires unique non-empty opcodes")
            if not self.registers or len(set(self.registers)) != len(self.registers):
                raise AdaptiveSynthesisError("register_isa requires unique non-empty registers")
        elif self.kind == "byte_stream":
            lo, hi = self.byte_range
            if type(lo) is not int or type(hi) is not int or lo < 0 or hi <= lo or hi > 255:
                raise AdaptiveSynthesisError("byte_stream requires valid byte_range within [0, 255]")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "alphabet": list(self.alphabet),
            "opcodes": list(self.opcodes),
            "registers": list(self.registers),
            "flags": list(self.flags),
            "byte_range": list(self.byte_range),
            "output_format": self.output_format,
        }

    @classmethod
    def from_dict(cls, doc: Mapping[str, Any]) -> OracleInterfaceSpec:
        if not isinstance(doc, Mapping):
            raise AdaptiveSynthesisError("interface spec must be a mapping")
        br = doc.get("byte_range", [0, 255])
        if not isinstance(br, (list, tuple)) or len(br) != 2:
            raise AdaptiveSynthesisError("byte_range must have length 2")
        return cls(
            kind=str(doc.get("kind", "")),
            alphabet=tuple(doc.get("alphabet", ())),
            opcodes=tuple(doc.get("opcodes", ())),
            registers=tuple(doc.get("registers", ())),
            flags=tuple(doc.get("flags", ())),
            byte_range=(int(br[0]), int(br[1])),
            output_format=str(doc.get("output_format", "scalar")),
        )


class BlackBoxOracle:
    """Sealed observation-only proxy around an unfamiliar system.

    Uses strict __slots__ storing ONLY opaque reset/step callables and the
    observable interface spec. Exposes zero internal state, source code,
    transition tables, or opcode definitions.
    """

    __slots__ = (
        "_interface",
        "_query_count",
        "_reset_count",
        "_reset_fn",
        "_step_fn",
        "_system_id",
    )

    def __init__(
        self,
        *,
        system_id: str,
        interface: OracleInterfaceSpec,
        reset_fn: Callable[[], Any],
        step_fn: Callable[[Any], Any],
    ) -> None:
        if not isinstance(system_id, str) or not system_id.strip():
            raise AdaptiveSynthesisError("system_id must be non-empty text")
        if not isinstance(interface, OracleInterfaceSpec):
            raise AdaptiveSynthesisError("interface must be an OracleInterfaceSpec")
        if not callable(reset_fn) or not callable(step_fn):
            raise AdaptiveSynthesisError("reset_fn and step_fn must be callable")
        self._system_id = system_id
        self._interface = interface
        self._reset_fn = reset_fn
        self._step_fn = step_fn
        self._query_count = 0
        self._reset_count = 0

    @property
    def system_id(self) -> str:
        return self._system_id

    @property
    def query_count(self) -> int:
        return self._query_count

    @property
    def reset_count(self) -> int:
        return self._reset_count

    def interface_spec(self) -> OracleInterfaceSpec:
        return self._interface

    def reset(self) -> Any:
        self._reset_count += 1
        return _normalize_json(self._reset_fn())

    def step(self, event: Any) -> Any:
        self._query_count += 1
        return _normalize_json(self._step_fn(copy.deepcopy(event)))

    def run_sequence(self, sequence: Sequence[Any]) -> tuple[Any, ...]:
        self.reset()
        outputs = []
        for event in sequence:
            outputs.append(self.step(event))
        return tuple(outputs)


# ---------------------------------------------------------------------------
# 2. Boundary Profile, Discrepancy Witness, and Refinement Trajectory
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BoundaryProfile:
    """Observed boundary partition and candidate invariants from Stage 1."""

    system_id: str
    interface_kind: str
    determinism_verified: bool
    stateful_verified: bool
    initial_observation: Any
    observed_output_summary: Mapping[str, Any]
    candidate_invariants: tuple[str, ...]
    probe_queries: int
    discovered_modulus: int | None = None

    @property
    def profile_digest(self) -> str:
        return digest(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "system_id": self.system_id,
            "interface_kind": self.interface_kind,
            "determinism_verified": self.determinism_verified,
            "stateful_verified": self.stateful_verified,
            "initial_observation": _thaw(self.initial_observation),
            "observed_output_summary": _thaw(self.observed_output_summary),
            "candidate_invariants": list(self.candidate_invariants),
            "probe_queries": self.probe_queries,
            "discovered_modulus": self.discovered_modulus,
        }


@dataclass(frozen=True, slots=True)
class DiscrepancyWitness:
    """Concrete holdout counterexample separating provisional model from oracle."""

    iteration: int
    sequence: tuple[Any, ...]
    mismatch_index: int
    predicted_output: Any
    observed_output: Any
    distinguishing_suffix: tuple[Any, ...] = ()
    context: Mapping[str, Any] = MappingProxyType({})

    @property
    def witness_digest(self) -> str:
        return digest(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "iteration": self.iteration,
            "sequence": _thaw(self.sequence),
            "mismatch_index": self.mismatch_index,
            "predicted_output": _thaw(self.predicted_output),
            "observed_output": _thaw(self.observed_output),
            "distinguishing_suffix": _thaw(self.distinguishing_suffix),
            "context": _thaw(self.context),
        }


@dataclass(frozen=True, slots=True)
class RefinementStep:
    """One recorded iteration of the provisional -> holdout -> refine loop."""

    iteration: int
    model_kind: str
    model_complexity: Mapping[str, Any]
    holdout_sequences: int
    holdout_steps: int
    holdout_sequence_accuracy: float
    holdout_step_accuracy: float
    counterexample: DiscrepancyWitness | None
    refinement_action: str
    invariants: tuple[str, ...]
    interpreter_digest: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "iteration": self.iteration,
            "model_kind": self.model_kind,
            "model_complexity": _thaw(self.model_complexity),
            "holdout_sequences": self.holdout_sequences,
            "holdout_steps": self.holdout_steps,
            "holdout_sequence_accuracy": self.holdout_sequence_accuracy,
            "holdout_step_accuracy": self.holdout_step_accuracy,
            "counterexample": None if self.counterexample is None else self.counterexample.to_dict(),
            "refinement_action": self.refinement_action,
            "invariants": list(self.invariants),
            "interpreter_digest": self.interpreter_digest,
        }


# ---------------------------------------------------------------------------
# 3. Symbolic Register-ALU Micro-Operation Library (Family B)
# ---------------------------------------------------------------------------

ISA_OP_LIBRARY: tuple[tuple[int, str], ...] = (
    # Rank 1: identity / constant / immediate / move / inc-dec
    (1, "nop"),
    (1, "clear"),
    (1, "load_imm"),
    (1, "mov"),
    (1, "inc"),
    (1, "dec"),
    # Rank 2: standard ALU / bitwise / shift
    (2, "add"),
    (2, "sub"),
    (2, "xor"),
    (2, "and"),
    (2, "or"),
    (2, "not"),
    (2, "shl"),
    (2, "shr"),
    (2, "add_imm"),
    (2, "xor_imm"),
    # Rank 3: carry-dependent / rotate / conditional / nibble / multiply
    (3, "adc"),
    (3, "sbc"),
    (3, "rol"),
    (3, "ror"),
    (3, "rcl"),
    (3, "rcr"),
    (3, "cmovz"),
    (3, "cmovnz"),
    (3, "cmovc"),
    (3, "swap_nib"),
    (3, "mul_lo"),
)

ISA_FLAG_MODES: tuple[tuple[int, str], ...] = (
    (1, "keep"),
    (2, "set_z_keep_c"),
    (2, "set_z_clear_c"),
    (3, "set_z_set_c"),
    (4, "keep_z_set_c"),
)

VALID_ISA_OPS: frozenset[str] = frozenset(name for _, name in ISA_OP_LIBRARY)
VALID_ISA_FLAG_MODES: frozenset[str] = frozenset(name for _, name in ISA_FLAG_MODES)


def apply_isa_micro_op(
    state: Mapping[str, Any],
    *,
    op_kind: str,
    flag_mode: str,
    dst: str,
    src: str,
    imm: int,
) -> dict[str, Any]:
    """Deterministically execute one symbolic 8-bit register-ALU micro-op."""
    regs = {k: int(v) & 0xFF for k, v in state["registers"].items()}
    flags = {k: int(v) & 1 for k, v in state["flags"].items()}
    if dst not in regs or src not in regs:
        raise AdaptiveSynthesisError(f"unknown register operand dst={dst!r}, src={src!r}")
    if isinstance(imm, bool) or not isinstance(imm, int) or not 0 <= imm <= 255:
        raise AdaptiveSynthesisError(f"immediate out of 8-bit bounds: {imm!r}")

    d_val = regs[dst]
    s_val = regs[src]
    z_in = flags.get("Z", 0)
    c_in = flags.get("C", 0)
    raw_carry = c_in

    if op_kind == "nop":
        res = d_val
    elif op_kind == "clear":
        res = 0
        raw_carry = 0
    elif op_kind == "load_imm":
        res = imm & 0xFF
    elif op_kind == "mov":
        res = s_val
    elif op_kind == "inc":
        total = d_val + 1
        res = total & 0xFF
        raw_carry = (total >> 8) & 1
    elif op_kind == "dec":
        res = (d_val - 1) & 0xFF
        raw_carry = 1 if d_val == 0 else 0
    elif op_kind == "add":
        total = d_val + s_val
        res = total & 0xFF
        raw_carry = (total >> 8) & 1
    elif op_kind == "sub":
        res = (d_val - s_val) & 0xFF
        raw_carry = 1 if d_val < s_val else 0
    elif op_kind == "xor":
        res = d_val ^ s_val
        raw_carry = 0
    elif op_kind == "and":
        res = d_val & s_val
        raw_carry = 0
    elif op_kind == "or":
        res = d_val | s_val
        raw_carry = 0
    elif op_kind == "not":
        res = (~d_val) & 0xFF
        raw_carry = 0
    elif op_kind == "shl":
        res = (d_val << 1) & 0xFF
        raw_carry = (d_val >> 7) & 1
    elif op_kind == "shr":
        res = (d_val >> 1) & 0xFF
        raw_carry = d_val & 1
    elif op_kind == "add_imm":
        total = d_val + imm
        res = total & 0xFF
        raw_carry = (total >> 8) & 1
    elif op_kind == "xor_imm":
        res = d_val ^ imm
        raw_carry = 0
    elif op_kind == "adc":
        total = d_val + s_val + c_in
        res = total & 0xFF
        raw_carry = (total >> 8) & 1
    elif op_kind == "sbc":
        res = (d_val - s_val - c_in) & 0xFF
        raw_carry = 1 if d_val < (s_val + c_in) else 0
    elif op_kind == "rol":
        res = ((d_val << 1) | (d_val >> 7)) & 0xFF
        raw_carry = (d_val >> 7) & 1
    elif op_kind == "ror":
        res = ((d_val >> 1) | ((d_val & 1) << 7)) & 0xFF
        raw_carry = d_val & 1
    elif op_kind == "rcl":
        res = ((d_val << 1) | c_in) & 0xFF
        raw_carry = (d_val >> 7) & 1
    elif op_kind == "rcr":
        res = ((d_val >> 1) | (c_in << 7)) & 0xFF
        raw_carry = d_val & 1
    elif op_kind == "cmovz":
        res = s_val if z_in == 1 else d_val
    elif op_kind == "cmovnz":
        res = s_val if z_in == 0 else d_val
    elif op_kind == "cmovc":
        res = s_val if c_in == 1 else d_val
    elif op_kind == "swap_nib":
        res = ((d_val & 0x0F) << 4) | ((d_val >> 4) & 0x0F)
    elif op_kind == "mul_lo":
        prod = d_val * s_val
        res = prod & 0xFF
        raw_carry = 1 if prod > 0xFF else 0
    else:
        raise AdaptiveSynthesisError(f"unsupported ISA op_kind: {op_kind!r}")

    regs[dst] = res
    z_out = z_in
    c_out = c_in
    if flag_mode == "keep":
        pass
    elif flag_mode == "set_z_keep_c":
        z_out = 1 if res == 0 else 0
    elif flag_mode == "set_z_clear_c":
        z_out = 1 if res == 0 else 0
        c_out = 0
    elif flag_mode == "set_z_set_c":
        z_out = 1 if res == 0 else 0
        c_out = raw_carry & 1
    elif flag_mode == "keep_z_set_c":
        c_out = raw_carry & 1
    else:
        raise AdaptiveSynthesisError(f"unsupported ISA flag_mode: {flag_mode!r}")

    if "Z" in flags:
        flags["Z"] = z_out
    if "C" in flags:
        flags["C"] = c_out
    return {"registers": regs, "flags": flags}


# ---------------------------------------------------------------------------
# 4. Exact Linear Solver over Z_M (Prime and Composite Moduli via Hensel + CRT)
# ---------------------------------------------------------------------------


def _factor_prime_powers(modulus: int) -> list[tuple[int, int]]:
    factors: list[tuple[int, int]] = []
    n = modulus
    d = 2
    while d * d <= n:
        if n % d == 0:
            exp = 0
            while n % d == 0:
                n //= d
                exp += 1
            factors.append((d, exp))
        d += 1 if d == 2 else 2
    if n > 1:
        factors.append((n, 1))
    return factors


def _solve_mod_prime(
    matrix: Sequence[Sequence[int]], rhs: Sequence[int], prime: int
) -> tuple[list[int], list[int]] | None:
    """Solve A x = b (mod prime); return (solution, pivot_row_indices) or None."""
    if not matrix:
        return None
    m = len(matrix)
    n = len(matrix[0])
    aug = [[v % prime for v in row] + [rhs[i] % prime, i] for i, row in enumerate(matrix)]
    pivot_cols: list[int] = []
    pivot_rows: list[int] = []
    row_idx = 0
    for col in range(n):
        pivot = None
        for r in range(row_idx, m):
            if aug[r][col] % prime != 0:
                pivot = r
                break
        if pivot is None:
            continue
        aug[row_idx], aug[pivot] = aug[pivot], aug[row_idx]
        inv = pow(aug[row_idx][col], -1, prime)
        for c in range(col, n + 1):
            aug[row_idx][c] = (aug[row_idx][c] * inv) % prime
        for r in range(m):
            if r != row_idx and aug[r][col] != 0:
                factor = aug[r][col]
                for c in range(col, n + 1):
                    aug[r][c] = (aug[r][c] - factor * aug[row_idx][c]) % prime
        pivot_cols.append(col)
        pivot_rows.append(aug[row_idx][n + 1])
        row_idx += 1
        if row_idx == m:
            break
    for r in range(row_idx, m):
        if aug[r][n] % prime != 0:
            return None
    sol = [0] * n
    for r, col in enumerate(pivot_cols):
        sol[col] = aug[r][n] % prime
    return sol, pivot_rows


def _invert_mod_prime(square: Sequence[Sequence[int]], prime: int) -> list[list[int]] | None:
    n = len(square)
    aug = [
        [square[r][c] % prime for c in range(n)] + [1 if r == c else 0 for c in range(n)]
        for r in range(n)
    ]
    for col in range(n):
        pivot = None
        for r in range(col, n):
            if aug[r][col] % prime != 0:
                pivot = r
                break
        if pivot is None:
            return None
        aug[col], aug[pivot] = aug[pivot], aug[col]
        inv = pow(aug[col][col], -1, prime)
        for c in range(col, 2 * n):
            aug[col][c] = (aug[col][c] * inv) % prime
        for r in range(n):
            if r != col and aug[r][col] != 0:
                factor = aug[r][col]
                for c in range(col, 2 * n):
                    aug[r][c] = (aug[r][c] - factor * aug[col][c]) % prime
    return [row[n:] for row in aug]


def _solve_mod_prime_power(
    matrix: Sequence[Sequence[int]], rhs: Sequence[int], prime: int, exp: int
) -> list[int] | None:
    """Solve A x = b (mod prime^exp) via F_p elimination + Hensel lifting."""
    base = _solve_mod_prime(matrix, rhs, prime)
    if base is None:
        return None
    sol, pivot_rows = base
    mod = prime ** exp
    if exp == 1:
        return sol
    n = len(matrix[0])
    if len(pivot_rows) < n:
        # Underdetermined mod prime; fall back if sol already fits mod prime^exp.
        if all(
            sum(matrix[i][j] * sol[j] for j in range(n)) % mod == rhs[i] % mod
            for i in range(len(matrix))
        ):
            return sol
        return None
    sub_a = [list(matrix[r]) for r in pivot_rows]
    sub_b = [rhs[r] for r in pivot_rows]
    inv_a = _invert_mod_prime(sub_a, prime)
    if inv_a is None:
        return None
    x = list(sol)
    cur_mod = prime
    for _ in range(1, exp):
        residual = [
            ((sub_b[r] - sum(sub_a[r][c] * x[c] for c in range(n))) // cur_mod) % prime
            for r in range(n)
        ]
        delta = [
            sum(inv_a[r][c] * residual[c] for c in range(n)) % prime
            for r in range(n)
        ]
        next_mod = cur_mod * prime
        x = [(x[c] + cur_mod * delta[c]) % next_mod for c in range(n)]
        cur_mod = next_mod
    if not all(
        sum(matrix[i][j] * x[j] for j in range(n)) % mod == rhs[i] % mod
        for i in range(len(matrix))
    ):
        return None
    return x


def solve_linear_mod(
    matrix: Sequence[Sequence[int]], rhs: Sequence[int], modulus: int
) -> list[int] | None:
    """Solve A x = b (mod modulus) exactly for any integer modulus >= 2."""
    if modulus < 2 or not matrix or len(matrix) != len(rhs):
        return None
    n = len(matrix[0])
    factors = _factor_prime_powers(modulus)
    part_sols: list[tuple[list[int], int]] = []
    for prime, exp in factors:
        pe = prime ** exp
        sub = _solve_mod_prime_power(matrix, rhs, prime, exp)
        if sub is None:
            return None
        part_sols.append((sub, pe))
    if len(part_sols) == 1:
        return [v % modulus for v in part_sols[0][0]]
    combined = [0] * n
    for col in range(n):
        acc = 0
        for sub, pe in part_sols:
            other = modulus // pe
            inv = pow(other, -1, pe)
            acc = (acc + sub[col] * other * inv) % modulus
        combined[col] = acc
    if not all(
        sum(matrix[i][j] * combined[j] for j in range(n)) % modulus == rhs[i] % modulus
        for i in range(len(matrix))
    ):
        return None
    return combined


# ---------------------------------------------------------------------------
# 5. Standalone Serializable Executable Interpreter
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SynthesizedInterpreter:
    """Standalone deterministic executable interpreter synthesized from probes.

    Contains ZERO reference to any oracle callable. Fully serializable to
    canonical JSON with SHA-256 tamper verification, executable standalone, and
    compilable into Intelligent Emulation's kernel `SystemDefinition`.
    """

    system_id: str
    version: str
    model_kind: str  # "mealy_transducer" | "register_isa" | "modular_stream"
    interface: OracleInterfaceSpec
    model_spec: Mapping[str, Any]
    invariants: tuple[str, ...]
    interpreter_digest: str
    schema: str = INTERPRETER_SCHEMA

    def __post_init__(self) -> None:
        if self.schema != INTERPRETER_SCHEMA:
            raise AdaptiveSynthesisError(f"unsupported interpreter schema: {self.schema!r}")
        if not self.system_id.strip() or not self.version.strip():
            raise AdaptiveSynthesisError("system_id and version must be non-empty")
        if self.model_kind not in {"mealy_transducer", "register_isa", "modular_stream"}:
            raise AdaptiveSynthesisError(f"unsupported model_kind: {self.model_kind!r}")
        self._validate_spec()
        frozen_spec = _freeze(self.model_spec)
        object.__setattr__(self, "model_spec", frozen_spec)
        object.__setattr__(self, "invariants", tuple(self.invariants))
        expected = self._compute_digest()
        if self.interpreter_digest != expected:
            raise AdaptiveSynthesisError("interpreter_digest mismatch (tampered or malformed)")

    def _validate_spec(self) -> None:
        spec = self.model_spec
        if not isinstance(spec, Mapping):
            raise AdaptiveSynthesisError("model_spec must be a mapping")
        if self.model_kind == "mealy_transducer":
            states = spec.get("states")
            alphabet = spec.get("alphabet")
            initial = spec.get("initial_state")
            transitions = spec.get("transitions")
            if not isinstance(states, (list, tuple)) or not states:
                raise AdaptiveSynthesisError("mealy_transducer requires non-empty states")
            if initial not in states:
                raise AdaptiveSynthesisError("initial_state outside states")
            if not isinstance(alphabet, (list, tuple)) or not alphabet:
                raise AdaptiveSynthesisError("mealy_transducer requires non-empty alphabet")
            if not isinstance(transitions, Mapping) or set(transitions) != set(states):
                raise AdaptiveSynthesisError("mealy_transducer transitions must cover every state")
            for st in states:
                row = transitions[st]
                if not isinstance(row, Mapping) or set(row) != set(alphabet):
                    raise AdaptiveSynthesisError(f"incomplete transition row for state {st!r}")
                for sym in alphabet:
                    cell = row[sym]
                    if not isinstance(cell, Mapping) or cell.get("next_state") not in states or "output" not in cell:
                        raise AdaptiveSynthesisError(f"invalid transition cell ({st!r}, {sym!r})")
        elif self.model_kind == "register_isa":
            regs = spec.get("registers")
            flags = spec.get("flags")
            init = spec.get("initial_state")
            rules = spec.get("opcode_rules")
            if not isinstance(regs, (list, tuple)) or not regs:
                raise AdaptiveSynthesisError("register_isa requires registers")
            if not isinstance(flags, (list, tuple)):
                raise AdaptiveSynthesisError("register_isa requires flags list")
            if not isinstance(init, Mapping) or "registers" not in init or "flags" not in init:
                raise AdaptiveSynthesisError("register_isa requires initial_state with registers/flags")
            if not isinstance(rules, Mapping) or not rules:
                raise AdaptiveSynthesisError("register_isa requires opcode_rules")
            for op, rule in rules.items():
                if (
                    not isinstance(rule, Mapping)
                    or rule.get("op_kind") not in VALID_ISA_OPS
                    or rule.get("flag_mode") not in VALID_ISA_FLAG_MODES
                ):
                    raise AdaptiveSynthesisError(f"invalid opcode rule for {op!r}")
        elif self.model_kind == "modular_stream":
            mod = spec.get("modulus")
            order = spec.get("window_order")
            period = spec.get("phase_period")
            laws = spec.get("phase_laws")
            if type(mod) is not int or mod < 2:
                raise AdaptiveSynthesisError("modular_stream requires integer modulus >= 2")
            if type(order) is not int or order < 0:
                raise AdaptiveSynthesisError("modular_stream requires window_order >= 0")
            if type(period) is not int or period < 1:
                raise AdaptiveSynthesisError("modular_stream requires phase_period >= 1")
            if not isinstance(laws, (list, tuple)) or len(laws) != period:
                raise AdaptiveSynthesisError("phase_laws length must match phase_period")
            for law in laws:
                if (
                    not isinstance(law, Mapping)
                    or len(law.get("window_weights", ())) != order
                ):
                    raise AdaptiveSynthesisError("invalid phase law specification")

    def _unsigned_payload(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "system_id": self.system_id,
            "version": self.version,
            "model_kind": self.model_kind,
            "interface": self.interface.to_dict(),
            "model_spec": _thaw(self.model_spec),
            "invariants": list(self.invariants),
        }

    def _compute_digest(self) -> str:
        return digest(self._unsigned_payload())

    @classmethod
    def create(
        cls,
        *,
        system_id: str,
        version: str,
        model_kind: str,
        interface: OracleInterfaceSpec,
        model_spec: Mapping[str, Any],
        invariants: Sequence[str],
    ) -> SynthesizedInterpreter:
        payload = {
            "schema": INTERPRETER_SCHEMA,
            "system_id": system_id,
            "version": version,
            "model_kind": model_kind,
            "interface": interface.to_dict(),
            "model_spec": _normalize_json(model_spec),
            "invariants": list(invariants),
        }
        return cls(
            system_id=system_id,
            version=version,
            model_kind=model_kind,
            interface=interface,
            model_spec=payload["model_spec"],
            invariants=tuple(invariants),
            interpreter_digest=digest(payload),
        )

    def to_dict(self) -> dict[str, Any]:
        doc = self._unsigned_payload()
        doc["interpreter_digest"] = self.interpreter_digest
        return doc

    @classmethod
    def from_dict(cls, doc: Mapping[str, Any]) -> SynthesizedInterpreter:
        if not isinstance(doc, Mapping):
            raise AdaptiveSynthesisError("interpreter document must be a mapping")
        return cls(
            schema=str(doc.get("schema", "")),
            system_id=str(doc.get("system_id", "")),
            version=str(doc.get("version", "")),
            model_kind=str(doc.get("model_kind", "")),
            interface=OracleInterfaceSpec.from_dict(doc.get("interface", {})),
            model_spec=doc.get("model_spec", {}),
            invariants=tuple(doc.get("invariants", ())),
            interpreter_digest=str(doc.get("interpreter_digest", "")),
        )

    def save_json(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(self.to_dict(), sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        return target

    @classmethod
    def load_json(cls, path: str | Path) -> SynthesizedInterpreter:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(raw)

    # -- Standalone execution without the oracle --

    def initial_state(self) -> dict[str, Any]:
        if self.model_kind == "mealy_transducer":
            return {"state": str(self.model_spec["initial_state"]), "last_output": None}
        if self.model_kind == "register_isa":
            return _thaw(self.model_spec["initial_state"])
        if self.model_kind == "modular_stream":
            order = int(self.model_spec["window_order"])
            return {
                "acc": int(self.model_spec["initial_acc"]),
                "window": [0] * order,
                "phase": 0,
                "frame_sync": False,
            }
        raise AdaptiveSynthesisError(f"unsupported model_kind: {self.model_kind}")

    def step(self, state: Mapping[str, Any], event: Any) -> tuple[dict[str, Any], Any]:
        if self.model_kind == "mealy_transducer":
            cur = str(state["state"])
            sym = str(event)
            row = self.model_spec["transitions"].get(cur)
            if row is None or sym not in row:
                raise AdaptiveSynthesisError(f"invalid transducer step ({cur!r}, {sym!r})")
            cell = row[sym]
            output = _thaw(cell["output"])
            return {"state": str(cell["next_state"]), "last_output": output}, output

        if self.model_kind == "register_isa":
            if not isinstance(event, Mapping):
                raise AdaptiveSynthesisError("register_isa event must be an instruction mapping")
            op = str(event.get("op", ""))
            rule = self.model_spec["opcode_rules"].get(op)
            if rule is None:
                raise AdaptiveSynthesisError(f"unknown opcode: {op!r}")
            nxt = apply_isa_micro_op(
                state,
                op_kind=str(rule["op_kind"]),
                flag_mode=str(rule["flag_mode"]),
                dst=str(event["dst"]),
                src=str(event["src"]),
                imm=int(event["imm"]),
            )
            return nxt, copy.deepcopy(nxt)

        if self.model_kind == "modular_stream":
            if isinstance(event, bool) or not isinstance(event, int) or not 0 <= event <= 255:
                raise AdaptiveSynthesisError(f"modular_stream expects byte int in 0..255, got {event!r}")
            byte_val = int(event)
            mod = int(self.model_spec["modulus"])
            order = int(self.model_spec["window_order"])
            period = int(self.model_spec["phase_period"])
            init_acc = int(self.model_spec["initial_acc"])
            structured = bool(self.model_spec.get("structured_output", False))
            guards = self.model_spec.get("sync_guards", {})
            guard = guards.get(str(byte_val))
            acc = int(state["acc"])
            window = [int(x) for x in state["window"]]
            phase = int(state["phase"])

            if guard is not None:
                emitted_acc = (
                    int(guard["out_acc_coeff"]) * acc + int(guard["out_bias"])
                ) % mod
                emitted_sync = bool(guard.get("frame_sync", True))
                if bool(guard.get("resets_state", True)):
                    nxt_acc = int(guard.get("reset_acc", init_acc)) % mod
                    nxt_window = [0] * order
                    nxt_phase = 0
                else:
                    nxt_acc = emitted_acc
                    nxt_window = ([byte_val] + window)[:order] if order > 0 else []
                    nxt_phase = (phase + 1) % period
                nxt_state = {
                    "acc": nxt_acc,
                    "window": nxt_window,
                    "phase": nxt_phase,
                    "frame_sync": emitted_sync,
                }
                output: Any = (
                    {"acc": emitted_acc, "frame_sync": emitted_sync}
                    if structured
                    else emitted_acc
                )
                return nxt_state, output

            law = self.model_spec["phase_laws"][phase]
            nxt_acc = (
                int(law["acc_weight"]) * acc
                + int(law["input_weight"]) * byte_val
                + sum(int(w) * window[i] for i, w in enumerate(law["window_weights"]))
                + int(law["bias"])
            ) % mod
            nxt_window = ([byte_val] + window)[:order] if order > 0 else []
            nxt_phase = (phase + 1) % period
            nxt_state = {
                "acc": nxt_acc,
                "window": nxt_window,
                "phase": nxt_phase,
                "frame_sync": False,
            }
            output = {"acc": nxt_acc, "frame_sync": False} if structured else nxt_acc
            return nxt_state, output

        raise AdaptiveSynthesisError(f"unsupported model_kind: {self.model_kind}")

    def run(self, sequence: Sequence[Any]) -> tuple[tuple[Any, ...], dict[str, Any]]:
        state = self.initial_state()
        outputs: list[Any] = []
        for event in sequence:
            state, out = self.step(state, event)
            outputs.append(out)
        return tuple(outputs), state

    def complexity_metric(self) -> dict[str, Any]:
        if self.model_kind == "mealy_transducer":
            return {
                "states": len(self.model_spec["states"]),
                "alphabet_size": len(self.model_spec["alphabet"]),
            }
        if self.model_kind == "register_isa":
            rules = self.model_spec["opcode_rules"]
            return {
                "opcodes": len(rules),
                "distinct_ops": len({r["op_kind"] for r in rules.values()}),
                "flag_sensitive_ops": sum(
                    1 for r in rules.values() if r["flag_mode"] != "keep" or r["op_kind"] in {"adc", "sbc", "rcl", "rcr", "cmovz", "cmovnz", "cmovc"}
                ),
            }
        if self.model_kind == "modular_stream":
            return {
                "modulus": int(self.model_spec["modulus"]),
                "window_order": int(self.model_spec["window_order"]),
                "phase_period": int(self.model_spec["phase_period"]),
                "sync_guards": len(self.model_spec.get("sync_guards", {})),
            }
        return {}

    # -- Bridges into Intelligent Emulation's existing core architecture --

    def compile_system_definition(self) -> SystemDefinition:
        """Compile this synthesized interpreter into an invariant-gated kernel SystemDefinition."""
        init = self.initial_state()

        def step_handler(state: dict[str, Any], args: dict[str, Any]) -> Mapping[str, Any]:
            if "event" not in args:
                raise AdaptiveSynthesisError("kernel step requires 'event' argument")
            nxt, _ = self.step(state, args["event"])
            return nxt

        invariants: list[Invariant] = []
        if self.model_kind == "mealy_transducer":
            valid_states = frozenset(self.model_spec["states"])
            invariants.append(
                Invariant(
                    "valid_transducer_state",
                    lambda s, vs=valid_states: s.get("state") in vs,
                    "State must belong to the synthesized quotient state set.",
                )
            )
        elif self.model_kind == "register_isa":
            reg_names = set(self.model_spec["registers"])
            flag_names = set(self.model_spec["flags"])
            invariants.append(
                Invariant(
                    "registers_8bit_domain",
                    lambda s, rn=reg_names: (
                        isinstance(s.get("registers"), Mapping)
                        and set(s["registers"]) == rn
                        and all(type(v) is int and 0 <= v <= 255 for v in s["registers"].values())
                    ),
                    "All registers remain exact 8-bit unsigned integers in [0, 255].",
                )
            )
            invariants.append(
                Invariant(
                    "flags_binary_domain",
                    lambda s, fn=flag_names: (
                        isinstance(s.get("flags"), Mapping)
                        and set(s["flags"]) == fn
                        and all(type(v) is int and v in (0, 1) for v in s["flags"].values())
                    ),
                    "All flags remain exact bits in {0, 1}.",
                )
            )
        elif self.model_kind == "modular_stream":
            mod = int(self.model_spec["modulus"])
            order = int(self.model_spec["window_order"])
            period = int(self.model_spec["phase_period"])
            invariants.append(
                Invariant(
                    "accumulator_mod_bounds",
                    lambda s, m=mod: type(s.get("acc")) is int and 0 <= s["acc"] < m,
                    f"Accumulator remains within [0, {mod - 1}].",
                )
            )
            invariants.append(
                Invariant(
                    "window_and_phase_bounds",
                    lambda s, w=order, p=period: (
                        isinstance(s.get("window"), list)
                        and len(s["window"]) == w
                        and all(type(b) is int and 0 <= b <= 255 for b in s["window"])
                        and type(s.get("phase")) is int
                        and 0 <= s["phase"] < p
                    ),
                    f"Sliding window length == {order} and phase in [0, {period - 1}].",
                )
            )

        return SystemDefinition(
            system_id=f"synthesized.{self.system_id}",
            version=self.version,
            initial_state=init,
            operations={"step": Operation("step", step_handler, "Execute one synthesized interpreter step.")},
            invariants=tuple(invariants),
            implementation_digest=self.interpreter_digest,
        )

    def to_finite_ground_and_quotient(self) -> tuple[FiniteSystemGround, ObserverGroundQuotient]:
        """Convert a synthesized Mealy transducer to a FiniteSystemGround + exact observer quotient.

        Encodes each Mealy state's 1-step output signature as an observer value so
        `minimize_observer_ground` independently verifies quotient minimality.
        """
        if self.model_kind != "mealy_transducer":
            raise AdaptiveSynthesisError("finite ground conversion applies to mealy_transducer interpreters")
        states = tuple(str(s) for s in self.model_spec["states"])
        actions = tuple(str(a) for a in self.model_spec["alphabet"])
        transitions = []
        sig_obs: dict[str, Any] = {}
        for st in states:
            row = self.model_spec["transitions"][st]
            sig_obs[st] = {act: _thaw(row[act]["output"]) for act in actions}
            for act in actions:
                nxt = str(row[act]["next_state"])
                transitions.append(
                    TransitionEvidence(
                        source=st,
                        action=act,
                        target=nxt,
                        evidence=Evidence(supports=True),
                    )
                )
        ground = FiniteSystemGround(
            ground_id=f"synthesized:{self.system_id}",
            revision=self.interpreter_digest[:16],
            states=states,
            actions=actions,
            transitions=tuple(transitions),
            observations={"mealy_output_row": sig_obs},
            closed_world=True,
        )
        quotient = minimize_observer_ground(ground, observer_id="mealy_output_row")
        return ground, quotient

    def to_interchange_model_envelope(self) -> ModelEnvelope:
        """Emit an Intelligent Emulation ModelEnvelope (preserving model-vs-observation boundary)."""
        return ModelEnvelope(
            model_id=f"adaptive-interpreter:{self.system_id}",
            version=self.version,
            target_id=self.system_id,
            model_class=f"synthesized.{self.model_kind}",
            domain=self.interface.to_dict(),
            semantics=_thaw(self.model_spec),
            assumptions=self.invariants,
            origin={
                "synthesizer": "intelligent_emulation.adaptive_interpreter",
                "interpreter_digest": self.interpreter_digest,
            },
            status="fitted",
        )


@dataclass(frozen=True)
class SynthesisReport:
    """Complete audit report of one adaptive black-box synthesis run."""

    system_id: str
    boundary_profile: BoundaryProfile
    trajectory: tuple[RefinementStep, ...]
    final_interpreter: SynthesizedInterpreter
    final_holdout_accuracy: float
    independent_validation_accuracy: float
    independent_validation_sequences: int
    oracle_queries: int
    oracle_resets: int
    converged: bool
    schema: str = SYNTHESIS_REPORT_SCHEMA

    @property
    def report_digest(self) -> str:
        return digest(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "system_id": self.system_id,
            "boundary_profile": self.boundary_profile.to_dict(),
            "trajectory": [step.to_dict() for step in self.trajectory],
            "final_interpreter_digest": self.final_interpreter.interpreter_digest,
            "final_complexity": self.final_interpreter.complexity_metric(),
            "final_holdout_accuracy": self.final_holdout_accuracy,
            "independent_validation_accuracy": self.independent_validation_accuracy,
            "independent_validation_sequences": self.independent_validation_sequences,
            "oracle_queries": self.oracle_queries,
            "oracle_resets": self.oracle_resets,
            "converged": self.converged,
        }


# ---------------------------------------------------------------------------
# 6. Unified Capability Protocol (`vl.capability-envelope.v1`)
# ---------------------------------------------------------------------------


def compute_capability_envelope_sha256(envelope: Mapping[str, Any]) -> str:
    """Compute canonical SHA-256 of a capability envelope excluding provenance.envelope_sha256."""
    clone = copy.deepcopy(dict(envelope))
    prov = clone.get("provenance")
    if isinstance(prov, Mapping):
        prov_copy = dict(prov)
        prov_copy.pop("envelope_sha256", None)
        clone["provenance"] = prov_copy
    return hashlib.sha256(canonical_bytes(clone)).hexdigest()


def file_sha256(path: str | Path) -> tuple[str, int]:
    data = Path(path).read_bytes()
    return hashlib.sha256(data).hexdigest(), len(data)


def _contains_wire_float(value: Any) -> bool:
    """Return True if a binary floating-point value appears in a JSON tree."""
    if isinstance(value, float):
        return True
    if isinstance(value, Mapping):
        return any(_contains_wire_float(key) or _contains_wire_float(child) for key, child in value.items())
    if isinstance(value, (list, tuple)):
        return any(_contains_wire_float(child) for child in value)
    return False


def _zero_float_wire(value: Any) -> Any:
    """Convert evidence metrics to exact decimal strings for zero-float envelopes."""
    if isinstance(value, float):
        return format(value, ".17g")
    if isinstance(value, Mapping):
        return {str(key): _zero_float_wire(child) for key, child in value.items()}
    if isinstance(value, (list, tuple)):
        return [_zero_float_wire(child) for child in value]
    return copy.deepcopy(value)


def _contract_field_type(spec: Any) -> str:
    if not isinstance(spec, Mapping):
        return "any"
    schema_type = spec.get("type")
    return {
        "string": "str",
        "integer": "int",
        "boolean": "bool",
        "array": "list",
        "object": "dict",
        "number": "any",
    }.get(schema_type, "any")


def _normalize_capability_contract(contract: Mapping[str, Any], *, output: bool) -> dict[str, Any]:
    """Add the shared typed contract ABI without changing declared JSON properties."""
    normalized = copy.deepcopy(dict(contract))
    normalized.setdefault("schema", "vl.contract.v1")
    normalized.setdefault("media_type", "application/json")
    properties = normalized.get("properties", {})
    if not isinstance(properties, Mapping):
        raise AdaptiveSynthesisError("capability contract properties must be an object")

    field_key = "provided_fields" if output else "required_fields"
    legacy_fields = normalized.get("required", [])
    fields = normalized.get(field_key, legacy_fields)
    if output and not fields:
        fields = list(properties.keys())
    if not isinstance(fields, list) or not fields or any(not isinstance(name, str) or not name for name in fields):
        raise AdaptiveSynthesisError(f"capability contract {field_key} must be a non-empty list")

    field_types = dict(normalized.get("field_types", {}))
    for name in fields:
        if name not in field_types:
            field_types[name] = _contract_field_type(properties.get(name))
        elif field_types[name] not in {"int", "str", "bool", "list", "dict", "any"}:
            field_types[name] = _contract_field_type(properties.get(name))
    normalized[field_key] = list(fields)
    normalized["field_types"] = field_types
    invariant_key = "guaranteed_invariants" if output else "required_invariants"
    invariants = normalized.get(invariant_key, [])
    if not isinstance(invariants, list) or any(not isinstance(item, str) or not item for item in invariants):
        raise AdaptiveSynthesisError(f"capability contract {invariant_key} must be a list of strings")
    normalized[invariant_key] = list(invariants)
    normalized.setdefault("additional_properties", False)
    return normalized


def build_capability_envelope(
    *,
    identity: str,
    version: str,
    source_repository: str,
    source_revision: str,
    intention: str,
    input_contract: Mapping[str, Any],
    output_contract: Mapping[str, Any],
    invariants: Sequence[Any],
    dependencies: Sequence[Any],
    executable_artifacts: Sequence[Mapping[str, Any]],
    verification_evidence: Mapping[str, Any],
    resource_requirements: Mapping[str, Any],
    compatibility: Mapping[str, Any],
    provenance: Mapping[str, Any],
) -> dict[str, Any]:
    """Construct a zero-float, cross-repository typed capability envelope."""
    if isinstance(intention, Mapping):
        intention = " ".join(
            part for part in (
                str(intention.get("goal", "")).strip(),
                f"Domain: {intention['domain']}." if intention.get("domain") else "",
                f"Operations: {', '.join(intention['operations'])}." if isinstance(intention.get("operations"), list) and intention["operations"] else "",
                f"Tags: {', '.join(intention['tags'])}." if isinstance(intention.get("tags"), list) and intention["tags"] else "",
            ) if part
        )
    if not isinstance(intention, str) or not intention.strip():
        raise AdaptiveSynthesisError("capability intention must be a non-empty string")

    normalized_invariants: list[str] = []
    for item in invariants:
        if isinstance(item, str) and item:
            normalized_invariants.append(item)
        elif isinstance(item, Mapping):
            token = item.get("id", item.get("name", item.get("invariant")))
            if isinstance(token, str) and token:
                normalized_invariants.append(token)
            else:
                raise AdaptiveSynthesisError("structured invariant requires a non-empty id or name")
        else:
            raise AdaptiveSynthesisError("capability invariants must be strings or identified invariant objects")
    if not normalized_invariants or len(set(normalized_invariants)) != len(normalized_invariants):
        raise AdaptiveSynthesisError("capability invariants must be non-empty and unique")

    input_abi = _normalize_capability_contract(input_contract, output=False)
    output_abi = _normalize_capability_contract(output_contract, output=True)

    evidence = _zero_float_wire(dict(verification_evidence))
    evidence["status"] = str(evidence.get("status", "VERIFIED")).upper()
    if evidence["status"] != "VERIFIED":
        raise AdaptiveSynthesisError("only VERIFIED evidence can be exported")
    evidence.setdefault("verifier", "independent adaptive-interpreter verifier")
    evidence.setdefault("passed", True)
    evidence.setdefault("failed_count", 0)
    evidence.setdefault("checks_passed", 1)
    evidence.setdefault("test_vectors", ["adaptive-interpreter-independent-holdout"])
    if not isinstance(evidence["test_vectors"], list) or not evidence["test_vectors"]:
        raise AdaptiveSynthesisError("verification evidence requires non-empty test_vectors")

    artifacts = [copy.deepcopy(dict(artifact)) for artifact in executable_artifacts]
    if not artifacts:
        raise AdaptiveSynthesisError("capability export requires executable artifacts")
    previous_model_digest = evidence.get("evidence_sha256")
    record = evidence.get("evidence_record")
    if not isinstance(record, Mapping):
        record = {
            "identity": identity,
            "source_repository": source_repository,
            "source_revision": source_revision,
            "artifact_sha256s": [artifact.get("sha256", "") for artifact in artifacts],
            "test_vectors": list(evidence["test_vectors"]),
            "verifier": evidence["verifier"],
        }
        if isinstance(previous_model_digest, str) and re.fullmatch(r"[0-9a-f]{64}", previous_model_digest):
            record["model_evidence_sha256"] = previous_model_digest
    else:
        record = _zero_float_wire(dict(record))
    record = _zero_float_wire(dict(record))
    evidence_digest = hashlib.sha256(
        json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    ).hexdigest()
    evidence["evidence_record"] = record
    evidence["evidence_digest"] = evidence_digest
    evidence["evidence_sha256"] = evidence_digest

    resources = dict(resource_requirements)
    resources.setdefault("max_memory_bytes", 64 * 1024 * 1024)
    memory_bytes = resources.get("max_memory_bytes")
    if type(memory_bytes) is not int or memory_bytes <= 0:
        raise AdaptiveSynthesisError("max_memory_bytes must be a positive integer")
    resources.setdefault("max_memory_mb", max(1, (memory_bytes + (1024 * 1024 - 1)) // (1024 * 1024)))
    resources.setdefault("max_wall_seconds", 30)
    wall_seconds = resources.get("max_wall_seconds")
    if type(wall_seconds) is not int or wall_seconds <= 0:
        raise AdaptiveSynthesisError("max_wall_seconds must be a positive integer")
    resources.setdefault("max_time_ms", wall_seconds * 1000)
    resources.setdefault("max_bytes_transferred", 1)
    if type(resources["max_bytes_transferred"]) is not int or resources["max_bytes_transferred"] <= 0:
        raise AdaptiveSynthesisError("max_bytes_transferred must be a positive integer")
    resources.setdefault("network_required", resources.get("network_policy", "none") != "none")
    resources.setdefault("external_packages", [])
    resources.setdefault("requires_native_rust", False)
    resources.setdefault("requires_gpu", False)
    resources.setdefault("deterministic", True)

    compat = dict(compatibility)
    compat.setdefault("envelope_schema", CAPABILITY_ENVELOPE_SCHEMA)
    compat.setdefault("protocol_version", CAPABILITY_ENVELOPE_SCHEMA)
    compat.setdefault("python", ">=3.11,<3.14")
    compat.setdefault("python_min", "3.11")
    compat.setdefault("platforms", ["linux", "windows", "darwin"])
    compat.setdefault("zero_float_wire", False)

    prov = dict(provenance)
    prov.pop("envelope_sha256", None)
    prov.setdefault("author", "Kier73")
    prov.setdefault("producer", source_repository)
    prov.setdefault("created_by", "Kier73 capability mesh")
    prov.setdefault("created_at", datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    prov.setdefault("lineage_kind", "atomic_peer")
    prov.setdefault("parent_capabilities", [])
    prov.setdefault("supersedes", None)
    prov.setdefault("digest_algorithm", "sha256")
    prov.setdefault("source_repository", source_repository)
    prov.setdefault("source_revision", source_revision)

    envelope: dict[str, Any] = {
        "schema": CAPABILITY_ENVELOPE_SCHEMA,
        "identity": identity,
        "version": version,
        "source_repository": source_repository,
        "source_revision": source_revision,
        "intention": intention,
        "input_contract": input_abi,
        "output_contract": output_abi,
        "invariants": normalized_invariants,
        "dependencies": copy.deepcopy(list(dependencies)),
        "executable_artifacts": artifacts,
        "verification_evidence": evidence,
        "resource_requirements": resources,
        "compatibility": compat,
        "provenance": prov,
    }
    if _contains_wire_float(envelope):
        raise AdaptiveSynthesisError("capability envelope must not contain binary floating-point values")
    envelope["provenance"]["envelope_sha256"] = compute_capability_envelope_sha256(envelope)
    validate_capability_envelope(envelope)
    return envelope


def validate_capability_envelope(
    envelope: Mapping[str, Any],
    *,
    repo_root: str | Path | None = None,
) -> dict[str, Any]:
    """Fail-closed validation of all 14 required fields, digest, and artifact hashes."""
    if not isinstance(envelope, Mapping):
        raise AdaptiveSynthesisError("capability envelope must be a JSON object")
    if _contains_wire_float(envelope):
        raise AdaptiveSynthesisError("capability envelope must not contain binary floating-point values")
    if envelope.get("schema") != CAPABILITY_ENVELOPE_SCHEMA:
        raise AdaptiveSynthesisError(f"unsupported capability schema: {envelope.get('schema')!r}")

    expected_keys = set(REQUIRED_CAPABILITY_FIELDS) | {"schema"}
    missing = [f for f in REQUIRED_CAPABILITY_FIELDS if f not in envelope]
    if missing:
        raise AdaptiveSynthesisError(f"missing required capability envelope fields: {missing}")
    extra = sorted(set(envelope) - expected_keys)
    if extra:
        raise AdaptiveSynthesisError(f"unexpected top-level capability envelope fields: {extra}")

    for field_name in ("identity", "version", "source_repository", "source_revision", "intention"):
        val = envelope[field_name]
        if not isinstance(val, str) or not val.strip():
            raise AdaptiveSynthesisError(f"field {field_name!r} must be a non-empty string")
    if not _SEMVER_RE.fullmatch(envelope["version"]):
        raise AdaptiveSynthesisError(
            f"field 'version' must be strict SemVer MAJOR.MINOR.PATCH, got {envelope['version']!r}"
        )

    for map_field in (
        "input_contract",
        "output_contract",
        "verification_evidence",
        "resource_requirements",
        "compatibility",
        "provenance",
    ):
        if not isinstance(envelope[map_field], Mapping) or not envelope[map_field]:
            raise AdaptiveSynthesisError(f"field {map_field!r} must be a non-empty mapping")

    if (
        not isinstance(envelope["invariants"], list)
        or not envelope["invariants"]
        or any(not isinstance(item, str) or not item for item in envelope["invariants"])
    ):
        raise AdaptiveSynthesisError("field 'invariants' must be a non-empty list of strings")

    for contract_name, field_name, invariant_name in (
        ("input_contract", "required_fields", "required_invariants"),
        ("output_contract", "provided_fields", "guaranteed_invariants"),
    ):
        contract = envelope[contract_name]
        if contract.get("schema") != "vl.contract.v1" or contract.get("media_type") != "application/json":
            raise AdaptiveSynthesisError(f"{contract_name} must use the shared vl.contract.v1 JSON ABI")
        fields = contract.get(field_name)
        field_types = contract.get("field_types")
        contract_invariants = contract.get(invariant_name)
        if not isinstance(fields, list) or not fields or not isinstance(field_types, Mapping):
            raise AdaptiveSynthesisError(f"{contract_name} requires typed {field_name}")
        if any(name not in field_types for name in fields):
            raise AdaptiveSynthesisError(f"{contract_name} field_types must cover every {field_name} entry")
        if any(value not in {"int", "str", "bool", "list", "dict", "any"} for value in field_types.values()):
            raise AdaptiveSynthesisError(f"{contract_name} contains an unsupported field type")
        if not isinstance(contract_invariants, list) or any(not isinstance(item, str) for item in contract_invariants):
            raise AdaptiveSynthesisError(f"{contract_name}.{invariant_name} must be a list of strings")
    deps = envelope["dependencies"]
    if not isinstance(deps, list):
        raise AdaptiveSynthesisError("field 'dependencies' must be a list")
    for idx, dep in enumerate(deps):
        if (
            not isinstance(dep, Mapping)
            or not isinstance(dep.get("identity"), str)
            or not dep["identity"].strip()
            or not isinstance(dep.get("version_constraint"), str)
            or not dep["version_constraint"].strip()
        ):
            raise AdaptiveSynthesisError(
                f"dependencies[{idx}] must have non-empty 'identity' and 'version_constraint'"
            )
    artifacts = envelope["executable_artifacts"]
    if not isinstance(artifacts, list) or not artifacts:
        raise AdaptiveSynthesisError("field 'executable_artifacts' must be a non-empty list")

    for idx, art in enumerate(artifacts):
        if not isinstance(art, Mapping):
            raise AdaptiveSynthesisError(f"executable_artifacts[{idx}] must be a mapping")
        art_id = art.get("id", art.get("name"))
        art_path = art.get("path")
        art_sha = art.get("sha256")
        art_kind = art.get("kind")
        art_entry = art.get("entrypoint")
        if not isinstance(art_id, str) or not art_id.strip():
            raise AdaptiveSynthesisError(f"executable_artifacts[{idx}] requires non-empty 'id' or 'name'")
        if not isinstance(art_path, str) or not art_path.strip():
            raise AdaptiveSynthesisError(f"executable_artifacts[{idx}].path must be non-empty")
        norm_path = art_path.replace("\\", "/")
        if (
            Path(art_path).is_absolute()
            or norm_path.startswith("/")
            or re.match(r"^[A-Za-z]:", norm_path)
            or ".." in norm_path.split("/")
        ):
            raise AdaptiveSynthesisError(f"executable_artifacts[{idx}].path must be repo-relative")
        if not isinstance(art_sha, str) or not _SHA256_RE.fullmatch(art_sha):
            raise AdaptiveSynthesisError(f"executable_artifacts[{idx}].sha256 must be lowercase sha256")
        if not isinstance(art_kind, str) or art_kind not in VALID_ARTIFACT_KINDS:
            raise AdaptiveSynthesisError(
                f"executable_artifacts[{idx}].kind must be in {sorted(VALID_ARTIFACT_KINDS)}"
            )
        if not isinstance(art_entry, str) or not art_entry.strip():
            raise AdaptiveSynthesisError(f"executable_artifacts[{idx}].entrypoint must be non-empty")
        if repo_root is not None:
            resolved = Path(repo_root) / art_path
            if not resolved.is_file():
                raise AdaptiveSynthesisError(f"artifact path does not exist: {art_path!r}")
            actual_sha, actual_size = file_sha256(resolved)
            if actual_sha != art_sha:
                raise AdaptiveSynthesisError(
                    f"artifact digest mismatch for {art_path!r}: expected {art_sha}, got {actual_sha}"
                )
            if "size_bytes" in art and art["size_bytes"] != actual_size:
                raise AdaptiveSynthesisError(
                    f"artifact size mismatch for {art_path!r}: expected {art['size_bytes']}, got {actual_size}"
                )

    claimed_sha = envelope["provenance"].get("envelope_sha256")
    if not isinstance(claimed_sha, str) or not _SHA256_RE.fullmatch(claimed_sha):
        raise AdaptiveSynthesisError("provenance.envelope_sha256 must be a lowercase sha256 hex digest")
    computed_sha = compute_capability_envelope_sha256(envelope)
    if claimed_sha != computed_sha:
        raise AdaptiveSynthesisError(
            f"envelope_sha256 mismatch: claimed {claimed_sha}, computed {computed_sha}"
        )

    return {
        "valid": True,
        "identity": envelope["identity"],
        "version": envelope["version"],
        "envelope_sha256": computed_sha,
        "artifact_count": len(artifacts),
    }


# ---------------------------------------------------------------------------
# 7. Adaptive Interpreter-Generation Engine (Stages 1 -> 4)
# ---------------------------------------------------------------------------


class AdaptiveInterpreterGenerator:
    """Closed-loop observation-to-executable-interpreter synthesis engine.

    Supports unfamiliar black-box systems across three structural families:
      - `discrete_alphabet`: Active L* + Rivest-Schapire counterexample splitting.
      - `register_isa`: Counterexample-guided symbolic 8-bit ALU rule narrowing.
      - `byte_stream`: Algebraic modulus discovery + window/phase/sync-guard ladder.
    """

    def __init__(self, *, version: str = "1.0.0") -> None:
        self.version = version

    def synthesize(
        self,
        oracle: BlackBoxOracle,
        *,
        holdout_seed: int = 20261229,
        validation_seed: int = 90919293,
        max_iterations: int = 24,
        holdout_count: int = 64,
        validation_count: int = 80,
    ) -> SynthesisReport:
        if not isinstance(oracle, BlackBoxOracle):
            raise AdaptiveSynthesisError("oracle must be a BlackBoxOracle instance")
        if max_iterations < 1:
            raise AdaptiveSynthesisError("max_iterations must be >= 1")
        spec = oracle.interface_spec()
        if spec.kind == "discrete_alphabet":
            return self._synthesize_mealy(
                oracle,
                holdout_seed=holdout_seed,
                validation_seed=validation_seed,
                max_iterations=max_iterations,
                holdout_count=holdout_count,
                validation_count=validation_count,
            )
        if spec.kind == "register_isa":
            return self._synthesize_register_isa(
                oracle,
                holdout_seed=holdout_seed,
                validation_seed=validation_seed,
                max_iterations=max_iterations,
                holdout_count=holdout_count,
                validation_count=validation_count,
            )
        if spec.kind == "byte_stream":
            return self._synthesize_modular_stream(
                oracle,
                holdout_seed=holdout_seed,
                validation_seed=validation_seed,
                max_iterations=max_iterations,
                holdout_count=holdout_count,
                validation_count=validation_count,
            )
        raise AdaptiveSynthesisError(f"unsupported oracle kind: {spec.kind!r}")

    # -----------------------------------------------------------------------
    # Family A: Active L* / Rivest-Schapire Mealy Quotient Synthesis
    # -----------------------------------------------------------------------

    def _synthesize_mealy(
        self,
        oracle: BlackBoxOracle,
        *,
        holdout_seed: int,
        validation_seed: int,
        max_iterations: int,
        holdout_count: int,
        validation_count: int,
    ) -> SynthesisReport:
        spec = oracle.interface_spec()
        alphabet = spec.alphabet
        q0_before = oracle.query_count

        # Cached black-box sequence runner (prevents redundant queries while
        # strictly invoking only oracle.run_sequence).
        seq_cache: dict[tuple[str, ...], tuple[Any, ...]] = {}

        def query_seq(seq: tuple[str, ...]) -> tuple[Any, ...]:
            if seq in seq_cache:
                return seq_cache[seq]
            outs = oracle.run_sequence(seq)
            for k in range(1, len(seq) + 1):
                seq_cache[seq[:k]] = outs[:k]
            return outs

        def query_last(prefix: tuple[str, ...], suffix: tuple[str, ...]) -> Any:
            return query_seq(prefix + suffix)[-1]

        # Stage 1: Inspect & partition boundaries (determinism + statefulness)
        init_obs = oracle.reset()
        det_word = tuple(alphabet[i % len(alphabet)] for i in range(min(8, max(4, len(alphabet) + 2))))
        det_a = oracle.run_sequence(det_word)
        det_b = oracle.run_sequence(det_word)
        if det_a != det_b:
            raise AdaptiveSynthesisError("oracle failed determinism replay check")
        seq_cache[det_word] = det_a

        observed_outputs: list[Any] = list(det_a)
        single_responses = {}
        for sym in alphabet:
            out = query_last((), (sym,))
            single_responses[sym] = out
            observed_outputs.append(out)

        # Check whether multi-step responses differ from 1-step response (statefulness)
        stateful = False
        for sym1 in alphabet:
            for sym2 in alphabet:
                out2 = query_last((sym1,), (sym2,))
                observed_outputs.append(out2)
                if out2 != single_responses[sym2]:
                    stateful = True
        if not stateful:
            for sym in alphabet:
                for depth in (3, 4):
                    out_d = query_last((sym,) * (depth - 1), (sym,))
                    observed_outputs.append(out_d)
                    if out_d != single_responses[sym]:
                        stateful = True
                        break
                if stateful:
                    break
        unique_outputs = sorted({canonical_bytes(x).decode("utf-8") for x in observed_outputs})

        candidate_invariants = [
            "deterministic_replay",
            f"finite_input_alphabet(size={len(alphabet)})",
            f"observed_output_domain(size={len(unique_outputs)})",
        ]
        if stateful:
            candidate_invariants.append("history_dependent_transitions")

        boundary = BoundaryProfile(
            system_id=oracle.system_id,
            interface_kind=spec.kind,
            determinism_verified=True,
            stateful_verified=stateful,
            initial_observation=init_obs,
            observed_output_summary={
                "single_step_responses": single_responses,
                "distinct_observed_outputs": len(unique_outputs),
            },
            candidate_invariants=tuple(candidate_invariants),
            probe_queries=oracle.query_count - q0_before,
        )

        # Stage 2: Coarse initial observation table (S = {()}, E = 1-step suffixes)
        prefixes: list[tuple[str, ...]] = [()]
        suffixes: list[tuple[str, ...]] = [(a,) for a in alphabet]

        def row_signature(u: tuple[str, ...]) -> tuple[bytes, ...]:
            return tuple(canonical_bytes(query_last(u, e)) for e in suffixes)

        def close_and_make_consistent() -> None:
            while True:
                # Closure
                existing = {row_signature(s) for s in prefixes}
                added = False
                for s in list(prefixes):
                    for a in alphabet:
                        sa = s + (a,)
                        sig = row_signature(sa)
                        if sig not in existing:
                            prefixes.append(sa)
                            existing.add(sig)
                            added = True
                            break
                    if added:
                        break
                if added:
                    continue
                # Consistency check (defensive even with Rivest-Schapire)
                inconsistent = False
                for i, s1 in enumerate(prefixes):
                    for s2 in prefixes[i + 1:]:
                        if row_signature(s1) == row_signature(s2):
                            for a in alphabet:
                                if row_signature(s1 + (a,)) != row_signature(s2 + (a,)):
                                    for e in suffixes:
                                        if canonical_bytes(query_last(s1 + (a,), e)) != canonical_bytes(query_last(s2 + (a,), e)):
                                            new_e = (a,) + e
                                            if new_e not in suffixes:
                                                suffixes.append(new_e)
                                                inconsistent = True
                                                break
                                if inconsistent:
                                    break
                        if inconsistent:
                            break
                    if inconsistent:
                        break
                if not inconsistent:
                    break

        def build_mealy_interpreter(invariants_list: list[str]) -> tuple[SynthesizedInterpreter, dict[str, tuple[str, ...]]]:
            close_and_make_consistent()
            sig_to_state: dict[tuple[bytes, ...], str] = {}
            state_to_prefix: dict[str, tuple[str, ...]] = {}
            ordered_states: list[str] = []
            for s in prefixes:
                sig = row_signature(s)
                if sig not in sig_to_state:
                    sid = f"q{len(ordered_states)}"
                    sig_to_state[sig] = sid
                    state_to_prefix[sid] = s
                    ordered_states.append(sid)

            transitions: dict[str, dict[str, dict[str, Any]]] = {}
            for sid in ordered_states:
                rep = state_to_prefix[sid]
                row_map: dict[str, dict[str, Any]] = {}
                for a in alphabet:
                    nxt_sig = row_signature(rep + (a,))
                    nxt_state = sig_to_state[nxt_sig]
                    out_val = query_last(rep, (a,))
                    row_map[a] = {"next_state": nxt_state, "output": out_val}
                transitions[sid] = row_map

            all_model_outputs = sorted({
                canonical_bytes(transitions[st][a]["output"]).decode("utf-8")
                for st in ordered_states
                for a in alphabet
            })
            refined_invs = list(dict.fromkeys(invariants_list + [
                f"minimal_quotient_states(count={len(ordered_states)})",
                f"distinguishing_suffix_basis(size={len(suffixes)})",
                f"closed_output_alphabet(size={len(all_model_outputs)})",
            ]))
            interp = SynthesizedInterpreter.create(
                system_id=oracle.system_id,
                version=self.version,
                model_kind="mealy_transducer",
                interface=spec,
                model_spec={
                    "states": ordered_states,
                    "initial_state": ordered_states[0],
                    "alphabet": list(alphabet),
                    "transitions": transitions,
                },
                invariants=refined_invs,
            )
            return interp, state_to_prefix

        def generate_mealy_holdout(
            rng: random.Random,
            access_prefixes: Sequence[tuple[str, ...]],
            count: int,
        ) -> list[tuple[str, ...]]:
            """Generate unseen holdout sequences: fresh random walks + cover-guided random extensions."""
            seqs: list[tuple[str, ...]] = []
            seen: set[tuple[str, ...]] = set()
            # Half pure fresh random sequences from initial state
            pure_target = count // 2
            while len(seqs) < pure_target:
                length = rng.randint(5, 22)
                w = tuple(rng.choice(alphabet) for _ in range(length))
                if w not in seen:
                    seen.add(w)
                    seqs.append(w)
            # Half state-cover access prefix + fresh random suffix (W-method exploration)
            attempts = 0
            while len(seqs) < count and attempts < count * 10:
                attempts += 1
                base = rng.choice(access_prefixes)
                tail_len = rng.randint(2, 10)
                w = base + tuple(rng.choice(alphabet) for _ in range(tail_len))
                if w not in seen:
                    seen.add(w)
                    seqs.append(w)
            return seqs

        def evaluate_mealy_suite(
            interp: SynthesizedInterpreter,
            suite: Sequence[tuple[str, ...]],
            iteration: int,
        ) -> tuple[float, float, int, DiscrepancyWitness | None]:
            seq_exact = 0
            step_exact = 0
            total_steps = 0
            witness: DiscrepancyWitness | None = None
            for w in suite:
                pred, _ = interp.run(w)
                obs = oracle.run_sequence(w)
                total_steps += len(w)
                first_bad = None
                for idx, (p_val, o_val) in enumerate(zip(pred, obs)):
                    if p_val == o_val:
                        step_exact += 1
                    elif first_bad is None:
                        first_bad = idx
                if first_bad is None:
                    seq_exact += 1
                elif witness is None:
                    witness = DiscrepancyWitness(
                        iteration=iteration,
                        sequence=w,
                        mismatch_index=first_bad,
                        predicted_output=pred[first_bad],
                        observed_output=obs[first_bad],
                    )
            seq_acc = seq_exact / len(suite) if suite else 1.0
            step_acc = step_exact / total_steps if total_steps else 1.0
            return seq_acc, step_acc, total_steps, witness

        def rivest_schapire_suffix(
            interp: SynthesizedInterpreter,
            state_to_prefix: Mapping[str, tuple[str, ...]],
            witness: DiscrepancyWitness,
        ) -> tuple[str, ...]:
            """Extract an exact distinguishing suffix in O(log m) oracle queries."""
            w = witness.sequence[: witness.mismatch_index + 1]
            m = len(w)
            # Trace states visited by current hypothesis along w
            st = interp.initial_state()
            visited_states = [st["state"]]
            for sym in w[:-1]:
                st, _ = interp.step(st, sym)
                visited_states.append(st["state"])

            def alpha(i: int) -> Any:
                rep = state_to_prefix[visited_states[i]]
                return query_last(rep, w[i:])

            lo = 0
            hi = m - 1
            val_lo = alpha(lo)
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if alpha(mid) == val_lo:
                    lo = mid
                else:
                    hi = mid
            return tuple(w[lo + 1:])

        holdout_rng = random.Random(holdout_seed)
        trajectory: list[RefinementStep] = []
        converged = False
        final_interp, state_to_prefix = build_mealy_interpreter(candidate_invariants)
        last_seq_acc = 0.0

        for iteration in range(max_iterations):
            access_list = tuple(state_to_prefix.values())
            suite = generate_mealy_holdout(holdout_rng, access_list, holdout_count)
            seq_acc, step_acc, total_steps, witness = evaluate_mealy_suite(
                final_interp, suite, iteration
            )
            last_seq_acc = seq_acc

            if witness is None:
                trajectory.append(
                    RefinementStep(
                        iteration=iteration,
                        model_kind=final_interp.model_kind,
                        model_complexity=final_interp.complexity_metric(),
                        holdout_sequences=len(suite),
                        holdout_steps=total_steps,
                        holdout_sequence_accuracy=seq_acc,
                        holdout_step_accuracy=step_acc,
                        counterexample=None,
                        refinement_action="converged_exact_on_holdout",
                        invariants=final_interp.invariants,
                        interpreter_digest=final_interp.interpreter_digest,
                    )
                )
                converged = True
                break

            distinguishing = rivest_schapire_suffix(final_interp, state_to_prefix, witness)
            enriched_witness = DiscrepancyWitness(
                iteration=witness.iteration,
                sequence=witness.sequence,
                mismatch_index=witness.mismatch_index,
                predicted_output=witness.predicted_output,
                observed_output=witness.observed_output,
                distinguishing_suffix=distinguishing,
            )
            if distinguishing not in suffixes:
                suffixes.append(distinguishing)
            else:
                # Defensive fallback: add full failing prefix suffixes
                for k in range(1, witness.mismatch_index + 1):
                    cand = tuple(witness.sequence[k : witness.mismatch_index + 1])
                    if cand not in suffixes:
                        suffixes.append(cand)
                        break

            prev_states = len(final_interp.model_spec["states"])
            next_interp, next_s2p = build_mealy_interpreter(candidate_invariants)
            new_states = len(next_interp.model_spec["states"])
            trajectory.append(
                RefinementStep(
                    iteration=iteration,
                    model_kind=final_interp.model_kind,
                    model_complexity=final_interp.complexity_metric(),
                    holdout_sequences=len(suite),
                    holdout_steps=total_steps,
                    holdout_sequence_accuracy=seq_acc,
                    holdout_step_accuracy=step_acc,
                    counterexample=enriched_witness,
                    refinement_action=(
                        f"rivest_schapire_split(suffix={list(distinguishing)}, "
                        f"states={prev_states}->{new_states})"
                    ),
                    invariants=final_interp.invariants,
                    interpreter_digest=final_interp.interpreter_digest,
                )
            )
            final_interp, state_to_prefix = next_interp, next_s2p

        # Final completely disjoint validation suite
        val_rng = random.Random(validation_seed)
        val_suite = generate_mealy_holdout(val_rng, tuple(state_to_prefix.values()), validation_count)
        val_seq_acc, _, _, val_witness = evaluate_mealy_suite(final_interp, val_suite, len(trajectory))
        if val_witness is not None:
            converged = False

        return SynthesisReport(
            system_id=oracle.system_id,
            boundary_profile=boundary,
            trajectory=tuple(trajectory),
            final_interpreter=final_interp,
            final_holdout_accuracy=last_seq_acc,
            independent_validation_accuracy=val_seq_acc,
            independent_validation_sequences=len(val_suite),
            oracle_queries=oracle.query_count,
            oracle_resets=oracle.reset_count,
            converged=converged,
        )

    # -----------------------------------------------------------------------
    # Family B: Unknown 8-Bit Register-ALU Mini-ISA Synthesis
    # -----------------------------------------------------------------------

    def _synthesize_register_isa(
        self,
        oracle: BlackBoxOracle,
        *,
        holdout_seed: int,
        validation_seed: int,
        max_iterations: int,
        holdout_count: int,
        validation_count: int,
    ) -> SynthesisReport:
        spec = oracle.interface_spec()
        opcodes = spec.opcodes
        regs = spec.registers
        flags = spec.flags
        q0_before = oracle.query_count

        # Stage 1: Inspect & partition boundaries
        init_state = oracle.reset()
        if not isinstance(init_state, Mapping) or "registers" not in init_state or "flags" not in init_state:
            raise AdaptiveSynthesisError("register_isa oracle must emit {'registers': ..., 'flags': ...}")

        # Determinism replay probe
        probe_prog = [
            {"op": opcodes[i % len(opcodes)], "dst": regs[i % len(regs)], "src": regs[(i + 1) % len(regs)], "imm": (i * 17 + 5) & 0xFF}
            for i in range(min(6, len(opcodes)))
        ]
        det_a = oracle.run_sequence(probe_prog)
        det_b = oracle.run_sequence(probe_prog)
        if det_a != det_b:
            raise AdaptiveSynthesisError("register_isa oracle failed determinism check")

        # Initial low-value probe discovery (strictly from reset, small values < 16, C=0, MSB=0!)
        # Step 1a: probe each opcode from reset with small immediate to find any loader-like op
        evidence_by_op: dict[str, list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]]] = {
            op: [] for op in opcodes
        }
        loader_op: str | None = None
        for op in opcodes:
            pre = oracle.reset()
            instr = {"op": op, "dst": regs[0], "src": regs[min(1, len(regs) - 1)], "imm": 5}
            post = oracle.step(instr)
            evidence_by_op[op].append((pre, instr, post))
            if post["registers"][regs[0]] == 5 and loader_op is None:
                # Confirm it really tracks imm (not a fixed constant 5)
                pre2 = oracle.reset()
                instr2 = {"op": op, "dst": regs[0], "src": regs[min(1, len(regs) - 1)], "imm": 9}
                post2 = oracle.step(instr2)
                evidence_by_op[op].append((pre2, instr2, post2))
                if post2["registers"][regs[0]] == 9:
                    loader_op = op

        # Step 1b: if a loader opcode was discovered, probe each opcode once on a small
        # non-overflowing, MSB=0, Z=0, C=0 state (e.g. R0=6, R1=3, R2=2)
        stateful = False
        if loader_op is not None and len(regs) >= 2:
            small_vals = [6, 3, 2, 1]
            for op in opcodes:
                oracle.reset()
                cur = init_state
                for r_idx, r_name in enumerate(regs):
                    cur = oracle.step(
                        {"op": loader_op, "dst": r_name, "src": regs[0], "imm": small_vals[r_idx % len(small_vals)]}
                    )
                instr = {"op": op, "dst": regs[0], "src": regs[1], "imm": 4}
                post = oracle.step(instr)
                evidence_by_op[op].append((cur, instr, post))
                if post != cur:
                    stateful = True
        else:
            stateful = any(st != init_state for st in det_a)

        all_obs_regs = [
            v
            for evs in evidence_by_op.values()
            for _, _, st in evs
            for v in st["registers"].values()
        ]
        all_obs_flags = [
            v
            for evs in evidence_by_op.values()
            for _, _, st in evs
            for v in st["flags"].values()
        ]
        candidate_invariants = [
            "deterministic_isa_transitions",
            f"registers_8bit_domain(count={len(regs)}, range=0..255)",
            f"flags_binary_domain(names={list(flags)}, values=0..1)",
            f"unknown_opcode_alphabet(count={len(opcodes)})",
        ]

        boundary = BoundaryProfile(
            system_id=oracle.system_id,
            interface_kind=spec.kind,
            determinism_verified=True,
            stateful_verified=stateful,
            initial_observation=init_state,
            observed_output_summary={
                "discovered_loader_opcode": loader_op,
                "observed_reg_bounds": [min(all_obs_regs, default=0), max(all_obs_regs, default=0)],
                "observed_flag_values": sorted(set(all_obs_flags)),
            },
            candidate_invariants=tuple(candidate_invariants),
            probe_queries=oracle.query_count - q0_before,
        )

        # Ordered Occam hypothesis space per opcode
        ranked_candidates: list[tuple[tuple[int, int, str, str], str, str]] = sorted(
            (
                (op_rank, flag_rank, op_name, flag_mode),
                op_name,
                flag_mode,
            )
            for op_rank, op_name in ISA_OP_LIBRARY
            for flag_rank, flag_mode in ISA_FLAG_MODES
        )

        def surviving_rules(op: str) -> list[tuple[str, str]]:
            evs = evidence_by_op[op]
            survivors: list[tuple[str, str]] = []
            for _, op_kind, flag_mode in ranked_candidates:
                ok = True
                for pre, instr, post in evs:
                    pred = apply_isa_micro_op(
                        pre,
                        op_kind=op_kind,
                        flag_mode=flag_mode,
                        dst=instr["dst"],
                        src=instr["src"],
                        imm=instr["imm"],
                    )
                    if pred != post:
                        ok = False
                        break
                if ok:
                    survivors.append((op_kind, flag_mode))
            if not survivors:
                raise AdaptiveSynthesisError(f"no symbolic ALU rule matches observed evidence for {op!r}")
            return survivors

        def build_isa_interpreter() -> tuple[SynthesizedInterpreter, dict[str, int]]:
            opcode_rules: dict[str, dict[str, str]] = {}
            ambiguity: dict[str, int] = {}
            for op in opcodes:
                surv = surviving_rules(op)
                op_kind, flag_mode = surv[0]
                opcode_rules[op] = {"op_kind": op_kind, "flag_mode": flag_mode}
                ambiguity[op] = len(surv)
            invs = list(candidate_invariants) + [
                f"remaining_hypothesis_space(total={sum(ambiguity.values())})",
                f"uniquely_identified_opcodes(count={sum(1 for c in ambiguity.values() if c == 1)}/{len(opcodes)})",
            ]
            interp = SynthesizedInterpreter.create(
                system_id=oracle.system_id,
                version=self.version,
                model_kind="register_isa",
                interface=spec,
                model_spec={
                    "registers": list(regs),
                    "flags": list(flags),
                    "initial_state": init_state,
                    "opcode_rules": opcode_rules,
                },
                invariants=invs,
            )
            return interp, ambiguity

        def generate_isa_programs(rng: random.Random, count: int) -> list[tuple[dict[str, Any], ...]]:
            programs: list[tuple[dict[str, Any], ...]] = []
            for _ in range(count):
                length = rng.randint(6, 14)
                prog: list[dict[str, Any]] = []
                for step_i in range(length):
                    # Bias early instructions slightly toward loader if discovered so registers
                    # get populated with diverse 8-bit values (including MSB=1 and edge bytes).
                    if step_i < 2 and loader_op is not None and rng.random() < 0.65:
                        op = loader_op
                    else:
                        op = rng.choice(opcodes)
                    dst = rng.choice(regs)
                    src = rng.choice(regs)
                    if rng.random() < 0.25:
                        imm = rng.choice([0, 1, 127, 128, 254, 255])
                    else:
                        imm = rng.randint(0, 255)
                    prog.append({"op": op, "dst": dst, "src": src, "imm": imm})
                programs.append(tuple(prog))
            return programs

        def evaluate_isa_suite(
            interp: SynthesizedInterpreter,
            suite: Sequence[tuple[dict[str, Any], ...]],
            iteration: int,
        ) -> tuple[float, float, int, DiscrepancyWitness | None, tuple[dict[str, Any], dict[str, Any], dict[str, Any]] | None]:
            prog_exact = 0
            step_exact = 0
            total_steps = 0
            witness: DiscrepancyWitness | None = None
            witness_transition: tuple[dict[str, Any], dict[str, Any], dict[str, Any]] | None = None

            for prog in suite:
                pred_trace, _ = interp.run(prog)
                obs_trace = oracle.run_sequence(prog)
                total_steps += len(prog)
                first_bad = None
                for idx, (p_st, o_st) in enumerate(zip(pred_trace, obs_trace)):
                    if p_st == o_st:
                        step_exact += 1
                    elif first_bad is None:
                        first_bad = idx
                if first_bad is None:
                    prog_exact += 1
                elif witness is None:
                    pre_st = init_state if first_bad == 0 else obs_trace[first_bad - 1]
                    failing_instr = prog[first_bad]
                    witness = DiscrepancyWitness(
                        iteration=iteration,
                        sequence=prog,
                        mismatch_index=first_bad,
                        predicted_output=pred_trace[first_bad],
                        observed_output=obs_trace[first_bad],
                        context={
                            "failing_opcode": failing_instr["op"],
                            "pre_state": pre_st,
                            "instruction": failing_instr,
                        },
                    )
                    witness_transition = (pre_st, failing_instr, obs_trace[first_bad])

            prog_acc = prog_exact / len(suite) if suite else 1.0
            step_acc = step_exact / total_steps if total_steps else 1.0
            return prog_acc, step_acc, total_steps, witness, witness_transition

        holdout_rng = random.Random(holdout_seed)
        trajectory: list[RefinementStep] = []
        converged = False
        final_interp, ambiguity = build_isa_interpreter()
        last_prog_acc = 0.0

        for iteration in range(max_iterations):
            suite = generate_isa_programs(holdout_rng, holdout_count)
            prog_acc, step_acc, total_steps, witness, transition = evaluate_isa_suite(
                final_interp, suite, iteration
            )
            last_prog_acc = prog_acc

            if witness is None:
                trajectory.append(
                    RefinementStep(
                        iteration=iteration,
                        model_kind=final_interp.model_kind,
                        model_complexity={
                            **final_interp.complexity_metric(),
                            "remaining_candidates": sum(ambiguity.values()),
                        },
                        holdout_sequences=len(suite),
                        holdout_steps=total_steps,
                        holdout_sequence_accuracy=prog_acc,
                        holdout_step_accuracy=step_acc,
                        counterexample=None,
                        refinement_action="converged_exact_on_holdout",
                        invariants=final_interp.invariants,
                        interpreter_digest=final_interp.interpreter_digest,
                    )
                )
                converged = True
                break

            assert transition is not None
            pre_st, failing_instr, obs_post = transition
            fail_op = str(failing_instr["op"])
            old_rule = dict(final_interp.model_spec["opcode_rules"][fail_op])
            old_cand_count = ambiguity[fail_op]
            evidence_by_op[fail_op].append((pre_st, failing_instr, obs_post))

            next_interp, next_ambiguity = build_isa_interpreter()
            new_rule = dict(next_interp.model_spec["opcode_rules"][fail_op])
            new_cand_count = next_ambiguity[fail_op]

            trajectory.append(
                RefinementStep(
                    iteration=iteration,
                    model_kind=final_interp.model_kind,
                    model_complexity={
                        **final_interp.complexity_metric(),
                        "remaining_candidates": sum(ambiguity.values()),
                    },
                    holdout_sequences=len(suite),
                    holdout_steps=total_steps,
                    holdout_sequence_accuracy=prog_acc,
                    holdout_step_accuracy=step_acc,
                    counterexample=witness,
                    refinement_action=(
                        f"narrow_opcode({fail_op}: {old_rule['op_kind']}/{old_rule['flag_mode']} -> "
                        f"{new_rule['op_kind']}/{new_rule['flag_mode']}, "
                        f"candidates={old_cand_count}->{new_cand_count})"
                    ),
                    invariants=final_interp.invariants,
                    interpreter_digest=final_interp.interpreter_digest,
                )
            )
            final_interp, ambiguity = next_interp, next_ambiguity

        val_rng = random.Random(validation_seed)
        val_suite = generate_isa_programs(val_rng, validation_count)
        val_acc, _, _, val_witness, _ = evaluate_isa_suite(final_interp, val_suite, len(trajectory))
        if val_witness is not None:
            converged = False

        return SynthesisReport(
            system_id=oracle.system_id,
            boundary_profile=boundary,
            trajectory=tuple(trajectory),
            final_interpreter=final_interp,
            final_holdout_accuracy=last_prog_acc,
            independent_validation_accuracy=val_acc,
            independent_validation_sequences=len(val_suite),
            oracle_queries=oracle.query_count,
            oracle_resets=oracle.reset_count,
            converged=converged,
        )

    # -----------------------------------------------------------------------
    # Family C: Stateful Sliding-Window Modular Checksum / Sync Stream
    # -----------------------------------------------------------------------

    def _synthesize_modular_stream(
        self,
        oracle: BlackBoxOracle,
        *,
        holdout_seed: int,
        validation_seed: int,
        max_iterations: int,
        holdout_count: int,
        validation_count: int,
    ) -> SynthesisReport:
        spec = oracle.interface_spec()
        lo_byte, hi_byte = spec.byte_range
        q0_before = oracle.query_count

        init_obs = oracle.reset()
        structured = isinstance(init_obs, Mapping) and "acc" in init_obs

        def extract_acc(obs: Any) -> int:
            if structured:
                return int(obs["acc"])
            return int(obs)

        def extract_sync(obs: Any) -> bool:
            if structured:
                return bool(obs.get("frame_sync", False))
            return False

        init_acc = extract_acc(init_obs)

        # Stage 1a: Determinism check
        det_seq = [3, 11, 27, 5, 19, 41, 2, 13]
        det_a = oracle.run_sequence(det_seq)
        det_b = oracle.run_sequence(det_seq)
        if det_a != det_b:
            raise AdaptiveSynthesisError("byte_stream oracle failed determinism check")

        # Stage 1b: Active algebraic modulus discovery (using low bytes first, zero hardcoding!)
        def discover_modulus() -> tuple[int, list[int]]:
            observed_vals: list[int] = [init_acc] + [extract_acc(o) for o in det_a]
            # Sweep b in 0..47 from reset and check consecutive difference jumps
            low_limit = min(48, hi_byte - lo_byte + 1)
            single_y: dict[int, int] = {}
            for b in range(lo_byte, lo_byte + low_limit):
                oracle.reset()
                o = oracle.step(b)
                observed_vals.append(extract_acc(o))
                if not extract_sync(o):
                    single_y[b] = extract_acc(o)

            jump_counts: Counter[int] = Counter()
            deltas: list[tuple[int, int]] = []
            sorted_b = sorted(single_y)
            for i in range(len(sorted_b) - 1):
                if sorted_b[i + 1] == sorted_b[i] + 1:
                    deltas.append((sorted_b[i], single_y[sorted_b[i + 1]] - single_y[sorted_b[i]]))
            for i in range(len(deltas) - 1):
                diff = abs(deltas[i + 1][1] - deltas[i][1])
                if diff >= 2:
                    jump_counts[diff] += 1

            max_obs = max(observed_vals)
            if jump_counts:
                for cand_m, _ in jump_counts.most_common():
                    if cand_m > max_obs:
                        return cand_m, observed_vals

            # Fallback for very small input weight beta (no wrap in 0..47):
            # Probe bilinear residues (y(b1)-y(0)) + (y(b2)-y(0)) - (y(b1+b2)-y(0)) == 0 (mod M)
            probe_points = sorted(set(
                list(range(lo_byte, min(lo_byte + 20, hi_byte + 1)))
                + [64, 65, 96, 128, 129, 160, 192, 224, 240, 250, 251, 252, 253, 254, 255]
            ))
            probe_points = [b for b in probe_points if lo_byte <= b <= hi_byte]
            for b in probe_points:
                if b not in single_y:
                    oracle.reset()
                    o = oracle.step(b)
                    observed_vals.append(extract_acc(o))
                    if not extract_sync(o):
                        single_y[b] = extract_acc(o)
            max_obs = max(observed_vals)

            residues: Counter[int] = Counter()
            y0 = single_y.get(0)
            if y0 is not None:
                keys = sorted(single_y)
                for b1 in keys:
                    for b2 in keys:
                        if b1 > 0 and b2 > 0 and (b1 + b2) in single_y:
                            r = abs((single_y[b1] - y0) + (single_y[b2] - y0) - (single_y[b1 + b2] - y0))
                            if r > max_obs:
                                residues[r] += 1
            if residues:
                # Filter outliers (from potential rare sync byte) by majority / gcd of frequent residues
                top_val = residues.most_common(1)[0][0]
                g = top_val
                for val, cnt in residues.most_common(5):
                    if cnt >= 2:
                        cand_g = math.gcd(g, val)
                        if cand_g > max_obs:
                            g = cand_g
                if g > max_obs:
                    return g, observed_vals

            # Second fallback: probe from a shifted prefix to force wrap
            for prefix in ([200], [200, 200]):
                shifted_y: dict[int, int] = {}
                for b in range(lo_byte, min(lo_byte + 64, hi_byte + 1)):
                    outs = oracle.run_sequence(prefix + [b])
                    o = outs[-1]
                    observed_vals.append(extract_acc(o))
                    if not extract_sync(o):
                        shifted_y[b] = extract_acc(o)
                max_obs = max(observed_vals)
                s_deltas = [
                    shifted_y[b + 1] - shifted_y[b]
                    for b in range(lo_byte, min(lo_byte + 63, hi_byte))
                    if b in shifted_y and (b + 1) in shifted_y
                ]
                s_jumps = Counter(
                    abs(s_deltas[i + 1] - s_deltas[i])
                    for i in range(len(s_deltas) - 1)
                    if abs(s_deltas[i + 1] - s_deltas[i]) > max_obs
                )
                if s_jumps:
                    return s_jumps.most_common(1)[0][0], observed_vals

            raise AdaptiveSynthesisError("failed to infer modulus M from black-box byte stream")

        modulus, obs_vals = discover_modulus()

        # Collect initial low-byte training traces (bytes in 0..63 so high-byte syncs remain unseen!)
        probe_rng = random.Random(1337)
        train_traces: list[tuple[tuple[int, ...], tuple[Any, ...]]] = []
        low_hi = min(63, hi_byte)
        for _ in range(10):
            seq = tuple(probe_rng.randint(lo_byte, low_hi) for _ in range(14))
            outs = oracle.run_sequence(seq)
            train_traces.append((seq, outs))
            obs_vals.extend(extract_acc(o) for o in outs)

        # Statefulness check
        oracle.reset()
        o_first = oracle.step(7)
        o_second = oracle.step(7)
        stateful = o_first != o_second

        candidate_invariants = [
            "deterministic_stream_replay",
            f"discovered_modular_domain(modulus={modulus})",
            f"bounded_byte_inputs(range={lo_byte}..{hi_byte})",
        ]
        if stateful:
            candidate_invariants.append("stateful_stream_accumulation")

        boundary = BoundaryProfile(
            system_id=oracle.system_id,
            interface_kind=spec.kind,
            determinism_verified=True,
            stateful_verified=stateful,
            initial_observation=init_obs,
            observed_output_summary={
                "discovered_modulus": modulus,
                "observed_acc_range": [min(obs_vals), max(obs_vals)],
                "structured_frame_output": structured,
            },
            candidate_invariants=tuple(candidate_invariants),
            probe_queries=oracle.query_count - q0_before,
            discovered_modulus=modulus,
        )

        # Known sync guards discovered via counterexamples: byte -> guard dict
        sync_guards: dict[int, dict[str, Any]] = {}

        def infer_sync_guard(trigger_byte: int) -> dict[str, Any]:
            """Actively probe a candidate control/sync byte across multiple distinct states."""
            probe_prefixes = [
                [],
                [5],
                [11, 23],
                [3, 17, 29],
                [41, 7, 13, 2],
            ]
            # Filter out trigger_byte from prefixes
            probe_prefixes = [
                [b for b in p if b != trigger_byte]
                for p in probe_prefixes
            ]
            pairs: list[tuple[int, int, bool]] = []
            resets_all = True
            post_test_suffix = [1, 2, 3] if trigger_byte not in (1, 2, 3) else [4, 5, 6]
            fresh_suffix_outs = oracle.run_sequence(post_test_suffix)
            reset_acc = init_acc

            for pref in probe_prefixes:
                if pref:
                    pref_outs = oracle.run_sequence(pref)
                    pre_acc = extract_acc(pref_outs[-1])
                else:
                    oracle.reset()
                    pre_acc = init_acc
                full_outs = oracle.run_sequence(pref + [trigger_byte] + post_test_suffix)
                trig_out = full_outs[len(pref)]
                after_outs = full_outs[len(pref) + 1:]
                pairs.append((pre_acc, extract_acc(trig_out), extract_sync(trig_out)))
                if after_outs != fresh_suffix_outs:
                    resets_all = False

            # Fit emitted_acc = (out_acc_coeff * pre_acc + out_bias) mod modulus
            mat = [[pre_a % modulus, 1] for pre_a, _, _ in pairs]
            rhs = [em_a % modulus for _, em_a, _ in pairs]
            sol = solve_linear_mod(mat, rhs, modulus)
            if sol is None:
                # Constant emission fallback
                out_acc_coeff, out_bias = 0, pairs[0][1] % modulus
            else:
                out_acc_coeff, out_bias = int(sol[0]), int(sol[1])

            emitted_sync = all(s for _, _, s in pairs) if structured else False
            return {
                "trigger_byte": trigger_byte,
                "out_acc_coeff": out_acc_coeff,
                "out_bias": out_bias,
                "frame_sync": emitted_sync,
                "resets_state": resets_all,
                "reset_acc": reset_acc,
            }

        def extract_normal_segments(
            traces: Sequence[tuple[tuple[int, ...], tuple[Any, ...]]],
            order: int,
            period: int,
        ) -> dict[int, tuple[list[list[int]], list[int]]]:
            """Extract per-phase linear regression rows from normal (non-sync) trace transitions."""
            by_phase: dict[int, tuple[list[list[int]], list[int]]] = {
                p: ([], []) for p in range(period)
            }
            for seq, outs in traces:
                acc = init_acc
                window = [0] * order
                phase = 0
                for b, out in zip(seq, outs):
                    if b in sync_guards or extract_sync(out):
                        # Reset frame segment tracking when encountering a sync guard
                        guard = sync_guards.get(b)
                        if guard is None or guard.get("resets_state", True):
                            acc = init_acc
                            window = [0] * order
                            phase = 0
                        else:
                            acc = extract_acc(out)
                            window = ([b] + window)[:order] if order > 0 else []
                            phase = (phase + 1) % period
                        continue
                    y = extract_acc(out)
                    row = [acc, b] + list(window) + [1]
                    by_phase[phase][0].append(row)
                    by_phase[phase][1].append(y)
                    acc = y
                    window = ([b] + window)[:order] if order > 0 else []
                    phase = (phase + 1) % period
            return by_phase

        def fit_stream_model(
            order: int,
            period: int,
            *,
            allow_coarse_prefix: bool = False,
        ) -> SynthesizedInterpreter | None:
            by_phase = extract_normal_segments(train_traces, order, period)
            laws: list[dict[str, Any]] = []
            for p in range(period):
                mat, rhs = by_phase[p]
                if not mat:
                    return None
                sol = solve_linear_mod(mat, rhs, modulus)
                if sol is None and allow_coarse_prefix:
                    # Deliberately fit coarse initial hypothesis on minimal prefix equations
                    n_cols = len(mat[0])
                    sol = solve_linear_mod(mat[:n_cols], rhs[:n_cols], modulus)
                    if sol is None:
                        sol = [1, 1] + [0] * order + [0]
                if sol is None:
                    return None
                laws.append(
                    {
                        "acc_weight": int(sol[0]),
                        "input_weight": int(sol[1]),
                        "window_weights": [int(v) for v in sol[2 : 2 + order]],
                        "bias": int(sol[2 + order]),
                    }
                )
            invs = list(candidate_invariants) + [
                f"sliding_window_order(W={order})",
                f"periodic_phase_schedule(P={period})",
                f"discovered_sync_guards(bytes={sorted(sync_guards)})",
            ]
            return SynthesizedInterpreter.create(
                system_id=oracle.system_id,
                version=self.version,
                model_kind="modular_stream",
                interface=spec,
                model_spec={
                    "modulus": modulus,
                    "initial_acc": init_acc,
                    "window_order": order,
                    "phase_period": period,
                    "structured_output": structured,
                    "phase_laws": laws,
                    "sync_guards": {str(k): copy.deepcopy(v) for k, v in sync_guards.items()},
                },
                invariants=invs,
            )

        def generate_stream_holdout(rng: random.Random, count: int) -> list[tuple[int, ...]]:
            """Generate unseen randomized multi-frame byte streams over the full declared byte range."""
            streams: list[tuple[int, ...]] = []
            for _ in range(count):
                length = rng.randint(20, 32)
                streams.append(tuple(rng.randint(lo_byte, hi_byte) for _ in range(length)))
            return streams

        def evaluate_stream_suite(
            interp: SynthesizedInterpreter,
            suite: Sequence[tuple[int, ...]],
            iteration: int,
        ) -> tuple[float, float, int, DiscrepancyWitness | None, tuple[int, ...] | None, tuple[Any, ...] | None]:
            seq_exact = 0
            step_exact = 0
            total_steps = 0
            witness: DiscrepancyWitness | None = None
            fail_seq: tuple[int, ...] | None = None
            fail_obs: tuple[Any, ...] | None = None

            for seq in suite:
                pred, _ = interp.run(seq)
                obs = oracle.run_sequence(seq)
                total_steps += len(seq)
                first_bad = None
                for idx, (p_val, o_val) in enumerate(zip(pred, obs)):
                    if p_val == o_val:
                        step_exact += 1
                    elif first_bad is None:
                        first_bad = idx
                if first_bad is None:
                    seq_exact += 1
                elif witness is None:
                    witness = DiscrepancyWitness(
                        iteration=iteration,
                        sequence=seq,
                        mismatch_index=first_bad,
                        predicted_output=pred[first_bad],
                        observed_output=obs[first_bad],
                        context={
                            "trigger_byte": seq[first_bad],
                            "observed_frame_sync": extract_sync(obs[first_bad]),
                        },
                    )
                    fail_seq = seq
                    fail_obs = obs

            seq_acc = seq_exact / len(suite) if suite else 1.0
            step_acc = step_exact / total_steps if total_steps else 1.0
            return seq_acc, step_acc, total_steps, witness, fail_seq, fail_obs

        # Stage 2: Deliberately start with coarse Order-0, Period-1 provisional model!
        cur_order, cur_period = 0, 1
        final_interp = fit_stream_model(0, 1, allow_coarse_prefix=True)
        if final_interp is None:
            raise AdaptiveSynthesisError("failed to build initial provisional modular stream model")

        # Complexity lattice ordered cleanly by (order + period, period, order)
        complexity_ladder = sorted(
            [(w, p) for w in range(4) for p in range(1, 5)],
            key=lambda pair: (pair[0] + pair[1], pair[1], pair[0]),
        )

        holdout_rng = random.Random(holdout_seed)
        trajectory: list[RefinementStep] = []
        converged = False
        last_seq_acc = 0.0

        for iteration in range(max_iterations):
            suite = generate_stream_holdout(holdout_rng, holdout_count)
            seq_acc, step_acc, total_steps, witness, fail_seq, fail_obs = evaluate_stream_suite(
                final_interp, suite, iteration
            )
            last_seq_acc = seq_acc

            if witness is None:
                trajectory.append(
                    RefinementStep(
                        iteration=iteration,
                        model_kind=final_interp.model_kind,
                        model_complexity=final_interp.complexity_metric(),
                        holdout_sequences=len(suite),
                        holdout_steps=total_steps,
                        holdout_sequence_accuracy=seq_acc,
                        holdout_step_accuracy=step_acc,
                        counterexample=None,
                        refinement_action="converged_exact_on_holdout",
                        invariants=final_interp.invariants,
                        interpreter_digest=final_interp.interpreter_digest,
                    )
                )
                converged = True
                break

            assert fail_seq is not None and fail_obs is not None
            prefix_seq = fail_seq[: witness.mismatch_index + 1]
            prefix_obs = fail_obs[: witness.mismatch_index + 1]
            train_traces.append((prefix_seq, prefix_obs))
            trigger_byte = int(fail_seq[witness.mismatch_index])
            obs_sync = extract_sync(witness.observed_output)
            action_desc = ""
            next_interp: SynthesizedInterpreter | None = None

            # Check if the discrepancy is a special boundary/sync byte
            action_parts: list[str] = []
            if obs_sync and trigger_byte not in sync_guards:
                guard = infer_sync_guard(trigger_byte)
                sync_guards[trigger_byte] = guard
                action_parts.append(
                    f"discover_sync_guard(byte=0x{trigger_byte:02X}, resets={guard['resets_state']})"
                )
                next_interp = fit_stream_model(
                    cur_order,
                    cur_period,
                    allow_coarse_prefix=(cur_order == 0 and cur_period == 1),
                )

            if next_interp is None:
                # Search complexity ladder for the minimal exact (window_order, phase_period)
                for cand_w, cand_p in complexity_ladder:
                    cand_interp = fit_stream_model(cand_w, cand_p)
                    if cand_interp is not None:
                        cur_order, cur_period = cand_w, cand_p
                        next_interp = cand_interp
                        action_parts.append(f"refine_modular_law(W={cand_w}, P={cand_p}, M={modulus})")
                        break

            if next_interp is None and trigger_byte not in sync_guards:
                # Unstructured stream case: check if trigger_byte is an implicit reset/sync byte!
                guard = infer_sync_guard(trigger_byte)
                sync_guards[trigger_byte] = guard
                for cand_w, cand_p in complexity_ladder:
                    cand_interp = fit_stream_model(cand_w, cand_p)
                    if cand_interp is not None:
                        cur_order, cur_period = cand_w, cand_p
                        next_interp = cand_interp
                        action_parts.append(
                            f"discover_implicit_sync_guard(byte=0x{trigger_byte:02X}, "
                            f"W={cand_w}, P={cand_p})"
                        )
                        break

            action_desc = " + ".join(action_parts)

            if next_interp is None:
                raise AdaptiveSynthesisError(
                    f"unable to refine modular stream model at iteration {iteration}"
                )

            trajectory.append(
                RefinementStep(
                    iteration=iteration,
                    model_kind=final_interp.model_kind,
                    model_complexity=final_interp.complexity_metric(),
                    holdout_sequences=len(suite),
                    holdout_steps=total_steps,
                    holdout_sequence_accuracy=seq_acc,
                    holdout_step_accuracy=step_acc,
                    counterexample=witness,
                    refinement_action=action_desc,
                    invariants=final_interp.invariants,
                    interpreter_digest=final_interp.interpreter_digest,
                )
            )
            final_interp = next_interp

        val_rng = random.Random(validation_seed)
        val_suite = generate_stream_holdout(val_rng, validation_count)
        val_acc, _, _, val_witness, _, _ = evaluate_stream_suite(
            final_interp, val_suite, len(trajectory)
        )
        if val_witness is not None:
            converged = False

        return SynthesisReport(
            system_id=oracle.system_id,
            boundary_profile=boundary,
            trajectory=tuple(trajectory),
            final_interpreter=final_interp,
            final_holdout_accuracy=last_seq_acc,
            independent_validation_accuracy=val_acc,
            independent_validation_sequences=len(val_suite),
            oracle_queries=oracle.query_count,
            oracle_resets=oracle.reset_count,
            converged=converged,
        )
