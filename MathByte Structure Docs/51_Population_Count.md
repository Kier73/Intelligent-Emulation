# Population Count (Hamming Weight)

## 1. Mathematical Formula
The population count (often called `popcnt` in assembly) calculates the number of set bits (1s) in a binary representation of an integer. Mathematically, it is the Hamming distance from the zero vector.
$$H(x) = \sum_{i=0}^{W-1} \left[ (x \gg i) \ \& \ 1 \right]$$
Where $W$ is the word size in bits.

## 2. Notation
*   $x$: The input unsigned integer.
*   $W$: Word size (e.g., 32 or 64).
*   $\gg$: Right shift.
*   $\&$: Bitwise AND.

## 3. Python Syntax Expression
*(Implementation using a highly efficient bitwise parallel tree reduction, avoiding loops. Ready for test-harness validation).*
```python
def popcount_32(x: int) -> int:
    \"\"\"
    Computes the population count of a 32-bit integer using SWAR
    (SIMD Within A Register) tree reduction.
    \"\"\"
    x = x & 0xFFFFFFFF

    # Put count of each 2 bits into those 2 bits
    x = x - ((x >> 1) & 0x55555555)

    # Put count of each 4 bits into those 4 bits
    x = (x & 0x33333333) + ((x >> 2) & 0x33333333)

    # Put count of each 8 bits into those 8 bits
    x = (x + (x >> 4)) & 0x0F0F0F0F

    # Multiply by 0x01010101 to sum all 8-bit counts into the top byte
    x = (x * 0x01010101) & 0xFFFFFFFF

    # The sum is now in the top 8 bits
    return x >> 24

# Native Python fallback (Python 3.10+)
def popcount_native(x: int) -> int:
    return x.bit_count()
```

## 4. WebAssembly (WAT) Expression
*(WASM provides a direct, hardware-accelerated opcode for this)*
```wat
(func $popcount32 (param $x i32) (result i32)
  ;; Directly maps to x86 POPCNT or ARM VCNT instructions
  local.get $x
  i32.popcnt
)

;; If writing a polyfill for environments without popcnt:
(func $popcount32_polyfill (param $x i32) (result i32)
  (local.get $x)
  (i32.const 1)
  (i32.shr_u)
  (i32.const 0x55555555)
  (i32.and)
  (local.get $x)
  ;; Stack contains: x, (x>>1)&0x55...
  ;; Perform i32.sub and continue the SWAR reduction
  ...
)
```

## 5. Codonic Expression
Based on the Virtual Layer primitives:
**Chain**: `pc` (8 bits)

**Explanation**:
The `pc` (Population Count) codon is a foundational primitive for cryptography, error correction, and binary neural networks (Binarized Neural Networks / XNOR-Nets). In the Virtual Layer, this codon synthesizes directly into a parallel Wallace tree adder within the FPGA fabric, allowing instantaneous $O(1)$ evaluation of Hamming distances rather than sequential software looping.
