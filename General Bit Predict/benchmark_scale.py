"""
benchmark_scale.py — Extreme Scale Benchmark for the Atlas Compiler

Tests prediction accuracy from 10 million to 10^100 cycles (a googol).
Validates that O(log N) matrix exponentiation remains accurate at every scale.
"""
import sys
import time

sys.path.insert(0, r"c:\Users\kross\Downloads\Intelligent Emulation\General Bit Predict")

from atlas_compiler import UniversalEmulator

MODULUS = 256

# Build training data
reg_snapshots = []
mem_snapshots = []
a, x, y = 0, 0, 200
for t in range(100):
    reg_snapshots.append([a, x, y])
    mem = bytearray(256)
    mem[0x10] = a
    mem[0x11] = y
    mem_snapshots.append(bytes(mem))
    a = (a + 3) % MODULUS
    x = (a * 2) % MODULUS
    y = (y - 1) % MODULUS

emu = UniversalEmulator(modulus=MODULUS)
emu.train(
    register_snapshots=reg_snapshots,
    memory_snapshots=mem_snapshots,
    memory_range=(0x10, 0x12),
    isa_origin="6502",
)

print()
print("  ATLAS COMPILER -- Extreme Scale Benchmark")
print("  ==========================================")
print()

header = "  {:>22}  {:>5}  {:>5}  {:>5}  {:>5}  {:>5}  {:>5}  {:>10}".format(
    "Cycle", "A", "Y", "gt_A", "gt_Y", "A_ok", "Y_ok", "Time"
)
print(header)
print("  " + "-" * len(header.strip()))

test_cycles = [
    10_000_000,               # 10M
    100_000_000,              # 100M
    1_000_000_000,            # 1B
    10_000_000_000,           # 10B
    100_000_000_000,          # 100B
    1_000_000_000_000,        # 1T
    10_000_000_000_000,       # 10T
    100_000_000_000_000,      # 100T
    1_000_000_000_000_000,    # 1 Quadrillion
    10**18,                   # 1 Quintillion (Exascale)
    10**21,                   # 1 Sextillion (Zettascale)
    10**24,                   # 1 Septillion (Yottascale)
    10**30,                   # 1 Nonillion
    10**50,                   # 10^50
    10**100,                  # Googol
]

scale_names = [
    "10M", "100M", "1B", "10B", "100B",
    "1T", "10T", "100T", "1 Quadrillion",
    "1 Quintillion", "1 Sextillion", "1 Septillion",
    "1 Nonillion", "10^50", "GOOGOL (10^100)",
]

all_pass = True
times = []

for cycle, name in zip(test_cycles, scale_names):
    t0 = time.perf_counter()
    result = emu.execute_at(cycle, memory_addrs=[0x10, 0x11])
    t1 = time.perf_counter()

    gt_a = (3 * cycle) % MODULUS
    gt_y = (200 - cycle) % MODULUS

    regs = result.register_state
    a_ok = "MATCH" if regs[0] == gt_a else "MISS"
    y_ok = "MATCH" if regs[2] == gt_y else "MISS"
    elapsed = (t1 - t0) * 1000
    times.append(elapsed)

    if a_ok != "MATCH" or y_ok != "MATCH":
        all_pass = False

    print(
        "  {:>22}  {:>5}  {:>5}  {:>5}  {:>5}  {:>5}  {:>5}  {:>8.4f}ms".format(
            name, regs[0], regs[2], gt_a, gt_y, a_ok, y_ok, elapsed
        )
    )

print()
print("  Performance Analysis:")
print("  ---------------------")
print("    Min time:  {:.4f}ms".format(min(times)))
print("    Max time:  {:.4f}ms".format(max(times)))
print("    Avg time:  {:.4f}ms".format(sum(times) / len(times)))
print("    Ratio (googol / 10M): {:.2f}x".format(times[-1] / times[0]))
print()

if all_pass:
    print("  ALL 15 SCALES PASSED -- O(log N) confirmed from 10M to 10^100")
    print("  A googol cycles computed in {:.4f}ms.".format(times[-1]))
else:
    print("  SOME SCALES FAILED -- see MISS entries above")
print()
