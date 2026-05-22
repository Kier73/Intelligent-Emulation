# Xorshift Pseudorandom Number Generator

## 1. Mathematical Formula
Xorshift is a class of pseudorandom number generators that are incredibly fast and lightweight in hardware. They generate the next number in their sequence by repeatedly taking the exclusive OR (XOR) of a number with a bit-shifted version of itself.
For a 32-bit state $x$, a common triplet of shifts $(a, b, c)$ is applied:
$$x \gets x \oplus (x \ll a)$$
$$x \gets x \oplus (x \gg b)$$
$$x \gets x \oplus (x \ll c)$$

## 2. Notation
*   $x$: The current random state (must not be zero).
*   $\ll$: Left shift.
*   $\gg$: Logical right shift.
*   $\oplus$: Bitwise XOR.

## 3. Python Syntax Expression
*(A standard 32-bit Xorshift implementation)*
```python
def xorshift32(state: int) -> int:
    \"\"\"
    Generates a 32-bit pseudorandom number using Xorshift.
    Typical shift triplet: 13, 17, 5.
    \"\"\"
    if state == 0:
        raise ValueError("Xorshift state cannot be 0.")

    state ^= (state << 13) & 0xFFFFFFFF
    state ^= (state >> 17)
    state ^= (state << 5)  & 0xFFFFFFFF

    return state
```

## 4. WebAssembly (WAT) Expression
```wat
(func $xorshift32 (param $state i32) (result i32)
  ;; 1. x ^= (x << 13)
  local.get $state
  local.get $state
  i32.const 13
  i32.shl
  i32.xor
  local.set $state

  ;; 2. x ^= (x >> 17)
  local.get $state
  local.get $state
  i32.const 17
  i32.shr_u
  i32.xor
  local.set $state

  ;; 3. x ^= (x << 5)
  local.get $state
  local.get $state
  i32.const 5
  i32.shl
  i32.xor

  ;; Return value is left on the stack
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `xs` (8 bits)

**Explanation**:
The `xs` codon encodes the XOR-shift diffusion logic. While the Linear Congruential Generator (`mu · ad · mo`) is used for generating procedural noise coordinates, the Xorshift algorithm is used internally by the Dynamic Hardware Synthesizer to rapidly shuffle and map software addresses into physical SRAM lookup tables without the multiplier overhead required by LCGs. It executes entirely in $O(1)$ hardware latency.
