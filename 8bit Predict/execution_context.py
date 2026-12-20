"""Pre-instruction context extraction from emulator state or serialized snapshots."""
from __future__ import annotations

from emu6502 import CPU6502
from opcode_semantics import describe_opcode


def context_from_cpu(cpu: CPU6502) -> dict[str, str]:
    """Describe the next instruction from the current, pre-execution CPU state."""
    pc = cpu.pc
    opcode = cpu.read(pc)
    flags = cpu.p & 0xC3  # N, V, Z, C
    semantics = describe_opcode(opcode)
    return {
        **semantics,
        "pc": f"{pc:04X}",
        "opcode": f"{opcode:02X}",
        "opcode_group": f"{opcode >> 5:03b}",
        "flags": f"{flags:02X}",
        "opcode_flags": f"{opcode:02X}:{flags:02X}",
        "pc_opcode": f"{pc:04X}:{opcode:02X}",
        "pc_opcode_flags": f"{pc:04X}:{opcode:02X}:{flags:02X}",
        "register_bucket": f"{cpu.a >> 6}{cpu.x >> 6}{cpu.y >> 6}",
        "operation_flags": f"{semantics['operation']}:{flags:02X}",
        "family_flags": f"{semantics['operation_family']}:{flags:02X}",
        "pc_operation": f"{pc:04X}:{semantics['operation']}",
        "pc_operation_mode": f"{pc:04X}:{semantics['operation_mode']}",
        "family_destination": f"{semantics['operation_family']}:{semantics['destination']}",
    }


def context_from_snapshot(
    snapshot: bytes,
    program: bytes,
    *,
    load_address: int = 0x0600,
) -> dict[str, str]:
    """Reconstruct source-side context from a 6502 snapshot and static program.

    Snapshot schema is A, X, Y, SP, PC-low, PC-high, P, then 256 zero-page
    bytes. Static program bytes outside zero page are restored from the supplied
    program image. Stack-page memory and other writable RAM are not captured;
    self-modifying code is not supported.
    """
    if len(snapshot) != 263:
        raise ValueError("6502 context extraction requires a 263-byte snapshot")
    cpu = CPU6502()
    cpu.load_program(program, addr=load_address)
    cpu.a, cpu.x, cpu.y, cpu.sp = snapshot[0:4]
    cpu.pc = snapshot[4] | (snapshot[5] << 8)
    cpu.p = snapshot[6]
    cpu.memory[0:256] = snapshot[7:263]
    return context_from_cpu(cpu)


def capture_execution_contexts(
    program: bytes,
    count: int,
    *,
    load_address: int = 0x0600,
) -> list[dict[str, str]]:
    """Capture one pre-instruction context per snapshot in a real emulator run."""
    if count < 1:
        raise ValueError("count must be positive")
    cpu = CPU6502()
    cpu.load_program(program, addr=load_address)
    contexts = []
    for _ in range(count):
        if cpu.halted:
            raise ValueError("program halted before requested context count")
        contexts.append(context_from_cpu(cpu))
        cpu.step()
    return contexts


def capture_memory_access_traces(
    program: bytes,
    instruction_count: int,
    *,
    load_address: int = 0x0600,
) -> list[dict]:
    """Capture actual read/write footprints for each executed instruction.

    Traces are evaluation evidence only; they are not supplied to the
    predictor as future context.
    """
    if instruction_count < 1:
        raise ValueError("instruction_count must be positive")
    cpu = CPU6502()
    cpu.load_program(program, addr=load_address)
    cpu.trace_memory_accesses = True
    traces = []
    for _ in range(instruction_count):
        if cpu.halted:
            raise ValueError("program halted before requested access trace count")
        source_pc = cpu.pc
        opcode = cpu.memory[source_pc]
        cpu.step()
        accesses = []
        for index, (kind, address, value) in enumerate(cpu.last_memory_accesses):
            role = "opcode_fetch" if index == 0 and kind == "read" and address == source_pc else kind
            accesses.append({
                "kind": kind,
                "role": role,
                "address": address,
                "value": value,
            })
        reads = [item for item in accesses if item["kind"] == "read"]
        writes = [item for item in accesses if item["kind"] == "write"]
        traces.append({
            "source_pc": source_pc,
            "opcode": opcode,
            "accesses": accesses,
            "read_addresses": [item["address"] for item in reads],
            "write_addresses": [item["address"] for item in writes],
        })
    return traces
