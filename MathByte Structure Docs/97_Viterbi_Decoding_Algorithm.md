# Viterbi Decoding Algorithm

## 1. Mathematical Formula
The Viterbi algorithm is a dynamic programming algorithm for finding the most likely sequence of hidden states (the Viterbi path) that results in a sequence of observed events, especially in the context of Hidden Markov Models (HMM).
For observation sequence $Y = (y_1, y_2, \dots, y_T)$, the probability of the most likely path ending in state $j$ at time $t$ is $V_{t,j}$:
$$V_{1,j} = P(y_1 | k_j) \cdot \pi_j$$
$$V_{t,j} = P(y_t | k_j) \cdot \max_{i \in S} \left( A_{i,j} \cdot V_{t-1, i} \right)$$

Where the back-pointer array tracking the maximum argument is:
$$Ptr_{t,j} = \text{argmax}_{i \in S} \left( A_{i,j} \cdot V_{t-1, i} \right)$$

## 2. Notation
*   $V_{t,j}$: The Viterbi matrix containing highest path probabilities.
*   $P(y_t | k_j)$: The emission probability of observing $y_t$ given state $k_j$.
*   $A_{i,j}$: The transition probability from state $i$ to state $j$.
*   $\pi_j$: The initial state probabilities.
*   $\max$: The operation selecting the most probable path to the current node.

## 3. Python Syntax Expression
*(Abstract recursive step)*
```python
import numpy as np

def viterbi_step(V_prev: np.ndarray, transition_matrix: np.ndarray, emission_probs: np.ndarray) -> tuple:
    \"\"\"
    Computes one time-step of the Viterbi algorithm.
    V_prev: Array of probabilities of the best paths reaching each state at t-1.
    \"\"\"
    num_states = len(V_prev)
    V_curr = np.zeros(num_states)
    Ptr_curr = np.zeros(num_states, dtype=int)

    for j in range(num_states):
        # Calculate transition * previous path probabilities
        path_probs = transition_matrix[:, j] * V_prev

        # Find the max and its index
        best_prev_state = np.argmax(path_probs)
        best_prob = path_probs[best_prev_state]

        # Multiply by emission probability
        V_curr[j] = best_prob * emission_probs[j]
        Ptr_curr[j] = best_prev_state

    return V_curr, Ptr_curr
```

## 4. WebAssembly (WAT) Expression
```wat
(func $viterbi_max_prob (param $path_probs_ptr i32) (param $len i32) (result f64 i32)
  (local $max_val f64)
  (local $max_idx i32)
  (local $i i32)

  (local.set $max_val (f64.const -1.0))
  (local.set $max_idx (i32.const 0))
  (local.set $i (i32.const 0))

  (loop $loop
    local.get $path_probs_ptr
    f64.load
    local.tee $current_val

    local.get $max_val
    f64.gt
    (if
      (then
        local.get $current_val
        local.set $max_val
        local.get $i
        local.set $max_idx
      )
    )

    ;; Increment pointer and index
    ...
    (br_if $loop (i32.lt_s (local.get $i) (local.get $len)))
  )

  ;; Return max value and its index
  local.get $max_val
  local.get $max_idx
)
```

## 5. Codonic Expression
Based on the Virtual Layer machine learning architecture:
**Chain**: `mu · lo` (17 bits)

**Explanation**:
The Viterbi decoder is structurally simple but extremely powerful, resolving to `mu` (Multiply probabilities) and `lo` (Logical Threshold / Max selection). In the Virtual OS Engine, Viterbi is utilized for branch execution tracing. Because modern CPUs utilize massive speculative branch predictors, the Virtual Layer uses Viterbi math across the instruction topology graph to "guess" the Hidden State of the user's software, allowing the Emulated Hardware to dynamically reconfigure gates before the software even asks for them.
