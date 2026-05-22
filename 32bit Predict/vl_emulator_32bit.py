"""
vl_emulator_32bit.py

Adapts the Virtual Layer Emulator for 32-bit RISC-V computation.
Uses the Unicorn Engine (RV32I) and Keystone for dynamic assembly.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List

# Map paths for dependencies
_vl_root = Path(__file__).resolve().parent.parent / "VL_Continuity"
if str(_vl_root) not in sys.path:
    sys.path.insert(0, str(_vl_root))

_8bit_root = Path(__file__).resolve().parent.parent / "8bit Predict"
if str(_8bit_root) not in sys.path:
    sys.path.insert(0, str(_8bit_root))

from vl_geometry import (
    CHIRAL_LEFT,
    CHIRAL_RIGHT,
    Feistel4,
    byte_parity_flip,
)

from emu_rv32i_unicorn import RV32IEmulator
from programs_rv32i import linear_counter, fibonacci, memory_scatter
from structural_predict import perceived_orientation, train_round_keys
from word_daemon_predict import WordDaemonPredictor


class VLEmulator32Bit:
    def __init__(self, feistel_seed: bytes = b"vl-32bit-seed"):
        self.feistel_L = Feistel4.from_seed(feistel_seed, chirality=CHIRAL_LEFT)
        self.feistel_R = Feistel4.from_seed(feistel_seed, chirality=CHIRAL_RIGHT)

        self.keys_L = list(self.feistel_L.round_keys)
        self.keys_R = list(self.feistel_R.round_keys)

        # Z/2^32Z computational engine (operates on 33 32-bit RV32I registers)
        self.word_engine = WordDaemonPredictor(feistel_seed)

        self.snapshots: List[bytes] = []

    def ingest_and_train(self, snapshots: List[bytes], epochs: int = 20, lr: float = 0.08) -> Dict:
        self.snapshots = snapshots
        self.word_engine.ingest(snapshots)

        self.keys_L, log_L = train_round_keys(
            snapshots, self.keys_L, chirality=CHIRAL_LEFT, epochs=epochs, lr=lr
        )
        self.keys_R, log_R = train_round_keys(
            snapshots, self.keys_R, chirality=CHIRAL_RIGHT, epochs=epochs, lr=lr
        )

        return {
            "word_profile": self.word_engine.signature_profile(),
            "log_L": log_L,
            "log_R": log_R,
        }

    def compute_future_state(self, target_index: int, actual: bytes) -> Dict:
        predicted_bytes = self.word_engine.predict_bytes(target_index)

        min_len = min(len(predicted_bytes), len(actual))
        byte_matches = sum(1 for i in range(min_len) if predicted_bytes[i] == actual[i])
        byte_acc = byte_matches / min_len if min_len > 0 else 0.0

        q_L_pred = perceived_orientation(predicted_bytes, self.keys_L, CHIRAL_LEFT)
        q_R_pred = perceived_orientation(predicted_bytes, self.keys_R, CHIRAL_RIGHT)

        q_L_actual = perceived_orientation(actual, self.keys_L, CHIRAL_LEFT)
        q_R_actual = perceived_orientation(actual, self.keys_R, CHIRAL_RIGHT)

        delta_pred = (q_L_pred * q_R_pred.inverse()).normalized()
        delta_actual = (q_L_actual * q_R_actual.inverse()).normalized()

        flip_pred = byte_parity_flip(predicted_bytes)
        flip_actual = byte_parity_flip(actual)
        q_flip_pred = perceived_orientation(flip_pred, self.keys_L, CHIRAL_LEFT)
        q_flip_actual = perceived_orientation(flip_actual, self.keys_L, CHIRAL_LEFT)

        return {
            "offset": target_index - (len(self.snapshots) - 1),
            "byte_accuracy": byte_acc,
            "error_left": q_L_pred.geodesic_distance(q_L_actual),
            "error_right": q_R_pred.geodesic_distance(q_R_actual),
            "error_delta": delta_pred.geodesic_distance(delta_actual),
            "error_enantiomorphic": q_flip_pred.geodesic_distance(q_flip_actual),
        }


def run_emulator(program_name: str, train_instr: int = 100) -> None:
    predict_offsets = [1, 4, 8, 16, 32]

    cpu = RV32IEmulator()
    if program_name == "linear":
        program, desc = linear_counter()
    elif program_name == "fibonacci":
        program, desc = fibonacci()
    elif program_name == "scatter":
        program, desc = memory_scatter()
    else:
        raise ValueError(f"Unknown program: {program_name}")

    max_p = max(predict_offsets)
    # Load and run program up to (train_instr + max_p + 1)
    all_snaps = cpu.load_and_run(program, num_instructions=(train_instr + max_p + 1))

    # We need to account for programs that halt early or don't generate enough snaps
    actual_train = min(train_instr, len(all_snaps) - max_p - 1)
    if actual_train < 10:
        print(f"Warning: {program_name} ran too short. Only {len(all_snaps)} total snapshots.")
        return

    train = all_snaps[:actual_train + 1]

    print("\n" + "=" * 85)
    print("  VIRTUAL LAYER 32-BIT EMULATOR (Z/2^32Z dynamics over Z/2^32Z fields)")
    print("  Engine: Unicorn (QEMU) & Keystone (LLVM)")
    print("=" * 85)
    print(f"\n  Program: {program_name} -- {desc}")
    print(f"  Training: {actual_train} instructions, testing up to +{max_p} offsets")

    emulator = VLEmulator32Bit()
    info = emulator.ingest_and_train(train, epochs=20, lr=0.08)

    prof = info["word_profile"]
    print(f"\n  Computation Profile (Z/2^32Z Orbit Keys):")
    print(f"    Total 32-bit registers:  {prof['total_positions']}")
    print(f"    Perfect structural fits: {prof['perfect_match_count']} ({prof['high_match_pct']:.1f}%)")
    print(f"      - Depth 1 (Linear):    {prof.get('perfect_d1', 0)}")
    print(f"      - Depth 2 (Tower):     {prof.get('perfect_d2', 0)}")

    log_L = info["log_L"]
    print(f"\n  Left-Chiral Perception Training:")
    print(f"    Initial rotor variance: {log_L[0]['rotor_variance']:.6e}")
    print(f"    Final rotor variance:   {log_L[-1]['rotor_variance']:.6e}")

    predictions = []
    for offset in predict_offsets:
        target_idx = actual_train + offset
        if target_idx < len(all_snaps):
            actual = all_snaps[target_idx]
            predictions.append(emulator.compute_future_state(target_idx, actual))

    print(f"\n  {'Offset':>8}  {'Byte Acc':>9}  {'Left Err':>12}  {'Right Err':>12}  {'Delta Err':>12}  {'Enantiom':>12}")
    print(f"  {'--------':>8}  {'---------':>9}  {'------------':>12}  {'------------':>12}  {'------------':>12}  {'------------':>12}")

    for p in predictions:
        print(
            f"  {p['offset']:>8}"
            f"  {p['byte_accuracy']:>9.4f}"
            f"  {p['error_left']:>12.6f}"
            f"  {p['error_right']:>12.6f}"
            f"  {p['error_delta']:>12.6f}"
            f"  {p['error_enantiomorphic']:>12.6f}"
        )
    print("=" * 85 + "\n")


if __name__ == "__main__":
    for prog in ["linear", "fibonacci", "scatter"]:
        run_emulator(prog)
