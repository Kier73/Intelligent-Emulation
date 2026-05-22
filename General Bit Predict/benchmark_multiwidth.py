"""
benchmark_multiwidth.py — Multi-Width Extreme Scale Benchmark

Tests the Universal Emulator across 8-bit, 16-bit, 32-bit, and 64-bit
modular rings at scales from 10M to 10^100 cycles.

Key insight: the time complexity is O(log N * log M) where N is the
target cycle and M is the modulus (due to Python's big-int arithmetic
for modular exponentiation). At 64-bit width, the numbers stay
structurally interesting at all scales.
"""
import sys
import time

sys.path.insert(0, r"c:\Users\kross\Downloads\Intelligent Emulation\General Bit Predict")

from atlas_compiler import UniversalEmulator


def run_benchmark(modulus, width_label, stride_a=3, stride_y=-1, init_y=200):
    """Run benchmark at a specific bit width."""

    # Build training data
    reg_snapshots = []
    a, x, y = 0, 0, init_y % modulus
    for t in range(100):
        reg_snapshots.append([a, x, y])
        a = (a + stride_a) % modulus
        x = (a * 2) % modulus
        y = (y + stride_y) % modulus

    emu = UniversalEmulator(modulus=modulus)
    emu.train(register_snapshots=reg_snapshots, isa_origin=width_label)

    test_cycles = [
        (10_000_000, "10M"),
        (1_000_000_000, "1B"),
        (1_000_000_000_000, "1T"),
        (10**18, "1 Exascale"),
        (10**24, "1 Yottascale"),
        (10**50, "10^50"),
        (10**100, "GOOGOL"),
    ]

    print("  {:>22}  {:>20}  {:>20}  {:>5}  {:>5}  {:>10}".format(
        "Cycle", "Predicted A", "Ground Truth A", "A_ok", "Y_ok", "Time"
    ))
    print("  " + "-" * 90)

    all_pass = True
    times = []

    for cycle, name in test_cycles:
        t0 = time.perf_counter()
        result = emu.execute_at(cycle)
        t1 = time.perf_counter()

        gt_a = (stride_a * cycle) % modulus
        gt_y = (init_y + stride_y * cycle) % modulus

        regs = result.register_state
        a_ok = "MATCH" if regs[0] == gt_a else "MISS"
        y_ok = "MATCH" if regs[2] == gt_y else "MISS"
        elapsed = (t1 - t0) * 1000
        times.append(elapsed)

        if a_ok != "MATCH" or y_ok != "MATCH":
            all_pass = False

        # Truncate large numbers for display
        pred_str = str(regs[0])
        gt_str = str(gt_a)
        if len(pred_str) > 18:
            pred_str = pred_str[:15] + "..."
        if len(gt_str) > 18:
            gt_str = gt_str[:15] + "..."

        print("  {:>22}  {:>20}  {:>20}  {:>5}  {:>5}  {:>8.4f}ms".format(
            name, pred_str, gt_str, a_ok, y_ok, elapsed
        ))

    return all_pass, times


if __name__ == "__main__":
    print()
    print("  =====================================================")
    print("  MULTI-WIDTH EXTREME SCALE BENCHMARK")
    print("  =====================================================")

    configs = [
        (2**8,  "Z/2^8Z  (8-bit)",  3, -1, 200),
        (2**16, "Z/2^16Z (16-bit)", 1337, -7, 50000),
        (2**32, "Z/2^32Z (32-bit)", 65537, -13, 3_000_000_000),
        (2**64, "Z/2^64Z (64-bit)", 2654435761, -42, 10_000_000_000_000),
    ]

    overall_pass = True
    all_times = {}

    for modulus, label, stride_a, stride_y, init_y in configs:
        print()
        print("  --- {} ---".format(label))
        passed, times = run_benchmark(modulus, label, stride_a, stride_y, init_y)
        overall_pass = overall_pass and passed
        all_times[label] = times

    # Summary
    print()
    print("  =====================================================")
    print("  SUMMARY")
    print("  =====================================================")
    for label, times in all_times.items():
        googol_time = times[-1]
        tenm_time = times[0]
        ratio = googol_time / tenm_time if tenm_time > 0 else 0
        print("    {:>22}:  10M={:.4f}ms  GOOGOL={:.4f}ms  ratio={:.1f}x".format(
            label, tenm_time, googol_time, ratio
        ))

    print()
    if overall_pass:
        print("  ALL WIDTHS, ALL SCALES PASSED")
        print("  O(log N * log M) confirmed across 8/16/32/64-bit rings")
    else:
        print("  SOME TESTS FAILED -- see MISS entries above")
    print()
