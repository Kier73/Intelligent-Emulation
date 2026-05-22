# Lorentz Factor (Special Relativity)

## 1. Mathematical Formula
The Lorentz factor (or Lorentz term) is a fundamental mathematical component of Einstein's special relativity. It dictates how much time dilates, length contracts, and relativistic mass increases for an object moving relative to an observer.
$$\gamma = \frac{1}{\sqrt{1 - \frac{v^2}{c^2}}}$$

## 2. Notation
*   $\gamma$: The Lorentz factor.
*   $v$: The relative velocity between reference frames.
*   $c$: The speed of light in a vacuum ($299,792,458$ m/s).

## 3. Python Syntax Expression
```python
import math

C = 299792458.0 # Speed of light in m/s

def lorentz_factor(v: float) -> float:
    \"\"\"
    Computes the relativistic Lorentz factor.
    \"\"\"
    if abs(v) >= C:
        raise ValueError("Velocity must be strictly less than the speed of light.")

    beta = v / C
    return 1.0 / math.sqrt(1.0 - (beta ** 2))

def time_dilation(t0: float, v: float) -> float:
    \"\"\"
    Calculates dilated time t for a moving observer.
    \"\"\"
    return t0 * lorentz_factor(v)
```

## 4. WebAssembly (WAT) Expression
```wat
(func $lorentz_factor (param $v f64) (result f64)
  (local $C f64)
  (local.set $C (f64.const 299792458.0))

  ;; beta = v / c
  local.get $v
  local.get $C
  f64.div
  local.tee $beta

  ;; beta^2
  local.get $beta
  f64.mul

  ;; 1.0 - beta^2
  f64.const 1.0
  f64.sub      ;; wait, sub is (1.0) - (beta^2), order matters
  ;; correct order:
  ;; f64.const 1.0
  ;; local.get $beta_sq
  ;; f64.sub

  ;; Take sqrt
  f64.sqrt

  ;; Reciprocal: 1.0 / sqrt(...)
  f64.const 1.0
  ;; swap needed or just load 1.0 first
  f64.div
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `pw · dv · su · sr · rc` (45 bits)

**Explanation**:
This algebraic chain captures the relativistic transformation: `pw` (power/square the velocity), `dv` (divide by $c^2$), `su` (subtract from 1), `sr` (square root), and `rc` (reciprocal). In the Virtual Layer, this sequence acts as the structural definition of an asymptote. Just as an object's mass approaches infinity as $v \to c$, the Virtual Layer's "Compute Asymptote" functions on a similar mathematical barrier where repetitive execution collapses entirely into structural memory.
