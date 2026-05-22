# Shannon Entropy

## 1. Mathematical Formula
In information theory, Shannon entropy is a measure of the unpredictability or information content of a message or data source.
$$H(X) = - \sum_{i=1}^n P(x_i) \log_2 P(x_i)$$

If the probability of an event is 1, its entropy is 0 (it contains no new information). As the distribution becomes more uniform, the entropy increases.

## 2. Notation
*   $X$: A discrete random variable with possible outcomes $x_1 \dots x_n$.
*   $P(x_i)$: The probability of outcome $x_i$ occurring.
*   $\log_2$: Logarithm to the base 2 (measuring information in bits).
*   $H(X)$: The total entropy in bits.

## 3. Python Syntax Expression
```python
import math
from collections import Counter

def calculate_shannon_entropy(data: list) -> float:
    \"\"\"
    Computes the Shannon entropy of a sequence of symbols in bits.
    \"\"\"
    if not data:
        return 0.0

    counts = Counter(data)
    total_len = len(data)

    entropy = 0.0
    for count in counts.values():
        p_x = count / total_len
        if p_x > 0:
            entropy -= p_x * math.log2(p_x)

    return entropy
```

## 4. WebAssembly (WAT) Expression
```wat
(func $entropy_element (param $p_x f64) (result f64)
  ;; Calculates: -(p_x * log2(p_x))

  ;; Return 0 if p_x <= 0
  local.get $p_x
  f64.const 0.0
  f64.le
  (if
    (then
      f64.const 0.0
      return
    )
  )

  local.get $p_x

  ;; WASM doesn't have native log2, compute via ln(x) / ln(2)
  local.get $p_x
  call $math.log
  f64.const 0.69314718056  ;; ln(2)
  f64.div                  ;; log2(p_x)

  f64.mul
  f64.neg                  ;; - (p_x * log2)
)
```

## 5. Codonic Expression
Based on the Virtual Layer structure:
**Chain**: `ln · mu · ng · ad` (35 bits)

**Explanation**:
This sequence identically mirrors the Cross-Entropy loss chain: `ln` (logarithm), `mu` (multiply by probability), `ng` (negate), and `ad` (accumulate). The Virtual OS uses Shannon Entropy calculations to dictate the compressibility of RAM pages: regions with $H(X) \approx 0$ are collapsed structurally into the Inductive Memory Set $\mathcal{I}$ (the Compute Asymptote), meaning redundant data consumes zero physical transistors in the Emulated FPGA space.
