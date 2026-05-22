# Hidden Markov Model (Viterbi Algorithm)

## 1. Mathematical Formula
The Viterbi algorithm is a dynamic programming algorithm for finding the most likely sequence of hidden states (the Viterbi path) that results in a sequence of observed events.
$$V_{t,k} = P(y_t | k) \cdot \max_{x \in S} (A_{x,k} \cdot V_{t-1,x})$$

Where $V_{t,k}$ is the probability of the most likely path ending in state $k$ at time $t$.

## 2. Notation
*   $V_{t,k}$: Viterbi path probability at time $t$ for hidden state $k$.
*   $y_t$: The observation at time $t$.
*   $P(y_t | k)$: The emission probability of seeing observation $y_t$ given state $k$.
*   $A_{x,k}$: The transition probability of moving from state $x$ to state $k$.
*   $S$: The state space.

## 3. Python Syntax Expression
```python
import numpy as np

def viterbi(obs: list[int], states: list[int], start_p: dict, trans_p: dict, emit_p: dict) -> list[int]:
    \"\"\"
    Computes the most likely sequence of hidden states.
    \"\"\"
    V = [{}]
    path = {}

    # Initialize base cases (t == 0)
    for y in states:
        V[0][y] = start_p[y] * emit_p[y][obs[0]]
        path[y] = [y]

    # Run Viterbi for t > 0
    for t in range(1, len(obs)):
        V.append({})
        newpath = {}
        for y in states:
            # Maximize (Transition * Previous_V)
            (prob, state) = max((trans_p[y0][y] * V[t-1][y0], y0) for y0 in states)
            V[t][y] = prob * emit_p[y][obs[t]]
            newpath[y] = path[state] + [y]

        path = newpath

    n = len(obs) - 1
    (prob, state) = max((V[n][y], y) for y in states)
    return path[state]
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of the inner maximization loop)*
```wat
(func $viterbi_max_transition (param $t i32) (param $k i32) (result f64)
  ;; Iterate over all previous states x to find max( A_xk * V_{t-1, x} )
  (local $max_val f64)
  (local.set $max_val (f64.const 0.0))

  (loop $x_loop
    ;; Calculate A[x][k] * V[t-1][x]
    ...
    f64.mul

    ;; update max_val
    local.tee $current
    local.get $max_val
    call $math.max_f64
    local.set $max_val
  )
  local.get $max_val
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `mm3 · lo` (17 bits)

**Explanation**:
The transition matrix multiplication of a Markov Chain exactly mirrors the standard state projection `mm3`. However, the Viterbi algorithm replaces the standard summation with a `max` operator. In the Codonic registry, the `lo` codon (Logical OR / MAX operator in continuous space) serves this role. The combination `mm3 · lo` physically executes the max-plus algebra required to traverse a Hidden Markov Model lattice.
