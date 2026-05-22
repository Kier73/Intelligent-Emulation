# Carry-Lookahead Adder (CLA) Logic

## 1. Mathematical Formula
A Carry-Lookahead Adder improves computational speed by pre-calculating the carry bits rather than waiting for them to ripple through the sum. It uses Generate ($G$) and Propagate ($P$) boolean logic signals.
For each bit $i$:
$$G_i = A_i \cdot B_i \quad \text{(AND)}$$
$$P_i = A_i \oplus B_i \quad \text{(XOR)}$$

The carry for the next stage is calculated concurrently:
$$C_{i+1} = G_i + (P_i \cdot C_i) \quad \text{(OR)}$$

Unrolling the logic for a 4-bit block allows calculating $C_4$ directly from $C_0$ in constant time:
$$C_4 = G_3 + P_3 \cdot G_2 + P_3 \cdot P_2 \cdot G_1 + P_3 \cdot P_2 \cdot P_1 \cdot G_0 + P_3 \cdot P_2 \cdot P_1 \cdot P_0 \cdot C_0$$

## 2. Notation
*   $A_i, B_i$: The $i$-th bits of the inputs.
*   $C_i$: The carry-in for the $i$-th bit.
*   $G_i$: Generate signal (1 if this bit produces a carry regardless of carry-in).
*   $P_i$: Propagate signal (1 if this bit passes an incoming carry to the next bit).
*   $\cdot$: Logical AND.
*   $+$: Logical OR.

## 3. Python Syntax Expression
*(Logic-level simulation of a 4-bit CLA Block. Testable boolean circuit validation).*
```python
def cla_4bit(a: int, b: int, c0: int) -> tuple[int, int]:
    \"\"\"
    Simulates a 4-bit Carry Lookahead Adder using pure boolean operators.
    Returns (Sum, Carry_Out).
    \"\"\"
    # Extract bits
    A = [(a >> i) & 1 for i in range(4)]
    B = [(b >> i) & 1 for i in range(4)]

    # Generate and Propagate
    G = [A[i] & B[i] for i in range(4)]
    P = [A[i] ^ B[i] for i in range(4)]

    # Lookahead Carries (Concurrent evaluation)
    C = [0] * 5
    C[0] = c0
    C[1] = G[0] | (P[0] & C[0])
    C[2] = G[1] | (P[1] & G[0]) | (P[1] & P[0] & C[0])
    C[3] = G[2] | (P[2] & G[1]) | (P[2] & P[1] & G[0]) | (P[2] & P[1] & P[0] & C[0])
    C[4] = G[3] | (P[3] & G[2]) | (P[3] & P[2] & G[1]) | (P[3] & P[2] & P[1] & G[0]) | (P[3] & P[2] & P[1] & P[0] & C[0])

    # Calculate Sum = P XOR C
    S = [(P[i] ^ C[i]) for i in range(4)]

    # Pack result
    sum_res = sum(S[i] << i for i in range(4))
    return sum_res, C[4]
```

## 4. WebAssembly (WAT) Expression
*(WASM abstracts this hardware, but this represents the logic gate unrolling)*
```wat
(func $cla_propagate_generate (param $a i32) (param $b i32) (result i32 i32)
  ;; P = a ^ b
  local.get $a
  local.get $b
  i32.xor

  ;; G = a & b
  local.get $a
  local.get $b
  i32.and

  ;; Returns P, G on stack
)
```

## 5. Codonic Expression
Based on the hardware synthesis engine:
**Chain**: `ad` (8 bits)

**Explanation**:
When the Virtual Layer's `VLSynthesizer` encouters the `ad` (Add) codon, it must determine whether to synthesize a Ripple-Carry Adder (low transistor count, high latency) or a Carry-Lookahead Adder (high transistor count, low latency). This logic is actively evaluated by the Quine-McCluskey minimization routines inside `dhs_engine.py` to optimize the physical footprint on the emulated substrate based on the requested clock frequency.
