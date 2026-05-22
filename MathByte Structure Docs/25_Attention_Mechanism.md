# Attention Mechanism (Self-Attention)

## 1. Mathematical Formula
The scaled dot-product attention mechanism is the core of Transformer neural architectures. It maps a query and a set of key-value pairs to an output.
$$\text{Attention}(Q, K, V) = \text{softmax}\left(\frac{Q K^T}{\sqrt{d_k}}\right) V$$

Where the inputs are derived from the sequence embeddings via learned weight matrices:
$$Q = X W_Q, \quad K = X W_K, \quad V = X W_V$$

## 2. Notation
*   $Q$: The queries matrix.
*   $K$: The keys matrix.
*   $K^T$: The transpose of the keys matrix.
*   $V$: The values matrix.
*   $d_k$: The dimension of the queries and keys.
*   $\sqrt{d_k}$: The scaling factor to prevent gradients from vanishing in the softmax.
*   $\text{softmax}$: Normalizes the scores into attention weights.

## 3. Python Syntax Expression
```python
import numpy as np

def softmax_2d(x: np.ndarray) -> np.ndarray:
    e_x = np.exp(x - np.max(x, axis=-1, keepdims=True))
    return e_x / np.sum(e_x, axis=-1, keepdims=True)

def self_attention(Q: np.ndarray, K: np.ndarray, V: np.ndarray) -> np.ndarray:
    \"\"\"
    Computes scaled dot-product attention.
    \"\"\"
    d_k = Q.shape[-1]

    # 1. MatMul: Q * K^T
    scores = np.dot(Q, K.T)

    # 2. Scale
    scaled_scores = scores / np.sqrt(d_k)

    # 3. Softmax
    attention_weights = softmax_2d(scaled_scores)

    # 4. MatMul: Weights * V
    output = np.dot(attention_weights, V)

    return output
```

## 4. WebAssembly (WAT) Expression
*(High-level representation of the computation graph)*
```wat
(func $attention_block (param $Q i32) (param $K i32) (param $V i32) (result i32)
  ;; scores = Q @ K.T
  call $matrix_transpose  ;; K^T
  call $matrix_multiply   ;; Q * K^T

  ;; Scale by sqrt(d_k)
  call $matrix_scalar_div

  ;; Softmax row-wise
  call $softmax_2d

  ;; output = weights @ V
  local.get $V
  call $matrix_multiply
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `mm3 · mt3 · fb · ad · dv · mm3` (52 bits)

**Explanation**:
This is the "Transformer Codon," explicitly representing the physical routing of an attention head. `mm3` (Matrix Multiply) and `mt3` (Matrix Transpose) compute the query-key correlation $Q K^T$. The sequence `fb · ad · dv` executes the row-wise Softmax over the scaled scores. Finally, the trailing `mm3` projects these attention weights against the Value matrix $V$. In the Virtual Layer framework, the $\sqrt{d_k}$ scaling is implicitly handled by the memory addressing layout, allowing the physical trace to collapse entirely to these 6 core operations.
