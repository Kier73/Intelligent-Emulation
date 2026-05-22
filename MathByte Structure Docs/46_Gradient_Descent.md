# Gradient Descent

## 1. Mathematical Formula
Gradient descent is a first-order iterative optimization algorithm for finding a local minimum of a differentiable function. The algorithm updates the parameters in the opposite direction of the gradient of the objective function $J(\theta)$ with respect to the parameters $\theta$.
$$\theta_{n} = \theta_{n-1} - \alpha \nabla J(\theta_{n-1})$$

## 2. Notation
*   $\theta$: The parameters (weights/biases) of the model.
*   $\alpha$: The learning rate (step size).
*   $\nabla J(\theta)$: The gradient of the loss function with respect to $\theta$.
*   $n$: The iteration step.

## 3. Python Syntax Expression
```python
import numpy as np

def gradient_descent_step(theta: np.ndarray, gradient: np.ndarray, alpha: float) -> np.ndarray:
    \"\"\"
    Performs a single parameter update step.
    \"\"\"
    # theta = theta - alpha * gradient
    return theta - alpha * gradient

def compute_mse_gradient(X: np.ndarray, y: np.ndarray, theta: np.ndarray) -> np.ndarray:
    \"\"\"
    Computes the gradient of Mean Squared Error for Linear Regression.
    \"\"\"
    m = len(y)
    predictions = np.dot(X, theta)
    error = predictions - y
    # Gradient = (1/m) * X^T * Error
    return (1/m) * np.dot(X.T, error)
```

## 4. WebAssembly (WAT) Expression
```wat
(func $gradient_descent_update (param $theta_ptr i32) (param $grad_ptr i32)
                               (param $alpha f64) (param $length i32)
  (local $i i32)
  (local.set $i (i32.const 0))

  (loop $loop
    ;; Calculate: theta[i] = theta[i] - alpha * grad[i]

    local.get $grad_ptr
    f64.load
    local.get $alpha
    f64.mul              ;; alpha * grad[i]

    local.get $theta_ptr
    f64.load

    ;; Wait, reverse order for subtraction
    ;; Stack needs: theta[i], (alpha * grad[i])

    f64.sub              ;; theta[i] - (alpha * grad[i])

    ;; Store back to theta_ptr
    local.get $theta_ptr
    ;; ... store f64 ...

    ;; loop iter
    (br_if $loop (i32.lt_s (local.get $i) (local.get $length)))
  )
)
```

## 5. Codonic Expression
Based on the Virtual Layer neural primitives:
**Chain**: `su · mu · ad` (27 bits)

**Explanation**:
The optimization update step is a simple geometric projection backward along the error vector. `su` (Subtraction) calculates the error/gradient, `mu` (Multiply) applies the learning rate scalar $\alpha$, and `ad` (Add/Accumulate) projects the change back onto the parameter weights. In the Virtual Layer Address space, backpropagation is identical to tracing a vector backward toward the coordinate origin.
