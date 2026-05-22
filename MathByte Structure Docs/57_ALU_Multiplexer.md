# Arithmetic Logic Unit (ALU) Multiplexer

## 1. Mathematical Formula
In computer architecture, a multiplexer (MUX) selects one of several input signals and forwards the selected input into a single line. It is the physical realization of an `if-else` or `switch` statement without software branching.
For a 2-to-1 MUX selecting between $A$ and $B$ using a selector bit $S$:
$$M(A, B, S) = (A \cdot \sim S) + (B \cdot S)$$

For an ALU executing opcodes, a large N-to-1 MUX routes the output of all parallel hardware units (Add, Sub, AND, OR, XOR) based on the current Instruction Opcode.

## 2. Notation
*   $A, B$: The data inputs.
*   $S$: The selector signal (0 or 1).
*   $\cdot$: Logical AND.
*   $+$: Logical OR.
*   $\sim$: Logical NOT.

## 3. Python Syntax Expression
*(Logic-level simulation of a 4-operation ALU MUX)*
```python
OP_ADD = 0b00
OP_SUB = 0b01
OP_AND = 0b10
OP_XOR = 0b11

def alu_mux_simulate(a: int, b: int, opcode: int) -> int:
    \"\"\"
    Simulates a hardware ALU MUX.
    In actual hardware, ALL operations evaluate simultaneously,
    and the MUX simply masks out the unwanted results.
    \"\"\"
    # All hardware units fire concurrently
    res_add = a + b
    res_sub = a - b
    res_and = a & b
    res_xor = a ^ b

    # The MUX selects the output purely via boolean logic (no if-statements)
    # Mask is 0xFFFFFFFF if condition is true, 0x0 otherwise
    m_add = -((opcode == OP_ADD) & 1)
    m_sub = -((opcode == OP_SUB) & 1)
    m_and = -((opcode == OP_AND) & 1)
    m_xor = -((opcode == OP_XOR) & 1)

    # Combine outputs using OR
    final_out = (res_add & m_add) | (res_sub & m_sub) | (res_and & m_and) | (res_xor & m_xor)
    return final_out
```

## 4. WebAssembly (WAT) Expression
```wat
(func $select_operator (param $a i32) (param $b i32) (param $condition i32) (result i32)
  ;; WASM 'select' instruction acts as a ternary operator / MUX
  ;; Returns $a if $condition != 0, else returns $b

  local.get $a
  local.get $b
  local.get $condition
  select
)
```

## 5. Codonic Expression
Based on the Virtual Layer hardware synthesizer:
**Chain**: `sl` (8 bits)

**Explanation**:
The `sl` (Select) codon is critical for transforming imperative software loops into side-effect-free dataflow graphs. In the Virtual Layer framework, software branching (`if/else`) is considered mathematically impure because it creates non-deterministic execution time. The `sl` codon solves this by executing both paths simultaneously and using a physical MUX to select the valid coordinate at the end of the clock cycle, guaranteeing $O(k)$ execution time regardless of the data payload.
