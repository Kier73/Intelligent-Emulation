# Kolmogorov-Smirnov Test

## 1. Mathematical Formula
The Kolmogorov-Smirnov (K-S) test is a nonparametric test of the equality of continuous, one-dimensional probability distributions. It quantifies the distance between the empirical distribution function $F_n(x)$ of the sample and the cumulative distribution function $F(x)$ of the reference distribution.
The K-S statistic is the supremum of the absolute distances:
$$D_n = \sup_x |F_n(x) - F(x)|$$

If $D_n$ is greater than a critical value, the null hypothesis (that the sample comes from the reference distribution) is rejected.

## 2. Notation
*   $D_n$: The Kolmogorov-Smirnov statistic.
*   $\sup$: The supremum (least upper bound, essentially the maximum in discrete cases).
*   $F_n(x)$: The empirical step function of the observed data.
*   $F(x)$: The theoretical cumulative distribution function.

## 3. Python Syntax Expression
```python
import numpy as np

def kolmogorov_smirnov_statistic(data: np.ndarray, cdf_func: callable) -> float:
    \"\"\"
    Computes the D statistic for a one-sample K-S test.
    \"\"\"
    n = len(data)
    sorted_data = np.sort(data)

    # Calculate the empirical CDF values (steps)
    ecdf_vals = np.arange(1, n + 1) / n

    # Evaluate theoretical CDF at data points
    theoretical_cdf_vals = np.array([cdf_func(x) for x in sorted_data])

    # Calculate absolute differences (both before and after the step jump)
    diffs_positive = np.abs(ecdf_vals - theoretical_cdf_vals)
    diffs_negative = np.abs(theoretical_cdf_vals - np.arange(0, n) / n)

    # Supremum (Max distance)
    return max(np.max(diffs_positive), np.max(diffs_negative))
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of the supremum accumulator)*
```wat
(func $find_supremum (param $ecdf_ptr i32) (param $cdf_ptr i32) (param $len i32) (result f64)
  (local $max_diff f64)
  (local $i i32)
  (local.set $max_diff (f64.const 0.0))

  (loop $loop
    ;; Calculate |ecdf[i] - cdf[i]|
    local.get $ecdf_ptr
    f64.load
    local.get $cdf_ptr
    f64.load
    f64.sub
    f64.abs

    ;; Compare with max_diff
    local.tee $diff
    local.get $max_diff
    call $math.max_f64
    local.set $max_diff

    ;; Increment and loop
    ...
  )
  local.get $max_diff
)
```

## 5. Codonic Expression
Based on the Virtual Layer boundary metrics:
**Chain**: `su · lo` (17 bits)

**Explanation**:
The K-S test is the statistical equivalent of a hardware bounding box. It translates functionally to `su` (Subtraction to find the error residual) and `lo` (Logical OR / Max to extract the supremum). In the `VL_Emulation_Monolith`, this metric is used by the `VLSynthesizer` to prove that the behavior of an emulated software program falls within the acceptable distribution curve of a physically realized FPGA circuit.
