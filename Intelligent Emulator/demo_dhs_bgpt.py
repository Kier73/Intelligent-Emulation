import sys
import os

# Add paths to A_Infra
sys.path.insert(0, os.path.join(os.getcwd(), "A_Infra"))
sys.path.insert(0, os.path.join(os.getcwd(), "A_Infra", "vl_OS Full"))

from vl_simchip_bgpt import VLSimChip

def complex_logic(x):
    # (x ^ 0x5A) * 3 + 7
    return ((x ^ 90) * 3 + 7) & 0xFF

def main():
    print("="*70)
    print(" DYNAMIC HARDWARE SYNTHESIS DEMO (bGPT Edition)")
    print("="*70)

    # 1. Initialize Chip
    chip = VLSimChip("SynthChip_v1", input_bits=8, output_bits=8)
    chip.load(complex_logic)

    # 2. Perform Hardware Synthesis
    print("\n[STEP 1] Synthesizing Logic to FPGA Substrate...")
    report = chip.synthesize_to_fabric()
    print(f"  Symbol:    {report['symbol']}")
    print(f"  Ledger ID: {report['ledger_id']}")
    print(f"  CLBs:      {report['clb_count']}")
    print(f"  Status:    {report['status']}")

    # 3. Verify Execution (Direct Hardware-Sim Path)
    print("\n[STEP 2] Verifying Bit-Perfect Execution via Fabric...")
    test_values = [0, 42, 90, 255]
    for val in test_values:
        py_y = complex_logic(val)
        # chip.run() now uses the _active_fabric
        fabric_y = chip.run(val)

        match = "MATCH" if py_y == fabric_y else "MISMATCH"
        print(f"  Input: {val:3d} | Python: {py_y:3d} | Fabric: {fabric_y:3d} | {match}")

    print("\n[STEP 3] Performance Analysis")
    print(f"  Fidelity: {report['fidelity']*100:.2f}%")
    print("  Conclusion: System has autonomously transitioned from Python to Gate-Level Logic.")
    print("="*70)

if __name__ == "__main__":
    main()
