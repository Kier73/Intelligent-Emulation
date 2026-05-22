# GARCH(p, q) Volatility Model

## 1. Mathematical Formula
The Generalized Autoregressive Conditional Heteroskedasticity (GARCH) model is used to estimate the volatility of financial returns, capturing volatility clustering.
The conditional variance $\sigma_t^2$ is modeled as:
$$\sigma_t^2 = \omega + \sum_{i=1}^q \alpha_i \epsilon_{t-i}^2 + \sum_{j=1}^p \beta_j \sigma_{t-j}^2$$

Where the return at time $t$ is $r_t = \mu + \epsilon_t$, and $\epsilon_t \sim \mathcal{N}(0, \sigma_t^2)$.

## 2. Notation
*   $\sigma_t^2$: The conditional variance (volatility squared) at time $t$.
*   $\omega$: A constant baseline variance term ($\omega > 0$).
*   $\epsilon_{t-i}^2$: The squared residuals/innovations from $i$ periods ago (ARCH terms).
*   $\alpha_i$: The coefficients for the ARCH terms.
*   $\sigma_{t-j}^2$: The forecasted variance from $j$ periods ago (GARCH terms).
*   $\beta_j$: The coefficients for the GARCH terms.

## 3. Python Syntax Expression
```python
def garch_1_1(returns: list[float], omega: float, alpha: float, beta: float) -> list[float]:
    \"\"\"
    Computes a GARCH(1,1) volatility series.
    \"\"\"
    variances = [np.var(returns)] # Initialize with unconditional variance

    for i in range(1, len(returns)):
        # Residual is the mean-zero return
        epsilon_sq = returns[i-1]**2

        # Calculate next variance
        sigma_sq = omega + alpha * epsilon_sq + beta * variances[-1]
        variances.append(sigma_sq)

    return variances
```

## 4. WebAssembly (WAT) Expression
```wat
(func $garch_step (param $omega f64) (param $alpha f64) (param $epsilon_prev f64)
                  (param $beta f64) (param $sigma_sq_prev f64) (result f64)
  ;; Computes: omega + (alpha * epsilon_prev^2) + (beta * sigma_sq_prev)

  ;; alpha * epsilon_prev^2
  local.get $epsilon_prev
  local.get $epsilon_prev
  f64.mul            ;; epsilon^2
  local.get $alpha
  f64.mul

  ;; beta * sigma_sq_prev
  local.get $sigma_sq_prev
  local.get $beta
  f64.mul

  ;; Add components
  f64.add
  local.get $omega
  f64.add
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `pw · mu · ad · pw · mu · ad` (54 bits)

**Explanation**:
This is the longest non-neural chain in the registry (54 bits). It physically maps the two sums of the GARCH model into the address space: `pw` (power/square) operations are applied to the residuals, multiplied (`mu`) by $\alpha$ and accumulated (`ad`), immediately followed by another `pw` (exponentiation/variance scaling), multiplied by $\beta$, and accumulated again. The run-counter natively encodes $\max(p, q)$, transforming the historical lookback into a depth coordinate rather than a sequential loop.
