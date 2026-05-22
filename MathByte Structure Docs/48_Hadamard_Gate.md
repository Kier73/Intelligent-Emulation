# Hadamard Gate (Quantum Computing)

## 1. Mathematical Formula
The Hadamard gate ($H$) is a single-qubit operation that maps the basis states $|0\rangle$ and $|1\rangle$ to superpositions with equal probabilities. It is represented by the matrix:
$$H = \frac{1}{\sqrt{2}} \begin{bmatrix} 1 & 1 \\ 1 & -1 \end{bmatrix}$$

Applying it to an arbitrary qubit state $|\psi\rangle = \alpha |0\rangle + \beta |1\rangle$:
$$H |\psi\rangle = \frac{1}{\sqrt{2}} \begin{bmatrix} 1 & 1 \\ 1 & -1 \end{bmatrix} \begin{bmatrix} \alpha \\ \beta \end{bmatrix} = \frac{1}{\sqrt{2}} \begin{bmatrix} \alpha + \beta \\ \alpha - \beta \end{bmatrix}$$

## 2. Notation
*   $|0\rangle, |1\rangle$: The standard computational basis states.
*   $\alpha, \beta$: Complex probability amplitudes.
*   $\frac{1}{\sqrt{2}}$: The normalization factor to ensure probabilities sum to 1.

## 3. Python Syntax Expression
```python
import numpy as np

# Define the Hadamard Matrix
H_matrix = (1.0 / np.sqrt(2.0)) * np.array([
    [1,  1],
    [1, -1]
])

def apply_hadamard(state_vector: np.ndarray) -> np.ndarray:
    \"\"\"
    Applies the Hadamard gate to a single qubit state vector.
    \"\"\"
    return np.dot(H_matrix, state_vector)
```

## 4. WebAssembly (WAT) Expression
```wat
(func $apply_hadamard (param $alpha f64) (param $beta f64) (result f64 f64)
  (local $norm_factor f64)

  ;; Compute 1 / sqrt(2)
  f64.const 2.0
  f64.sqrt
  f64.const 1.0
  ;; WASM stack ordering: 1.0 / sqrt(2)
  ;; ... load logic ...
  local.set $norm_factor

  ;; new_alpha = (alpha + beta) * norm_factor
  local.get $alpha
  local.get $beta
  f64.add
  local.get $norm_factor
  f64.mul

  ;; new_beta = (alpha - beta) * norm_factor
  local.get $alpha
  local.get $beta
  f64.sub
  local.get $norm_factor
  f64.mul

  ;; Returns the two components on the stack
)
```

## 5. Codonic Expression
Based on the Virtual Layer vector routines:
**Chain**: `mm3 · sr · dv` (27 bits)

**Explanation**:
The Virtual Layer engine simulates quantum circuits using standard linear algebra sequences. The Hadamard transform maps to `mm3` (multiplying the state vector by the $[1, 1; 1, -1]$ matrix), followed by `sr` (calculating $\sqrt{2}$) and `dv` (dividing the resultant vector by the root). This structural symmetry enables the FPGA hardware to emulate qubit superposition deterministically.
