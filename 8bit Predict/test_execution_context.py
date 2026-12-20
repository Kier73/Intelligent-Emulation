import unittest

from emu6502 import CPU6502
from execution_context import (
    capture_execution_contexts,
    context_from_cpu,
    context_from_snapshot,
)
from programs_6502 import linear_counter


class ExecutionContextTests(unittest.TestCase):
    def test_snapshot_context_matches_live_cpu_context(self):
        program, _ = linear_counter(step_val=3, iterations=120)
        cpu = CPU6502()
        cpu.load_program(program)
        for _ in range(24):
            live = context_from_cpu(cpu)
            restored = context_from_snapshot(cpu.snapshot(), program)
            self.assertEqual(restored, live)
            cpu.step()

    def test_capture_contexts_are_pre_instruction(self):
        program, _ = linear_counter(step_val=3, iterations=120)
        contexts = capture_execution_contexts(program, 4)
        self.assertEqual(contexts[0]["operation"], "CLC")
        self.assertEqual(contexts[1]["operation"], "LDA")
        self.assertEqual(contexts[1]["addressing_mode"], "imm")
        self.assertEqual(contexts[3]["operation"], "ADC")


if __name__ == "__main__":
    unittest.main()
