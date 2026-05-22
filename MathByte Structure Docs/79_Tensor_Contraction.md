# Tensor Contraction (Einstein Summation)

## 1. Mathematical Formula
Tensor contraction is a generalization of the trace of a matrix, the inner product of vectors, and matrix multiplication. The Einstein summation convention simplifies the notation by omitting the summation symbol $\Sigma$; whenever an index variable appears twice in a single term, it implies summation over all possible values of that index.
For a matrix-vector multiplication $C = AB$:
$$C_i = \sum_j A_{ij} B_j \implies C_i = A_{ij} B_j$$

For general tensors, contracting a rank-3 tensor with a rank-2 tensor to form a rank-3 tensor:
$$C_{ikl} = A_{ijk} B_{jl}$$

## 2. Notation
*   $A_{ij}$: The element of tensor $A$ at indices $i$ and $j$.
*   Repeated indices (like $j$ above) denote the axis of summation.
*   The number of unrepeated (free) indices dictates the rank of the resulting tensor.

## 3. Python Syntax Expression
```python
import numpy as np

def tensor_contraction_einsum(A: np.ndarray, B: np.ndarray) -> np.ndarray:
    \"\"\"
    Demonstrates Einstein Summation convention via numpy.
    Example: Matrix Multiplication C_ik = A_ij * B_jk
    \"\"\"
    # 'ij,jk->ik' maps identically to the mathematical notation
    return np.einsum('ij,jk->ik', A, B)

def tensor_contraction_manual(A: np.ndarray, B: np.ndarray) -> np.ndarray:
    \"\"\"
    Manual implementation of C_ikl = A_ijk * B_jl
    \"\"\"
    dim_i, dim_j, dim_k = A.shape
    _, dim_l = B.shape

    C = np.zeros((dim_i, dim_k, dim_l))

    for i in range(dim_i):
        for k in range(dim_k):
            for l in range(dim_l):
                sum_val = 0.0
                for j in range(dim_j):
                    sum_val += A[i, j, k] * B[j, l]
                C[i, k, l] = sum_val

    return C
```

## 4. WebAssembly (WAT) Expression
*(WASM lacks native N-dimensional arrays; they must be mapped to flat 1D linear memory using strides)*
```wat
(func $get_tensor_A (param $i i32) (param $j i32) (param $k i32)
                    (param $stride_i i32) (param $stride_j i32) (param $stride_k i32)
                    (param $base_ptr i32) (result f64)
  ;; index = i*stride_i + j*stride_j + k*stride_k
  local.get $i
  local.get $stride_i
  i32.mul

  local.get $j
  local.get $stride_j
  i32.mul
  i32.add

  local.get $k
  local.get $stride_k
  i32.mul
  i32.add

  ;; Multiply by 8 for f64 offset
  i32.const 8
  i32.mul

  local.get $base_ptr
  i32.add

  f64.load
)
```

## 5. Codonic Expression
Based on the Virtual Layer matrix engine:
**Chain**: `mm3` (8 bits)

**Explanation**:
In the Virtual OS architecture, the `mm3` (Matrix Multiply) codon doesn't just mean 2D multiplication; it represents generalized dimensional projection. High-dimensional state routing in the neural backend (`manifold_generator.py`) requires shrinking massive dimensional manifolds back down to 3D observable coordinates. This reduction is achieved precisely via Tensor Contraction, collapsing abstract data structures back into classical Boolean constraints.
