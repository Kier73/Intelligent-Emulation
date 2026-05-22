# Softmax Function

## 1. Mathematical Formula
The softmax function converts a vector of $K$ real numbers into a probability distribution of $K$ possible outcomes.
$$\sigma(\mathbf{z})_i = \frac{e^{z_i}}{\sum_{j=1}^K e^{z_j}}$$

To maintain numerical stability (preventing overflow from large exponents), it is usually implemented by shifting the vector by its maximum value:
$$z'_i = z_i - \max(\mathbf{z})$$
$$\sigma(\mathbf{z})_i = \frac{e^{z'_i}}{\sum_{j=1}^K e^{z'_j}}$$

## 2. Notation
*   $\mathbf{z}$: The input vector (logits).
*   $z_i$: The $i$-th element of the input vector.
*   $K$: The number of dimensions (classes) in the vector.
*   $\sigma(\mathbf{z})_i$: The resulting probability of the $i$-th element, constrained such that $\sum \sigma = 1$.

## 3. Python Syntax Expression
```python
import numpy as np

def softmax(z: np.ndarray) -> np.ndarray:
    \"\"\"
    Numerically stable implementation of the Softmax function.
    \"\"\"
    # Shift values to avoid exponential overflow
    shifted_z = z - np.max(z)

    # Calculate exponentials
    exp_z = np.exp(shifted_z)

    # Normalize
    return exp_z / np.sum(exp_z)
```

## 4. WebAssembly (WAT) Expression
*(Iterative vector approach)*
```wat
(func $softmax_kernel (param $vec_ptr i32) (param $length i32)
  ;; 1. Loop over vector to find max
  ;; 2. Loop over vector: vec[i] = exp(vec[i] - max), accumulate sum
  ;; 3. Loop over vector: vec[i] = vec[i] / sum

  ;; (Snippet for the exponentiation and sum phase)
  local.get $val
  local.get $max
  f64.sub
  call $math.exp
  local.tee $exp_val

  ;; Add to running sum
  local.get $sum
  f64.add
  local.set $sum
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `fb · ad · dv` (27 bits)

**Explanation**:
The `fb` codon is the arbitrary precision exponentiation analog (Fibonacci Big, but used in the registry for $e^x$ extensions). `ad` accumulates the running sum in the denominator. `dv` performs the final normalization division. The registry notes this sequence ensures "log-sum-exp stable" computation for predictive models.
