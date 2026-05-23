from __future__ import annotations

from pathlib import Path
import sys

from c_agi.chip_shim import AsmBridge, CodonicMetaprogrammer, SiliconBridge, WasmBridge


A_INFRA = Path(__file__).resolve().parents[3] / "A_Infra"
if str(A_INFRA) not in sys.path:
    sys.path.insert(0, str(A_INFRA))

from wasm_mathbyte_host import compile_and_invoke_wat


def _target_function(value: int) -> int:
    # Math: y0=(x0*x2) xor (x1*x3), y1=x0 xor x3 gives a mixed affine and
    # quadratic truth table for checking ANF synthesis and target lowering.
    x0 = (int(value) >> 0) & 1
    x1 = (int(value) >> 1) & 1
    x2 = (int(value) >> 2) & 1
    x3 = (int(value) >> 3) & 1
    y0 = (x0 & x2) ^ (x1 & x3)
    y1 = x0 ^ x3
    return int(y0 | (y1 << 1))


def test_chip_anf_synthesis_matches_truth_table() -> None:
    # Math: Mobius synthesis should produce the unique ANF polynomial whose
    # evaluation equals every truth-table coordinate.
    truth = {value: _target_function(value) for value in range(16)}
    program = CodonicMetaprogrammer(4).synthesize(truth, output_bits=2)
    namespace: dict[str, object] = {}
    exec(program.python_code, namespace)
    kernel = namespace["kernel"]

    assert program.proof_status == "exact"
    assert set(program.anf_terms) == {"y0=x0*x2", "y0=x1*x3", "y1=x0", "y1=x3"}
    assert program.algebraic_degree == 2
    assert program.gate_count == 4
    assert all(kernel(value) == expected for value, expected in truth.items())


def test_chip_bridges_emit_functional_targets() -> None:
    # Math: every target bridge lowers the same ANF term set, so WAT execution,
    # Verilog assignments, and assembly reductions carry one shared law.
    truth = {value: _target_function(value) for value in range(16)}
    terms = CodonicMetaprogrammer(4).synthesize(truth, output_bits=2).anf_terms
    verilog = SiliconBridge(4, 2).compile_to_verilog(terms, "VL_Target", truth_table=truth)
    wasm = WasmBridge(4, 2).compile_to_wasm(terms, "VL_Target")
    asm = AsmBridge(4, 2).compile_to_asm(terms, "VL_Target")

    assert "..." not in verilog.verilog_code
    assert "assign out[0]" in verilog.verilog_code
    assert "case (i)" in verilog.testbench_code
    assert verilog.critical_path_depth >= 1
    assert "..." not in wasm.wat_code
    assert "(export \"evaluate\")" in wasm.wat_code
    assert wasm.instruction_count > 0
    assert "ret" in asm.asm_code
    assert asm.instruction_count > 0

    for value, expected in truth.items():
        result = compile_and_invoke_wat(wasm.wat_code, export_name="evaluate", args=[value])
        assert result["invocation"]["result"] == expected
