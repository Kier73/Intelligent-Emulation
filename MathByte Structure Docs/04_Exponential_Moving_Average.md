# Exponential Moving Average (EMA) / Ornstein-Uhlenbeck Drift

## 1. Mathematical Formula
An Exponential Moving Average applies weighting factors which decrease exponentially, giving more importance to recent observations.
$$S_t = \alpha x_t + (1 - \alpha) S_{t-1}$$

This can be algebraically rearranged into a residual update form (which is structurally isomorphic to Ornstein-Uhlenbeck mean-reverting drift):
$$S_t = S_{t-1} + \alpha(x_t - S_{t-1})$$

## 2. Notation
*   $S_t$: The EMA value at time $t$.
*   $S_{t-1}$: The previous EMA value.
*   $x_t$: The value of the current observation.
*   $\alpha$: The smoothing factor ($0 < \alpha \le 1$).
*   $(x_t - S_{t-1})$: The residual or "innovation" term.

## 3. Python Syntax Expression
```python
def calculate_ema(x: float, S_prev: float, alpha: float) -> float:
    \"\"\"
    Computes the EMA for a single time step using the residual form.
    \"\"\"
    residual = x - S_prev
    return S_prev + alpha * residual
```

## 4. WebAssembly (WAT) Expression
```wat
(func $calculate_ema (param $x f64) (param $S_prev f64) (param $alpha f64) (result f64)
  ;; Computes: S_prev + alpha * (x - S_prev)
  local.get $S_prev

  local.get $alpha
  local.get $x
  local.get $S_prev
  f64.sub           ;; (x - S_prev)
  f64.mul           ;; alpha * (x - S_prev)

  f64.add           ;; S_prev + (alpha * residual)
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `mu · su · mu · ad` (36 bits)

**Explanation**:
According to the codonic registry, this chain represents the EMA state update. Furthermore, the registry notes an explicit isomorphism: **EMA decay $\cong$ Ornstein-Uhlenbeck drift step**. The `su` codon computes the residual error ($x_t - S_{t-1}$), the `mu` codon applies the gain/smoothing parameter $\alpha$, and `ad` integrates the error back into the state memory.
