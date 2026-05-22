# Floating Point Addition (IEEE 754)

## 1. Mathematical Formula
Adding two floating-point numbers $A$ and $B$ (where $A = (-1)^{S_A} \cdot 1.M_A \cdot 2^{E_A}$) requires hardware to decouple the components, align the radices, perform integer addition, and re-normalize.
1. Extract Sign ($S$), Exponent ($E$), and Mantissa ($M$).
2. Determine $\Delta E = |E_A - E_B|$.
3. Right-shift the mantissa of the smaller exponent by $\Delta E$.
4. Add or subtract mantissas based on signs.
5. Re-normalize: If mantissa overflows $> 2.0$, shift right and $E = E+1$. If underflows $< 1.0$, shift left and $E = E-1$.

## 2. Notation
*   $S$: 1-bit sign.
*   $E$: 8-bit biased exponent (Bias = 127 for float32).
*   $M$: 23-bit fraction (with an implicit leading 1).

## 3. Python Syntax Expression
*(A pure integer-based simulation of IEEE 754 float32 addition. Fully testable logic without using native float `+`)*
```python
import struct

def float_to_bits(f: float) -> int:
    return struct.unpack('>I', struct.pack('>f', f))[0]

def bits_to_float(b: int) -> float:
    return struct.unpack('>f', struct.pack('>I', b))[0]

def ieee754_add_sim(a_f: float, b_f: float) -> float:
    \"\"\"
    Simulates float32 addition using integer bit-banging.
    (Simplified: does not handle NaN, Inf, or subnormals for brevity).
    \"\"\"
    a = float_to_bits(a_f)
    b = float_to_bits(b_f)

    if a == 0: return b_f
    if b == 0: return a_f

    # Extract components
    sign_a = (a >> 31) & 1
    exp_a = (a >> 23) & 0xFF
    mant_a = (a & 0x7FFFFF) | 0x800000 # Add implicit 1

    sign_b = (b >> 31) & 1
    exp_b = (b >> 23) & 0xFF
    mant_b = (b & 0x7FFFFF) | 0x800000

    # Align exponents
    if exp_a > exp_b:
        mant_b >>= (exp_a - exp_b)
        exp_res = exp_a
    else:
        mant_a >>= (exp_b - exp_a)
        exp_res = exp_b

    # Add/Sub mantissas
    if sign_a == sign_b:
        mant_res = mant_a + mant_b
        sign_res = sign_a
    else:
        if mant_a >= mant_b:
            mant_res = mant_a - mant_b
            sign_res = sign_a
        else:
            mant_res = mant_b - mant_a
            sign_res = sign_b

    if mant_res == 0:
        return 0.0

    # Normalize
    if mant_res & 0x1000000: # Overflowed to 2.xx
        mant_res >>= 1
        exp_res += 1
    else:
        while not (mant_res & 0x800000) and exp_res > 0:
            mant_res <<= 1
            exp_res -= 1

    # Pack result
    res_bits = (sign_res << 31) | (exp_res << 23) | (mant_res & 0x7FFFFF)
    return bits_to_float(res_bits)
```

## 4. WebAssembly (WAT) Expression
```wat
(func $f32_add (param $a f32) (param $b f32) (result f32)
  ;; WASM hardware FPU execution
  local.get $a
  local.get $b
  f32.add
)
```

## 5. Codonic Expression
Based on the Virtual Layer logic parameters:
**Chain**: `fa` (8 bits)

**Explanation**:
The `fa` (Float Add) codon is an abstraction. The `dhs_engine.py` (Dynamic Hardware Synthesis) must physically unroll the Python logic shown above into actual Boolean logic gates (AND, OR, XOR) via Quine-McCluskey minimization if it needs to synthesize a floating-point unit onto the raw FPGA fabric. Because IEEE 754 logic consumes thousands of transistors, the Virtual Layer often prefers scaling integer logic (`ad`) instead when mapping state coordinates.
