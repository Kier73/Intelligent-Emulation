"""Independent differential checks against pinned SingleStepTests vectors.

Set SINGLESTEP_TEST_DIR to a directory containing the selected opcode JSON
files from SingleStepTests/65x02. Unsupported predictor cases and decimal-mode
ADC/SBC cases are counted and excluded, never treated as successful matches.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import unittest

from semantic_transition_predictor import predict_semantic_transition


DATA_DIR = os.environ.get("SINGLESTEP_TEST_DIR")
OPCODES = ("a9", "a5", "ad", "69", "e9", "85", "e6", "f0", "4c", "0a")
MAX_CASES_PER_OPCODE = 2000


@unittest.skipUnless(DATA_DIR, "set SINGLESTEP_TEST_DIR to pinned SingleStepTests JSON")
class SingleStepExternalDifferentialTests(unittest.TestCase):
    def test_semantic_predictions_against_external_instruction_vectors(self):
        root = Path(DATA_DIR)
        total_supported = 0
        skipped_unsupported = 0
        skipped_decimal = 0
        per_opcode = {}

        for opcode_hex in OPCODES:
            path = root / f"{opcode_hex}.json"
            self.assertTrue(path.is_file(), f"missing external vector file: {path}")
            cases = json.loads(path.read_text(encoding="utf-8"))
            stride = max(1, len(cases) // MAX_CASES_PER_OPCODE)
            selected = cases[::stride][:MAX_CASES_PER_OPCODE]
            matched = 0
            unsupported = 0
            decimal = 0

            for case in selected:
                initial = case["initial"]
                final = case["final"]

                # Binary ADC/SBC are the current predictor contract. Do not
                # conflate this with NMOS decimal-mode flag/ALU behavior.
                if int(opcode_hex, 16) in (0x69, 0xE9) and initial["p"] & 0x08:
                    decimal += 1
                    continue

                memory = bytearray(65536)
                for address, value in initial["ram"]:
                    memory[address] = value

                pc = initial["pc"]
                program = bytes((
                    memory[pc],
                    memory[(pc + 1) & 0xFFFF],
                    memory[(pc + 2) & 0xFFFF],
                ))
                snapshot = bytes((
                    initial["a"], initial["x"], initial["y"], initial["s"],
                    pc & 0xFF, (pc >> 8) & 0xFF, initial["p"],
                )) + bytes(memory[:256])

                prediction = predict_semantic_transition(
                    snapshot, program, load_address=pc, memory=memory,
                )
                if not prediction["supported"]:
                    unsupported += 1
                    continue

                expected_pc = final["pc"]
                self.assertEqual(prediction["next_pc"], expected_pc, case["name"])
                for register, initial_key in (("A", "a"), ("X", "x"), ("Y", "y"), ("SP", "s")):
                    expected = prediction["register_updates"].get(register, initial[initial_key])
                    self.assertEqual(expected, final[initial_key], (case["name"], register))
                expected_status = (
                    initial["p"] if prediction["status"] is None
                    else prediction["status"]
                )
                self.assertEqual(expected_status, final["p"], (case["name"], "P"))

                final_ram = {address: value for address, value in final["ram"]}
                initial_ram = {address: value for address, value in initial["ram"]}
                changed_addresses = {
                    address for address, value in final_ram.items()
                    if initial_ram.get(address) != value
                }
                predicted_addresses = set(prediction["memory_writes"])
                self.assertTrue(
                    changed_addresses.issubset(predicted_addresses),
                    (case["name"], "unpredicted memory change",
                     sorted(changed_addresses - predicted_addresses)),
                )
                for address, value in prediction["memory_writes"].items():
                    self.assertIn(address, final_ram, (case["name"], "missing final RAM address", address))
                    self.assertEqual(value, final_ram[address], (case["name"], "memory write", address))

                matched += 1

            self.assertGreater(
                matched, 0,
                f"no supported external cases matched for opcode {opcode_hex}; "
                f"unsupported={unsupported}, decimal={decimal}",
            )
            per_opcode[opcode_hex] = {
                "matched": matched, "unsupported": unsupported, "decimal_skipped": decimal,
            }
            total_supported += matched
            skipped_unsupported += unsupported
            skipped_decimal += decimal

        self.assertGreater(total_supported, 0)
        self.assertEqual(set(per_opcode), set(OPCODES))
        # Keep a concise, inspectable coverage summary in the test output.
        print({
            "external_vector_matches": total_supported,
            "unsupported_skipped": skipped_unsupported,
            "decimal_skipped": skipped_decimal,
            "per_opcode": per_opcode,
        })


if __name__ == "__main__":
    unittest.main()
