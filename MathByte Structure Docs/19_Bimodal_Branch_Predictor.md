# Bimodal Branch Predictor

## 1. Mathematical Formula
A bimodal branch predictor utilizes a microarchitectural state machine (often a 2-bit saturating counter) to predict whether a conditional jump will be taken based on its historical behavior.
The state $S$ (where $S \in \{0, 1, 2, 3\}$) updates based on the actual branch outcome $T \in \{1, -1\}$:
$$S_{t+1} = \max(0, \min(3, S_t + T_t))$$

The prediction $P_{t+1}$ is then simply a threshold check:
$$P_{t+1} = \begin{cases} \text{Taken} & \text{if } S_{t+1} \ge 2 \\ \text{Not Taken} & \text{if } S_{t+1} < 2 \end{cases}$$

## 2. Notation
*   $S_t$: State of the saturating counter at time $t$ (0=Strongly Not Taken, 3=Strongly Taken).
*   $T_t$: Ground truth branch outcome (1 for Taken, -1 for Not Taken).
*   $\max, \min$: Clamping boundaries to saturate the counter at 0 or 3.

## 3. Python Syntax Expression
```python
class BimodalPredictor:
    def __init__(self, table_size=1024):
        # Initialize table of 2-bit counters (states 0 to 3), starting weakly taken (2)
        self.table = [2] * table_size

    def predict(self, pc: int) -> bool:
        index = pc % len(self.table)
        return self.table[index] >= 2

    def update(self, pc: int, taken: bool):
        index = pc % len(self.table)
        change = 1 if taken else -1
        # Saturating math: max(0, min(3, S + change))
        self.table[index] = max(0, min(3, self.table[index] + change))
```

## 4. WebAssembly (WAT) Expression
```wat
(func $update_counter (param $state i32) (param $taken i32) (result i32)
  ;; Converts taken (0 or 1) to (-1 or 1)
  ;; change = (taken * 2) - 1
  local.get $taken
  i32.const 2
  i32.mul
  i32.const 1
  i32.sub
  local.tee $change

  ;; state + change
  local.get $state
  i32.add

  ;; saturate to [0, 3]
  i32.const 0
  call $math.max_i32
  i32.const 3
  call $math.min_i32
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `sl · xa · mo` (27 bits)

**Explanation**:
This represents the state machine advance. `sl` (Shift Left) is the universal history-advance primitive for microarchitectural states. `xa` (XOR) mixes the history bits into the new state address, and `mo` (Modulo) saturates the counter within the finite $S \in \{0, 1, 2, 3\}$ bounds.

Crucially, the registry identifies an isomorphism: **The Bimodal predictor is structurally isomorphic to the ARMA state loop.** Both are `sl · xa · (accumulate)` chains, proving that time-series analysis and CPU branch prediction are geometrically identical functions acting on different finite spaces.
