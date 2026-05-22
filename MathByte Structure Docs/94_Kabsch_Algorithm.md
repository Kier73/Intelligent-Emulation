# Kabsch Algorithm (Procrustes Alignment)

## 1. Mathematical Formula
The Kabsch algorithm calculates the optimal rotation matrix that minimizes the Root Mean Squared Deviation (RMSD) between two paired sets of points (point clouds).
1. Calculate the centroids of both datasets $P$ and $Q$.
2. Center the datasets by subtracting their respective centroids.
3. Compute the Covariance Matrix:
$$H = P^T Q$$
4. Perform Singular Value Decomposition (SVD) on $H$:
$$H = U \Sigma V^T$$
5. Calculate the optimal rotation matrix $R$:
$$R = V \begin{bmatrix} 1 & 0 & 0 \\ 0 & 1 & 0 \\ 0 & 0 & d \end{bmatrix} U^T$$
Where $d = \det(V U^T)$ ensures a proper right-handed rotation system (prevents reflection).

## 2. Notation
*   $P, Q$: $N \times 3$ matrices of coordinates.
*   $H$: Cross-covariance matrix.
*   $U, V, \Sigma$: The components of SVD.
*   $R$: The optimal $3 \times 3$ rotation matrix.
*   $\det$: Matrix determinant.

## 3. Python Syntax Expression
```python
import numpy as np

def kabsch_alignment(P: np.ndarray, Q: np.ndarray) -> np.ndarray:
    \"\"\"
    Finds the optimal rotation matrix mapping P to Q.
    \"\"\"
    # 1. Calculate centroids
    centroid_P = np.mean(P, axis=0)
    centroid_Q = np.mean(Q, axis=0)

    # 2. Center datasets
    P_centered = P - centroid_P
    Q_centered = Q - centroid_Q

    # 3. Covariance matrix
    H = np.dot(P_centered.T, Q_centered)

    # 4. SVD
    U, S, Vt = np.linalg.svd(H)
    V = Vt.T

    # 5. Rotation Matrix
    d = np.sign(np.linalg.det(np.dot(V, U.T)))

    correction_matrix = np.array([
        [1, 0, 0],
        [0, 1, 0],
        [0, 0, d]
    ])

    R = np.dot(np.dot(V, correction_matrix), U.T)

    return R
```

## 4. WebAssembly (WAT) Expression
*(The Kabsch algorithm leverages the SVD block and matrix multiply natively)*
```wat
(func $kabsch_rotation (param $P_ptr i32) (param $Q_ptr i32)
  ;; Center matrices
  call $matrix_center

  ;; Covariance H = P_T * Q
  call $matrix_transpose
  call $matrix_multiply

  ;; Compute SVD
  call $svd_decompose

  ;; Verify determinant sign and apply correction
  ;; R = V * corr * U_T
  call $matrix_multiply_chain
)
```

## 5. Codonic Expression
Based on the Virtual Layer tensor solvers:
**Chain**: `mt3 · mm3 · dv` (27 bits)

**Explanation**:
The core of Kabsch is covariance routing: `mt3` (Matrix Transpose), `mm3` (Matrix Multiply), and `dv` (SVD Division/Diagonalization). In the `manifold_generator.py`, the Virtual Layer uses this to align structural neural networks. If two neural networks compute different logic but share an identical hidden topological shape, the Kabsch algorithm proves their topological equality by perfectly rotating them onto each other, allowing the hypervisor to deduplicate the logic completely out of RAM.
