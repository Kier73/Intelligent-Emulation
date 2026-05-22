# Kalman Filter (Update Phase)

## 1. Mathematical Formula
A Kalman filter is an algorithm that uses a series of measurements observed over time, containing statistical noise, and produces estimates of unknown variables that tend to be more accurate than those based on a single measurement alone.
While the *Predict* phase advances the state, the *Update* phase incorporates new sensor data via the Kalman Gain matrix $K$.
Innovation (residual) covariance:
$$S_k = H P_k H^T + R$$
Kalman Gain:
$$K_k = P_k H^T S_k^{-1}$$
State Update:
$$\hat{x}_k = \hat{x}_{k|k-1} + K_k (z_k - H \hat{x}_{k|k-1})$$
Covariance Update:
$$P_{k|k} = (I - K_k H) P_k$$

## 2. Notation
*   $P_k$: State covariance matrix.
*   $H$: Observation model matrix.
*   $R$: Measurement noise covariance matrix.
*   $K_k$: Optimal Kalman Gain.
*   $z_k$: Actual measurement.
*   $\hat{x}_k$: State estimate.

## 3. Python Syntax Expression
*(Abstract linear algebra execution of the update)*
```python
import numpy as np

def kalman_update(x_pred: np.ndarray, P_pred: np.ndarray, z: np.ndarray, H: np.ndarray, R: np.ndarray) -> tuple:
    \"\"\"
    Executes the Kalman Filter Update (Measurement) step.
    \"\"\"
    # S = H * P_pred * H^T + R
    S = np.dot(H, np.dot(P_pred, H.T)) + R

    # K = P_pred * H^T * S^-1
    K = np.dot(P_pred, np.dot(H.T, np.linalg.inv(S)))

    # Innovation (residual): y = z - H * x_pred
    y = z - np.dot(H, x_pred)

    # State update: x = x_pred + K * y
    x_new = x_pred + np.dot(K, y)

    # Covariance update: P = (I - K * H) * P_pred
    I = np.eye(P_pred.shape[0])
    P_new = np.dot((I - np.dot(K, H)), P_pred)

    return x_new, P_new
```

## 4. WebAssembly (WAT) Expression
*(Requires an external dense linear algebra/matrix inversion subroutine)*
```wat
(func $kalman_gain (param $P_ptr i32) (param $H_ptr i32) (param $R_ptr i32)
  ;; 1. H_T = Transpose(H)
  call $matrix_transpose

  ;; 2. S = H * P * H_T + R
  call $matrix_multiply_chain
  call $matrix_add

  ;; 3. S_inv = Invert(S)
  call $matrix_invert

  ;; 4. K = P * H_T * S_inv
  call $matrix_multiply_chain
)
```

## 5. Codonic Expression
Based on the Virtual Layer matrix synthesis routines:
**Chain**: `mm3 · mt3 · ad · mi2` (36 bits)

**Explanation**:
The Kalman update step is computationally demanding due to the matrix inversion. It resolves to a massive pipeline of `mm3` (Matrix Multiply), `mt3` (Transpose), `ad` (Addition of measurement noise), and `mi2` (Matrix Inverse). In the Virtual OS scheduler, the hypervisor runs a background Kalman filter constantly. It tracks the noisy metric of VM "Tick Times" to predict hardware drift, securely allocating resources via inverted covariance matrices mapped physically into the Emulated FPGA execution state.
