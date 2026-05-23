import sys
from pathlib import Path
import json

# Ensure we can import the original Agent API
root = Path(r'C:\Users\kross\Downloads\Intelligent Emulation\A_Infra')
if str(root) not in sys.path:
    sys.path.append(str(root))

from agent_machine_api import AgentMachineAPI
from x402_gateway import X402Gateway
from x402_wallet import AgentWallet, X402AgentClient

def main():
    print("=== x402 Agent Economy Demo ===\n")

    # 1. Initialize the Base API
    print("[System] Initializing the base AgentMachineAPI...")
    api = AgentMachineAPI(root=root, state_root=root.parent / 'Personal Utility' / 'agent_state')

    # 2. Setup the x402 Gateway
    print("[System] Spinning up x402 Gateway with priced capabilities...")
    pricing = {
        "emulation.vector_add_i64": 0,               # Basic compute is free
        "emulation.geometric_fast_forward": 50       # Exascale O(log N) compute costs 50 credits
    }
    gateway = X402Gateway(target_api=api, pricing_table=pricing)

    # 3. Setup the Agent Client and Wallet
    print("[System] Initializing Agent with 100 compute credits...\n")
    wallet = AgentWallet(initial_balance=100)
    client = X402AgentClient(gateway=gateway, wallet=wallet)

    # --- Test 1: A Free API Call ---
    print("\n--- Test 1: Free Compute ---")
    res1 = client.call_capability("emulation.vector_add_i64", {"left": [1, 2], "right": [10, 20]})
    print(f"[Agent] Result: {res1.get('status')} - Output: {res1.get('result', {}).get('output')}")

    # --- Test 2: An Expensive API Call ---
    print("\n--- Test 2: Exascale Compute (Costs 50 credits) ---")
    payload = {
        "kernel_name": "phonon_chain",
        "target_cycle": 10**18
    }
    res2 = client.call_capability("emulation.geometric_fast_forward", payload)

    if res2.get("status") == "modeled":
        print(f"[Agent] Success! Extrapolated state at cycle {10**18}:")
        print(f"        {res2['result']['extrapolated_state']}")
        print(f"        Receipt digest: {res2['receipt']['receipt_digest']}")

    # --- Test 3: Running out of funds ---
    print("\n--- Test 3: Insufficient Funds ---")
    print("[System] Agent attempts to fast-forward again (another 50 credits), then again...")
    res3 = client.call_capability("emulation.geometric_fast_forward", payload) # Cost 50, balance 50. Should succeed.
    res4 = client.call_capability("emulation.geometric_fast_forward", payload) # Cost 50, balance 0. Should fail.

    print("\n=== Demo Complete ===")

if __name__ == "__main__":
    main()
