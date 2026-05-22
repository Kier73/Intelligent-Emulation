# Gray Code Encoder / Decoder

## 1. Mathematical Formula
Gray code (or reflected binary code) is an ordering of the binary numeral system such that two successive values differ in only one bit. It is heavily used in hardware to prevent spurious states during transitions (e.g., in mechanical encoders or asynchronous clock domain crossing).
**Binary to Gray Code:**
$$G = B \oplus (B \gg 1)$$

**Gray Code to Binary (Iterative Unpacking):**
$$B_i = B_{i+1} \oplus G_i \quad \text{for } i \text{ from MSB-1 down to 0}$$

## 2. Notation
*   $B$: Standard binary integer.
*   $G$: Gray code integer.
*   $\oplus$: Bitwise XOR.
*   $\gg$: Logical right shift.

## 3. Python Syntax Expression
```python
def binary_to_gray(b: int) -> int:
    \"\"\"
    Converts a standard binary number to Gray code.
    \"\"\"
    return b ^ (b >> 1)

def gray_to_binary(g: int) -> int:
    \"\"\"
    Converts a Gray code back to standard binary.
    \"\"\"
    b = g
    shift = 1

    # Loop until shift exceeds bit width
    while True:
        g_shifted = b >> shift
        if g_shifted == 0:
            break
        b ^= g_shifted
        shift <<= 1

    return b
```

## 4. WebAssembly (WAT) Expression
```wat
(func $binary_to_gray (param $b i32) (result i32)
  ;; G = B ^ (B >> 1)
  local.get $b

  local.get $b
  i32.const 1
  i32.shr_u

  i32.xor
)

(func $gray_to_binary_32 (param $g i32) (result i32)
  ;; Unrolled XOR cascade for 32-bit conversion
  (local $b i32)
  local.get $g
  local.set $b

  ;; b ^= (b >> 16)
  local.get $b
  local.get $b
  i32.const 16
  i32.shr_u
  i32.xor
  local.set $b

  ;; b ^= (b >> 8)
  local.get $b
  local.get $b
  i32.const 8
  i32.shr_u
  i32.xor
  local.set $b

  ;; b ^= (b >> 4)
  local.get $b
  local.get $b
  i32.const 4
  i32.shr_u
  i32.xor
  local.set $b

  ;; b ^= (b >> 2)
  local.get $b
  local.get $b
  i32.const 2
  i32.shr_u
  i32.xor
  local.set $b

  ;; b ^= (b >> 1)
  local.get $b
  local.get $b
  i32.const 1
  i32.shr_u
  i32.xor
)
```

## 5. Codonic Expression
Based on the Virtual Layer hardware translation logic:
**Chain**: `gc` (8 bits)

**Explanation**:
The `gc` (Gray Code) codon is exclusively a hardware-safety mechanism. When the Virtual OS migrates the execution of a codonic chain from the Emulated CPU (`vl_CPU`) over to the physical FPGA (`vl_FPGA`), the state vectors must cross an asynchronous clock boundary. By mapping the address coordinates into Gray code using `gc`, the Virtual Layer ensures that clock jitter cannot produce invalid intermediate states, guaranteeing the mathematical authenticity of the migration.
