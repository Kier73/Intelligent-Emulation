# Fourier Series Expansion

## 1. Mathematical Formula
A Fourier series is an expansion of a periodic function into a sum of trigonometric functions (sines and cosines). It shows how any complex periodic waveform can be decomposed into simple harmonic components.
For a function $f(x)$ with period $2L$:
$$f(x) \sim \frac{a_0}{2} + \sum_{n=1}^\infty \left[ a_n \cos\left(\frac{n \pi x}{L}\right) + b_n \sin\left(\frac{n \pi x}{L}\right) \right]$$

Where the Fourier coefficients are given by:
$$a_0 = \frac{1}{L} \int_{-L}^L f(x) dx$$
$$a_n = \frac{1}{L} \int_{-L}^L f(x) \cos\left(\frac{n \pi x}{L}\right) dx$$
$$b_n = \frac{1}{L} \int_{-L}^L f(x) \sin\left(\frac{n \pi x}{L}\right) dx$$

## 2. Notation
*   $L$: Half-period of the function.
*   $n$: The harmonic integer index.
*   $a_0$: The DC offset (average value of the signal).
*   $a_n, b_n$: The amplitudes of the cosine and sine components.

## 3. Python Syntax Expression
*(Numerical approximation of the coefficients using Riemann sums)*
```python
import math

def compute_fourier_coefficients(func: callable, L: float, N_harmonics: int, steps: int = 1000) -> tuple:
    \"\"\"
    Numerically integrates to find the Fourier coefficients of func(x).
    \"\"\"
    dx = (2 * L) / steps

    a_0 = 0.0
    a_n = [0.0] * N_harmonics
    b_n = [0.0] * N_harmonics

    # Integrate over [-L, L]
    for i in range(steps):
        x = -L + i * dx
        f_x = func(x)

        a_0 += f_x * dx

        for n in range(1, N_harmonics + 1):
            angle = (n * math.pi * x) / L
            a_n[n-1] += f_x * math.cos(angle) * dx
            b_n[n-1] += f_x * math.sin(angle) * dx

    # Normalize by 1/L
    a_0 = a_0 / L
    a_n = [val / L for val in a_n]
    b_n = [val / L for val in b_n]

    return a_0, a_n, b_n
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of the integration loop for a single harmonic)*
```wat
(func $integrate_harmonic (param $L f64) (param $n f64) (param $dx f64) (result f64)
  (local $sum_an f64)
  (local $x f64)

  (local.set $sum_an (f64.const 0.0))
  ;; start x at -L
  local.get $L
  f64.neg
  local.set $x

  (loop $loop
    ;; Calculate angle: (n * pi * x) / L
    ...
    call $math.cos

    ;; Multiply by f(x) and dx
    call $func
    f64.mul
    local.get $dx
    f64.mul

    ;; Accumulate
    local.get $sum_an
    f64.add
    local.set $sum_an

    ;; x += dx
    ...

    ;; branch if x < L
  )

  ;; Return sum / L
)
```

## 5. Codonic Expression
Based on the Virtual Layer signal synthesis block:
**Chain**: `ff2` (8 bits)

**Explanation**:
While the Fourier Series represents continuous integration, the Virtual Layer engine abstracts all harmonic logic into the single `ff2` (Fast Fourier Transform) primitive. In the mathematical framework of the engine, breaking continuous logic into discrete sums is structurally identical to running a frequency-domain transformation across an execution pipeline, collapsing infinite algebraic sums into a single 8-bit deterministic hardware trace.
