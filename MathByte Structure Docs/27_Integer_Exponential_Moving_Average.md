# Integer-Based Exponential Moving Average

## 1. Mathematical Formula
While standard EMA uses floating-point decimals for its smoothing factor $\alpha$, hardware-level or deterministic systems often implement EMA using strictly integer arithmetic by representing $\alpha$ as a rational fraction $\frac{\alpha_{num}}{\alpha_{den}}$.
$$S_t = \lfloor \frac{\alpha_{num} \cdot x_t + (\alpha_{den} - \alpha_{num}) \cdot S_{t-1}}{\alpha_{den}} \rfloor$$

## 2. Notation
*   $S_t$: The new state / average.
*   $S_{t-1}$: The previous state.
*   $x_t$: The current observation.
*   $\alpha_{num}$: The numerator of the smoothing factor.
*   $\alpha_{den}$: The denominator of the smoothing factor.
*   $\lfloor \dots \rfloor$: The floor function (integer division).

## 3. Python Syntax Expression
*(As extracted directly from `quine_engine.py` in the Virtual Layer codebase)*
```python
def integer_ema_step(x: int, state: int, alpha_num: int, alpha_den: int) -> int:
    \"\"\"
    Computes an EMA update entirely in integer arithmetic.
    Avoids floating-point drift across different CPU architectures.
    \"\"\"
    # result = (alpha_num * x + (alpha_den - alpha_num) * state) // alpha_den
    return (alpha_num * x + (alpha_den - alpha_num) * state) // alpha_den
```

## 4. WebAssembly (WAT) Expression
```wat
(func $integer_ema (param $x i64) (param $state i64)
                   (param $alpha_num i64) (param $alpha_den i64) (result i64)

  ;; 1. alpha_num * x
  local.get $alpha_num
  local.get $x
  i64.mul

  ;; 2. (alpha_den - alpha_num) * state
  local.get $alpha_den
  local.get $alpha_num
  i64.sub
  local.get $state
  i64.mul

  ;; 3. Add together
  i64.add

  ;; 4. Integer divide by alpha_den
  local.get $alpha_den
  i64.div_s
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `mu · su · mu · ad · dv` (45 bits)

**Explanation**:
This is the fixed-point/integer equivalent of the standard EMA chain (`mu · su · mu · ad`). By executing in integers, the Virtual Layer guarantees that an observation run on an x86 CPU yields the exact same bit-for-bit state as the same operation run on an FPGA. The `dv` codon acts as the floor division (`//`) at the end of the accumulation.
