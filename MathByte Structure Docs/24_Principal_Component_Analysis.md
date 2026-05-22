# Principal Component Analysis (PCA)

## 1. Mathematical Formula
PCA is a dimensionality reduction method that operates by finding the principal components of the data. It does this by calculating the eigenvectors and eigenvalues of the data's covariance matrix.
For a centered data matrix $X$, the covariance matrix is proportional to $X^T X$. PCA decomposes this matrix:
$$X^T X = V \Lambda V^T$$

The projection of the original data onto the $k$ principal components is:
$$T_k = X V_k$$

## 2. Notation
*   $X$: The mean-centered $m \times n$ data matrix.
*   $X^T$: The transpose of $X$.
*   $V$: The $n \times n$ matrix whose columns are the eigenvectors of $X^T X$ (the principal axes).
*   $\Lambda$: The diagonal matrix of eigenvalues, representing the variance explained by each component.
*   $T_k$: The transformed/projected data matrix (scores).

## 3. Python Syntax Expression
```python
import numpy as np

def compute_pca(X: np.ndarray, num_components: int) -> np.ndarray:
    \"\"\"
    Computes PCA using Eigendecomposition of the Covariance Matrix.
    \"\"\"
    # 1. Mean centering
    X_centered = X - np.mean(X, axis=0)

    # 2. Covariance matrix (X^T * X)
    covariance_matrix = np.cov(X_centered, rowvar=False)

    # 3. Eigen decomposition
    eigenvalues, eigenvectors = np.linalg.eigh(covariance_matrix)

    # 4. Sort by eigenvalues descending
    sorted_idx = np.argsort(eigenvalues)[::-1]
    sorted_eigenvectors = eigenvectors[:, sorted_idx]

    # 5. Subset components and project
    subset_eigenvectors = sorted_eigenvectors[:, :num_components]
    return np.dot(X_centered, subset_eigenvectors)
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of Covariance Calculation)*
```wat
(func $covariance_matrix (param $X_ptr i32) (param $Cov_ptr i32)
  ;; Computes X^T * X
  ;; Essentially a specialized Matrix Multiply where B is A transposed

  local.get $X_ptr
  call $matrix_transpose
  local.tee $XT_ptr

  local.get $X_ptr
  local.get $Cov_ptr
  call $matrix_multiply
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `mt3 · mm3 · sv2` (25 bits)

**Explanation**:
The Codonic sequence directly traces the linear algebra pipeline: `mt3` (Matrix Transpose) generates $X^T$. `mm3` (Matrix Multiply) computes the covariance matrix $X^T X$. Finally, `sv2` (Singular Value Decomposition) is utilized instead of standard eigendecomposition due to its superior numerical stability, separating the matrix into its principal components $U \Sigma V^T$. This chain is foundational for data compression within the Virtual Layer.
