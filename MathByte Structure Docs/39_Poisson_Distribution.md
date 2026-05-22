# Poisson Distribution

## 1. Mathematical Formula
The Poisson distribution expresses the probability of a given number of events occurring in a fixed interval of time or space if these events occur with a known constant mean rate and independently of the time since the last event.
$$P(k \text{ events}) = \frac{\lambda^k e^{-\lambda}}{k!}$$

## 2. Notation
*   $k$: The number of occurrences of an event (an integer $0, 1, 2, \dots$).
*   $\lambda$: The expected number of events that occur during the given interval ($\lambda > 0$).
*   $e$: Euler's number ($\approx 2.71828$).
*   $k!$: The factorial of $k$.

## 3. Python Syntax Expression
```python
import math

def poisson_probability(k: int, lambda_rate: float) -> float:
    \"\"\"
    Computes the probability of exactly k events happening given the rate lambda.
    \"\"\"
    if k < 0:
        return 0.0

    numerator = (lambda_rate ** k) * math.exp(-lambda_rate)
    denominator = math.factorial(k)

    return numerator / denominator
```

## 4. WebAssembly (WAT) Expression
```wat
(func $poisson_prob (param $k i32) (param $lambda f64) (result f64)
  ;; Computes: (lambda^k * e^-lambda) / k!

  ;; 1. Compute lambda^k (typically via a loop or pow function)
  local.get $lambda
  local.get $k
  f64.convert_i32_s
  call $math.pow

  ;; 2. Compute e^-lambda
  local.get $lambda
  f64.neg
  call $math.exp

  ;; 3. Multiply numerator
  f64.mul

  ;; 4. Compute k! and divide
  local.get $k
  call $math.factorial
  f64.div
)
```

## 5. Codonic Expression
Based on the Virtual Layer statistical routines:
**Chain**: `pw · fb · mu · dv` (36 bits)

**Explanation**:
This sequence calculates the probabilistic arrival of events in the Virtual OS Kernel (e.g., interrupt requests or cache misses). `pw` executes $\lambda^k$. `fb` handles the exponentiation $e^{-\lambda}$. `mu` joins the numerator together, and `dv` normalizes the result by the factorial denominator (which is often pre-calculated in a lookup table for speed). In hardware synthesis, this models the stochastic noise limits of the fabric's bandwidth.
