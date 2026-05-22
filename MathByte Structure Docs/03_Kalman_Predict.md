# Kalman Filter (Prediction Phase)

## 1. Mathematical Formula
The prediction phase projects the state and error covariance forward in time.
**State Prediction:**
$$\hat{x}_{k|k-1} = F_k \hat{x}_{k-1|k-1} + B_k u_k$$

**Covariance Prediction:**
$$P_{k|k-1} = F_k P_{k-1|k-1} F_k^T + Q_k$$

## 2. Notation
*   $\hat{x}_{k|k-1}$: A priori state estimate at time step $k$.
*   $F_k$: State transition model applied to the previous state.
*   $B_k$: Control-input model (often omitted if no control vector).
*   $u_k$: Control vector.
*   $P_{k|k-1}$: A priori error covariance matrix.
*   $Q_k$: Process noise covariance.

## 3. Python Syntax Expression
```python
import numpy as np

def kalman_predict(x: np.ndarray, P: np.ndarray, F: np.ndarray, Q: np.ndarray,
                  B: np.ndarray = None, u: np.ndarray = None) -> tuple:
    \"\"\"
    Executes the prediction phase of a discrete Kalman Filter.
    \"\"\"
    # Project the state ahead
    x_pred = np.dot(F, x)
    if B is not None and u is not None:
        x_pred += np.dot(B, u)

    # Project the error covariance ahead
    P_pred = np.dot(np.dot(F, P), F.T) + Q

    return x_pred, P_pred
```

## 4. WebAssembly (WAT) Expression
*(Assuming external imports for matrix multiplication primitives)*
```wat
(func $kalman_predict (param $x_ptr i32) (param $P_ptr i32) (param $F_ptr i32)
  ;; State prediction: x_pred = F * x
  local.get $F_ptr
  local.get $x_ptr
  call $matrix_vector_mul

  ;; Covariance prediction: P_pred = F * P * F^T + Q
  local.get $F_ptr
  local.get $P_ptr
  call $matrix_matrix_mul

  call $matrix_transpose_mul ;; Handles the F^T multiplication
  call $matrix_add           ;; Adds Q
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `mm3 · mt3 · ad` (25 bits)
**Hex Address Base**: `0x0C1` + `0x0C2` + `0x001`

**Explanation**:
The chain sequences Matrix Multiply (`mm3`), Matrix Transpose (`mt3`), and Accumulate/Add (`ad`). This exactly mirrors the state matrix transition $F\hat{x}$ and the covariance propagation $FPF^T + Q$. In the registry, the Kalman Update phase is a much longer chain (`mm3 · mi2 · su · ad`), completing the recursive loop.
