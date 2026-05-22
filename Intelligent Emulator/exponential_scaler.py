import os
import sys
import time
import json
import psutil
import textwrap

# Add paths to A_Infra
sys.path.insert(0, os.path.join(os.getcwd(), "A_Infra"))
sys.path.insert(0, os.path.join(os.getcwd(), "A_Infra", "vl_OS Full"))

from vl_simchip_bgpt import VLSimChip
from dhs_engine import DHSEngine

LOG_PATH = "Exponential_Scaling_Log.md"

def get_alu_logic(n):
    mask = (1 << n) - 1
    def alu_logic(x):
        a = x & mask
        b = (x >> n) & mask
        op = (x >> (2 * n)) & 3
        if op == 0: return (a + b) & mask
        if op == 1: return (a - b) & mask
        if op == 2: return (a * b) & mask
        if op == 3: return (a ^ b) & mask
        return 0
    return alu_logic

def log_event(iteration, n, k, clbs, mem, status):
    line = f"| {iteration} | {n}-bit | {k} | {clbs:,} | {mem:.2f} | {status} |\n"
    if not os.path.exists(LOG_PATH):
        with open(LOG_PATH, "w") as f:
            f.write("# Exponential Scaling Log\n\n| Iter | Bits | K | CLBs | RAM (MB) | Status |\n|---|---|---|---|---|---|\n")
    with open(LOG_PATH, "a") as f:
        f.write(line)

def main():
    print("!!! INITIATING AUTHENTIC EXPONENTIAL SCALING !!!")
    engine = DHSEngine()

    n = 8 # Start smaller for verification speed
    k = 4
    iteration = 1

    try:
        while True:
            total_bits = n * 2 + 2
            print(f"\n[ITERATION {iteration}] Target: {n}-bit ALU | K={k}")

            t_start = time.perf_counter()
            process = psutil.Process(os.getpid())
            mem_mb = process.memory_info().rss / (1024 * 1024)

            # 1. Generate Logic and Source
            target_fn = get_alu_logic(n)
            mask = (1 << n) - 1
            source = textwrap.dedent(f"""
                def alu_target(x):
                    a = x & {mask}
                    b = (x >> {n}) & {mask}
                    op = (x >> {2*n}) & 3
                    if op == 0: return (a + b) & {mask}
                    if op == 1: return (a - b) & {mask}
                    if op == 2: return (a * b) & {mask}
                    if op == 3: return (a ^ b) & {mask}
                    return 0
            """).strip()

            # 2. Synthesis + Formal Verification
            # We pass total_bits because the ALU state depends on a, b, and op
            receipt = engine.synthesize(target_fn, bits=total_bits, source=source)

            t_end = time.perf_counter()

            # Verify status
            if receipt.fidelity == 1.0:
                v_status = "PROVEN"
            else:
                v_status = "FAILED_PROOF"

            status = f"{v_status} ({t_end - t_start:.2f}s)"

            log_event(iteration, n, k, receipt.clb_count, mem_mb, status)

            print(f"  Synthesis Success: {receipt.clb_count} CLBs")
            print(f"  Fidelity: {receipt.fidelity * 100:.2f}% ({v_status})")
            print(f"  Memory Usage: {mem_mb:.2f} MB")

            # Exponential Growth
            iteration += 1
            n += 4  # Aggressive growth
            k *= 2

            if n > 512:
                print("!!! EXTREME SCALE REACHED !!!")

            time.sleep(0.5)

    except Exception as e:
        print(f"!!! SYSTEM COLLAPSE !!!")
        print(f"Reason: {e}")
        log_event(iteration, n, k, 0, 0, f"COLLAPSE: {str(e)[:50]}")
        raise

if __name__ == "__main__":
    main()
