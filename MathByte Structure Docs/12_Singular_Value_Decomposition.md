# Singular Value Decomposition (SVD)

## 1. Mathematical Formula
SVD is a factorization of a real or complex matrix that generalizes the eigendecomposition of a square normal matrix to any $m \times n$ matrix via an extension of the polar decomposition.
$$A = U \Sigma V^T$$

Where:
*   $A$ is an $m \times n$ matrix.
*   $U$ is an $m \times m$ orthogonal matrix (left singular vectors).
*   $\Sigma$ is an $m \times n$ diagonal matrix with non-negative real numbers on the diagonal (singular values).
*   $V^T$ is the transpose of an $n \times n$ orthogonal matrix (right singular vectors).

## 2. Notation
*   $A$: The original data matrix.
*   $U$: Left singular vectors ($A A^T = U \Sigma^2 U^T$).
*   $\Sigma$: Diagonal matrix of singular values $\sigma_i$.
*   $V$: Right singular vectors ($A^T A = V \Sigma^2 V^T$).

## 3. Python Syntax Expression
```python
import numpy as np

def compute_svd(A: np.ndarray) -> tuple:
    \"\"\"
    Computes the Singular Value Decomposition of a matrix A.
    \"\"\"
    # Returns U, Sigma (as a 1D array), and V^T
    U, Sigma, Vt = np.linalg.svd(A, full_matrices=False)
    return U, Sigma, Vt

def least_squares_via_svd(A: np.ndarray, b: np.ndarray) -> np.ndarray:
    \"\"\"
    Solves min ||Ax - b||^2 using SVD pseudo-inverse.
    \"\"\"
    U, Sigma, Vt = np.linalg.svd(A, full_matrices=False)
    # x = V * Sigma^-1 * U^T * b
    Sigma_inv = np.diag(1 / Sigma)
    pseudo_inv = Vt.T @ Sigma_inv @ U.T
    return pseudo_inv @ b
```

## 4. WebAssembly (WAT) Expression
*(SVD is highly complex; this represents a call to an LAPACK-equivalent WASM module)*
```wat
(func $compute_svd (param $A_ptr i32) (param $M i32) (param $N i32)
  ;; Calls external highly-optimized routine (e.g., Golub-Reinsch algorithm)
  ;; passing pointers for output U, S, and V

  local.get $A_ptr
  local.get $M
  local.get $N
  global.get $U_buffer_ptr
  global.get $S_buffer_ptr
  global.get $V_buffer_ptr

  call $lapack.dgesvd
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `sv2` (8 bits)
**Hex Address Base**: `0x0C6`

**Explanation**:
The `sv2` codon is a higher-order linear algebra primitive. It serves as the foundation for the `LeastSquares` algorithm (`sv2 · mi2 · mt3`) which computes $\min \|Ax - b\|_2$ using the pseudo-inverse. Because it is computationally dense ($O(mn^2)$), it is encapsulated in a single 8-bit codon to allow the virtual machine to navigate directly to the decomposed coordinate space without unpacking the micro-steps of the Golub-Kahan algorithm.
