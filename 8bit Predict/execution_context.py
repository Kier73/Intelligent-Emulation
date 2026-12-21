"""Pre-instruction context extraction from emulator state or serialized snapshots."""
from __future__ import annotations

from emu6502 import CPU6502
from opcode_semantics import describe_opcode


def _effective_address(cpu: CPU6502, mode: str) -> int | None:
    pc = cpu.pc
    operand_address = (pc + 1) & 0xFFFF
    low = cpu.memory[operand_address]
    high = cpu.memory[(operand_address + 1) & 0xFFFF]
    absolute = low | (high << 8)
    if mode == "zp":
        return low
    if mode == "zpx":
        return (low + cpu.x) & 0xFF
    if mode == "zpy":
        return (low + cpu.y) & 0xFF
    if mode == "abs":
        return absolute
    if mode == "absx":
        return (absolute + cpu.x) & 0xFFFF
    if mode == "absy":
        return (absolute + cpu.y) & 0xFFFF
    if mode == "indx":
        pointer = (low + cpu.x) & 0xFF
        return cpu.memory[pointer] | (cpu.memory[(pointer + 1) & 0xFF] << 8)
    if mode == "indy":
        base = cpu.memory[low] | (cpu.memory[(low + 1) & 0xFF] << 8)
        return (base + cpu.y) & 0xFFFF
    if mode == "ind":
        return cpu.read16_bug(absolute)
    if mode == "rel":
        displacement = low if low < 0x80 else low - 0x100
        return (pc + 2 + displacement) & 0xFFFF
    return None


def _memory_write_value(cpu: CPU6502, operation: str, address: int) -> tuple[int | None, str, str]:
    if operation == "STA":
        return cpu.a, "A", "store"
    if operation == "STX":
        return cpu.x, "X", "store"
    if operation == "STY":
        return cpu.y, "Y", "store"
    old = cpu.read(address)
    if operation == "INC":
        return (old + 1) & 0xFF, "memory", "read-modify-write"
    if operation == "DEC":
        return (old - 1) & 0xFF, "memory", "read-modify-write"
    if operation == "ASL":
        return (old << 1) & 0xFF, "memory", "read-modify-write"
    if operation == "LSR":
        return old >> 1, "memory", "read-modify-write"
    if operation == "ROL":
        return ((old << 1) | int(cpu._flag(0))) & 0xFF, "memory", "read-modify-write"
    if operation == "ROR":
        return ((old >> 1) | (int(cpu._flag(0)) << 7)) & 0xFF, "memory", "read-modify-write"
    return None, "none", "none"


def context_from_cpu(cpu: CPU6502) -> dict[str, str]:
    """Describe the next instruction from the current, pre-execution CPU state."""
    pc = cpu.pc
    opcode = cpu.read(pc)
    flags = cpu.p & 0xC3  # N, V, Z, C
    semantics = describe_opcode(opcode)
    effective_address = _effective_address(cpu, semantics["addressing_mode"])
    memory_write_address = None
    memory_write_value = None
    memory_write_source = "none"
    memory_write_role = "none"
    if semantics["memory_effect"] in ("write", "read-write") and effective_address is not None:
        memory_write_address = effective_address
        memory_write_value, memory_write_source, memory_write_role = _memory_write_value(
            cpu, semantics["operation"], effective_address
        )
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
        "accumulator": f"{cpu.a:02X}",
        "x_register": f"{cpu.x:02X}",
        "y_register": f"{cpu.y:02X}",
        "operation_flags": f"{semantics['operation']}:{flags:02X}",
        "family_flags": f"{semantics['operation_family']}:{flags:02X}",
        "pc_operation": f"{pc:04X}:{semantics['operation']}",
        "pc_operation_mode": f"{pc:04X}:{semantics['operation_mode']}",
        "family_destination": f"{semantics['operation_family']}:{semantics['destination']}",
        "effective_address": f"{effective_address:04X}" if effective_address is not None else "none",
        "effective_address_bucket": f"{effective_address >> 4:03X}" if effective_address is not None else "none",
        "memory_region": (
            "zero-page" if effective_address is not None and effective_address < 0x100
            else "stack" if effective_address is not None and 0x100 <= effective_address < 0x200
            else "other" if effective_address is not None else "none"
        ),
        "memory_write_address": f"{memory_write_address:04X}" if memory_write_address is not None else "none",
        "memory_write_value": f"{memory_write_value:02X}" if memory_write_value is not None else "none",
        "memory_write_source": memory_write_source,
        "memory_write_role": memory_write_role,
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
