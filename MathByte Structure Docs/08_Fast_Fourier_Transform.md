# Fast Fourier Transform (FFT) / Number Theoretic Transform (NTT)

## 1. Mathematical Formula
The Discrete Fourier Transform (DFT) converts a sequence into its frequency domain representation. The standard DFT is defined as:
$$X_k = \sum_{n=0}^{N-1} x_n \cdot e^{-i 2 \pi k n / N}$$

The Number Theoretic Transform (NTT) is the exact finite-field analog of the FFT. Instead of operating on complex numbers, it operates over a finite field $\mathbb{Z}_p$, substituting the complex root of unity with $\omega$, a primitive $N$-th root of unity modulo $p$:
$$X_k \equiv \sum_{n=0}^{N-1} x_n \cdot \omega^{k n} \pmod p$$

## 2. Notation
*   $x_n$: The discrete signal in the time/spatial domain.
*   $X_k$: The signal representation in the frequency domain.
*   $N$: The number of samples.
*   $e^{-i 2 \pi / N}$: The principal $N$-th root of unity in the complex plane.
*   $\omega$: The primitive $N$-th root of unity in $\mathbb{Z}_p$.
*   $p$: A prime modulus.

## 3. Python Syntax Expression
```python
import numpy as np

def compute_fft(x: np.ndarray) -> np.ndarray:
    \"\"\"
    Computes the 1D discrete Fourier Transform using NumPy's FFT algorithm.
    \"\"\"
    # Under the hood, this uses the Cooley-Tukey O(N log N) algorithm
    return np.fft.fft(x)

def compute_ntt(x: list, p: int, omega: int, n: int) -> list:
    \"\"\"
    Naive O(N^2) Number Theoretic Transform for demonstration.
    \"\"\"
    X = [0] * n
    for k in range(n):
        for j in range(n):
            X[k] = (X[k] + x[j] * pow(omega, k * j, p)) % p
    return X
```

## 4. WebAssembly (WAT) Expression
*(Skeleton for a Cooley-Tukey butterfly operation)*
```wat
(func $butterfly (param $u_r f64) (param $u_i f64) (param $v_r f64) (param $v_i f64)
                 (param $w_r f64) (param $w_i f64) (result f64 f64 f64 f64)
  ;; Complex multiplication: t = v * w
  ;; t_r = v_r * w_r - v_i * w_i
  ;; t_i = v_r * w_i + v_i * w_r

  ;; Y_even = u + t
  ;; Y_odd = u - t
  ...
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `ff2` (8 bits)

**Explanation**:
The `ff2` codon encodes the Cooley-Tukey radix-2 FFT/NTT algorithm. In the Virtual Layer, this operates exactly in $\mathbb{Z}_p$ for the NTT, allowing for exact $O(N \log N)$ convolution without floating-point drift. It is also used in transformer chains (like TimesFM) for patch tokenization. The inverse operation is `if2b`.
