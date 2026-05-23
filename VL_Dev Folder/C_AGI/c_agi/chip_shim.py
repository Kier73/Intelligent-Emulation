"""Functional CHIP compiler bridges for finite VL kernels.

The C_AGI model-compression path treats a small predictive kernel as a finite
Boolean map f:{0,1}^n -> {0,1}^m.  This module compiles that map into Algebraic
Normal Form (ANF), then lowers the same exact law to Python, Verilog,
WebAssembly Text, and x86-like assembly text.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence


TERM_RE = re.compile(r"^y(?P<bit>\d+)=(?P<body>1|x\d+(?:\*x\d+)*)$")


@dataclass(frozen=True)
class AnfTerm:
    """One ANF monomial assigned to one output bit."""

    output_bit: int
    variables: tuple[int, ...]

    @property
    def degree(self) -> int:
        # Math: degree(1)=0 and degree(prod_i x_i)=|variables|.
        return len(self.variables)

    def encode(self) -> str:
        # Math: a term is serialized as y_b = product(variable bits), where
        # product over the empty set is the multiplicative identity 1.
        body = "1" if not self.variables else "*".join(f"x{index}" for index in self.variables)
        return f"y{int(self.output_bit)}={body}"


@dataclass
class AnfProgram:
    anf_terms: list[str]
    python_code: str
    netlist: str
    gate_count: int
    algebraic_degree: int
    proof_status: str


def _sanitize_identifier(value: str) -> str:
    # Math: target identifiers are projected onto [A-Za-z_][A-Za-z0-9_]* so
    # code generation is stable across Verilog, WAT labels, and assembly.
    text = re.sub(r"[^A-Za-z0-9_]", "_", str(value).strip())
    if not text:
        return "vl_kernel"
    if text[0].isdigit():
        text = f"vl_{text}"
    return text


def _parse_terms(terms: Sequence[str]) -> tuple[AnfTerm, ...]:
    # Math: encoded ANF strings are the finite target-independent basis; this
    # parser reopens them as monomial coordinates for code generation.
    parsed: list[AnfTerm] = []
    for raw in terms:
        match = TERM_RE.match(str(raw).strip())
        if not match:
            raise ValueError(f"invalid ANF term: {raw}")
        variables = () if match.group("body") == "1" else tuple(int(item[1:]) for item in match.group("body").split("*"))
        parsed.append(AnfTerm(output_bit=int(match.group("bit")), variables=variables))
    return tuple(parsed)


def _terms_by_output(terms: Sequence[str], output_bits: int) -> dict[int, tuple[AnfTerm, ...]]:
    # Math: ANF evaluation is independent per output coordinate, so grouping by
    # y_b gives each output bit its own XOR support set.
    grouped: dict[int, list[AnfTerm]] = {bit: [] for bit in range(max(1, int(output_bits)))}
    for term in _parse_terms(terms):
        grouped.setdefault(int(term.output_bit), []).append(term)
    return {bit: tuple(items) for bit, items in grouped.items()}


def _truth_table_bits(truth_table: Mapping[int, int], input_bits: int, output_bit: int) -> list[int]:
    # Math: f_b is the b-th output coordinate over all masks in lexicographic
    # integer order 0..2^n-1.
    size = 1 << max(0, int(input_bits))
    return [(int(truth_table.get(mask, 0)) >> int(output_bit)) & 1 for mask in range(size)]


def _mobius_anf_coefficients(values: Sequence[int], input_bits: int) -> list[int]:
    # Math: the Boolean Mobius transform converts truth-table values into ANF
    # coefficients over GF(2): c_S = xor_{T subset S} f(T).
    coeffs = [int(item) & 1 for item in values]
    for bit in range(max(0, int(input_bits))):
        step = 1 << bit
        for mask in range(len(coeffs)):
            if mask & step:
                coeffs[mask] ^= coeffs[mask ^ step]
    return coeffs


def _mask_to_variables(mask: int, input_bits: int) -> tuple[int, ...]:
    # Math: mask bits define the monomial support set S for prod_{i in S} x_i.
    return tuple(index for index in range(max(0, int(input_bits))) if int(mask) & (1 << index))


def _monomial_python(term: AnfTerm, input_name: str = "value") -> str:
    # Math: a monomial evaluates to 1 for the empty support, otherwise the AND
    # of selected input bit projections.
    if not term.variables:
        return "1"
    pieces = [f"(({input_name} >> {index}) & 1)" for index in term.variables]
    return "(" + " & ".join(pieces) + ")"


def _python_code(terms: Sequence[str], input_bits: int, output_bits: int) -> str:
    # Math: ANF evaluation computes each output bit as XOR of its monomial
    # support, then packs y_b into bit b of the integer result.
    grouped = _terms_by_output(terms, output_bits)
    lines = [
        "def kernel(value: int) -> int:",
        "    # Math: value is projected to the finite input cube {0,1}^n.",
        f"    value = int(value) & {(1 << max(0, int(input_bits))) - 1}",
        "    result = 0",
    ]
    for bit in range(max(1, int(output_bits))):
        bit_terms = grouped.get(bit, ())
        lines.append("    bit_value = 0")
        for term in bit_terms:
            lines.append(f"    bit_value ^= {_monomial_python(term)}")
        lines.append(f"    result |= (bit_value & 1) << {bit}")
    lines.append(f"    return result & {(1 << max(1, int(output_bits))) - 1}")
    return "\n".join(lines) + "\n"


def _netlist(terms: Sequence[str], input_bits: int, output_bits: int) -> str:
    # Math: the netlist is a gate-level ANF expansion: AND trees produce
    # monomials and XOR reductions produce output bits.
    grouped = _terms_by_output(terms, output_bits)
    lines = [
        f"# ANF netlist input_bits={int(input_bits)} output_bits={int(output_bits)}",
        "# Math: y_b = XOR(term_j), term_j = AND(selected input bits).",
    ]
    for bit in range(max(1, int(output_bits))):
        names: list[str] = []
        for index, term in enumerate(grouped.get(bit, ())):
            name = f"t_y{bit}_{index}"
            names.append(name)
            if not term.variables:
                lines.append(f"{name} = CONST(1)")
            elif len(term.variables) == 1:
                lines.append(f"{name} = WIRE(x{term.variables[0]})")
            else:
                lines.append(f"{name} = AND({', '.join(f'x{v}' for v in term.variables)})")
        lines.append(f"y{bit} = XOR({', '.join(names)})" if names else f"y{bit} = CONST(0)")
    return "\n".join(lines) + "\n"


def _gate_count(parsed: Sequence[AnfTerm], output_bits: int) -> int:
    # Math: AND cost for a degree-d term is max(0,d-1); XOR cost for k terms
    # per output is max(0,k-1).
    and_gates = sum(max(0, term.degree - 1) for term in parsed)
    grouped: dict[int, int] = {}
    for term in parsed:
        grouped[term.output_bit] = grouped.get(term.output_bit, 0) + 1
    xor_gates = sum(max(0, count - 1) for count in grouped.values())
    return int(and_gates + xor_gates)


def _critical_path_depth(parsed: Sequence[AnfTerm], output_bits: int) -> int:
    # Math: a balanced AND tree has ceil(log2(d)) depth and a balanced XOR
    # tree over k monomials has ceil(log2(k)) depth.
    by_bit: dict[int, list[AnfTerm]] = {}
    for term in parsed:
        by_bit.setdefault(term.output_bit, []).append(term)
    depth = 0
    for terms in by_bit.values():
        and_depth = max((math.ceil(math.log2(max(1, term.degree))) for term in terms), default=0)
        xor_depth = math.ceil(math.log2(max(1, len(terms))))
        depth = max(depth, int(and_depth + xor_depth))
    return max(0, int(depth))


class CodonicMetaprogrammer:
    """Compile finite truth tables into exact ANF programs."""

    def __init__(self, input_bits: int):
        # Math: input_bits defines the domain size |{0,1}^n|=2^n.
        self.input_bits = max(0, int(input_bits))

    def synthesize(self, truth_table: Mapping[int, int], output_bits: int) -> AnfProgram:
        # Math: for each output coordinate b, Mobius(f_b) yields the unique ANF
        # polynomial over GF(2) equal to the supplied truth table.
        active_output_bits = max(1, int(output_bits))
        terms: list[AnfTerm] = []
        for bit in range(active_output_bits):
            values = _truth_table_bits(truth_table, self.input_bits, bit)
            coeffs = _mobius_anf_coefficients(values, self.input_bits)
            for mask, coeff in enumerate(coeffs):
                if coeff & 1:
                    terms.append(AnfTerm(output_bit=bit, variables=_mask_to_variables(mask, self.input_bits)))
        encoded = [term.encode() for term in terms]
        degree = max((term.degree for term in terms), default=0)
        return AnfProgram(
            anf_terms=encoded,
            python_code=_python_code(encoded, self.input_bits, active_output_bits),
            netlist=_netlist(encoded, self.input_bits, active_output_bits),
            gate_count=_gate_count(terms, active_output_bits),
            algebraic_degree=int(degree),
            proof_status="exact",
        )


@dataclass
class SiliconSpec:
    verilog_code: str
    testbench_code: str
    gate_count: int
    critical_path_depth: int
    lut_count: int
    proof_status: str


def _verilog_expr(term: AnfTerm, input_name: str = "in") -> str:
    # Math: Verilog monomial expression is a bitwise AND of input bit wires.
    if not term.variables:
        return "1'b1"
    return " & ".join(f"{input_name}[{index}]" for index in term.variables)


class SiliconBridge:
    """Lower ANF terms to synthesizable Verilog."""

    def __init__(self, input_bits: int, output_bits: int):
        # Math: bridge dimensions define the Verilog input/output vector widths.
        self.input_bits = max(1, int(input_bits))
        self.output_bits = max(1, int(output_bits))

    def compile_to_verilog(self, terms: list[str], module_name: str, **kwargs: Any) -> SiliconSpec:
        # Math: Verilog assigns each output bit to the XOR reduction of its ANF
        # monomial expressions, preserving the truth table exactly.
        name = _sanitize_identifier(module_name)
        grouped = _terms_by_output(terms, self.output_bits)
        parsed = _parse_terms(terms)
        lines = [
            f"module {name}(input wire [{self.input_bits - 1}:0] in, output wire [{self.output_bits - 1}:0] out);",
            "  // Math: each assign is one ANF coordinate y_b over GF(2).",
        ]
        for bit in range(self.output_bits):
            exprs = [_verilog_expr(term) for term in grouped.get(bit, ())]
            expr = " ^ ".join(exprs) if exprs else "1'b0"
            lines.append(f"  assign out[{bit}] = {expr};")
        lines.append("endmodule")
        truth_table = kwargs.get("truth_table", {})
        testbench = self._testbench(name, truth_table if isinstance(truth_table, Mapping) else {})
        return SiliconSpec(
            verilog_code="\n".join(lines) + "\n",
            testbench_code=testbench,
            gate_count=_gate_count(parsed, self.output_bits),
            critical_path_depth=_critical_path_depth(parsed, self.output_bits),
            lut_count=len(parsed),
            proof_status="exact",
        )

    def _testbench(self, module_name: str, truth_table: Mapping[int, int]) -> str:
        # Math: the testbench replays every known truth-table coordinate and
        # checks out == f(in), making the generated hardware law auditable.
        lines = [
            "module tb;",
            f"  reg [{self.input_bits - 1}:0] in;",
            f"  wire [{self.output_bits - 1}:0] out;",
            f"  reg [{self.output_bits - 1}:0] expected;",
            "  integer i;",
            f"  {module_name} dut(.in(in), .out(out));",
            "  initial begin",
            f"    for (i = 0; i < {1 << self.input_bits}; i = i + 1) begin",
            "      in = i;",
            "      #1;",
            "      case (i)",
        ]
        for key in sorted(int(item) for item in truth_table):
            lines.append(f"        {key}: expected = {self.output_bits}'d{int(truth_table[key])};")
        lines.extend(
            [
                "        default: expected = 0;",
                "      endcase",
                "      if (out !== expected) $fatal;",
                "    end",
                "    $finish;",
                "  end",
                "endmodule",
            ]
        )
        return "\n".join(lines) + "\n"


@dataclass
class WasmSpec:
    wat_code: str
    instruction_count: int
    proof_status: str


def _emit_wat_monomial(term: AnfTerm) -> list[str]:
    # Math: WAT monomial evaluation pushes 1 for constants or the AND of
    # selected `(in >> i) & 1` bit projections.
    if not term.variables:
        return ["    i32.const 1"]
    lines: list[str] = []
    for index, variable in enumerate(term.variables):
        lines.extend(
            [
                "    local.get $in",
                f"    i32.const {variable}",
                "    i32.shr_u",
                "    i32.const 1",
                "    i32.and",
            ]
        )
        if index > 0:
            lines.append("    i32.and")
    return lines


class WasmBridge:
    """Lower ANF terms to WebAssembly Text."""

    def __init__(self, input_bits: int, output_bits: int):
        # Math: bridge dimensions bound the finite input and output bit spaces.
        self.input_bits = max(1, int(input_bits))
        self.output_bits = max(1, int(output_bits))

    def compile_to_wasm(self, terms: list[str], module_name: str) -> WasmSpec:
        # Math: the WAT stack program evaluates ANF terms, XORs each y_b, shifts
        # it into position, and ORs it into the output accumulator.
        name = _sanitize_identifier(module_name)
        grouped = _terms_by_output(terms, self.output_bits)
        lines = [
            "(module",
            f"  (func ${name} (export \"evaluate\") (param $in i32) (result i32)",
            "    (local $out i32)",
        ]
        for bit in range(self.output_bits):
            bit_terms = grouped.get(bit, ())
            if not bit_terms:
                continue
            for index, term in enumerate(bit_terms):
                lines.extend(_emit_wat_monomial(term))
                if index > 0:
                    lines.append("    i32.xor")
            if bit:
                lines.extend([f"    i32.const {bit}", "    i32.shl"])
            lines.extend(["    local.get $out", "    i32.or", "    local.set $out"])
        lines.extend(["    local.get $out", "  )", ")"])
        executable = [line.strip().split(" ", 1)[0] for line in lines if line.strip().startswith(("i32.", "local."))]
        return WasmSpec(wat_code="\n".join(lines) + "\n", instruction_count=len(executable), proof_status="exact")


@dataclass
class AsmBridgeSpec:
    asm_code: str
    instruction_count: int
    proof_status: str


class AsmBridge:
    """Lower ANF terms to portable x86-64 style assembly text."""

    def __init__(self, input_bits: int, output_bits: int):
        # Math: input is carried in edi and packed output is returned in eax.
        self.input_bits = max(1, int(input_bits))
        self.output_bits = max(1, int(output_bits))

    def compile_to_asm(self, terms: list[str], module_name: str) -> AsmBridgeSpec:
        # Math: assembly evaluation mirrors ANF: term products use AND, output
        # reductions use XOR, and packed output uses shift/OR into eax.
        name = _sanitize_identifier(module_name)
        grouped = _terms_by_output(terms, self.output_bits)
        lines = [
            f"{name}:",
            "    ; Math: edi holds input bits; eax accumulates packed output bits.",
            "    xor eax, eax",
        ]
        instruction_count = 1
        for bit in range(self.output_bits):
            lines.append("    xor ebx, ebx")
            instruction_count += 1
            for term_index, term in enumerate(grouped.get(bit, ())):
                lines.append(f"    ; term y{bit}.{term_index}: {term.encode()}")
                if not term.variables:
                    lines.append("    mov ecx, 1")
                    instruction_count += 1
                else:
                    first = True
                    for variable in term.variables:
                        lines.extend(["    mov edx, edi", f"    shr edx, {variable}", "    and edx, 1"])
                        instruction_count += 3
                        if first:
                            lines.append("    mov ecx, edx")
                            instruction_count += 1
                            first = False
                        else:
                            lines.append("    and ecx, edx")
                            instruction_count += 1
                lines.append("    xor ebx, ecx")
                instruction_count += 1
            if bit:
                lines.append(f"    shl ebx, {bit}")
                instruction_count += 1
            lines.append("    or eax, ebx")
            instruction_count += 1
        lines.append("    ret")
        instruction_count += 1
        return AsmBridgeSpec(asm_code="\n".join(lines) + "\n", instruction_count=instruction_count, proof_status="exact")
