import unittest

from emu6502 import CPU6502
from semantic_transition_predictor import (
    compose_semantic_transition, predict_semantic_transition,
    TransitionEvidenceLedger,
)


class SemanticTransitionPredictorTests(unittest.TestCase):
    def predict_and_compare(self, program, *, a=0, x=0, y=0, p=0x24, zp=None):
        cpu = CPU6502(a=a, x=x, y=y, p=p)
        if zp:
            for address, value in zp.items():
                cpu.memory[address] = value
        cpu.load_program(program)
        cpu.trace_memory_accesses = True
        before = cpu.snapshot()
        predicted = predict_semantic_transition(before, program)
        self.assertTrue(predicted["supported"], predicted["reason"])
        cpu.step()
        after = cpu.snapshot()
        for name, index in (("A", 0), ("X", 1), ("Y", 2), ("SP", 3)):
            expected = predicted["register_updates"].get(name, before[index])
            self.assertEqual(after[index], expected, (program[0], name))
        expected_status = predicted["status"] if predicted["status"] is not None else before[6]
        self.assertEqual(after[6], expected_status, program[0])
        self.assertEqual(predicted["next_pc"], after[4] | (after[5] << 8), program[0])
        actual_writes = {
            address: value for kind, address, value in cpu.last_memory_accesses
            if kind == "write"
        }
        self.assertEqual(predicted["memory_writes"], actual_writes, program[0])
        return predicted

    def test_immediate_load_and_flag_effects(self):
        self.predict_and_compare(bytes((0xA9, 0x80)))
        self.predict_and_compare(bytes((0xA2, 0x00)))
        self.predict_and_compare(bytes((0xA0, 0x7F)))

    def test_predictor_matches_nmos_decimal_adc_and_sbc(self):
        # NMOS decimal mode stores BCD-adjusted A while N/Z/V reflect the
        # unadjusted binary ALU result and C reflects decimal carry/no-borrow.
        self.predict_and_compare(bytes([0x69, 0x55]), a=0x45, p=0x2C)
        self.predict_and_compare(bytes([0x69, 0x01]), a=0x09, p=0x2C)
        self.predict_and_compare(bytes([0xE9, 0x01]), a=0x00, p=0x2D)
        self.predict_and_compare(bytes([0xE9, 0x01]), a=0x10, p=0x2D)

    def test_adc_and_sbc_boundary_flags(self):
        self.predict_and_compare(bytes((0x69, 0x01)), a=0x7F, p=0x24)
        self.predict_and_compare(bytes((0x69, 0x00)), a=0xFF, p=0x25)
        self.predict_and_compare(bytes((0xE9, 0x01)), a=0x00, p=0x25)

    def test_full_memory_addressing_modes_and_absolute_rmw(self):
        cases = (
            (bytes((0xAD, 0x34, 0x12)), {0x1234: 0x9A}, {}),
            (bytes((0xBD, 0x30, 0x12)), {0x1232: 0x5B}, {"x": 2}),
            (bytes((0xA1, 0x10)), {0x20: 0x34, 0x21: 0x12, 0x1234: 0xA5}, {"x": 0x10}),
            (bytes((0xB1, 0x10)), {0x10: 0x33, 0x11: 0x12, 0x1234: 0xA5}, {"y": 1}),
            (bytes((0xEE, 0x34, 0x12)), {0x1234: 0xFF}, {}),
        )
        for program, memory_values, registers in cases:
            cpu = CPU6502(
                a=0x37, x=registers.get("x", 0),
                y=registers.get("y", 0), p=0x25,
            )
            for address, value in memory_values.items():
                cpu.memory[address] = value
            cpu.load_program(program)
            cpu.trace_memory_accesses = True
            before = cpu.snapshot()
            predicted = predict_semantic_transition(
                before, program, memory=bytes(cpu.memory)
            )
            self.assertTrue(predicted["supported"], predicted["reason"])
            cpu.step()
            after = cpu.snapshot()
            for name, index in (("A", 0), ("X", 1), ("Y", 2), ("SP", 3)):
                self.assertEqual(
                    after[index],
                    predicted["register_updates"].get(name, before[index]),
                )
            expected_status = predicted["status"] if predicted["status"] is not None else before[6]
            self.assertEqual(after[6], expected_status)
            self.assertEqual(predicted["next_pc"], after[4] | (after[5] << 8))
            actual_writes = {
                address: value for kind, address, value in cpu.last_memory_accesses
                if kind == "write"
            }
            self.assertEqual(predicted["memory_writes"], actual_writes)

    def test_absolute_read_without_full_memory_is_explicitly_unsupported(self):
        cpu = CPU6502()
        program = bytes((0xAD, 0x34, 0x12))
        cpu.load_program(program)
        result = predict_semantic_transition(cpu.snapshot(), program)
        self.assertFalse(result["supported"])
        self.assertIn("provide full memory", result["reason"])

    def test_zero_page_load_arithmetic_and_logic(self):
        for program in (
            bytes((0xA5, 0x20)), bytes((0xB5, 0x20)),
            bytes((0x65, 0x20)), bytes((0xE5, 0x20)),
            bytes((0x25, 0x20)), bytes((0x05, 0x20)),
            bytes((0x45, 0x20)), bytes((0xC5, 0x20)),
        ):
            self.predict_and_compare(program, a=0x91, x=3, zp={0x20: 0x27, 0x23: 0x44})

    def test_zero_page_read_modify_write_operations(self):
        for opcode in (0xE6, 0xC6, 0x06, 0x46, 0x26, 0x66):
            self.predict_and_compare(
                bytes((opcode, 0x20)), a=0x55, p=0x25, zp={0x20: 0x81}
            )
        self.predict_and_compare(bytes((0xE6, 0x20)), p=0x24, zp={0x20: 0xFF})
        self.predict_and_compare(bytes((0xC6, 0x20)), p=0x24, zp={0x20: 0x01})

    def test_register_arithmetic_and_transfers(self):
        for opcode in (0xE8, 0xC8, 0xCA, 0x88, 0xAA, 0xA8, 0x8A, 0x98, 0x9A, 0xBA):
            self.predict_and_compare(bytes((opcode,)), a=0xF0, x=0xFF, y=0x02)

    def test_accumulator_shifts_and_rotates(self):
        for opcode in (0x0A, 0x4A, 0x2A, 0x6A):
            self.predict_and_compare(bytes((opcode,)), a=0x81, p=0x25)

    def test_conditional_branches_match_emulator_for_taken_and_untaken_cases(self):
        cases = (
            (0xF0, 0x26, True), (0xF0, 0x24, False),
            (0xD0, 0x24, True), (0xD0, 0x26, False),
            (0xB0, 0x25, True), (0xB0, 0x24, False),
            (0x90, 0x24, True), (0x90, 0x25, False),
            (0x10, 0x24, True), (0x10, 0xA4, False),
            (0x30, 0xA4, True), (0x30, 0x24, False),
            (0x70, 0x64, True), (0x70, 0x24, False),
            (0x50, 0x24, True), (0x50, 0x64, False),
        )
        for opcode, status, _taken in cases:
            predicted = self.predict_and_compare(bytes((opcode, 0xFE)), p=status)
            self.assertEqual(predicted["next_pc"], 0x0600 if _taken else 0x0602)

    def test_direct_and_zero_page_indirect_jumps(self):
        self.predict_and_compare(bytes((0x4C, 0x34, 0x12)))
        self.predict_and_compare(
            bytes((0x6C, 0xFF, 0x00)),
            zp={0xFF: 0x34, 0x00: 0x12},
        )

    def test_indirect_jump_outside_observed_zero_page_is_unsupported(self):
        cpu = CPU6502()
        program = bytes((0x6C, 0x00, 0x10))
        cpu.load_program(program)
        result = predict_semantic_transition(cpu.snapshot(), program)
        self.assertFalse(result["supported"])
        self.assertIn("outside observed zero page", result["reason"])

    def test_flag_operations_and_nop(self):
        for opcode in (0x18, 0x38, 0xB8, 0xD8, 0xF8, 0x58, 0x78, 0xEA):
            self.predict_and_compare(bytes((opcode,)), p=0xFF)

    def test_all_supported_store_modes_match_emulator(self):
        cases = (
            (bytes((0x85, 0x20)), {}),
            (bytes((0x95, 0x20)), {}),
            (bytes((0x8D, 0x20, 0x00)), {}),
            (bytes((0x9D, 0x20, 0x00)), {}),
            (bytes((0x99, 0x20, 0x00)), {}),
            (bytes((0x86, 0x20)), {}),
            (bytes((0x8E, 0x20, 0x00)), {}),
            (bytes((0x84, 0x20)), {}),
            (bytes((0x8C, 0x20, 0x00)), {}),
        )
        for program, _ in cases:
            self.predict_and_compare(program, a=0x61, x=2, y=3)

    def test_unsupported_opcode_is_explicit(self):
        cpu = CPU6502()
        program = bytes((0x20, 0x00, 0x07))  # JSR uses stack state not in snapshot
        cpu.load_program(program)
        result = predict_semantic_transition(cpu.snapshot(), program)
        self.assertFalse(result["supported"])
        self.assertIn("outside", result["reason"])

    def test_composition_uses_semantic_value_when_recurrence_lane_is_inactive(self):
        source = bytearray(263)
        source[0] = 1
        recurrence = bytearray(source)
        recurrence[0] = 9
        semantic = {
            "supported": True,
            "register_updates": {"A": 5},
            "status": None,
            "next_pc": 0x0601,
            "memory_writes": {},
        }
        result = compose_semantic_transition(bytes(source), bytes(recurrence), semantic)
        self.assertEqual(result["snapshot"][0], 5)
        self.assertIn("A", result["semantic_only_fields"])
        self.assertFalse(result["conflicts"])

    def test_composition_preserves_active_model_conflict(self):
        source = bytearray(263)
        source[0] = 1
        recurrence = bytearray(source)
        recurrence[0] = 9
        semantic = {
            "supported": True,
            "register_updates": {"A": 5},
            "status": None,
            "next_pc": 0x0601,
            "memory_writes": {},
        }
        result = compose_semantic_transition(
            bytes(source), bytes(recurrence), semantic, active_lanes={0}
        )
        self.assertEqual(result["snapshot"][0], 5)
        self.assertEqual(result["conflicts"][0]["field"], "A")
        self.assertEqual(result["conflicts"][0]["semantic_value"], 5)

    def test_composition_blocks_semantics_from_untrusted_source(self):
        source = bytearray(263)
        recurrence = bytearray(source)
        recurrence[0] = 9
        semantic = {
            "supported": True,
            "register_updates": {"A": 5},
            "status": None,
            "next_pc": 0x0601,
            "memory_writes": {0x1234: 0x88},
        }
        result = compose_semantic_transition(
            bytes(source), bytes(recurrence), semantic, source_trusted=False
        )
        self.assertEqual(result["snapshot"], bytes(recurrence))
        self.assertFalse(result["semantic_applied"])
        self.assertTrue(result["blocked_by_untrusted_source"])
        self.assertEqual(result["out_of_snapshot_writes"], {0x1234: 0x88})

    def test_composition_records_agreement_and_unrepresented_writes(self):
        source = bytearray(263)
        recurrence = bytearray(source)
        recurrence[0] = 5
        semantic = {
            "supported": True,
            "register_updates": {"A": 5},
            "status": None,
            "next_pc": 0x0601,
            "memory_writes": {0x20: 0x77, 0x1234: 0x88},
        }
        result = compose_semantic_transition(
            bytes(source), bytes(recurrence), semantic, active_lanes={0}
        )
        self.assertIn("A", result["agreements"])
        self.assertEqual(result["snapshot"][7 + 0x20], 0x77)
        self.assertEqual(result["out_of_snapshot_writes"], {0x1234: 0x88})

    def test_transition_evidence_ledger_preserves_four_valued_conflict(self):
        ledger = TransitionEvidenceLedger()
        first = ledger.record("source", "program", "snapshot", True)
        self.assertEqual(first["status"], "support_only")
        second = ledger.record("source", "program", "snapshot", False)
        self.assertEqual(second["status"], "conflict")
        summary = ledger.summary()
        self.assertEqual(summary["status_counts"]["conflict"], 1)
        self.assertEqual(summary["comparison_count"], 2)

    def test_transition_evidence_ledger_keeps_unknown_distinct(self):
        ledger = TransitionEvidenceLedger()
        result = ledger.record("source", "program", "snapshot", None)
        self.assertEqual(result["status"], "neither")
        self.assertEqual(result["unknown_observations"], 1)
        self.assertEqual(ledger.summary()["status_counts"]["neither"], 1)

    def test_snapshot_width_is_validated(self):
        with self.assertRaises(ValueError):
            predict_semantic_transition(b"bad", b"\xEA")


if __name__ == "__main__":
    unittest.main()
