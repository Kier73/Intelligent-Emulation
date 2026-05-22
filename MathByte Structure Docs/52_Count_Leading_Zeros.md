# Count Leading Zeros (CLZ)

## 1. Mathematical Formula
Count Leading Zeros (`clz` or `lzcnt`) determines the number of zero bits preceding the most significant 1 bit in a binary word. It is mathematically equivalent to the integer floor base-2 logarithm subtracted from the word size:
$$CLZ_W(x) = \begin{cases} W & \text{if } x = 0 \\ W - 1 - \lfloor \log_2(x) \rfloor & \text{if } x > 0 \end{cases}$$

## 2. Notation
*   $x$: The input unsigned integer.
*   $W$: The word width (e.g., 32).
*   $\lfloor \log_2(x) \rfloor$: The index of the highest set bit.

## 3. Python Syntax Expression
*(Testable, binary-search implementation for $O(\log W)$ software execution)*
```python
def clz_32(x: int) -> int:
    \"\"\"
    Computes Count Leading Zeros for a 32-bit integer.
    Uses binary search for O(log W) execution.
    \"\"\"
    x = x & 0xFFFFFFFF
    if x == 0:
        return 32

    n = 0
    if (x & 0xFFFF0000) == 0:
        n += 16
        x <<= 16
    if (x & 0xFF000000) == 0:
        n += 8
        x <<= 8
    if (x & 0xF0000000) == 0:
        n += 4
        x <<= 4
    if (x & 0xC0000000) == 0:
        n += 2
        x <<= 2
    if (x & 0x80000000) == 0:
        n += 1

    return n

# Native Python fallback
def clz_native(x: int) -> int:
    return 32 - x.bit_length() if x != 0 else 32
```

## 4. WebAssembly (WAT) Expression
```wat
(func $clz32 (param $x i32) (result i32)
  ;; Directly maps to x86 LZCNT or ARM CLZ
  local.get $x
  i32.clz
)
```

## 5. Codonic Expression
Based on the Virtual Layer computational primitives:
**Chain**: `cz` (8 bits)

**Explanation**:
The `cz` (Count Zeros) codon is vital for software floating-point emulation, data compression algorithms (like LZ77), and fast integer scaling/normalization. The hardware synthesizer interprets this codon by wiring a priority encoder matrix in the FPGA fabric. Because `clz` identifies the highest magnitude, it serves as the geometric bounds-checker for the Virtual Layer's address space.
