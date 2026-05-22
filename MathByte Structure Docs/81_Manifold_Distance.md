# Manifold Distance (State Comparison)

## 1. Mathematical Formula
Manifold distance between two geodesics $G_a$ and $G_b$ is measured using Centered Kernel Alignment (CKA):
$$\text{CKA}(G_a, G_b) = \frac{\|G_a^T G_b\|_F^2}{\|G_a^T G_a\|_F \cdot \|G_b^T G_b\|_F}$$

$\text{CKA} \in [0, 1]$: value of 1.0 means the geodesics are structurally identical; 0.0 means orthogonal (maximally dissimilar).

Navigation progress is monotonic CKA increase:
$$\text{CKA}(G_c^{(t+1)}, G_*) > \text{CKA}(G_c^{(t)}, G_*)$$

## 2. Notation
- $G_a, G_b$: Two geodesic embeddings being compared.
- $\|\cdot\|_F$: Frobenius norm.
- $\text{CKA}$: Centered Kernel Alignment score in [0,1].
- $G_*$: Goal geodesic.
- $G_c^{(t)}$: Current geodesic at step $t$.

## 3. Python Syntax Expression
```python
import numpy as np

def centering_matrix(n: int) -> np.ndarray:
    return np.eye(n) - np.ones((n, n)) / n

def cka(G_a: np.ndarray, G_b: np.ndarray) -> float:
    n = G_a.shape[0]
    H = centering_matrix(n)
    K_a = G_a @ G_a.T
    K_b = G_b @ G_b.T
    K_a = H @ K_a @ H
    K_b = H @ K_b @ H
    num = np.linalg.norm(K_a @ K_b, ord='fro') ** 2
    den = np.linalg.norm(K_a, ord='fro') * np.linalg.norm(K_b, ord='fro')
    if den < 1e-12:
        return 0.0
    return float(num / den)

def navigation_progress(current: np.ndarray, goal: np.ndarray) -> float:
    return cka(current.reshape(1, -1), goal.reshape(1, -1))
```

## 4. WebAssembly (WAT) Expression
```wat
(func $cosine_similarity (param $a_ptr i32) (param $b_ptr i32)
                          (param $dims i32) (result f64)
  (local $dot f64)
  (local $na f64)
  (local $nb f64)
  (local $i i32)
  f64.const 0.0  local.set $dot
  f64.const 0.0  local.set $na
  f64.const 0.0  local.set $nb
  i32.const 0    local.set $i

  (block $done
    (loop $accum
      local.get $i  local.get $dims  i32.ge_u  br_if $done
      local.get $i  i32.const 8  i32.mul  local.set $i
      br $accum
    )
  )
  local.get $dot
  local.get $na  f64.sqrt
  local.get $nb  f64.sqrt
  f64.mul
  f64.div
)
```

## 5. Codonic Expression
**Chain**: `cm · mm3 · dv` (24 bits)

**Explanation**:
`cm` (Compare) initiates the distance measurement. `mm3` computes the Gram matrix products (the inner kernel alignment computation). `dv` normalises the result to the [0,1] range. In the navigation context, CKA measures **goal proximity**. A CKA of 1.0 between current and goal geodesics means the navigation is complete.
