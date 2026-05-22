# Black-Scholes Option Pricing Model

## 1. Mathematical Formula
The Black-Scholes formula prices European call and put options. The price of a European call option $C$ is given by:
$$C(S,t) = S \cdot N(d_1) - K \cdot e^{-r(T-t)} \cdot N(d_2)$$

Where $d_1$ and $d_2$ are:
$$d_1 = \frac{\ln(S/K) + (r + \frac{\sigma^2}{2})(T-t)}{\sigma \sqrt{T-t}}$$
$$d_2 = d_1 - \sigma \sqrt{T-t}$$

## 2. Notation
*   $C(S,t)$: Call option price.
*   $S$: Spot price of the underlying asset.
*   $K$: Strike price.
*   $r$: Risk-free interest rate.
*   $\sigma$: Volatility of returns of the underlying asset.
*   $T-t$: Time to maturity.
*   $N(x)$: Cumulative distribution function of the standard normal distribution.

## 3. Python Syntax Expression
```python
import numpy as np
from scipy.stats import norm

def black_scholes_call(S: float, K: float, T: float, r: float, sigma: float) -> float:
    \"\"\"
    Computes the Black-Scholes price for a European call option.
    \"\"\"
    if T <= 0:
        return max(0.0, S - K)

    d1 = (np.log(S / K) + (r + 0.5 * sigma**2) * T) / (sigma * np.sqrt(T))
    d2 = d1 - sigma * np.sqrt(T)

    call_price = S * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2)
    return call_price
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of the floating point math sequence)*
```wat
(func $bs_d1 (param $S f64) (param $K f64) (param $T f64) (param $r f64) (param $sigma f64) (result f64)
  ;; Computes the numerator: ln(S/K) + (r + 0.5 * sigma^2)*T
  local.get $S
  local.get $K
  f64.div
  call $math.log  ;; ln(S/K)

  ;; ... Compute denominator: sigma * sqrt(T)
  local.get $T
  f64.sqrt
  local.get $sigma
  f64.mul

  f64.div         ;; Numerator / Denominator
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `fb · su · sr · dv · mu` (45 bits)

**Explanation**:
The registry encodes Black-Scholes not by unrolling the full CDF, but via its core geometric transformations: `fb` handles the exponential $e^{-r(T-t)}$ (Fibonacci Big acting as exponential), `su` determines the spread (subtraction), `sr` calculates $\sqrt{T-t}$ (Square Root), `dv` performs the normalization division, and `mu` scales by the volatility. The run-counter natively encodes the expiry $T$, meaning time-decay is simply a coordinate progression in the address space.
