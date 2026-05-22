"""
vl_emulator_256bit.py — Heavy testing harness for the 256-bit Predictor.

Ingests synthetic EVM state traces (Linear Vesting, Compound Interest,
Oscillating Oracles) and tests the predictive accuracy of the U256Daemon
over massive future timelines.
"""

import struct
from evm256_daemon_predict import U256DaemonPredictor, MOD256
import programs_evm256 as p256

def run_test(name: str, trace_snapshots: list[bytes], target_cycle: int, ground_truth: list[int]):
    print(f"\\n=== Testing: {name} ===")

    # 1. Initialize Predictor
    predictor = U256DaemonPredictor()

    # 2. Ingest Trace
    print(f"Ingesting {len(trace_snapshots)} blocks of state history...")
    predictor.ingest(trace_snapshots)

    # 3. Print Profile
    profile = predictor.signature_profile()
    print(f"Profile: {profile['perfect_match_count']}/{profile['total_positions']} perfect fits.")

    # 4. Predict
    print(f"Predicting state at block {target_cycle:,}...")
    pred_bytes = predictor.predict_bytes(target_cycle)
    pred_u256 = [int.from_bytes(pred_bytes[i:i+32], 'big') for i in range(0, len(pred_bytes), 32)]

    # 5. Verify
    all_passed = True
    for i, (pred, truth) in enumerate(zip(pred_u256, ground_truth)):
        match = (pred == truth)
        status = "PASS" if match else "FAIL"
        print(f"  Slot {i}:")
        print(f"    Predicted: {hex(pred)}")
        print(f"    Truth:     {hex(truth)}")
        print(f"    Result:    {status}")
        if not match:
            all_passed = False

    if all_passed:
        print("\\nOVERALL RESULT: ALL TESTS PASSED.")
    else:
        print("\\nOVERALL RESULT: SOME TESTS FAILED.")

    return all_passed

def main():
    print("Initializing 256-bit Heavy Testing Harness...")
    TARGET = 1_000_000 # 1 million blocks into the future

    # TEST 1: Linear Vesting
    # Starting with 1M tokens (18 decimals), unlocking 10 tokens per block.
    start_bal = 1_000_000 * (10**18)
    unlock = 10 * (10**18)
    trace_linear = p256.generate_linear_vesting(start_bal, unlock, 10)
    snaps_linear = p256.pack_multi_state([trace_linear])
    truth_linear = [(start_bal + unlock * TARGET) % MOD256]
    run_test("Linear Vesting / Simple Accumulator", snaps_linear, TARGET, truth_linear)

    # TEST 2: Compound Interest (Geometric Progression)
    # Principal 10,000 USDC (6 decimals), compounding at multiplier 5 per block (extreme for testing).
    principal = 10_000 * (10**6)
    rate = 5
    trace_compound = p256.generate_compound_interest(principal, rate, 10)
    snaps_compound = p256.pack_multi_state([trace_compound])
    truth_compound = [(principal * pow(rate, TARGET, MOD256)) % MOD256]
    run_test("Compound Debt / Geometric Multiplier", snaps_compound, TARGET, truth_compound)

    # TEST 3: Oscillating TWAP Oracle
    # Oracle bounces between 2000 and 2100.
    base = 2050
    amp = 50
    trace_twap = p256.generate_oscillating_twap(base, amp, 10)
    snaps_twap = p256.pack_multi_state([trace_twap])
    # At block 1_000_000 (even), it should be base + amp
    truth_twap = [(base + amp) % MOD256]
    run_test("Oscillating Oracle / Depth-2 Tower", snaps_twap, TARGET, truth_twap)

    # TEST 4: Multi-State DeFi Position
    # A single user with a vesting contract AND a compounding debt position.
    snaps_multi = p256.pack_multi_state([trace_linear, trace_compound, trace_twap])
    truth_multi = truth_linear + truth_compound + truth_twap
    run_test("Multi-State Aggregation (Vesting + Debt + Oracle)", snaps_multi, TARGET, truth_multi)

if __name__ == "__main__":
    main()
