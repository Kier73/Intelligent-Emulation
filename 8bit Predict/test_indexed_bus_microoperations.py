from __future__ import annotations

import unittest

from emu6502 import CPU6502


def _bus(cpu: CPU6502):
    return [(kind, address, value) for kind, address, value in cpu.last_memory_accesses]


class IndexedBusMicroOperationTests(unittest.TestCase):
    def _cpu(self, program: bytes, **registers) -> CPU6502:
        cpu = CPU6502(**registers)
        cpu.load_program(program, addr=0x0600)
        cpu.trace_memory_accesses = True
        return cpu

    def test_zero_page_indexed_load_reads_unindexed_base_first(self):
        cpu = self._cpu(bytes((0xB5, 0x10)), x=4)
        cpu.memory[0x0010] = 0xAA
        cpu.memory[0x0014] = 0x55
        self.assertEqual(cpu.step(), 4)
        self.assertEqual(cpu.a, 0x55)
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0xB5),
            ("read", 0x0601, 0x10),
            ("read", 0x0010, 0xAA),
            ("read", 0x0014, 0x55),
        ])

    def test_absolute_indexed_load_reads_wrong_page_only_on_crossing(self):
        cpu = self._cpu(bytes((0xBD, 0xFF, 0x12)), x=1)
        cpu.memory[0x1200] = 0x33
        cpu.memory[0x1300] = 0x77
        self.assertEqual(cpu.step(), 5)
        self.assertEqual(cpu.a, 0x77)
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0xBD),
            ("read", 0x0601, 0xFF),
            ("read", 0x0602, 0x12),
            ("read", 0x1200, 0x33),
            ("read", 0x1300, 0x77),
        ])

    def test_absolute_indexed_store_always_performs_dummy_read(self):
        cpu = self._cpu(bytes((0x9D, 0x34, 0x12)), x=1, a=0x99)
        cpu.memory[0x1235] = 0x22
        self.assertEqual(cpu.step(), 5)
        self.assertEqual(cpu.memory[0x1235], 0x99)
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0x9D),
            ("read", 0x0601, 0x34),
            ("read", 0x0602, 0x12),
            ("read", 0x1235, 0x22),
            ("write", 0x1235, 0x99),
        ])

    def test_indexed_indirect_load_reads_original_zero_page_operand(self):
        cpu = self._cpu(bytes((0xA1, 0x20)), x=4)
        cpu.memory[0x0020] = 0xAA
        cpu.memory[0x0024] = 0x00
        cpu.memory[0x0025] = 0x30
        cpu.memory[0x3000] = 0x42
        self.assertEqual(cpu.step(), 6)
        self.assertEqual(cpu.a, 0x42)
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0xA1),
            ("read", 0x0601, 0x20),
            ("read", 0x0020, 0xAA),
            ("read", 0x0024, 0x00),
            ("read", 0x0025, 0x30),
            ("read", 0x3000, 0x42),
        ])

    def test_indirect_indexed_load_reads_wrong_page_on_crossing(self):
        cpu = self._cpu(bytes((0xB1, 0x20)), y=1)
        cpu.memory[0x0020] = 0xFF
        cpu.memory[0x0021] = 0x12
        cpu.memory[0x1200] = 0x11
        cpu.memory[0x1300] = 0x42
        self.assertEqual(cpu.step(), 6)
        self.assertEqual(cpu.a, 0x42)
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0xB1),
            ("read", 0x0601, 0x20),
            ("read", 0x0020, 0xFF),
            ("read", 0x0021, 0x12),
            ("read", 0x1200, 0x11),
            ("read", 0x1300, 0x42),
        ])

    def test_zero_page_shift_writes_old_then_new_value(self):
        cpu = self._cpu(bytes((0x06, 0x40)))
        cpu.memory[0x0040] = 0x81
        self.assertEqual(cpu.step(), 5)
        self.assertEqual(cpu.memory[0x0040], 0x02)
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0x06),
            ("read", 0x0601, 0x40),
            ("read", 0x0040, 0x81),
            ("write", 0x0040, 0x81),
            ("write", 0x0040, 0x02),
        ])


if __name__ == "__main__":
    unittest.main()
