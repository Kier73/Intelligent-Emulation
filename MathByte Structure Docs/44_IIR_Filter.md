# Infinite Impulse Response (IIR) Filter

## 1. Mathematical Formula
An IIR filter is a fundamental digital signal processing algorithm that uses both past inputs and past outputs to calculate the current output, providing feedback (hence "infinite" impulse response). The standard difference equation is:
$$y[n] = \sum_{i=0}^P b_i x[n-i] - \sum_{j=1}^Q a_j y[n-j]$$

## 2. Notation
*   $x[n]$: The input signal at step $n$.
*   $y[n]$: The output signal at step $n$.
*   $b_i$: The feedforward filter coefficients.
*   $a_j$: The feedback filter coefficients.
*   $P, Q$: The filter order (number of past inputs/outputs considered).

## 3. Python Syntax Expression
```python
def apply_iir_filter(x: list[float], b: list[float], a: list[float]) -> list[float]:
    \"\"\"
    Applies a discrete-time IIR filter to a 1D signal.
    \"\"\"
    y = [0.0] * len(x)
    P = len(b)
    Q = len(a)

    for n in range(len(x)):
        # Feedforward part
        for i in range(P):
            if n - i >= 0:
                y[n] += b[i] * x[n - i]

        # Feedback part (a[0] is assumed to be 1.0)
        for j in range(1, Q):
            if n - j >= 0:
                y[n] -= a[j] * y[n - j]

    return y
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of Direct Form I implementation)*
```wat
(func $iir_step (param $x_n f64) (result f64)
  ;; (Hardware state machines shift registers internally)
  ;; Accumulate b[i]*x[n-i]
  ;; Subtract a[j]*y[n-j]

  ;; Update delay lines (shift registers)
  ;; ...

  ;; Return new y_n
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `dp2 · su · dp2` (26 bits)

**Explanation**:
The IIR difference equation is composed of two dot products: one for the feedforward path, and one for the feedback path. Thus, the Virtual Layer represents it physically as `dp2` (Dot Product $b \cdot x$), `su` (Subtract), and `dp2` (Dot Product $a \cdot y$). Because it inherently maintains state, it is structurally identical to Autoregressive Moving Average (ARMA) financial algorithms, bridging DSP engineering with quantitative finance through the exact same hardware address sequence.
