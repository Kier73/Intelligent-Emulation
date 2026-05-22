# Dot Product (Inner Product)

## 1. Mathematical Formula
The dot product is an algebraic operation that takes two equal-length sequences of numbers and returns a single number. It is the fundamental operation for linear projection and perceptron execution.
$$\mathbf{a} \cdot \mathbf{b} = \sum_{i=1}^n a_i b_i = a_1 b_1 + a_2 b_2 + \cdots + a_n b_n$$

Geometrically, it relates to the magnitude and angle between vectors:
$$\mathbf{a} \cdot \mathbf{b} = \|\mathbf{a}\| \|\mathbf{b}\| \cos(\theta)$$

## 2. Notation
*   $\mathbf{a}, \mathbf{b}$: Two vectors of size $n$.
*   $a_i, b_i$: The $i$-th components of vectors $\mathbf{a}$ and $\mathbf{b}$.
*   $\|\mathbf{a}\|, \|\mathbf{b}\|$: The Euclidean magnitudes of the vectors.
*   $\theta$: The angle between the two vectors.

## 3. Python Syntax Expression
```python
import numpy as np

def dot_product(a: np.ndarray, b: np.ndarray) -> float:
    \"\"\"
    Computes the dot product of two arrays.
    \"\"\"
    # Standard NumPy implementation
    return np.dot(a, b)

def perceptron_predict(x: np.ndarray, w: np.ndarray, bias: float) -> int:
    \"\"\"
    Uses dot product for a binary perceptron classifier.
    \"\"\"
    activation = np.dot(w, x) + bias
    return 1 if activation >= 0 else 0
```

## 4. WebAssembly (WAT) Expression
```wat
(func $dot_product (param $len i32) (param $ptr_a i32) (param $ptr_b i32) (result f64)
  (local $i i32)
  (local $sum f64)

  (local.set $sum (f64.const 0.0))
  (local.set $i (i32.const 0))

  (loop $loop
    ;; sum += A[i] * B[i]
    (local.get $ptr_a)
    (f64.load)

    (local.get $ptr_b)
    (f64.load)

    f64.mul
    local.get $sum
    f64.add
    local.set $sum

    ;; Increment pointers and counter
    ...

    (br_if $loop (i32.lt_s (local.get $i) (local.get $len)))
  )

  local.get $sum
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `dp2` (8 bits)
**Hex Address**: `0x0C0`

**Explanation**:
The `dp2` codon is the core linear algebra primitive for inner products and projection ($w^T \cdot x$). In predictive domains, it represents the base Perceptron prediction logic and forms the inner core of AR/MA time-series state predictions. The CPU also has an accelerated `DOTP64` combo instruction that collapses this operation over memory lanes.
