from __future__ import annotations

import unittest

from emu6502 import CPU6502, FLAG_C


def _bus(cpu: CPU6502):
    return [(kind, address, value) for kind, address, value in cpu.last_memory_accesses]


class IndexedRMWBusMicroOperationTests(unittest.TestCase):
    def _cpu(self, program: bytes, **registers) -> CPU6502:
        cpu = CPU6502(**registers)
        cpu.load_program(program, addr=0x0600)
        cpu.trace_memory_accesses = True
        return cpu

    def test_inc_zero_page_x_reads_base_then_writes_old_and_new(self):
        cpu = self._cpu(bytes((0xF6, 0x20)), x=4)
        cpu.memory[0x0020] = 0xAA
        cpu.memory[0x0024] = 0x7F
        self.assertEqual(cpu.step(), 6)
        self.assertEqual(cpu.memory[0x0024], 0x80)
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0xF6),
            ("read", 0x0601, 0x20),
            ("read", 0x0020, 0xAA),
            ("read", 0x0024, 0x7F),
            ("write", 0x0024, 0x7F),
            ("write", 0x0024, 0x80),
        ])

    def test_asl_absolute_writes_original_value_before_shifted_value(self):
        cpu = self._cpu(bytes((0x0E, 0x34, 0x12)))
        cpu.memory[0x1234] = 0x81
        self.assertEqual(cpu.step(), 6)
        self.assertEqual(cpu.memory[0x1234], 0x02)
        self.assertTrue(cpu.p & (1 << FLAG_C))
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0x0E),
            ("read", 0x0601, 0x34),
            ("read", 0x0602, 0x12),
            ("read", 0x1234, 0x81),
            ("write", 0x1234, 0x81),
            ("write", 0x1234, 0x02),
        ])

    def test_ror_absolute_x_reads_wrong_page_then_old_and_new_values(self):
        cpu = self._cpu(bytes((0x7E, 0xFF, 0x12)), x=1)
        cpu.memory[0x1200] = 0xAA
        cpu.memory[0x1300] = 0x03
        self.assertEqual(cpu.step(), 7)
        self.assertEqual(cpu.memory[0x1300], 0x01)
        self.assertTrue(cpu.p & (1 << FLAG_C))
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0x7E),
            ("read", 0x0601, 0xFF),
            ("read", 0x0602, 0x12),
            ("read", 0x1200, 0xAA),
            ("read", 0x1300, 0x03),
            ("write", 0x1300, 0x03),
            ("write", 0x1300, 0x01),
        ])

    def test_dec_absolute_x_has_unconditional_indexed_dummy_read(self):
        cpu = self._cpu(bytes((0xDE, 0xFF, 0x12)), x=1)
        cpu.memory[0x1200] = 0xAA
        cpu.memory[0x1300] = 0x00
        self.assertEqual(cpu.step(), 7)
        self.assertEqual(cpu.memory[0x1300], 0xFF)
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0xDE),
            ("read", 0x0601, 0xFF),
            ("read", 0x0602, 0x12),
            ("read", 0x1200, 0xAA),
            ("read", 0x1300, 0x00),
            ("write", 0x1300, 0x00),
            ("write", 0x1300, 0xFF),
        ])


if __name__ == "__main__":
    unittest.main()
