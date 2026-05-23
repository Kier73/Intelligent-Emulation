from __future__ import annotations

"""Program builders and demo reports for VL_CPU Full."""

from typing import Any, Callable, Sequence

from .cpu import CPUConfig, I, INSTRUCTION_SIZE, NO_REGISTER, RunReport, VLCPU


def _store_text_program(text: str, *, console_addr: int, base: int = 0) -> list:
    # Math: the program writes one byte per character to the console interval,
    # so its observable output is exactly the input text sequence.
    program = [I("MOVI", dst=10, imm=int(console_addr))]
    for index, character in enumerate(str(text).encode("ascii", errors="replace")):
        program.append(I("MOVI", dst=0, imm=int(character)))
        program.append(I("STORE8", dst=0, src0=10))
    program.append(I("HALT"))
    return program


def build_countdown_program(*, iterations: int, output_addr: int, base: int = 0) -> list:
    # Math: the loop computes accumulator = iterations by repeated +1 and -1,
    # which matches the affine closed form recognized by VL navigation.
    loop_addr = int(base) + (2 * INSTRUCTION_SIZE)
    return [
        I("MOVI", dst=0, imm=int(iterations)),
        I("MOVI", dst=1, imm=0),
        I("ADDI", dst=1, src0=1, imm=1),
        I("ADDI", dst=0, src0=0, imm=-1),
        I("JNZ", dst=0, imm=loop_addr),
        I("MOVI", dst=2, imm=int(output_addr)),
        I("STORE256", dst=1, src0=2),
        I("HALT"),
    ]


def build_memcpy_loop_program(*, length: int, source_addr: int, dest_addr: int, result_addr: int, base: int = 0) -> list:
    # Math: the loop computes dest[i] = source[i] for i in [0, length), then
    # stores the copied length as one completion scalar.
    loop_addr = int(base) + (3 * INSTRUCTION_SIZE)
    return [
        I("MOVI", dst=0, imm=int(length)),
        I("MOVI", dst=1, imm=int(source_addr)),
        I("MOVI", dst=2, imm=int(dest_addr)),
        I("LOAD8", dst=3, src0=1),
        I("STORE8", dst=3, src0=2),
        I("ADDI", dst=1, src0=1, imm=1),
        I("ADDI", dst=2, src0=2, imm=1),
        I("ADDI", dst=0, src0=0, imm=-1),
        I("JNZ", dst=0, imm=loop_addr),
        I("MOVI", dst=4, imm=int(result_addr)),
        I("MOVI", dst=5, imm=int(length)),
        I("STORE256", dst=5, src0=4),
        I("HALT"),
    ]


def build_explicit_memcpy_program(*, length: int, source_addr: int, dest_addr: int, result_addr: int) -> list:
    # Math: the explicit combo encodes the whole byte-copy interval transfer in
    # one instruction instead of unfolding the load/store/update loop.
    return [
        I("MOVI", dst=0, imm=int(source_addr)),
        I("MOVI", dst=1, imm=int(dest_addr)),
        I("MOVI", dst=2, imm=int(length)),
        I("MEMCPY", dst=3, src0=0, src1=1, src2=2),
        I("MOVI", dst=4, imm=int(result_addr)),
        I("STORE256", dst=3, src0=4),
        I("HALT"),
    ]


def build_dot_product_program(*, length: int, left_addr: int, right_addr: int, result_addr: int) -> list:
    # Math: the combo computes sum_i left[i] * right[i] over length contiguous
    # 64-bit lanes and stores the scalar result in memory.
    return [
        I("MOVI", dst=0, imm=int(left_addr)),
        I("MOVI", dst=1, imm=int(right_addr)),
        I("MOVI", dst=2, imm=int(length)),
        I("DOTP64", dst=3, src0=0, src1=1, src2=2),
        I("MOVI", dst=4, imm=int(result_addr)),
        I("STORE256", dst=3, src0=4),
        I("HALT"),
    ]


def pack_u64_vector(values: Sequence[int]) -> bytes:
    # Math: vector packing serializes each lane into 8 little-endian bytes, so
    # the memory image is the direct product coordinate of the lane sequence.
    out = bytearray()
    for value in values:
        out.extend(int(value).to_bytes(8, "little", signed=False))
    return bytes(out)


def _cpu_for_demo(*, enable_navigation: bool, enable_instruction_recall: bool) -> VLCPU:
    # Math: each demo CPU shares one architectural parameter tuple, varying only
    # whether navigation and recall are allowed as alternate execution paths.
    config = CPUConfig(
        enable_navigation=bool(enable_navigation),
        enable_instruction_recall=bool(enable_instruction_recall),
    )
    return VLCPU(config=config)


def _run_program(
    program: list,
    *,
    enable_navigation: bool,
    enable_instruction_recall: bool,
    data_loader: Callable[[VLCPU], None] | None = None,
    max_cycles: int = 10000,
) -> tuple[VLCPU, RunReport]:
    # Math: the helper evaluates one fixed program image under one runtime mode,
    # so the returned pair is one bounded sample of that transition law.
    cpu = _cpu_for_demo(enable_navigation=enable_navigation, enable_instruction_recall=enable_instruction_recall)
    cpu.load_program(program)
    if data_loader is not None:
        data_loader(cpu)
    report = cpu.run(max_cycles=int(max_cycles))
    return cpu, report


def countdown_demo_report(*, iterations: int = 256, output_addr: int = 0x3000, max_cycles: int = 5000) -> dict[str, Any]:
    # Math: exact and navigated countdown runs are equivalent iff their stored
    # output scalars and final register digests agree.
    program = build_countdown_program(iterations=int(iterations), output_addr=int(output_addr))
    exact_cpu, exact = _run_program(program, enable_navigation=False, enable_instruction_recall=False, max_cycles=max_cycles)
    nav_cpu, navigated = _run_program(program, enable_navigation=True, enable_instruction_recall=True, max_cycles=max_cycles)
    exact_value = exact_cpu.memory.read_u(int(output_addr), 32)
    nav_value = nav_cpu.memory.read_u(int(output_addr), 32)
    return {
        "name": "vl_cpu_full_countdown",
        "status": "exact" if exact_value == nav_value == int(iterations) else "failed",
        "exact": exact.summary(),
        "navigated": navigated.summary(),
        "exact_value": int(exact_value),
        "navigated_value": int(nav_value),
    }


def memcpy_demo_report(
    *,
    length: int = 64,
    source_addr: int = 0x0800,
    dest_addr: int = 0x1000,
    result_addr: int = 0x1800,
    max_cycles: int = 5000,
) -> dict[str, Any]:
    # Math: copy correctness requires destination bytes equal source bytes under
    # both exact and navigated executions.
    payload = bytes(((index * 17) + 11) & 0xFF for index in range(int(length)))
    program = build_memcpy_loop_program(
        length=int(length),
        source_addr=int(source_addr),
        dest_addr=int(dest_addr),
        result_addr=int(result_addr),
    )

    def loader(cpu: VLCPU) -> None:
        # Math: the source interval preload fixes one deterministic copy target.
        cpu.load_data(int(source_addr), payload)

    exact_cpu, exact = _run_program(program, enable_navigation=False, enable_instruction_recall=False, data_loader=loader, max_cycles=max_cycles)
    nav_cpu, navigated = _run_program(program, enable_navigation=True, enable_instruction_recall=True, data_loader=loader, max_cycles=max_cycles)
    exact_dest = exact_cpu.memory.read_bytes(int(dest_addr), int(length))
    nav_dest = nav_cpu.memory.read_bytes(int(dest_addr), int(length))
    return {
        "name": "vl_cpu_full_memcpy_loop",
        "status": "exact" if exact_dest == nav_dest == payload else "failed",
        "payload_hex": payload.hex(),
        "exact": exact.summary(),
        "navigated": navigated.summary(),
        "destination_hex": nav_dest.hex(),
    }


def explicit_combo_demo_report(
    *,
    length: int = 48,
    source_addr: int = 0x0900,
    dest_addr: int = 0x1100,
    result_addr: int = 0x1900,
    max_cycles: int = 5000,
) -> dict[str, Any]:
    # Math: the explicit combo report succeeds only if one MEMCPY instruction
    # reproduces the original byte interval and records a combo receipt.
    payload = bytes(((index * 9) + 7) & 0xFF for index in range(int(length)))
    program = build_explicit_memcpy_program(
        length=int(length),
        source_addr=int(source_addr),
        dest_addr=int(dest_addr),
        result_addr=int(result_addr),
    )

    def loader(cpu: VLCPU) -> None:
        # Math: the explicit combo starts from one fixed source byte interval.
        cpu.load_data(int(source_addr), payload)

    cpu, report = _run_program(program, enable_navigation=False, enable_instruction_recall=False, data_loader=loader, max_cycles=max_cycles)
    copied = cpu.memory.read_bytes(int(dest_addr), int(length))
    return {
        "name": "vl_cpu_full_explicit_memcpy",
        "status": "exact" if copied == payload and len(report.combos) >= 1 else "failed",
        "run": report.summary(),
        "copied_hex": copied.hex(),
    }


def dot_product_demo_report(
    *,
    left: Sequence[int] = (1, 2, 3, 4),
    right: Sequence[int] = (5, 6, 7, 8),
    left_addr: int = 0x0A00,
    right_addr: int = 0x0B00,
    result_addr: int = 0x1A00,
    max_cycles: int = 5000,
) -> dict[str, Any]:
    # Math: the expected dot product is sum_i left[i] * right[i], evaluated in
    # the CPU word ring and compared against the stored output scalar.
    program = build_dot_product_program(
        length=len(tuple(left)),
        left_addr=int(left_addr),
        right_addr=int(right_addr),
        result_addr=int(result_addr),
    )

    def loader(cpu: VLCPU) -> None:
        # Math: left and right vectors are packed as adjacent 64-bit lane images.
        cpu.load_data(int(left_addr), pack_u64_vector(left))
        cpu.load_data(int(right_addr), pack_u64_vector(right))

    cpu, report = _run_program(program, enable_navigation=False, enable_instruction_recall=False, data_loader=loader, max_cycles=max_cycles)
    observed = cpu.memory.read_u(int(result_addr), 32)
    expected = sum(int(a) * int(b) for a, b in zip(left, right))
    return {
        "name": "vl_cpu_full_dot_product",
        "status": "exact" if int(observed) == int(expected) else "failed",
        "run": report.summary(),
        "expected": int(expected),
        "observed": int(observed),
    }


def console_demo_report(*, text: str = "VL256\n", max_cycles: int = 5000) -> dict[str, Any]:
    # Math: the console report succeeds only if the MMIO output lane reproduces
    # the exact input text written by the byte-store sequence.
    cpu = _cpu_for_demo(enable_navigation=False, enable_instruction_recall=False)
    program = _store_text_program(str(text), console_addr=int(cpu.config.console_addr))
    cpu.load_program(program)
    report = cpu.run(max_cycles=int(max_cycles))
    return {
        "name": "vl_cpu_full_console",
        "status": "exact" if report.console_text == str(text) else "failed",
        "run": report.summary(),
    }


def demo_report() -> dict[str, Any]:
    # Math: the top-level demo is the product of several bounded reports, one
    # for scalar loops, memory loops, combo instructions, and output surfaces.
    countdown = countdown_demo_report()
    memcpy = memcpy_demo_report()
    explicit = explicit_combo_demo_report()
    dot = dot_product_demo_report()
    console = console_demo_report()
    return {
        "name": "vl_cpu_full_suite",
        "status": "exact" if all(item["status"] == "exact" for item in (countdown, memcpy, explicit, dot, console)) else "failed",
        "countdown": countdown,
        "memcpy": memcpy,
        "explicit_combo": explicit,
        "dot_product": dot,
        "console": console,
    }
