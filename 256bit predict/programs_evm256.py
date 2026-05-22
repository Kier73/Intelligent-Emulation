"""
programs_evm256.py — Synthetic sequence generators for 256-bit EVM/DeFi states.

These generators produce sequences of 256-bit unsigned integers mimicking
common state transitions found in Ethereum smart contracts. They are used
to rigorously test the U256DaemonPredictor's ability to extract algebraic laws.
"""

MOD256 = 1 << 256

def generate_linear_vesting(start_balance: int, unlock_per_block: int, blocks: int) -> list[int]:
    """
    Mimics a linear token vesting contract or a simple accumulator.
    a(n+1) = a(n) + c
    Orbit Key: c1=2, c2=-1 (mod 2^256)
    """
    seq = []
    val = start_balance % MOD256
    for _ in range(blocks):
        seq.append(val)
        val = (val + unlock_per_block) % MOD256
    return seq


def generate_compound_interest(principal: int, rate_multiplier: int, blocks: int) -> list[int]:
    """
    Mimics a lending protocol's compounding debt or interest index.
    a(n+1) = r * a(n)
    Orbit Key: c1=r, c2=0 (mod 2^256)
    """
    seq = []
    val = principal % MOD256
    for _ in range(blocks):
        seq.append(val)
        val = (val * rate_multiplier) % MOD256
    return seq


def generate_amm_reserves(reserve_x: int, reserve_y: int, swap_in_x: int, blocks: int) -> tuple[list[int], list[int]]:
    """
    Mimics an Automated Market Maker (Constant Product x * y = k).
    A bot repeatedly swaps 'swap_in_x' amount of token X for token Y.
    (Ignoring 0.3% fee for pure algebraic recurrence testing).
    """
    seq_x = []
    seq_y = []
    k = reserve_x * reserve_y

    x = reserve_x
    y = reserve_y

    for _ in range(blocks):
        seq_x.append(x % MOD256)
        seq_y.append(y % MOD256)

        # Perform swap
        x = x + swap_in_x
        y = k // x  # Constant product invariant

    return seq_x, seq_y


def generate_oscillating_twap(base_price: int, amplitude: int, blocks: int) -> list[int]:
    """
    Mimics a price oracle oscillating between two states due to alternating
    arbitrage swaps. This tests the TowerDaemon's depth-2 capabilities.
    a(n+2) = a(n)
    Orbit Key: c1=0, c2=1 (mod 2^256)
    """
    seq = []
    for i in range(blocks):
        if i % 2 == 0:
            seq.append((base_price + amplitude) % MOD256)
        else:
            seq.append((base_price - amplitude) % MOD256)
    return seq


def pack_multi_state(state_lists: list[list[int]]) -> list[bytes]:
    """
    Packs parallel state lists into a list of 256-bit snapshots.
    E.g., combining reserve_x and reserve_y into single block snapshots.
    """
    length = len(state_lists[0])
    snapshots = []
    for i in range(length):
        snap = b''
        for slist in state_lists:
            # 32 bytes, big-endian for EVM
            snap += slist[i].to_bytes(32, 'big')
        snapshots.append(snap)
    return snapshots
