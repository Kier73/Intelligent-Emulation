# FPGA Transistor Density Scaling

## 1. Mathematical Formula
In the Dynamic Hardware Synthesis (`vl_fpga.py`) component, the physical footprint of logic is calculated geometrically based on the bit-width of the address space. The number of transistors required for a k-input SRAM lookup table (LUT) and its corresponding multiplexer tree scales exponentially:
$$T_{\text{total}} = T_{\text{SRAM}} + T_{\text{MUX}}$$
$$T_{\text{SRAM}} = 2^k \cdot c$$
$$T_{\text{MUX}} = (2^k - 1) \cdot 2$$

Where $c$ is the number of transistors per SRAM cell.

## 2. Notation
*   $T_{\text{total}}$: Total number of transistors for the LUT.
*   $k$: Number of input bits to the logic gate (e.g., 4-LUT, 6-LUT).
*   $c$: Transistors per SRAM cell (usually 6 for 6T-SRAM).
*   $2^k$: The number of memory cells required to map all possible Boolean inputs.

## 3. Python Syntax Expression
*(As extracted directly from `vl_fpga.py` in the Virtual Layer codebase)*
```python
TRANSISTORS_PER_SRAM_CELL = 6

def calculate_lut_transistors(k: int) -> int:
    \"\"\"
    Calculates the exact physical gate count for an Emulated FPGA LUT.
    \"\"\"
    # Uses bitwise shift left (1 << k) as a fast 2^k exponentiation
    sram = (1 << k) * TRANSISTORS_PER_SRAM_CELL

    # Multiplexer tree logic
    mux_tree = ((1 << k) - 1) * 2

    return sram + mux_tree
```

## 4. WebAssembly (WAT) Expression
```wat
(func $calc_lut_transistors (param $k i32) (result i32)
  (local $pow2 i32)
  (local $sram i32)
  (local $mux i32)

  ;; pow2 = 1 << k
  i32.const 1
  local.get $k
  i32.shl
  local.set $pow2

  ;; sram = pow2 * 6
  local.get $pow2
  i32.const 6
  i32.mul
  local.set $sram

  ;; mux = (pow2 - 1) * 2
  local.get $pow2
  i32.const 1
  i32.sub
  i32.const 2
  i32.mul
  local.set $mux

  ;; return sram + mux
  local.get $sram
  local.get $mux
  i32.add
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `sl · su · mu · ad` (36 bits)

**Explanation**:
The hardware resource calculation utilizes Shift Left (`sl`) as an intrinsic optimization for $2^k$ scaling. It is followed by subtraction (`su`), multiplication (`mu`) for the transistor cost constant, and addition (`ad`) to combine the SRAM and MUX trees.
This is an explicit example of the Virtual Layer acting as a **Hardware Synthesizer**: the Python math here literally predicts the physical silicon footprint needed to instantiate the Codonic chains defined in the other documents.
