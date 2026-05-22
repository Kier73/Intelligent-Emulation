# Cholesky Decomposition

## 1. Mathematical Formula
Cholesky decomposition is a decomposition of a Hermitian, positive-definite matrix $A$ into the product of a lower triangular matrix $L$ and its conjugate transpose $L^T$. It is roughly twice as efficient as the LU decomposition for solving systems of linear equations.
$$A = L L^T$$

The elements of $L$ are calculated sequentially:
For the diagonal elements ($j=i$):
$$L_{j,j} = \sqrt{A_{j,j} - \sum_{k=0}^{j-1} L_{j,k}^2}$$

For the off-diagonal elements ($i > j$):
$$L_{i,j} = \frac{1}{L_{j,j}} \left( A_{i,j} - \sum_{k=0}^{j-1} L_{i,k} L_{j,k} \right)$$

## 2. Notation
*   $A$: The original positive-definite matrix.
*   $L$: The resulting lower-triangular matrix.
*   $L^T$: The transpose of $L$.

## 3. Python Syntax Expression
```python
import math
import numpy as np

def cholesky_decomposition(A: np.ndarray) -> np.ndarray:
    \"\"\"
    Computes the Cholesky decomposition of a positive-definite matrix A.
    Returns the lower triangular matrix L.
    \"\"\"
    n = A.shape[0]
    L = np.zeros_like(A, dtype=float)

    for i in range(n):
        for j in range(i + 1):
            sum_val = 0.0

            if j == i:
                # Diagonal elements
                for k in range(j):
                    sum_val += L[j, k] ** 2
                L[j, j] = math.sqrt(A[j, j] - sum_val)
            else:
                # Off-diagonal elements
                for k in range(j):
                    sum_val += L[i, k] * L[j, k]
                if L[j, j] == 0:
                    raise ValueError("Matrix is not positive definite.")
                L[i, j] = (A[i, j] - sum_val) / L[j, j]

    return L
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of the off-diagonal subtraction and division)*
```wat
(func $cholesky_off_diag (param $A_ij f64) (param $sum f64) (param $L_jj f64) (result f64)
  ;; L_ij = (A_ij - sum) / L_jj

  local.get $A_ij
  local.get $sum
  f64.sub

  local.get $L_jj
  f64.div
)
```

## 5. Codonic Expression
Based on the Virtual Layer matrix solver bounds:
**Chain**: `sr · su · dv` (26 bits)

**Explanation**:
The Cholesky algorithm requires computing square roots (`sr`), subtraction of the summation (`su`), and division by the diagonal (`dv`). The `dhs_engine.py` employs Cholesky over LU Decomposition whenever possible because $A = L L^T$ implicitly proves the matrix is symmetrical. When Virtual Layer VMs map their execution states into covariance matrices for the `Kalman_Predict` filters, Cholesky decomposition allows the hardware synthesizer to allocate only half the SRAM footprint, securely throwing out the transposed identical data.
