# Matrix Multiplication

## 1. Mathematical Formula
Matrix multiplication produces a new matrix from two existing matrices by computing the dot products of the rows of the first matrix with the columns of the second.
Given $A$ (size $m \times p$) and $B$ (size $p \times n$), the resulting matrix $C$ (size $m \times n$) is defined as:
$$C_{i,j} = \sum_{k=1}^p A_{i,k} B_{k,j}$$

## 2. Notation
*   $A, B$: The input matrices.
*   $C$: The resulting product matrix.
*   $i, j$: The row and column indices of the resulting matrix $C$.
*   $p$: The inner dimension (number of columns in $A$, number of rows in $B$).

## 3. Python Syntax Expression
```python
import numpy as np

def matrix_multiply(A: np.ndarray, B: np.ndarray) -> np.ndarray:
    \"\"\"
    Computes the matrix product of two arrays.
    \"\"\"
    # Standard NumPy implementation (typically uses BLAS/LAPACK)
    return A @ B

def naive_matmul(A: list[list[float]], B: list[list[float]]) -> list[list[float]]:
    \"\"\"
    Naive O(n^3) implementation for reference.
    \"\"\"
    rows_A = len(A)
    cols_A = len(A[0])
    cols_B = len(B[0])

    C = [[0.0] * cols_B for _ in range(rows_A)]

    for i in range(rows_A):
        for j in range(cols_B):
            for k in range(cols_A):
                C[i][j] += A[i][k] * B[k][j]

    return C
```

## 4. WebAssembly (WAT) Expression
*(High-level outline of the triple-nested loop structure)*
```wat
(func $matmul (param $M i32) (param $P i32) (param $N i32)
              (param $A_ptr i32) (param $B_ptr i32) (param $C_ptr i32)
  ;; i loop (0 to M-1)
  (loop $loop_i
    ;; j loop (0 to N-1)
    (loop $loop_j
      ;; k loop (0 to P-1)
      (loop $loop_k
        ;; C[i,j] += A[i,k] * B[k,j]
        ;; Pointer arithmetic and f64.mul / f64.add
        ...
      )
    )
  )
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `mm3` (8 bits)
**Hex Address**: `0x0C1`

**Explanation**:
The `mm3` codon is the universal state transition primitive. It executes $F \cdot x$ (state transition in Kalman filters, dynamic state-space models) and $O(n^3)$ operations. The registry defines its Identity element as $I$ (the Identity Matrix) and its Inverse as `mi2` (Matrix Inverse). `mm3` is central to almost all sequence modeling and ensemble architectures within the Intelligent Emulation substrate.
