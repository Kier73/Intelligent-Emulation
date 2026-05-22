# Discrete Cosine Transform (DCT)

## 1. Mathematical Formula
The Discrete Cosine Transform expresses a finite sequence of data points in terms of a sum of cosine functions oscillating at different frequencies. It is the core algorithm behind JPEG image compression and MP3 audio compression. The most common variant is DCT-II:
$$X_k = \sum_{n=0}^{N-1} x_n \cos\left[ \frac{\pi}{N} \left( n + \frac{1}{2} \right) k \right]$$

For $k = 0, 1, \dots, N-1$.

## 2. Notation
*   $x_n$: The spatial or time-domain data point at index $n$.
*   $X_k$: The frequency-domain coefficient at index $k$.
*   $N$: The total number of data points.
*   $\cos$: The cosine function.

## 3. Python Syntax Expression
```python
import math

def dct_ii(x: list[float]) -> list[float]:
    \"\"\"
    Computes the 1D Discrete Cosine Transform Type-II.
    \"\"\"
    N = len(x)
    X = [0.0] * N

    for k in range(N):
        sum_val = 0.0
        for n in range(N):
            angle = (math.pi / N) * (n + 0.5) * k
            sum_val += x[n] * math.cos(angle)
        X[k] = sum_val

    return X
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of the inner angle calculation)*
```wat
(func $dct_angle (param $n f64) (param $k f64) (param $N f64) (result f64)
  ;; angle = (pi / N) * (n + 0.5) * k

  f64.const 3.141592653589793
  local.get $N
  f64.div

  local.get $n
  f64.const 0.5
  f64.add

  f64.mul
  local.get $k
  f64.mul

  ;; Result is passed to math.cos
)
```

## 5. Codonic Expression
Based on the Virtual Layer signal processing primitives:
**Chain**: `ff2 · rl` (17 bits)

**Explanation**:
The DCT can be computed by mirroring the data and running a Fast Fourier Transform. In the codonic engine, this is executed as `ff2` (FFT/NTT execution) followed by `rl` (Real extraction/projection). This maps the continuous spatial geometry into discrete frequency buckets, highly relevant for the tokenization systems in vision models utilizing the hardware substrate.
