"""Source-state semantic transitions for a bounded MOS 6502 instruction subset.

Predictions are derived only from the pre-instruction snapshot and static
program image. The module is deliberately partial: unsupported instructions
return an explicit unsupported result rather than inventing state changes.
"""
from __future__ import annotations

FLAG_C = 0
FLAG_Z = 1
FLAG_I = 2
FLAG_D = 3
FLAG_B = 4
FLAG_U = 5
FLAG_V = 6
FLAG_N = 7
_REGISTER_INDEX = {"A": 0, "X": 1, "Y": 2, "SP": 3}


def _nz(status: int, value: int) -> int:
    status &= ~((1 << FLAG_N) | (1 << FLAG_Z))
    if value & 0x80:
        status |= 1 << FLAG_N
    if (value & 0xFF) == 0:
        status |= 1 << FLAG_Z
    return status & 0xFF


def _set_flag(status: int, bit: int, enabled: bool) -> int:
    if enabled:
        return status | (1 << bit)
    return status & ~(1 << bit)


def _read_zp(snapshot: bytes, address: int) -> int:
    return snapshot[7 + (address & 0xFF)]


def _unsupported(opcode: int | None, pc: int | None, reason: str) -> dict:
    return {
        "schema": "intelligent_emulation.semantic_transition.v1",
        "supported": False,
        "opcode": opcode,
        "source_pc": pc,
        "next_pc": None,
        "register_updates": {},
        "status": None,
        "memory_writes": {},
        "reason": reason,
    }


def predict_semantic_transition(
    snapshot: bytes,
    program: bytes,
    *,
    load_address: int = 0x0600,
    memory: bytes | bytearray | None = None,
) -> dict:
    """Predict supported register/status/memory effects of one opcode.

    Snapshot layout is A, X, Y, SP, PC-low, PC-high, P, ZP[0..255].
    An optional full 64 KiB memory image enables reads outside zero page.
    This remains a bounded semantic side-channel, not a full emulator.
    """
    if len(snapshot) != 263:
        raise ValueError("6502 semantic prediction requires a 263-byte snapshot")
    if memory is not None:
        if not isinstance(memory, (bytes, bytearray)) or len(memory) != 65536:
            raise ValueError("full memory input must contain exactly 65536 bytes")
        if bytes(memory[:256]) != snapshot[7:]:
            raise ValueError("full memory zero page must match the source snapshot")

    pc = snapshot[4] | (snapshot[5] << 8)
    offset = pc - load_address
    if offset < 0 or offset >= len(program):
        return _unsupported(None, pc, "program counter is outside the static image")

    opcode = program[offset]
    a, x, y, sp = snapshot[:4]
    status = snapshot[6]
    register_updates: dict[str, int] = {}
    memory_writes: dict[int, int] = {}
    next_pc = (pc + 1) & 0xFFFF

    def operand(width: int = 1) -> int | None:
        if offset + width >= len(program):
            return None
        if width == 1:
            return program[offset + 1]
        return program[offset + 1] | (program[offset + 2] << 8)

    def read_memory(address: int) -> int | None:
        address &= 0xFFFF
        if memory is not None:
            return memory[address]
        if address < 256:
            return _read_zp(snapshot, address)
        return None

    def effective_address(mode: str) -> int | None:
        if mode in ("zp", "zpx", "zpy", "indx", "indy"):
            base = operand()
            if base is None:
                return None
            if mode == "zp":
                return base
            if mode == "zpx":
                return (base + x) & 0xFF
            if mode == "zpy":
                return (base + y) & 0xFF
            if mode == "indx":
                pointer = (base + x) & 0xFF
                low = _read_zp(snapshot, pointer)
                high = _read_zp(snapshot, (pointer + 1) & 0xFF)
                return (high << 8) | low
            low = _read_zp(snapshot, base)
            high = _read_zp(snapshot, (base + 1) & 0xFF)
            return (((high << 8) | low) + y) & 0xFFFF
        if mode in ("abs", "absx", "absy"):
            base = operand(2)
            if base is None:
                return None
            if mode == "absx":
                return (base + x) & 0xFFFF
            if mode == "absy":
                return (base + y) & 0xFFFF
            return base
        return None

    def set_nz(value: int) -> None:
        nonlocal status
        status = _nz(status, value)

    def adc(value: int) -> None:
        nonlocal a, status
        carry = 1 if status & (1 << FLAG_C) else 0
        binary_result = a + value + carry
        status = _set_flag(
            status, FLAG_V, bool((~(a ^ value) & (a ^ binary_result) & 0x80))
        )
        if status & (1 << FLAG_D):
            low = (a & 0x0F) + (value & 0x0F) + carry
            low_carry = low > 0x09
            if low_carry:
                low = (low - 0x0A) & 0x0F
            high = (a >> 4) + (value >> 4) + int(low_carry)
            intermediate_negative = bool(high & 0x08)
            overflow = bool(
                (((a >> 7) & 1) ^ int(intermediate_negative))
                & (((value >> 7) & 1) ^ int(intermediate_negative))
            )
            decimal_carry = high > 0x09
            if decimal_carry:
                high = (high - 0x0A) & 0x0F
            status = _set_flag(status, FLAG_C, decimal_carry)
            status = _set_flag(status, FLAG_V, overflow)
            status = _set_flag(status, FLAG_N, intermediate_negative)
            # NMOS 6502 Z is taken from the unadjusted binary ALU result.
            status = _set_flag(status, FLAG_Z, (binary_result & 0xFF) == 0)
            a = ((high << 4) | low) & 0xFF
            return
        status = _set_flag(status, FLAG_C, binary_result > 0xFF)
        a = binary_result & 0xFF
        set_nz(a)

    def sbc(value: int) -> None:
        nonlocal a, status
        carry = 1 if status & (1 << FLAG_C) else 0
        binary_result = a - value - (1 - carry)
        status = _set_flag(status, FLAG_C, binary_result >= 0)
        status = _set_flag(
            status, FLAG_V, bool((a ^ value) & (a ^ binary_result) & 0x80)
        )
        status = _set_flag(status, FLAG_N, bool(binary_result & 0x80))
        status = _set_flag(status, FLAG_Z, (binary_result & 0xFF) == 0)
        if status & (1 << FLAG_D):
            low = (a & 0x0F) - (value & 0x0F) - (1 - carry)
            high = (a >> 4) - (value >> 4)
            if low < 0:
                low -= 0x06
                high -= 1
            if high < 0:
                high -= 0x06
            a = (((high << 4) & 0xF0) | (low & 0x0F)) & 0xFF
            return
        a = binary_result & 0xFF

    # Immediate operations whose source byte is present in the static image.
    immediate = operand()
    if opcode in (0xA9, 0xA2, 0xA0, 0x69, 0xE9, 0x29, 0x09, 0x49, 0xC9, 0xE0, 0xC0):
        if immediate is None:
            return _unsupported(opcode, pc, "truncated immediate operand")
        next_pc = (pc + 2) & 0xFFFF
        if opcode == 0xA9:
            a = immediate; set_nz(a)
        elif opcode == 0xA2:
            x = immediate; set_nz(x)
        elif opcode == 0xA0:
            y = immediate; set_nz(y)
        elif opcode == 0x69:
            adc(immediate)
        elif opcode == 0xE9:
            sbc(immediate)
        elif opcode == 0x29:
            a &= immediate; set_nz(a)
        elif opcode == 0x09:
            a |= immediate; set_nz(a)
        elif opcode == 0x49:
            a ^= immediate; set_nz(a)
        else:
            register = a if opcode == 0xC9 else x if opcode == 0xE0 else y
            result = register - immediate
            status = _set_flag(status, FLAG_C, register >= immediate)
            set_nz(result & 0xFF)

    # Memory loads, arithmetic, logic and compare operations.
    elif opcode in (
        0xA5, 0xB5, 0xAD, 0xBD, 0xB9, 0xA1, 0xB1,
        0xA6, 0xAE, 0xA4, 0xAC,
        0x65, 0x6D, 0xE5, 0xED, 0x25, 0x05, 0x45, 0xC5, 0xCD,
    ):
        modes = {
            0xA5: "zp", 0xB5: "zpx", 0xAD: "abs",
            0xBD: "absx", 0xB9: "absy", 0xA1: "indx", 0xB1: "indy",
            0xA6: "zp", 0xAE: "abs", 0xA4: "zp", 0xAC: "abs",
            0x65: "zp", 0x6D: "abs", 0xE5: "zp", 0xED: "abs",
            0x25: "zp", 0x05: "zp", 0x45: "zp",
            0xC5: "zp", 0xCD: "abs",
        }
        mode = modes[opcode]
        address = effective_address(mode)
        if address is None:
            return _unsupported(opcode, pc, "truncated or unresolved memory operand")
        value = read_memory(address)
        if value is None:
            return _unsupported(
                opcode, pc,
                "effective memory address is outside observed zero page; provide full memory",
            )
        operand_bytes = 1 if mode in ("zp", "zpx", "zpy", "indx", "indy") else 2
        next_pc = (pc + 1 + operand_bytes) & 0xFFFF
        if opcode in (0xA5, 0xB5, 0xAD, 0xBD, 0xB9, 0xA1, 0xB1):
            a = value; set_nz(a)
        elif opcode in (0xA6, 0xAE):
            x = value; set_nz(x)
        elif opcode in (0xA4, 0xAC):
            y = value; set_nz(y)
        elif opcode in (0x65, 0x6D):
            adc(value)
        elif opcode in (0xE5, 0xED):
            sbc(value)
        elif opcode == 0x25:
            a &= value; set_nz(a)
        elif opcode == 0x05:
            a |= value; set_nz(a)
        elif opcode == 0x45:
            a ^= value; set_nz(a)
        else:
            result = a - value
            status = _set_flag(status, FLAG_C, a >= value)
            set_nz(result & 0xFF)

    # Store operations: full 16-bit destination calculation; only zero-page
    # writes can be represented in the current snapshot, but all are reported.
    elif opcode in (0x85, 0x95, 0x8D, 0x9D, 0x99, 0x86, 0x8E, 0x84, 0x8C):
        source = a if opcode in (0x85, 0x95, 0x8D, 0x9D, 0x99) else x if opcode in (0x86, 0x8E) else y
        if opcode in (0x85, 0x95, 0x86, 0x84):
            base = operand()
            if base is None:
                return _unsupported(opcode, pc, "truncated zero-page operand")
            address = (base + x) & 0xFF if opcode == 0x95 else base
            next_pc = (pc + 2) & 0xFFFF
        else:
            base = operand(2)
            if base is None:
                return _unsupported(opcode, pc, "truncated absolute operand")
            if opcode == 0x9D:
                address = (base + x) & 0xFFFF
            elif opcode == 0x99:
                address = (base + y) & 0xFFFF
            else:
                address = base
            next_pc = (pc + 3) & 0xFFFF
        memory_writes[address] = source

    # Read-modify-write operations. Absolute INC/DEC require full memory
    # when the target address is outside the observed zero page.
    elif opcode in (0xE6, 0xC6, 0xEE, 0xCE, 0x06, 0x46, 0x26, 0x66):
        mode = "abs" if opcode in (0xEE, 0xCE) else "zp"
        address = effective_address(mode)
        if address is None:
            return _unsupported(opcode, pc, "truncated memory operand")
        value = read_memory(address)
        if value is None:
            return _unsupported(
                opcode, pc,
                "read-modify-write address is outside observed zero page; provide full memory",
            )
        old_carry = 1 if status & (1 << FLAG_C) else 0
        if opcode in (0xE6, 0xEE):
            value = (value + 1) & 0xFF
            set_nz(value)
        elif opcode in (0xC6, 0xCE):
            value = (value - 1) & 0xFF
            set_nz(value)
        elif opcode == 0x06:
            status = _set_flag(status, FLAG_C, bool(value & 0x80))
            value = (value << 1) & 0xFF
            set_nz(value)
        elif opcode == 0x46:
            status = _set_flag(status, FLAG_C, bool(value & 0x01))
            value >>= 1
            set_nz(value)
        elif opcode == 0x26:
            status = _set_flag(status, FLAG_C, bool(value & 0x80))
            value = ((value << 1) | old_carry) & 0xFF
            set_nz(value)
        else:
            status = _set_flag(status, FLAG_C, bool(value & 0x01))
            value = (value >> 1) | (0x80 if old_carry else 0)
            set_nz(value)
        memory_writes[address] = value
        next_pc = (pc + (3 if mode == "abs" else 2)) & 0xFFFF

    # Register increments/decrements and transfers.
    elif opcode in (0xE8, 0xC8, 0xCA, 0x88, 0xAA, 0xA8, 0x8A, 0x98, 0x9A, 0xBA):
        if opcode == 0xE8:
            x = (x + 1) & 0xFF; set_nz(x)
        elif opcode == 0xC8:
            y = (y + 1) & 0xFF; set_nz(y)
        elif opcode == 0xCA:
            x = (x - 1) & 0xFF; set_nz(x)
        elif opcode == 0x88:
            y = (y - 1) & 0xFF; set_nz(y)
        elif opcode == 0xAA:
            x = a; set_nz(x)
        elif opcode == 0xA8:
            y = a; set_nz(y)
        elif opcode == 0x8A:
            a = x; set_nz(a)
        elif opcode == 0x98:
            a = y; set_nz(a)
        elif opcode == 0x9A:
            sp = x
        else:
            x = sp; set_nz(x)

    # Accumulator shifts and rotates.
    elif opcode in (0x0A, 0x4A, 0x2A, 0x6A):
        old_carry = 1 if status & (1 << FLAG_C) else 0
        if opcode == 0x0A:
            status = _set_flag(status, FLAG_C, bool(a & 0x80))
            a = (a << 1) & 0xFF
        elif opcode == 0x4A:
            status = _set_flag(status, FLAG_C, bool(a & 0x01))
            a >>= 1
        elif opcode == 0x2A:
            status = _set_flag(status, FLAG_C, bool(a & 0x80))
            a = ((a << 1) | old_carry) & 0xFF
        else:
            status = _set_flag(status, FLAG_C, bool(a & 0x01))
            a = (a >> 1) | (0x80 if old_carry else 0)
        set_nz(a)

    # Conditional branches use only the pre-instruction status flags.
    elif opcode in (0xF0, 0xD0, 0xB0, 0x90, 0x10, 0x30, 0x70, 0x50):
        displacement = operand()
        if displacement is None:
            return _unsupported(opcode, pc, "truncated relative operand")
        signed = displacement - 256 if displacement & 0x80 else displacement
        next_pc = (pc + 2) & 0xFFFF
        conditions = {
            0xF0: bool(status & (1 << FLAG_Z)),
            0xD0: not bool(status & (1 << FLAG_Z)),
            0xB0: bool(status & (1 << FLAG_C)),
            0x90: not bool(status & (1 << FLAG_C)),
            0x10: not bool(status & (1 << FLAG_N)),
            0x30: bool(status & (1 << FLAG_N)),
            0x70: bool(status & (1 << FLAG_V)),
            0x50: not bool(status & (1 << FLAG_V)),
        }
        if conditions[opcode]:
            next_pc = (next_pc + signed) & 0xFFFF

    # Direct absolute JMP and zero-page-addressed indirect JMP.
    elif opcode == 0x4C:
        target = operand(2)
        if target is None:
            return _unsupported(opcode, pc, "truncated absolute jump target")
        next_pc = target
    elif opcode == 0x6C:
        pointer = operand(2)
        if pointer is None:
            return _unsupported(opcode, pc, "truncated indirect jump pointer")
        if pointer >= 256:
            return _unsupported(opcode, pc, "indirect jump pointer is outside observed zero page")
        low = _read_zp(snapshot, pointer)
        high_address = (pointer & 0xFF00) | ((pointer + 1) & 0xFF)
        high = _read_zp(snapshot, high_address)
        next_pc = (high << 8) | low

    # Single-flag operations and NOP.
    elif opcode in (0x18, 0x38, 0xB8, 0xD8, 0xF8, 0x58, 0x78, 0xEA):
        bit_value = {
            0x18: (FLAG_C, False), 0x38: (FLAG_C, True),
            0xB8: (FLAG_V, False), 0xD8: (FLAG_D, False),
            0xF8: (FLAG_D, True), 0x58: (FLAG_I, False),
            0x78: (FLAG_I, True),
        }.get(opcode)
        if bit_value is not None:
            status = _set_flag(status, bit_value[0], bit_value[1])

    else:
        return _unsupported(opcode, pc, "opcode is outside the semantic predictor subset")

    for name, value in (("A", a), ("X", x), ("Y", y), ("SP", sp)):
        if value != snapshot[_REGISTER_INDEX[name]]:
            register_updates[name] = value & 0xFF

    return {
        "schema": "intelligent_emulation.semantic_transition.v1",
        "supported": True,
        "opcode": opcode,
        "source_pc": pc,
        "next_pc": next_pc,
        "register_updates": register_updates,
        "status": status & 0xFF if status != snapshot[6] else None,
        "memory_writes": memory_writes,
        "reason": None,
    }



def compose_semantic_transition(
    source_snapshot: bytes,
    recurrence_snapshot: bytes,
    semantic_prediction: dict,
    *,
    active_lanes: set[int] | frozenset[int] = frozenset(),
    source_trusted: bool = True,
) -> dict:
    """Compose a complete supported semantic transition with recurrence.

    Semantic execution is authoritative only when its source state is trusted.
    In that case, start from the source state (so known non-writes remain
    unchanged), apply the complete supported transition, and retain every
    disagreement with an active recurrence model. If source trust is absent,
    fall back to recurrence rather than propagating ungrounded semantics.
    """
    if len(source_snapshot) != 263 or len(recurrence_snapshot) != 263:
        raise ValueError("semantic composition requires 263-byte snapshots")
    if not semantic_prediction.get("supported", False) or not source_trusted:
        return {
            "snapshot": bytes(recurrence_snapshot),
            "semantic_applied": False,
            "blocked_by_untrusted_source": bool(
                semantic_prediction.get("supported", False) and not source_trusted
            ),
            "semantic_only_fields": [],
            "agreements": [],
            "conflicts": [],
            "out_of_snapshot_writes": dict(semantic_prediction.get("memory_writes", {}))
                if semantic_prediction.get("supported", False) else {},
        }

    semantic_state = bytearray(source_snapshot)
    indices = {"A": 0, "X": 1, "Y": 2, "SP": 3}
    for name, index in indices.items():
        semantic_state[index] = semantic_prediction.get(
            "register_updates", {}
        ).get(name, source_snapshot[index]) & 0xFF
    status = semantic_prediction.get("status")
    semantic_state[6] = (
        source_snapshot[6] if status is None else status & 0xFF
    )
    next_pc = semantic_prediction["next_pc"]
    semantic_state[4] = next_pc & 0xFF
    semantic_state[5] = (next_pc >> 8) & 0xFF

    outside: dict[int, int] = {}
    for address, value in semantic_prediction.get("memory_writes", {}).items():
        if 0 <= address < 256:
            semantic_state[7 + address] = value & 0xFF
        else:
            outside[address] = value & 0xFF

    field_names = {
        0: "A", 1: "X", 2: "Y", 3: "SP",
        4: "PC.low", 5: "PC.high", 6: "P",
    }
    semantic_only: list[str] = []
    agreements: list[str] = []
    conflicts: list[dict[str, int | str]] = []
    for lane, semantic_value in enumerate(semantic_state):
        field_name = field_names.get(lane, f"ZP:{lane - 7:02X}")
        recurrence_value = recurrence_snapshot[lane]
        if recurrence_value == semantic_value:
            agreements.append(field_name)
        elif lane in active_lanes:
            conflicts.append({
                "field": field_name,
                "lane": lane,
                "recurrence_value": recurrence_value,
                "semantic_value": semantic_value,
            })
        else:
            semantic_only.append(field_name)

    return {
        "snapshot": bytes(semantic_state),
        "semantic_applied": True,
        "blocked_by_untrusted_source": False,
        "semantic_only_fields": semantic_only,
        "agreements": agreements,
        "conflicts": conflicts,
        "out_of_snapshot_writes": outside,
    }



class TransitionEvidenceLedger:
    """Accumulate support/refutation without collapsing contradictory outcomes.

    Claims are keyed by source-state digest, program digest and declared
    observation scope. A recognized opcode is a candidate model, not evidence
    that the target followed that transition.
    """

    def __init__(self) -> None:
        self._claims: dict[tuple[str, str, str], dict[str, int | bool]] = {}

    def record(
        self,
        source_state_digest: str,
        program_digest: str,
        scope: str,
        matches: bool | None,
    ) -> dict:
        if not all(isinstance(value, str) and value for value in (
            source_state_digest, program_digest, scope
        )):
            raise ValueError("evidence keys and scope must be non-empty strings")
        if matches is not None and type(matches) is not bool:
            raise ValueError("matches must be bool or None")
        key = (source_state_digest, program_digest, scope)
        claim = self._claims.setdefault(
            key, {"supports": False, "refutes": False, "comparisons": 0, "unknown": 0}
        )
        if matches is None:
            claim["unknown"] += 1
        else:
            claim["comparisons"] += 1
            if matches:
                claim["supports"] = True
            else:
                claim["refutes"] = True
        supports = bool(claim["supports"])
        refutes = bool(claim["refutes"])
        status = (
            "conflict" if supports and refutes
            else "support_only" if supports
            else "refutation_only" if refutes
            else "neither"
        )
        return {
            "status": status,
            "supports": supports,
            "refutes": refutes,
            "comparisons": claim["comparisons"],
            "unknown_observations": claim["unknown"],
        }

    def summary(self) -> dict:
        counts = {
            "neither": 0, "support_only": 0,
            "refutation_only": 0, "conflict": 0,
        }
        for claim in self._claims.values():
            supports = bool(claim["supports"])
            refutes = bool(claim["refutes"])
            status = (
                "conflict" if supports and refutes
                else "support_only" if supports
                else "refutation_only" if refutes
                else "neither"
            )
            counts[status] += 1
        return {
            "schema": "intelligent_emulation.transition_evidence_ledger.v1",
            "scope": "claims grouped by source-state digest, program digest and observation projection",
            "claim_count": len(self._claims),
            "status_counts": counts,
            "comparison_count": sum(int(item["comparisons"]) for item in self._claims.values()),
            "unknown_observation_count": sum(int(item["unknown"]) for item in self._claims.values()),
        }
