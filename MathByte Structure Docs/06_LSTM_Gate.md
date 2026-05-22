# Long Short-Term Memory (LSTM) Gate

## 1. Mathematical Formula
An LSTM network utilizes multiple gate structures (forget, input, output) to regulate the flow of information. The basic mathematical structure of an LSTM gate (like the forget gate $f_t$) is a dense neural layer followed by a sigmoid activation:
$$f_t = \sigma(W_f \cdot [h_{t-1}, x_t] + b_f)$$

Where the concatenation $[h_{t-1}, x_t]$ is multiplied by the weight matrix $W_f$, followed by the addition of the bias vector $b_f$, and finally passed through the sigmoid function $\sigma(z) = \frac{1}{1 + e^{-z}}$.

## 2. Notation
*   $f_t$: The activation vector of the forget gate.
*   $\sigma$: The sigmoid activation function.
*   $W_f$: The weight matrix for the forget gate.
*   $h_{t-1}$: The hidden state vector from the previous timestep.
*   $x_t$: The input vector at the current timestep.
*   $b_f$: The bias vector for the forget gate.

## 3. Python Syntax Expression
```python
import numpy as np

def sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-z))

def lstm_forget_gate(x: np.ndarray, h_prev: np.ndarray, W: np.ndarray, b: np.ndarray) -> np.ndarray:
    \"\"\"
    Computes the activation of an LSTM forget gate.
    \"\"\"
    # Concatenate hidden state and input
    concat_input = np.concatenate((h_prev, x))

    # Linear projection (Weight matrix multiplication + bias)
    z = np.dot(W, concat_input) + b

    # Non-linear activation
    return sigmoid(z)
```

## 4. WebAssembly (WAT) Expression
*(Macro outline representing the Fused Multiply-Add instruction use)*
```wat
(func $lstm_gate_step (param $w f64) (param $x f64) (param $b f64) (result f64)
  ;; Core dense computation using Fused Multiply-Add (FMA)
  ;; Computes (w * x) + b with no intermediate rounding

  local.get $w
  local.get $x
  local.get $b
  call $math.fma    ;; Hardware-level fused multiply-add

  ;; Followed by sigmoid
  call $math.sigmoid
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `fma · rc · fma` (25 bits)

**Explanation**:
The `fma` codon (Fused Mul-Add) is critical for neural forecasting chains because it performs $A \cdot x + b$ without intermediate rounding errors, maintaining the integrity of the predictive state. The `rc` codon (Reciprocal) in this context acts as the non-linear sigmoid equivalent. The 4-gate LSTM encodes as repeating this structure: `fma·fma·fma·fma` for the input, forget, cell, and output transitions.
