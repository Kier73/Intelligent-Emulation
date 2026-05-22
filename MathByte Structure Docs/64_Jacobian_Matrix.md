# Jacobian Matrix Calculation

## 1. Mathematical Formula
The Jacobian matrix represents the best linear approximation to a differentiable function near a given point. It is a matrix containing all first-order partial derivatives of a vector-valued function.
For a function $\mathbf{f}: \mathbb{R}^n \to \mathbb{R}^m$, the Jacobian $J$ is an $m \times n$ matrix where the element at the $i$-th row and $j$-th column is:
$$J_{i,j} = \frac{\partial f_i}{\partial x_j}$$

When evaluated numerically via finite differences:
$$J_{i,j} \approx \frac{f_i(x_1, \dots, x_j + h, \dots, x_n) - f_i(x_1, \dots, x_j, \dots, x_n)}{h}$$

## 2. Notation
*   $f_i$: The $i$-th component of the output vector.
*   $x_j$: The $j$-th component of the input vector.
*   $h$: A small perturbation epsilon (e.g., $10^{-8}$).

## 3. Python Syntax Expression
```python
import numpy as np

def compute_jacobian_numerical(func: callable, x: np.ndarray, h: float = 1e-8) -> np.ndarray:
    \"\"\"
    Computes the Jacobian matrix using forward finite differences.
    func must take an array of shape (n,) and return an array of shape (m,)
    \"\"\"
    n = len(x)
    fx = func(x)
    m = len(fx)

    J = np.zeros((m, n))

    for j in range(n):
        x_perturbed = x.copy()
        x_perturbed[j] += h

        fx_perturbed = func(x_perturbed)

        # Approximate partial derivative column
        J[:, j] = (fx_perturbed - fx) / h

    return J
```

## 4. WebAssembly (WAT) Expression
```wat
(func $jacobian_element (param $f_x_plus_h f64) (param $f_x f64) (param $h f64) (result f64)
  ;; Computes ( f(x+h) - f(x) ) / h

  local.get $f_x_plus_h
  local.get $f_x
  f64.sub

  local.get $h
  f64.div
)
```

## 5. Codonic Expression
Based on the Virtual Layer neural architectures:
**Chain**: `su · dv` (17 bits)

**Explanation**:
The continuous act of taking a derivative physically manifests as `su` (Subtraction of the current state from the perturbed state) and `dv` (Division by the scale factor $h$). In continuous automatic differentiation (like JVP / VJP in neural networks), this logic scales to massive matrices but fundamentally boils down to this two-codon geometry evaluating the slope of the error surface.
