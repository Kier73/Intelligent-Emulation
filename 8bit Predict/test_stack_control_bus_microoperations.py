from __future__ import annotations

import unittest

from emu6502 import CPU6502, FLAG_B, FLAG_C, FLAG_U


def _bus(cpu: CPU6502):
    return [(kind, address, value) for kind, address, value in cpu.last_memory_accesses]


class StackControlBusMicroOperationTests(unittest.TestCase):
    def _cpu(self, program: bytes, **registers) -> CPU6502:
        cpu = CPU6502(**registers)
        cpu.load_program(program, addr=0x0600)
        cpu.trace_memory_accesses = True
        return cpu

    def test_pha_reads_next_pc_before_stack_write(self):
        cpu = self._cpu(bytes((0x48,)), a=0x55, sp=0xFD)
        cpu.memory[0x0601] = 0xEA
        cpu.memory[0x01FD] = 0xAA
        self.assertEqual(cpu.step(), 3)
        self.assertEqual(cpu.sp, 0xFC)
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0x48),
            ("read", 0x0601, 0xEA),
            ("write", 0x01FD, 0x55),
        ])

    def test_pla_reads_pc_and_current_stack_before_incremented_stack_read(self):
        cpu = self._cpu(bytes((0x68,)), sp=0xFC)
        cpu.memory[0x0601] = 0xEA
        cpu.memory[0x01FC] = 0x11
        cpu.memory[0x01FD] = 0x42
        self.assertEqual(cpu.step(), 4)
        self.assertEqual(cpu.a, 0x42)
        self.assertEqual(cpu.sp, 0xFD)
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0x68),
            ("read", 0x0601, 0xEA),
            ("read", 0x01FC, 0x11),
            ("read", 0x01FD, 0x42),
        ])

    def test_jsr_fetches_low_operand_then_stack_writes_then_high_operand(self):
        cpu = self._cpu(bytes((0x20, 0x34, 0x12)), sp=0xFD)
        cpu.memory[0x01FD] = 0xAA
        self.assertEqual(cpu.step(), 6)
        self.assertEqual(cpu.pc, 0x1234)
        self.assertEqual(cpu.sp, 0xFB)
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0x20),
            ("read", 0x0601, 0x34),
            ("read", 0x01FD, 0xAA),
            ("write", 0x01FD, 0x06),
            ("write", 0x01FC, 0x02),
            ("read", 0x0602, 0x12),
        ])

    def test_rts_performs_stack_and_return_address_dummy_reads(self):
        cpu = self._cpu(bytes((0x60,)), sp=0xFB)
        cpu.memory[0x0601] = 0xEA
        cpu.memory[0x01FB] = 0xAA
        cpu.memory[0x01FC] = 0x02
        cpu.memory[0x01FD] = 0x06
        cpu.memory[0x0602] = 0xEA
        self.assertEqual(cpu.step(), 6)
        self.assertEqual(cpu.pc, 0x0603)
        self.assertEqual(cpu.sp, 0xFD)
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0x60),
            ("read", 0x0601, 0xEA),
            ("read", 0x01FB, 0xAA),
            ("read", 0x01FC, 0x02),
            ("read", 0x01FD, 0x06),
            ("read", 0x0602, 0xEA),
        ])

    def test_rti_restores_status_and_program_counter_in_bus_order(self):
        cpu = self._cpu(bytes((0x40,)), sp=0xFA)
        cpu.memory[0x0601] = 0xEA
        cpu.memory[0x01FA] = 0xAA
        cpu.memory[0x01FB] = 0x01
        cpu.memory[0x01FC] = 0x34
        cpu.memory[0x01FD] = 0x12
        self.assertEqual(cpu.step(), 6)
        self.assertEqual(cpu.pc, 0x1234)
        self.assertEqual(cpu.sp, 0xFD)
        self.assertTrue(cpu.p & (1 << FLAG_C))
        self.assertTrue(cpu.p & (1 << FLAG_U))
        self.assertFalse(cpu.p & (1 << FLAG_B))
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0x40),
            ("read", 0x0601, 0xEA),
            ("read", 0x01FA, 0xAA),
            ("read", 0x01FB, 0x01),
            ("read", 0x01FC, 0x34),
            ("read", 0x01FD, 0x12),
        ])

    def test_brk_reads_padding_pushes_pc_and_status_then_reads_vector(self):
        cpu = self._cpu(bytes((0x00,)), sp=0xFD)
        cpu.memory[0x0601] = 0xEA
        cpu.memory[0xFFFE] = 0x00
        cpu.memory[0xFFFF] = 0x80
        self.assertEqual(cpu.step(), 7)
        self.assertEqual(cpu.pc, 0x8000)
        self.assertTrue(cpu.halted)
        self.assertEqual(_bus(cpu), [
            ("read", 0x0600, 0x00),
            ("read", 0x0601, 0xEA),
            ("write", 0x01FD, 0x06),
            ("write", 0x01FC, 0x02),
            ("write", 0x01FB, 0x34),
            ("read", 0xFFFE, 0x00),
            ("read", 0xFFFF, 0x80),
        ])

    def test_implied_nop_and_register_operation_read_next_pc(self):
        nop = self._cpu(bytes((0xEA,)))
        nop.memory[0x0601] = 0x55
        self.assertEqual(nop.step(), 2)
        self.assertEqual(_bus(nop), [
            ("read", 0x0600, 0xEA),
            ("read", 0x0601, 0x55),
        ])
        inx = self._cpu(bytes((0xE8,)), x=4)
        inx.memory[0x0601] = 0x66
        self.assertEqual(inx.step(), 2)
        self.assertEqual(inx.x, 5)
        self.assertEqual(_bus(inx), [
            ("read", 0x0600, 0xE8),
            ("read", 0x0601, 0x66),
        ])


if __name__ == "__main__":
    unittest.main()
