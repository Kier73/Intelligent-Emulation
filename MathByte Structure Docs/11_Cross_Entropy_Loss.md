# Cross-Entropy Loss

## 1. Mathematical Formula
Cross-entropy loss measures the performance of a classification model whose output is a probability value between 0 and 1. It quantifies the difference between two probability distributions: the true distribution $p$ and the predicted distribution $q$.
$$H(p, q) = - \sum_i p_i \log(q_i)$$

For binary classification, this simplifies to Binary Cross-Entropy (BCE):
$$L = - [y \log(\hat{y}) + (1 - y) \log(1 - \hat{y})]$$

## 2. Notation
*   $p_i$: The true probability of class $i$ (often 1 for the correct class and 0 for others in one-hot encoding).
*   $q_i$: The predicted probability of class $i$.
*   $y$: The binary true label (0 or 1).
*   $\hat{y}$: The predicted probability for the positive class.
*   $\log$: The natural logarithm.

## 3. Python Syntax Expression
```python
import numpy as np

def cross_entropy(p: np.ndarray, q: np.ndarray) -> float:
    \"\"\"
    Computes the categorical cross-entropy loss.
    Adds a small epsilon to prevent log(0).
    \"\"\"
    epsilon = 1e-15
    q_clipped = np.clip(q, epsilon, 1 - epsilon)
    return -np.sum(p * np.log(q_clipped))
```

## 4. WebAssembly (WAT) Expression
```wat
(func $cross_entropy (param $p_ptr i32) (param $q_ptr i32) (param $len i32) (result f64)
  (local $sum f64)
  (local.set $sum (f64.const 0.0))

  ;; Loop over elements
  (loop $loop
    ;; sum += p[i] * log(q[i])
    (local.get $q_ptr)
    (f64.load)
    call $math.log  ;; External log function

    (local.get $p_ptr)
    (f64.load)

    f64.mul
    local.get $sum
    f64.add
    local.set $sum

    ;; Increment and loop...
  )

  ;; Return -sum
  (f64.neg (local.get $sum))
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `ln · mu · ng · ad` (35 bits)

**Explanation**:
The chain reads from right-to-left mathematically but left-to-right structurally: `ln` computes the natural logarithm of the predictions, `mu` multiplies it by the ground truth probabilities, `ng` negates the product, and `ad` accumulates the sum across the vector. This forms the standard $- \sum p \cdot \log(q)$ sequence used to guide gradient descent correctors.
