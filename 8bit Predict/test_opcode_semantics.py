import re
import unittest
from pathlib import Path

from opcode_semantics import describe_opcode, implemented_opcodes


class OpcodeSemanticContextTests(unittest.TestCase):
    def test_metadata_matches_known_instruction_semantics(self):
        lda = describe_opcode(0xA9)
        self.assertEqual(lda["operation"], "LDA")
        self.assertEqual(lda["addressing_mode"], "imm")
        self.assertEqual(lda["operation_family"], "data-move")

        sta = describe_opcode(0x95)
        self.assertEqual(sta["operation"], "STA")
        self.assertEqual(sta["addressing_mode"], "zpx")
        self.assertEqual(sta["memory_effect"], "write")

        branch = describe_opcode(0xD0)
        self.assertEqual(branch["operation"], "BNE")
        self.assertEqual(branch["addressing_mode"], "rel")
        self.assertEqual(branch["destination"], "PC")

    def test_semantic_table_covers_every_emulator_dispatch_opcode(self):
        source = Path(__file__).with_name("emu6502.py").read_text(encoding="utf-8")
        dispatched = {
            int(value, 16)
            for value in re.findall(r"opcode == 0x([0-9A-Fa-f]{2})", source)
        }
        self.assertEqual(implemented_opcodes(), dispatched)

    def test_unknown_opcode_is_explicitly_unknown(self):
        result = describe_opcode(0x02)
        self.assertEqual(result["operation_family"], "unknown")
        self.assertEqual(result["addressing_mode"], "unknown")

    def test_invalid_opcode_values_rejected(self):
        for value in (-1, 256, 1.5):
            with self.assertRaises(ValueError):
                describe_opcode(value)


if __name__ == "__main__":
    unittest.main()
