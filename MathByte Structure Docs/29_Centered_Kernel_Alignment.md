# Centered Kernel Alignment (CKA)

## 1. Mathematical Formula
Centered Kernel Alignment (CKA) is a similarity metric used to compare representations in neural networks or high-dimensional spaces. It determines how similar the geometries of two different activation matrices are, invariant to orthogonal transformations and isotropic scaling.
$$CKA(K, L) = \frac{HSIC(K, L)}{\sqrt{HSIC(K, K) \cdot HSIC(L, L)}}$$

Where $HSIC$ (Hilbert-Schmidt Independence Criterion) for centered matrices $K$ and $L$ is:
$$HSIC(K, L) = \frac{1}{(n-1)^2} \text{tr}(K L)$$

## 2. Notation
*   $K, L$: Kernel matrices derived from the representations $X$ and $Y$ (e.g., $K = X X^T$).
*   $HSIC$: A measure of statistical dependence.
*   $\text{tr}(A)$: The trace of matrix $A$ (sum of its diagonal elements).
*   $CKA$: The similarity score, where $0$ means no similarity and $1$ means identical geometry.

## 3. Python Syntax Expression
*(Derived from the linear algebra required by `manifold_generator.py`)*
```python
import numpy as np

def center_matrix(K: np.ndarray) -> np.ndarray:
    n = K.shape[0]
    H = np.eye(n) - np.ones((n, n)) / n
    return H @ K @ H

def cka_linear(X: np.ndarray, Y: np.ndarray) -> float:
    \"\"\"
    Computes Linear CKA between two representation matrices.
    \"\"\"
    # Calculate kernels
    K = np.dot(X, X.T)
    L = np.dot(Y, Y.T)

    # Center kernels
    K_c = center_matrix(K)
    L_c = center_matrix(L)

    # Calculate HSIC
    hsic_kl = np.trace(np.dot(K_c, L_c))
    hsic_kk = np.trace(np.dot(K_c, K_c))
    hsic_ll = np.trace(np.dot(L_c, L_c))

    return hsic_kl / np.sqrt(hsic_kk * hsic_ll)
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of the Matrix Trace calculation)*
```wat
(func $matrix_trace (param $M_ptr i32) (param $size i32) (result f64)
  (local $i i32)
  (local $trace f64)

  (local.set $trace (f64.const 0.0))
  (local.set $i (i32.const 0))

  (loop $diag_loop
    ;; Load M[i, i]
    ;; Add to trace
    ...
    ;; i++
    (br_if $diag_loop (i32.lt_s (local.get $i) (local.get $size)))
  )
  local.get $trace
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `mm3 · mt3 · ad · sr · dv` (45 bits)

**Explanation**:
The `manifold_generator.py` relies on measuring the distance between execution paths. The CKA metric fundamentally requires Matrix Multiply (`mm3`), Matrix Transpose (`mt3`) for the kernels, accumulation/trace (`ad`), Square Root (`sr`) for the denominator, and Division (`dv`) for normalization. In the Virtual Layer, CKA acts as the compass ensuring that software behavior maps authentically to the FPGA physical topology.
