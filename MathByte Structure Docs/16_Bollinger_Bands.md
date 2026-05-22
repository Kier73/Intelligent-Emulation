# Bollinger Bands (Standard Deviation Bounds)

## 1. Mathematical Formula
Bollinger Bands consist of a middle band being an N-period simple moving average (SMA), an upper band at $k$ times an N-period standard deviation above the middle band, and a lower band at $k$ times an N-period standard deviation below the middle band.
$$\text{Middle Band (MB)} = \mu = \frac{1}{N} \sum_{i=1}^N x_i$$
$$\text{Upper Band (UB)} = \mu + k \cdot \sigma$$
$$\text{Lower Band (LB)} = \mu - k \cdot \sigma$$

Where standard deviation $\sigma$ is:
$$\sigma = \sqrt{\frac{1}{N} \sum_{i=1}^N (x_i - \mu)^2}$$

## 2. Notation
*   $x_i$: Price at time $i$.
*   $N$: The rolling period (typically 20 days).
*   $\mu$: The Simple Moving Average over period $N$.
*   $\sigma$: The standard deviation of the prices over period $N$.
*   $k$: The multiplier (typically 2).

## 3. Python Syntax Expression
```python
import numpy as np

def bollinger_bands(prices: np.ndarray, window=20, k=2.0) -> tuple:
    \"\"\"
    Calculates rolling Bollinger Bands for a price series.
    \"\"\"
    # Calculate rolling mean and std dev
    rolling_mean = np.convolve(prices, np.ones(window)/window, mode='valid')

    # Calculate rolling std (manual vectorization for clarity)
    rolling_std = np.zeros_like(rolling_mean)
    for i in range(len(rolling_mean)):
        window_slice = prices[i : i+window]
        rolling_std[i] = np.std(window_slice)

    upper_band = rolling_mean + (k * rolling_std)
    lower_band = rolling_mean - (k * rolling_std)

    return rolling_mean, upper_band, lower_band
```

## 4. WebAssembly (WAT) Expression
*(Snippet representing the Standard Deviation $\sigma$ accumulation)*
```wat
(func $calculate_std (param $ptr i32) (param $N f64) (param $mean f64) (result f64)
  (local $sum_sq f64)
  (local.set $sum_sq (f64.const 0.0))

  ;; Loop over window: sum_sq += (x_i - mean)^2
  ;; ...
  (f64.sub (local.get $x_i) (local.get $mean))
  local.tee $diff
  local.get $diff
  f64.mul  ;; diff^2
  local.get $sum_sq
  f64.add
  local.set $sum_sq

  ;; Return sqrt(sum_sq / N)
  (f64.sqrt (f64.div (local.get $sum_sq) (local.get $N)))
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `su · sq · ad · dv · sr` (45 bits)

**Explanation**:
This chain specifically encodes the computationally expensive phase of Bollinger Bands: the streaming variance and standard deviation. `su` subtracts the mean ($X - \mu$), `sq` squares the residual, `ad` accumulates the sum of squares, `dv` divides by $N$ (variance), and `sr` calculates the square root to return standard deviation ($\sigma$). The multiplication by $k$ is handled organically by predictive scaling layers further down the stack.
