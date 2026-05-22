# Gaussian / Normal Distribution (PDF)

## 1. Mathematical Formula
The probability density function (PDF) of a normal (Gaussian) distribution is a bell-shaped curve characterized by its mean and variance.
$$f(x) = \frac{1}{\sigma \sqrt{2\pi}} e^{-\frac{1}{2}\left(\frac{x-\mu}{\sigma}\right)^2}$$

## 2. Notation
*   $x$: The value of the random variable.
*   $\mu$: The mean or expectation of the distribution.
*   $\sigma$: The standard deviation.
*   $\sigma^2$: The variance.
*   $\pi$: Mathematical constant Pi ($\approx 3.14159$).
*   $e$: Euler's number ($\approx 2.71828$).

## 3. Python Syntax Expression
```python
import math

def gaussian_pdf(x: float, mu: float, sigma: float) -> float:
    \"\"\"
    Computes the probability density of a normal distribution at x.
    \"\"\"
    if sigma <= 0:
        raise ValueError("Standard deviation must be strictly positive.")

    coefficient = 1.0 / (sigma * math.sqrt(2 * math.pi))
    exponent = -0.5 * ((x - mu) / sigma)**2

    return coefficient * math.exp(exponent)
```

## 4. WebAssembly (WAT) Expression
```wat
(func $gaussian_pdf (param $x f64) (param $mu f64) (param $sigma f64) (result f64)
  (local $pi f64)
  (local.set $pi (f64.const 3.141592653589793))

  ;; Compute exponent: -0.5 * ((x - mu) / sigma)^2
  f64.const -0.5

  local.get $x
  local.get $mu
  f64.sub
  local.get $sigma
  f64.div
  local.tee $z      ;; z = (x - mu) / sigma

  local.get $z
  f64.mul           ;; z^2
  f64.mul           ;; -0.5 * z^2

  call $math.exp    ;; e^(...)

  ;; Multiply by 1 / (sigma * sqrt(2*pi))
  f64.const 1.0
  local.get $sigma
  f64.const 2.0
  local.get $pi
  f64.mul
  f64.sqrt
  f64.mul
  f64.div

  f64.mul
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `su · dv · pw · mu · fb · mu` (54 bits)

**Explanation**:
This chain structurally outlines the Gaussian curve generation. It begins with the Z-score normalization: `su` subtracts the mean ($x - \mu$) and `dv` divides by standard deviation ($\sigma$). The result is squared (`pw`) and multiplied by -0.5 (`mu`). The `fb` (Fibonacci Big) codon acts as the exponential $e^x$, and a final `mu` applies the constant scaling factor. The Virtual Layer uses this chain natively for Brownian noise injection and diffusion models.
