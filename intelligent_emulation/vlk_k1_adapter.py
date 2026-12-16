"""VL-K K1 request model and independent result verifier.

This module consumes the documented K1 ABI as data. It does not import, copy,
compile, or execute the VL-K native runtime. A host may supply a result produced
by its own C/WASM build; this module checks it against an independent model.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .interchange import (
    InterchangeError, ModelEnvelope, VerificationOutcome, VerificationRecord,
)
from .kernel import digest


U32_MASK = (1 << 32) - 1
U32_MODULUS = 1 << 32
U64_MAX = (1 << 64) - 1
U32_MAX = U32_MASK
K1_OPERATIONS = {"set", "copy", "add", "mul", "addr", "mulr"}
K1_MODES = {"auto", "reference", "ground"}


class VLKK1AdapterError(InterchangeError):
    """A VL-K K1 request or result violates the documented ABI."""


class VLKK1ResourceLimit(VLKK1AdapterError):
    """The independent non-affine reference exceeds its explicit work ceiling."""


@dataclass(frozen=True, slots=True)
class VLKK1Request:
    seed: tuple[int, int, int, int]
    program: tuple[tuple[str, int, int], ...]
    steps: int
    budget: int
    mode: str = "auto"

    def __post_init__(self) -> None:
        if len(self.seed) != 4 or any(
            type(value) is not int or not 0 <= value <= U32_MAX for value in self.seed
        ):
            raise VLKK1AdapterError("K1 seed must contain exactly four u32 registers")
        if len(self.program) > 64:
            raise VLKK1AdapterError("K1 program exceeds the 64-instruction limit")
        normalized = []
        for index, instruction in enumerate(self.program):
            if not isinstance(instruction, (tuple, list)) or len(instruction) != 3:
                raise VLKK1AdapterError(f"instruction {index} must be (op, destination, operand)")
            op, destination, operand = instruction
            if type(op) is not str or op not in K1_OPERATIONS:
                raise VLKK1AdapterError(f"instruction {index} has an unknown operation")
            if type(destination) is not int or not 0 <= destination < 4:
                raise VLKK1AdapterError(f"instruction {index} destination must be a register index")
            if type(operand) is not int:
                raise VLKK1AdapterError(f"instruction {index} operand must be an exact integer")
            if op in {"copy", "addr", "mulr"}:
                if not 0 <= operand < 4:
                    raise VLKK1AdapterError(f"instruction {index} source register is out of range")
            elif not 0 <= operand <= U32_MAX:
                raise VLKK1AdapterError(f"instruction {index} immediate must be u32")
            normalized.append((op, destination, operand))
        if type(self.steps) is not int or not 0 <= self.steps <= U64_MAX:
            raise VLKK1AdapterError("K1 steps must be a u64")
        if type(self.budget) is not int or not 0 <= self.budget <= U32_MAX:
            raise VLKK1AdapterError("K1 budget must be a u32")
        if type(self.mode) is not str or self.mode not in K1_MODES:
            raise VLKK1AdapterError("K1 mode must be auto, reference, or ground")
        object.__setattr__(self, "program", tuple(normalized))

    def to_dict(self) -> dict[str, Any]:
        return {
            "seed": list(self.seed),
            "program": [list(item) for item in self.program],
            "steps": self.steps,
            "budget": self.budget,
            "mode": self.mode,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "VLKK1Request":
        if not isinstance(value, Mapping) or set(value) != {"seed", "program", "steps", "budget", "mode"}:
            raise VLKK1AdapterError("K1 request fields mismatch")
        if not isinstance(value["seed"], (list, tuple)) or not isinstance(value["program"], (list, tuple)):
            raise VLKK1AdapterError("K1 seed and program must be arrays")
        return cls(
            seed=tuple(value["seed"]),  # type: ignore[arg-type]
            program=tuple(tuple(item) for item in value["program"]),  # type: ignore[arg-type]
            steps=value["steps"],
            budget=value["budget"],
            mode=value["mode"],
        )

    @property
    def request_digest(self) -> str:
        return digest(self.to_dict())


@dataclass(frozen=True, slots=True)
class VLKK1Import:
    request: VLKK1Request
    model: ModelEnvelope


@dataclass(frozen=True, slots=True)
class VLKK1Result:
    status: int
    registers: tuple[int, int, int, int] | None
    method: str | None
    work: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "registers": list(self.registers) if self.registers is not None else None,
            "method": self.method,
            "work": self.work,
        }


def import_vlk_k1_request(
    document: Mapping[str, Any],
    *,
    source_revision: str,
    source_repository: str = "Kier73/VL-K",
    source_path: str = "docs/ABI.md",
) -> VLKK1Import:
    if type(source_revision) is not str or not source_revision.strip():
        raise VLKK1AdapterError("source_revision must be non-empty text")
    if type(source_repository) is not str or not source_repository.strip():
        raise VLKK1AdapterError("source_repository must be non-empty text")
    if type(source_path) is not str or not source_path.strip():
        raise VLKK1AdapterError("source_path must be non-empty text")
    request = VLKK1Request.from_dict(document)
    model_class = "vlk-k1-u32-register-block"
    domain = {
        "register_count": 4,
        "register_width_bits": 32,
        "arithmetic": "modulo-2^32",
        "maximum_program_instructions": 64,
        "step_counter_bits": 64,
        "work_budget_bits": 32,
    }
    semantics = {
        "instructions": {
            "set": "r[d] := immediate",
            "copy": "r[d] := r[x]",
            "add": "r[d] := r[d] + immediate mod 2^32",
            "mul": "r[d] := r[d] * immediate mod 2^32",
            "addr": "r[d] := r[d] + r[x] mod 2^32",
            "mulr": "r[d] := r[d] * r[x] mod 2^32",
        },
        "execution": "repeat the complete instruction block for steps iterations",
        "affine_ground": "all instructions except mulr",
        "selection_modes": ["auto", "reference", "ground"],
    }
    model = ModelEnvelope(
        model_id="vlk-k1-u32-register-block",
        version="1",
        target_id=f"vlk-k1-request:{request.request_digest}",
        model_class=model_class,
        domain=domain,
        semantics=semantics,
        assumptions=(
            "register values are unsigned 32-bit integers",
            "all register arithmetic wraps modulo 2^32",
            "the program is a fixed block repeated exactly the declared number of steps",
            "MULR is non-affine and cannot use the affine Ground realization",
        ),
        ground_digest=digest({"model_class": model_class, "domain": domain, "semantics": semantics}),
        origin={
            "repository": source_repository,
            "path": source_path,
            "revision": source_revision,
        },
        status="hypothesis",
    )
    return VLKK1Import(request=request, model=model)


def affine_ground_cost(program_length: int, steps: int) -> int:
    if program_length < 0 or steps < 0:
        raise VLKK1AdapterError("program length and steps must be non-negative")
    cost = program_length * 5
    remaining = steps
    while remaining:
        if remaining & 1:
            cost += 25
        remaining >>= 1
        if remaining:
            cost += 125
    return cost


def _is_affine(request: VLKK1Request) -> bool:
    return all(op != "mulr" for op, _, _ in request.program)


def _matrix_multiply(left: list[list[int]], right: list[list[int]]) -> list[list[int]]:
    result = [[0] * 5 for _ in range(5)]
    for row in range(5):
        for column in range(5):
            total = 0
            for index in range(5):
                total += left[row][index] * right[index][column]
            result[row][column] = total & U32_MASK
    return result


def _affine_matrix(request: VLKK1Request) -> list[list[int]]:
    matrix = [[1 if row == column else 0 for column in range(5)] for row in range(5)]
    for op, destination, operand in request.program:
        row = matrix[destination]
        if op == "set":
            matrix[destination] = [0, 0, 0, 0, operand]
        elif op == "copy":
            matrix[destination] = list(matrix[operand])
        elif op == "add":
            changed = list(row)
            changed[4] = (changed[4] + operand) & U32_MASK
            matrix[destination] = changed
        elif op == "mul":
            matrix[destination] = [(value * operand) & U32_MASK for value in row]
        elif op == "addr":
            matrix[destination] = [
                (row[column] + matrix[operand][column]) & U32_MASK
                for column in range(5)
            ]
        else:
            raise VLKK1AdapterError("non-affine instruction reached affine matrix compiler")
    return matrix


def _affine_power_apply(matrix: list[list[int]], seed: Sequence[int], steps: int) -> tuple[int, int, int, int]:
    result = [[1 if row == column else 0 for column in range(5)] for row in range(5)]
    base = matrix
    exponent = steps
    while exponent:
        if exponent & 1:
            result = _matrix_multiply(base, result)
        exponent >>= 1
        if exponent:
            base = _matrix_multiply(base, base)
    vector = [*seed, 1]
    output = []
    for row in range(5):
        total = 0
        for column in range(5):
            total += result[row][column] * vector[column]
        output.append(total & U32_MASK)
    return tuple(output[:4])  # type: ignore[return-value]


def _run_reference(request: VLKK1Request) -> tuple[int, int, int, int]:
    registers = list(request.seed)
    for _ in range(request.steps):
        for op, destination, operand in request.program:
            if op == "set":
                registers[destination] = operand
            elif op == "copy":
                registers[destination] = registers[operand]
            elif op == "add":
                registers[destination] = (registers[destination] + operand) & U32_MASK
            elif op == "mul":
                registers[destination] = (registers[destination] * operand) & U32_MASK
            elif op == "addr":
                registers[destination] = (registers[destination] + registers[operand]) & U32_MASK
            elif op == "mulr":
                registers[destination] = (registers[destination] * registers[operand]) & U32_MASK
    return tuple(registers)  # type: ignore[return-value]


def evaluate_vlk_k1_reference(
    request: VLKK1Request,
    *,
    max_non_affine_reference_work: int = 1_000_000,
) -> VLKK1Result:
    """Evaluate K1 semantics independently, with an explicit nonlinear work ceiling."""
    if type(max_non_affine_reference_work) is not int or max_non_affine_reference_work < 0:
        raise VLKK1AdapterError("max_non_affine_reference_work must be a non-negative integer")
    length = len(request.program)
    if request.steps == 0 or length == 0:
        return VLKK1Result(0, request.seed, "identity", 0)

    affine = _is_affine(request)
    if request.mode == "ground" and not affine:
        return VLKK1Result(-1, None, None, 0)

    ground_work = affine_ground_cost(length, request.steps) if affine else 0
    use_ground = affine and (
        request.mode == "ground"
        or (request.mode == "auto" and request.steps > ground_work // length)
    )

    if use_ground:
        if ground_work > request.budget:
            return VLKK1Result(-4, None, None, 0)
        output = _affine_power_apply(_affine_matrix(request), request.seed, request.steps)
        return VLKK1Result(0, output, "ground", ground_work)

    reference_work = request.steps * length
    if reference_work > request.budget:
        return VLKK1Result(-4, None, None, 0)

    if affine:
        # For a large affine reference request, use an independent matrix
        # evaluation to avoid an unbounded verifier loop while preserving the
        # ABI's reported reference method and work accounting.
        if reference_work > max_non_affine_reference_work:
            output = _affine_power_apply(_affine_matrix(request), request.seed, request.steps)
        else:
            output = _run_reference(request)
    else:
        if reference_work > max_non_affine_reference_work:
            raise VLKK1ResourceLimit(
                "non-affine reference work exceeds the independent verifier ceiling"
            )
        output = _run_reference(request)
    return VLKK1Result(0, output, "reference", reference_work)


def _external_result(value: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != {"status", "registers", "method", "work"}:
        raise VLKK1AdapterError("native K1 result fields mismatch")
    if type(value["status"]) is not int:
        raise VLKK1AdapterError("native K1 status must be an exact integer")
    if type(value["work"]) is not int or not 0 <= value["work"] <= U32_MAX:
        raise VLKK1AdapterError("native K1 work must be a u32")
    registers = value["registers"]
    if registers is not None:
        if not isinstance(registers, (list, tuple)) or len(registers) != 4 or any(
            type(item) is not int or not 0 <= item <= U32_MAX for item in registers
        ):
            raise VLKK1AdapterError("native K1 registers must be four u32 values or null")
        registers = list(registers)
    method = value["method"]
    if method is not None and (type(method) is not str or method not in {"identity", "reference", "ground"}):
        raise VLKK1AdapterError("native K1 method is invalid")
    return {"status": value["status"], "registers": registers, "method": method, "work": value["work"]}


def verify_vlk_k1_result(
    imported: VLKK1Import,
    external_result: Mapping[str, Any],
    *,
    max_non_affine_reference_work: int = 1_000_000,
) -> VerificationRecord:
    """Compare a supplied VL-K native result with the independent IE reference."""
    observed = _external_result(external_result)
    observed_digest = digest(observed)
    evidence = tuple(dict.fromkeys((imported.model.model_digest, observed_digest)))
    try:
        expected = evaluate_vlk_k1_reference(
            imported.request,
            max_non_affine_reference_work=max_non_affine_reference_work,
        ).to_dict()
    except VLKK1ResourceLimit as exc:
        return VerificationRecord(
            subject_digest=imported.request.request_digest,
            verifier_id="intelligent-emulation.vlk-k1-reference",
            verifier_version="1",
            method="independent-u32-register-block-check",
            outcome=VerificationOutcome.INDETERMINATE,
            scope={
                "request_digest": imported.request.request_digest,
                "reason": str(exc),
                "external_result_digest": observed_digest,
                "non_affine_reference_work_ceiling": max_non_affine_reference_work,
            },
            evidence_digests=evidence,
            assumptions=(
                "VL-K K1 ABI matches the imported documented contract",
                "non-affine verification is bounded by the declared local work ceiling",
            ),
        )
    matches = observed == expected
    return VerificationRecord(
        subject_digest=imported.request.request_digest,
        verifier_id="intelligent-emulation.vlk-k1-reference",
        verifier_version="1",
        method="independent-u32-register-block-check",
        outcome=VerificationOutcome.SUPPORTED if matches else VerificationOutcome.REFUTED,
        scope={
            "request_digest": imported.request.request_digest,
            "model_digest": imported.model.model_digest,
            "steps": imported.request.steps,
            "program_length": len(imported.request.program),
            "requested_mode": imported.request.mode,
            "expected_result": expected,
            "observed_result": observed,
            "exact_match": matches,
        },
        evidence_digests=evidence,
        assumptions=(
            "VL-K K1 ABI matches the imported documented contract",
            "register arithmetic wraps modulo 2^32",
        ),
    )


__all__ = [
    "VLKK1AdapterError",
    "VLKK1ResourceLimit",
    "VLKK1Request",
    "VLKK1Import",
    "VLKK1Result",
    "import_vlk_k1_request",
    "affine_ground_cost",
    "evaluate_vlk_k1_reference",
    "verify_vlk_k1_result",
]
