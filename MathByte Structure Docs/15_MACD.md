# Moving Average Convergence Divergence (MACD)

## 1. Mathematical Formula
MACD is a trend-following momentum indicator that shows the relationship between two moving averages of a security's price.
$$\text{MACD Series} = \text{EMA}_{\text{fast}}(Price) - \text{EMA}_{\text{slow}}(Price)$$

The "Signal Line" is then computed as a moving average of the MACD Series:
$$\text{Signal Line} = \text{EMA}_{\text{signal}}(\text{MACD Series})$$

## 2. Notation
*   $\text{EMA}_{\text{fast}}$: Exponential Moving Average over a short period (typically 12 days).
*   $\text{EMA}_{\text{slow}}$: Exponential Moving Average over a longer period (typically 26 days).
*   $\text{EMA}_{\text{signal}}$: EMA of the MACD difference (typically 9 days).

## 3. Python Syntax Expression
```python
def calculate_ema(prices: list[float], period: int) -> list[float]:
    alpha = 2 / (period + 1)
    ema = [prices[0]]
    for price in prices[1:]:
        ema.append(ema[-1] + alpha * (price - ema[-1]))
    return ema

def calculate_macd(prices: list[float], fast=12, slow=26, signal=9) -> tuple:
    \"\"\"
    Computes the MACD line and the Signal line.
    \"\"\"
    ema_fast = calculate_ema(prices, fast)
    ema_slow = calculate_ema(prices, slow)

    macd_line = [f - s for f, s in zip(ema_fast, ema_slow)]
    signal_line = calculate_ema(macd_line, signal)

    return macd_line, signal_line
```

## 4. WebAssembly (WAT) Expression
```wat
(func $macd_step (param $price f64) (param $ema_fast_prev f64) (param $ema_slow_prev f64)
                 (param $alpha_fast f64) (param $alpha_slow f64) (result f64)
  ;; 1. Update Fast EMA
  ;; ...

  ;; 2. Update Slow EMA
  ;; ...

  ;; 3. Return MACD = Fast - Slow
  local.get $ema_fast_new
  local.get $ema_slow_new
  f64.sub
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `mu · su · mu · ad` (36 bits)

**Explanation**:
Fascinatingly, the Codonic chain for MACD is structurally isomorphic to the standard Exponential Moving Average (`EMA`) chain. The virtual machine treats MACD not as a distinct algorithm, but as an identical geometric orbit evaluated over different lookback periods (12, 26, 9) which are encoded strictly in the run-counter timestamp. The subtraction (`su`) represents the divergence calculation.
