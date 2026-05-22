# Root Mean Square Error (RMSE)

## 1. Mathematical Formula
RMSE is a frequently used measure of the differences between values (sample or population values) predicted by a model and the values observed. It represents the square root of the second sample moment of the differences between predicted values and observed values (the residuals).
$$RMSE = \sqrt{ \frac{1}{n} \sum_{i=1}^n (\hat{y}_i - y_i)^2 }$$

## 2. Notation
*   $n$: The number of observations.
*   $\hat{y}_i$: The predicted value for the $i$-th observation.
*   $y_i$: The actual ground truth value for the $i$-th observation.
*   $\Sigma$: The sum across all $n$ observations.

## 3. Python Syntax Expression
```python
import math

def calculate_rmse(predictions: list[float], actuals: list[float]) -> float:
    \"\"\"
    Computes the Root Mean Square Error between two numerical lists.
    \"\"\"
    if len(predictions) != len(actuals) or len(predictions) == 0:
        raise ValueError("Lists must be of the same non-zero length.")

    n = len(predictions)
    sum_squared_errors = 0.0

    for i in range(n):
        residual = predictions[i] - actuals[i]
        sum_squared_errors += residual ** 2

    mse = sum_squared_errors / n
    return math.sqrt(mse)
```

## 4. WebAssembly (WAT) Expression
```wat
(func $rmse (param $y_hat_ptr i32) (param $y_ptr i32) (param $len i32) (result f64)
  (local $sum_sq f64)
  (local $i i32)

  (local.set $sum_sq (f64.const 0.0))
  (local.set $i (i32.const 0))

  (loop $loop
    ;; residual = y_hat - y
    ...

    ;; residual^2
    f64.mul

    ;; accumulate
    local.get $sum_sq
    f64.add
    local.set $sum_sq

    ;; increment
    ...
    (br_if $loop (i32.lt_s (local.get $i) (local.get $len)))
  )

  ;; sum_sq / len
  local.get $sum_sq
  local.get $len
  f64.convert_i32_s
  f64.div

  ;; sqrt
  f64.sqrt
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `su · sq · ad · dv · sr` (45 bits)

**Explanation**:
This geometric sequence is identically utilized for both statistical Bollinger Bands and Error calculations: `su` subtracts the sets ($\hat{y} - y$), `sq` squares the differences, `ad` accumulates the sum of those squares, `dv` divides by $N$ (yielding Mean Squared Error, or Variance), and `sr` calculates the square root. The fact that standard deviation and RMSE share the exact same hardware instruction sequence proves the isomorphic efficiency of the Virtual Layer Engine.
