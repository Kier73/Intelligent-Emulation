"""Deterministic randomized differential checks for bounded 6502 semantics.

The local CPU emulator is the execution comparator, not an independent
hardware/ISA oracle. These tests broaden state and operand coverage while
keeping every trial reproducible. External-core differential validation remains
a separate follow-up.
"""
from __future__ import annotations

import random
import unittest

from emu6502 import CPU6502
from semantic_transition_predictor import predict_semantic_transition


SUPPORTED_OPCODES = (
    # Immediate loads, arithmetic, logic and compares.
    0xA9, 0xA2, 0xA0, 0x69, 0xE9, 0x29, 0x09, 0x49, 0xC9, 0xE0, 0xC0,
    # Memory reads, arithmetic, logic and compares.
    0xA5, 0xB5, 0xAD, 0xBD, 0xB9, 0xA1, 0xB1, 0xA6, 0xAE, 0xA4, 0xAC,
    0x65, 0x6D, 0xE5, 0xED, 0x25, 0x05, 0x45, 0xC5, 0xCD,
    # Stores.
    0x85, 0x95, 0x8D, 0x9D, 0x99, 0x86, 0x8E, 0x84, 0x8C,
    # Memory read/modify/write operations.
    0xE6, 0xC6, 0x06, 0x46, 0x26, 0x66, 0xEE, 0xCE,
    # Register operations and accumulator shifts/rotates.
    0xE8, 0xC8, 0xCA, 0x88, 0xAA, 0xA8, 0x8A, 0x98, 0x9A, 0xBA,
    0x0A, 0x4A, 0x2A, 0x6A,
    # Branches, direct JMP, supported zero-page-indirect JMP, flags and NOP.
    0xF0, 0xD0, 0xB0, 0x90, 0x10, 0x30, 0x70, 0x50, 0x4C, 0x6C,
    0x18, 0x38, 0xB8, 0xD8, 0xF8, 0x58, 0x78, 0xEA,
)


class RandomizedSemanticDifferentialTests(unittest.TestCase):
    def test_supported_opcodes_over_randomized_source_states(self):
        rng = random.Random(0x6502_2026)
        trials_per_opcode = 20
        comparisons = 0

        for opcode in SUPPORTED_OPCODES:
            for trial in range(trials_per_opcode):
                # A full memory image makes absolute/indexed/indirect reads
                # observable. Clear decimal mode because this bounded model
                # currently specifies binary ADC/SBC semantics.
                memory = bytearray(rng.randbytes(65536))
                a, x, y, sp = (rng.randrange(256) for _ in range(4))
                status = 0x20 | (rng.randrange(256) & ~0x18)

                operand_low = rng.randrange(256)
                # The current semantic predictor deliberately supports the
                # indirect JMP form only when its pointer is in zero page.
                operand_high = 0 if opcode == 0x6C else rng.randrange(256)
                program = bytes((opcode, operand_low, operand_high, 0xEA))

                cpu = CPU6502(a=a, x=x, y=y, sp=sp, p=status)
                cpu.memory[:] = memory
                cpu.load_program(program, addr=0x0600)
                cpu.trace_memory_accesses = True

                source = cpu.snapshot()
                prediction = predict_semantic_transition(
                    source, program, load_address=0x0600,
                    memory=bytes(cpu.memory),
                )
                self.assertTrue(
                    prediction["supported"],
                    (f"opcode=0x{opcode:02X}, trial={trial}, "
                     f"reason={prediction['reason']}"),
                )

                cpu.step()
                target = cpu.snapshot()

                for name, index in (("A", 0), ("X", 1), ("Y", 2), ("SP", 3)):
                    expected = prediction["register_updates"].get(name, source[index])
                    self.assertEqual(
                        target[index], expected,
                        (f"opcode=0x{opcode:02X}, trial={trial}, register={name}"),
                    )

                expected_status = (
                    source[6] if prediction["status"] is None
                    else prediction["status"]
                )
                self.assertEqual(
                    target[6], expected_status,
                    (f"opcode=0x{opcode:02X}, trial={trial}, status"),
                )
                actual_pc = target[4] | (target[5] << 8)
                self.assertEqual(
                    actual_pc, prediction["next_pc"],
                    (f"opcode=0x{opcode:02X}, trial={trial}, PC"),
                )

                actual_writes = {
                    address: value
                    for kind, address, value in cpu.last_memory_accesses
                    if kind == "write"
                }
                self.assertEqual(
                    prediction["memory_writes"], actual_writes,
                    (f"opcode=0x{opcode:02X}, trial={trial}, writes"),
                )
                comparisons += 1

        self.assertEqual(comparisons, len(SUPPORTED_OPCODES) * trials_per_opcode)


if __name__ == "__main__":
    unittest.main()
