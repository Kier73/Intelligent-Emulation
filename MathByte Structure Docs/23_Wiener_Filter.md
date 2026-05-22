# Wiener Filter (Optimal Signal Restoration)

## 1. Mathematical Formula
The Wiener filter computes a statistical estimate of an unknown signal using a related signal as an input and filtering that known signal to produce the estimate as an output. In the frequency domain, assuming the signal and noise are uncorrelated, the filter transfer function $G(f)$ is:
$$G(f) = \frac{S(f)}{S(f) + N(f)}$$
$$\hat{X}(f) = G(f) \cdot Y(f)$$

Where $Y(f)$ is the observed noisy signal, and $\hat{X}(f)$ is the estimated clean signal.

## 2. Notation
*   $G(f)$: The Wiener filter transfer function at frequency $f$.
*   $S(f)$: The mean or expected power spectral density of the pure signal.
*   $N(f)$: The mean or expected power spectral density of the noise.
*   $Y(f)$: The Fourier transform of the observed noisy signal.
*   $\hat{X}(f)$: The Fourier transform of the restored signal.

## 3. Python Syntax Expression
```python
import numpy as np

def wiener_filter(noisy_signal: np.ndarray, noise_power: float) -> np.ndarray:
    \"\"\"
    Applies a frequency-domain Wiener filter to a noisy 1D signal.
    \"\"\"
    # 1. Transform to frequency domain
    Y_f = np.fft.fft(noisy_signal)

    # 2. Estimate power spectral density of observed signal
    S_y = np.abs(Y_f)**2

    # 3. Estimate signal power (assuming Signal and Noise are independent)
    S_f = np.maximum(S_y - noise_power, 0)

    # 4. Construct filter
    G_f = S_f / (S_f + noise_power)

    # 5. Apply filter and invert
    X_hat_f = G_f * Y_f
    return np.real(np.fft.ifft(X_hat_f))
```

## 4. WebAssembly (WAT) Expression
*(Macro outline representing the filter application)*
```wat
(func $apply_wiener_filter (param $Y_ptr i32) (param $G_ptr i32) (param $len i32)
  ;; 1. call $fft
  ;; 2. loop: X_hat[i] = Y[i] * G[i] (Complex multiplication)
  ;; 3. call $ifft
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `ff2 · mi2 · mu · if2b` (34 bits)

**Explanation**:
This chain elegantly captures the entire sequence of the Wiener filtering process: `ff2` performs the Fast Fourier Transform to move the data into the frequency domain. `mi2` (Matrix Inverse) computes the denominator $1 / (S(f) + N(f))$ representing the spectral normalization. `mu` multiplies this factor against the observed spectrum $Y(f)$, and `if2b` (Inverse FFT) returns the data to the temporal/spatial domain.
