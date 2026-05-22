# Two's Complement Negation

## 1. Mathematical Formula
Two's complement is a mathematical operation on binary numbers, used to represent negative numbers in computer architecture. The two's complement of an $N$-bit number $x$ is defined as $2^N - x$. In Boolean logic hardware, this is accomplished by inverting all the bits (one's complement) and adding 1.
$$-x \equiv (\sim x) + 1 \pmod{2^N}$$

## 2. Notation
*   $x$: An unsigned binary integer.
*   $\sim$: Bitwise NOT (Inversion).
*   $N$: The bit width of the architecture.

## 3. Python Syntax Expression
*(Explicit bitwise demonstration of CPU-level negation)*
```python
def twos_complement_negate(x: int, bits: int = 32) -> int:
    \"\"\"
    Performs Two's Complement negation on an N-bit integer.
    \"\"\"
    mask = (1 << bits) - 1

    # Ensure x is within bounds
    x = x & mask

    # ~x + 1
    inverted = (~x) & mask
    negated = (inverted + 1) & mask

    return negated

# In standard Python, variables have infinite precision, so `-x`
# handles this implicitly, but hardware must explicitly mask.
```

## 4. WebAssembly (WAT) Expression
*(WASM lacks a unary negate for integers, so it subtracts from 0)*
```wat
(func $negate_i32 (param $x i32) (result i32)
  ;; Computes: 0 - x
  i32.const 0
  local.get $x
  i32.sub
)

;; Alternatively, explicitly replicating the hardware logic:
(func $twos_comp_i32 (param $x i32) (result i32)
  ;; Computes: (~x) + 1

  ;; ~x is computed as x XOR 0xFFFFFFFF
  local.get $x
  i32.const 0xFFFFFFFF
  i32.xor

  i32.const 1
  i32.add
)
```

## 5. Codonic Expression
Based on the Virtual Layer primitives:
**Chain**: `ng` (8 bits)

**Explanation**:
The `ng` (Negate) codon translates mathematically into spatial orientation reversal in the Virtual Layer. Just as backpropagation traces gradients backward (`su · mu · ad`), multiplying a coordinate by $-1$ via `ng` reflects it across the origin of the $S^3$ geometry, providing an $O(1)$ hardware inversion without needing to load the `0x00` identity element for a full subtraction.
