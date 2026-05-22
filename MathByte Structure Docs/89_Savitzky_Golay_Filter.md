# Savitzky-Golay Filter

## 1. Mathematical Formula
The Savitzky-Golay filter is a digital filter that smooths data (increasing the signal-to-noise ratio) without greatly distorting the signal. This is achieved by fitting successive sub-sets of adjacent data points with a low-degree polynomial by the method of linear least squares.
Because the points are equally spaced, the least squares fit can be evaluated analytically to produce a set of convolution coefficients $C_i$. The smoothed data point $y_j^*$ is:
$$y_j^* = \frac{1}{N} \sum_{i=-m}^m C_i y_{j+i}$$

Where $N$ is a normalizing constant, and the window size is $2m + 1$.

## 2. Notation
*   $y_j$: The original noisy data points.
*   $y_j^*$: The smoothed data points.
*   $C_i$: The pre-computed Savitzky-Golay coefficients (convolution kernel).
*   $m$: The half-window size.

## 3. Python Syntax Expression
```python
def savitzky_golay_smooth_5point_quadratic(data: list[float]) -> list[float]:
    \"\"\"
    Applies a simple 5-point quadratic Savitzky-Golay filter.
    Coefficients for 5-point quadratic: [-3, 12, 17, 12, -3]
    Normalization N = 35
    \"\"\"
    n = len(data)
    if n < 5:
        return data

    smoothed = data.copy()

    # Apply convolution (ignoring boundaries for simplicity)
    for j in range(2, n - 2):
        val = (
            -3 * data[j - 2] +
            12 * data[j - 1] +
            17 * data[j] +
            12 * data[j + 1] +
            -3 * data[j + 2]
        )
        smoothed[j] = val / 35.0

    return smoothed
```

## 4. WebAssembly (WAT) Expression
```wat
(func $sg_5point_step (param $y_minus2 f64) (param $y_minus1 f64) (param $y_0 f64)
                      (param $y_plus1 f64) (param $y_plus2 f64) (result f64)
  ;; Convolution using pre-calculated weights
  (local $sum f64)

  local.get $y_minus2
  f64.const -3.0
  f64.mul
  local.set $sum

  local.get $y_minus1
  f64.const 12.0
  f64.mul
  local.get $sum
  f64.add
  local.set $sum

  local.get $y_0
  f64.const 17.0
  f64.mul
  local.get $sum
  f64.add
  local.set $sum

  ;; ... Add y_plus1(12) and y_plus2(-3) ...

  ;; Divide by 35
  local.get $sum
  f64.const 35.0
  f64.div
)
```

## 5. Codonic Expression
Based on the Virtual Layer signal processing engine:
**Chain**: `dp2` (8 bits)

**Explanation**:
Because the Savitzky-Golay algorithm relies on a constant-sized moving window with fixed coefficients, it resolves structurally as a single continuous `dp2` (Dot Product) instruction crossing the data array. In the Virtual Layer engine, this maps perfectly to Systolic Array hardware synthesis on the Emulated FPGA, where the convolution kernel flows naturally through the logic gates without requiring the $O(N \log N)$ complexity of the `ff2` (Fourier Transform).
