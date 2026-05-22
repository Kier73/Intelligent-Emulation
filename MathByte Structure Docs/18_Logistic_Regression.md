# Logistic Regression / Sigmoid Classification

## 1. Mathematical Formula
Logistic regression models the probability that a given input belongs to a certain class. It uses the logistic (sigmoid) function to squash the output of a linear equation between 0 and 1.
$$P(y=1 | \mathbf{x}) = \sigma(\mathbf{w}^T \mathbf{x} + b) = \frac{1}{1 + e^{-(\mathbf{w}^T \mathbf{x} + b)}}$$

## 2. Notation
*   $\mathbf{x}$: The input feature vector.
*   $\mathbf{w}$: The learned weight vector.
*   $b$: The bias term.
*   $\mathbf{w}^T \mathbf{x}$: The dot product (linear projection) of weights and features.
*   $\sigma(z)$: The logistic sigmoid function $\frac{1}{1 + e^{-z}}$.
*   $y$: The binary class label.

## 3. Python Syntax Expression
```python
import numpy as np

def sigmoid(z: float) -> float:
    return 1.0 / (1.0 + np.exp(-z))

def logistic_predict(x: np.ndarray, w: np.ndarray, b: float) -> float:
    \"\"\"
    Outputs the probability prediction of a logistic regression model.
    \"\"\"
    z = np.dot(w, x) + b
    return sigmoid(z)
```

## 4. WebAssembly (WAT) Expression
```wat
(func $logistic_predict (param $z f64) (result f64)
  ;; Assume z = dot(w, x) + b has already been calculated
  ;; Computes: 1.0 / (1.0 + exp(-z))

  f64.const 1.0
  f64.const 1.0

  local.get $z
  f64.neg
  call $math.exp   ;; exp(-z)

  f64.add          ;; 1.0 + exp(-z)
  f64.div          ;; 1.0 / (...)
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `dp2 · rc · ad` (26 bits)

**Explanation**:
The logistic regression execution trace encodes perfectly to `dp2` (Dot Product: $\mathbf{w}^T \mathbf{x}$), followed by `rc` (Reciprocal), which in the Codonic framework acts as the sigmoid transfer function analog, and `ad` to accumulate the bias term $b$. The run-counter holds the weight vector address, ensuring the projection relies purely on constant-time lookups rather than recalculating the sigmoid on every pass.
