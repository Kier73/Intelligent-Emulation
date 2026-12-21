import unittest
from semantic_store_predictor import predict_zero_page_store
from emu6502 import CPU6502
from programs_6502 import memory_scatter

def snapshot(*, a=0, x=0, y=0, pc=0x0600):
    state = bytearray(263)
    state[0:3] = bytes((a, x, y))
    state[4] = pc & 0xFF
    state[5] = pc >> 8
    return bytes(state)

class SemanticStorePredictorTests(unittest.TestCase):
    def test_sta_zero_page_predicts_accumulator(self):
        self.assertEqual(predict_zero_page_store(snapshot(a=0xA7), bytes((0x85, 0x30))), {0x30: 0xA7})

    def test_indexed_zero_page_wraps_in_eight_bits(self):
        self.assertEqual(predict_zero_page_store(snapshot(a=0x5A, x=0xF0), bytes((0x95, 0x20))), {0x10: 0x5A})

    def test_stx_and_sty_use_their_own_registers(self):
        self.assertEqual(predict_zero_page_store(snapshot(x=0x31), bytes((0x86, 0x40))), {0x40: 0x31})
        self.assertEqual(predict_zero_page_store(snapshot(y=0x42), bytes((0x84, 0x41))), {0x41: 0x42})

    def test_absolute_indexed_store_is_included_only_if_zero_page(self):
        self.assertEqual(predict_zero_page_store(snapshot(a=0x77, x=2), bytes((0x9D, 0x20, 0x00))), {0x22: 0x77})
        self.assertEqual(predict_zero_page_store(snapshot(a=0x77, x=2), bytes((0x9D, 0xFE, 0x00))), {})

    def test_non_store_unknown_and_out_of_image_are_not_guessed(self):
        self.assertEqual(predict_zero_page_store(snapshot(), bytes((0xA9, 0x01))), {})
        self.assertEqual(predict_zero_page_store(snapshot(), bytes((0x85,))), {})
        self.assertEqual(predict_zero_page_store(snapshot(pc=0x0700), bytes((0x85, 0x10))), {})

    def test_predictions_match_emulator_zero_page_stores_on_scatter(self):
        program, _ = memory_scatter(count=30, start_value=0x41, base_address=0x30)
        cpu = CPU6502()
        cpu.load_program(program)
        cpu.trace_memory_accesses = True
        checked = 0
        for _ in range(180):
            if cpu.halted:
                break
            before = cpu.snapshot()
            predicted = predict_zero_page_store(before, program)
            cpu.step()
            actual = {
                address: value
                for kind, address, value in cpu.last_memory_accesses
                if kind == "write" and address < 256
            }
            if actual:
                self.assertEqual(predicted, actual)
                checked += len(actual)
        self.assertGreater(checked, 0)

    def test_snapshot_width_is_checked(self):
        with self.assertRaises(ValueError):
            predict_zero_page_store(b"short", b"\\x85\\x10")

if __name__ == "__main__":
    unittest.main()
