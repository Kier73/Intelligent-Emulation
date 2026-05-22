# Hyperdimensional Bundling (Superposition)

## 1. Mathematical Formula
In Hyperdimensional Computing, "Bundling" (or Superposition) is the operation used to combine multiple hypervectors into a single vector that represents a set.
For real-valued or integer vectors, this is standard vector addition:
$$S = \sum_{j=1}^k X^{(j)}$$

For binary vectors, this is typically followed by a thresholding step (Majority Rule) to force the vector back into the $\{0, 1\}$ space.
$$S'_i = \begin{cases} 1 & \text{if } \sum_{j=1}^k X_i^{(j)} > \frac{k}{2} \\ 0 & \text{otherwise} \end{cases}$$

## 2. Notation
*   $X^{(j)}$: The $j$-th hypervector in the set.
*   $k$: The total number of hypervectors being bundled.
*   $S$: The superposition vector.
*   $S'$: The thresholded binary superposition vector.

## 3. Python Syntax Expression
```python
import numpy as np

def hdc_bundle_binary(vectors: list[np.ndarray]) -> np.ndarray:
    \"\"\"
    Bundles a list of binary hypervectors using the Majority Rule.
    \"\"\"
    k = len(vectors)
    if k == 0:
        return np.array([])

    # Sum across the set
    sum_vector = np.sum(vectors, axis=0)

    # Threshold at k/2
    threshold = k / 2.0

    # In case of a tie (k is even and sum == threshold),
    # a random tie-breaker is usually applied. Here we default to 1.
    return np.where(sum_vector >= threshold, 1, 0)
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of vector addition and thresholding)*
```wat
(func $bundle_threshold (param $sum_ptr i32) (param $k i32) (param $len i32)
  (local $threshold i32)

  ;; threshold = k >> 1
  local.get $k
  i32.const 1
  i32.shr_u
  local.set $threshold

  ;; Loop through sum array
  ;; if sum[i] >= threshold: sum[i] = 1 else sum[i] = 0
  ...
)
```

## 5. Codonic Expression
Based on the Virtual Layer primitives:
**Chain**: `ad · mo` (17 bits)

**Explanation**:
Bundling maps to the sequence `ad` (Accumulate/Add) followed by `mo` (Modulo / Threshold). In the `VirtualLayer_Mathematical_Framework.md`, bundling is exactly how the "Inductive Memory Set" is constructed. As the observer measures repeated instances of logic, they are superimposed. The memory only solidifies when the statistical threshold (`mo`) is breached, pulling the logic out of the continuous noise field into a solid address.
