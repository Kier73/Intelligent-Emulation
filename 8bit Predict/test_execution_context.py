import unittest

from emu6502 import CPU6502
from execution_context import (
    capture_execution_contexts,
    capture_memory_access_traces,
    context_from_cpu,
    context_from_snapshot,
)
from programs_6502 import linear_counter, memory_scatter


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

    def test_source_context_derives_scatter_store_address_and_value(self):
        program, _ = memory_scatter(count=40, start_value=0x41, base_address=0x30)
        cpu = CPU6502()
        cpu.load_program(program)
        for _ in range(32):
            context = context_from_cpu(cpu)
            if context["operation"] == "STA":
                self.assertEqual(context["addressing_mode"], "zpx")
                self.assertEqual(context["memory_write_address"], "0030")
                self.assertEqual(context["memory_write_value"], "41")
                self.assertEqual(context["memory_write_source"], "A")
                self.assertEqual(context["memory_write_role"], "store")
                return
            cpu.step()
        self.fail("did not reach first STA instruction")

    def test_memory_access_trace_captures_opcode_fetch_and_scatter_writes(self):
        program, _ = memory_scatter(count=40, start_value=0x41, base_address=0x30)
        traces = capture_memory_access_traces(program, 32)
        self.assertEqual(traces[0]["accesses"][0]["role"], "opcode_fetch")
        self.assertEqual(traces[0]["accesses"][0]["address"], 0x0600)
        written = {
            address
            for trace in traces
            for address in trace["write_addresses"]
        }
        self.assertTrue({0x30, 0x31, 0x32, 0x33}.issubset(written))

    def test_capture_contexts_are_pre_instruction(self):
        program, _ = linear_counter(step_val=3, iterations=120)
        contexts = capture_execution_contexts(program, 4)
        self.assertEqual(contexts[0]["operation"], "CLC")
        self.assertEqual(contexts[1]["operation"], "LDA")
        self.assertEqual(contexts[1]["addressing_mode"], "imm")
        self.assertEqual(contexts[3]["operation"], "ADC")


if __name__ == "__main__":
    unittest.main()
