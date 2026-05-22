# Fast Inverse Square Root (Quake III Algorithm)

## 1. Mathematical Formula
The fast inverse square root computes $y \approx \frac{1}{\sqrt{x}}$ efficiently by utilizing the structural layout of IEEE 754 floating-point numbers. Rather than performing a hardware division and square root, it treats the float bits as an integer, performs a bitwise right-shift, and subtracts it from a "magic number." It then performs one iteration of Newton's method to refine the approximation.

**Bit-level approximation:**
$$I_y \approx \text{0x5F3759DF} - (I_x \gg 1)$$

**Newton-Raphson Refinement Step:**
$$y_{n+1} = y_n \left( 1.5 - \frac{x}{2} y_n^2 \right)$$

## 2. Notation
*   $x$: The input floating-point number.
*   $I_x$: The 32-bit integer representation of $x$'s bits.
*   $I_y$: The 32-bit integer representing the approximate float answer.
*   $y_n$: The floating point approximation before the Newton step.

## 3. Python Syntax Expression
*(Testable implementation using `struct` to bypass Python's type system)*
```python
import struct

def fast_inv_sqrt(x: float) -> float:
    \"\"\"
    Implements the Quake III Fast Inverse Square Root algorithm.
    \"\"\"
    if x <= 0:
        raise ValueError("Cannot calculate inverse root of non-positive numbers.")

    x2 = x * 0.5

    # 1. Evil floating point bit level hacking (Float -> Int)
    i = struct.unpack('>I', struct.pack('>f', x))[0]

    # 2. What the fuck?
    i = 0x5F3759DF - (i >> 1)

    # 3. Int -> Float
    y = struct.unpack('>f', struct.pack('>I', i))[0]

    # 4. 1st Newton iteration
    y = y * (1.5 - (x2 * y * y))

    return y
```

## 4. WebAssembly (WAT) Expression
```wat
(func $fast_inv_sqrt (param $x f32) (result f32)
  (local $x2 f32)
  (local $y f32)
  (local $i i32)

  ;; x2 = x * 0.5
  local.get $x
  f32.const 0.5
  f32.mul
  local.set $x2

  ;; Bit hack: i = 0x5F3759DF - (i >> 1)
  i32.const 0x5F3759DF

  local.get $x
  i32.reinterpret_f32    ;; Float to Int bitcast
  i32.const 1
  i32.shr_s

  i32.sub
  local.set $i

  ;; Bitcast back to float
  local.get $i
  f32.reinterpret_i32
  local.set $y

  ;; Newton Step: y = y * (1.5 - (x2 * y * y))
  local.get $y

  f32.const 1.5
  local.get $x2
  local.get $y
  f32.mul
  local.get $y
  f32.mul
  f32.sub

  f32.mul
)
```

## 5. Codonic Expression
Based on the Virtual Layer low-level math optimizations:
**Chain**: `sl · su · mu` (27 bits)

**Explanation**:
This is arguably the most famous example of bridging discrete integer logic and continuous geometry. The Virtual Layer encapsulates this sequence as `sl` (Shift Left/Right equivalent for bit scaling), `su` (Subtracting from the Magic Number), and `mu` (the Newton-Raphson multiplication step). This exact trick is heavily used by the `manifold_generator.py` to calculate topological norms in $O(1)$ without crashing the ALU.
