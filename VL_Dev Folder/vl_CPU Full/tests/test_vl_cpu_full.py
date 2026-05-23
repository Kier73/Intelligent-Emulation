from __future__ import annotations

from vl_cpu_full import (
    CPUConfig,
    I,
    InstructionWord,
    VLCPU,
    build_countdown_program,
    build_dot_product_program,
    build_explicit_memcpy_program,
    build_memcpy_loop_program,
    build_seed,
    countdown_demo_report,
    dot_product_demo_report,
    explicit_combo_demo_report,
    memcpy_demo_report,
    pack_u64_vector,
    parse_seed,
    verify_seed,
)


def test_seed_round_trip_and_checksum_validation() -> None:
    # Math: parsing(build(seed)) must return the same 256-bit field tuple, and
    # checksum verification must accept the canonical packed representation.
    seed = build_seed(0x1234, 0x5678, run_counter=19, nonce=23, quaternion_k=29, flags=3)
    parsed = parse_seed(seed.to_bytes())
    assert parsed.to_int() == seed.to_int()
    assert verify_seed(seed) is True


def test_instruction_pack_round_trip_preserves_256_bit_layout() -> None:
    # Math: unpack(pack(instr)) must recover the exact opcode and operand tuple
    # because packing is a bijection over the fixed 256-bit field layout.
    instruction = I("ADDI", dst=7, src0=7, imm=-13, meta=4)
    decoded = InstructionWord.unpack(instruction.pack())
    assert decoded.opcode == instruction.opcode
    assert decoded.dst == 7
    assert decoded.src0 == 7
    assert decoded.meta == 4
    assert decoded.imm == instruction.imm


def test_256_bit_addition_wraps_in_the_word_ring() -> None:
    # Math: (2^256 - 1) + 1 = 0 in Z/(2^256 Z), so the CPU must wrap the sum to
    # the additive identity instead of growing beyond one word.
    cpu = VLCPU(config=CPUConfig(enable_navigation=False, enable_instruction_recall=False))
    cpu.registers[1] = (1 << 256) - 1
    cpu.load_program([I("ADDI", dst=1, src0=1, imm=1), I("HALT")])
    report = cpu.run(max_cycles=8)
    assert report.halted is True
    assert cpu.registers[1] == 0


def test_instruction_recall_reuses_stable_register_only_effect() -> None:
    # Math: once XOR r1,r1,r1 reaches the stable input x=0 at the same loop pc,
    # later visits can replay the same zeroing effect without fresh execution.
    loop_addr = 2 * 32
    program = [
        I("MOVI", dst=0, imm=6),
        I("MOVI", dst=1, imm=123),
        I("XOR", dst=1, src0=1, src1=1),
        I("ADDI", dst=0, src0=0, imm=-1),
        I("JNZ", dst=0, imm=loop_addr),
        I("HALT"),
    ]
    cpu = VLCPU(config=CPUConfig(enable_navigation=False, enable_instruction_recall=True))
    cpu.load_program(program)
    report = cpu.run(max_cycles=128)
    assert report.halted is True
    assert cpu.registers[1] == 0
    assert report.recalled_steps > 0


def test_countdown_navigation_matches_exact_output() -> None:
    # Math: the navigated affine-loop closed form must store the same scalar as
    # the exact interpreter for the same iteration count.
    result = countdown_demo_report(iterations=128, output_addr=0x3200, max_cycles=4000)
    assert result["status"] == "exact"
    assert result["exact_value"] == 128
    assert result["navigated_value"] == 128
    assert result["navigated"]["accelerated_steps"] > 0


def test_memcpy_navigation_matches_exact_copy() -> None:
    # Math: interval copy navigation is exact only if the destination byte
    # vector equals the source byte vector under both execution paths.
    result = memcpy_demo_report(length=48, max_cycles=5000)
    assert result["status"] == "exact"
    assert result["exact"]["halted"] is True
    assert result["navigated"]["halted"] is True
    assert result["navigated"]["accelerated_steps"] > 0


def test_explicit_memcpy_combo_records_combo_receipt() -> None:
    # Math: the explicit MEMCPY instruction should collapse a byte interval
    # transfer into one combo receipt while preserving the copied payload.
    result = explicit_combo_demo_report(length=32, max_cycles=2000)
    assert result["status"] == "exact"
    assert len(result["run"]["combos"]) >= 1
    assert result["run"]["combos"][0]["kind"] == "memcpy_instruction"


def test_dot_product_combo_matches_scalar_expectation() -> None:
    # Math: the memory dot-product combo must store sum_i left[i]*right[i] in
    # the output word, exactly matching the scalar arithmetic definition.
    result = dot_product_demo_report(left=(2, 4, 6, 8), right=(1, 3, 5, 7), max_cycles=2000)
    assert result["status"] == "exact"
    assert result["observed"] == result["expected"] == (2 * 1) + (4 * 3) + (6 * 5) + (8 * 7)


def test_direct_program_builders_support_manual_cpu_execution() -> None:
    # Math: a manually loaded program plus packed vector payloads should produce
    # the same endpoint as the higher-level demo helpers.
    left_addr = 0x0C00
    right_addr = 0x0D00
    result_addr = 0x1C00
    cpu = VLCPU(config=CPUConfig(enable_navigation=False, enable_instruction_recall=False))
    cpu.load_program(build_dot_product_program(length=4, left_addr=left_addr, right_addr=right_addr, result_addr=result_addr))
    cpu.load_data(left_addr, pack_u64_vector((3, 3, 3, 3)))
    cpu.load_data(right_addr, pack_u64_vector((4, 5, 6, 7)))
    report = cpu.run(max_cycles=2000)
    assert report.halted is True
    assert cpu.memory.read_u(result_addr, 32) == (3 * 4) + (3 * 5) + (3 * 6) + (3 * 7)
