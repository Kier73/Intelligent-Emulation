# GShare Branch Predictor

## 1. Mathematical Formula
GShare is a two-level correlating branch predictor. It improves upon the bimodal predictor by factoring in the global history of recently executed branches. The index into the predictor table is computed by XOR-ing the program counter (PC) with the Global History Register (GHR).
$$\text{Index} = \text{PC} \oplus \text{GHR}$$

The state update and prediction logic at that index is identical to the saturating counter logic of the Bimodal Predictor:
$$S_{t+1}[\text{Index}] = \max(0, \min(3, S_t[\text{Index}] + T_t))$$

## 2. Notation
*   $\text{PC}$: The memory address (Program Counter) of the branch instruction.
*   $\text{GHR}$: A shift register storing the taken/not-taken history of the last $N$ branches.
*   $\oplus$: Bitwise XOR operation.
*   $S[\text{Index}]$: The 2-bit state at the computed table index.
*   $T_t$: Ground truth outcome of the branch.

## 3. Python Syntax Expression
```python
class GSharePredictor:
    def __init__(self, history_bits=10, table_size=1024):
        self.history_mask = (1 << history_bits) - 1
        self.ghr = 0
        self.table = [2] * table_size
        self.table_size = table_size

    def _get_index(self, pc: int) -> int:
        # Index = (PC ^ GHR) % TableSize
        return (pc ^ self.ghr) % self.table_size

    def predict(self, pc: int) -> bool:
        return self.table[self._get_index(pc)] >= 2

    def update(self, pc: int, taken: bool):
        index = self._get_index(pc)
        change = 1 if taken else -1

        # Update saturating counter
        self.table[index] = max(0, min(3, self.table[index] + change))

        # Shift GHR and insert new outcome
        self.ghr = ((self.ghr << 1) | int(taken)) & self.history_mask
```

## 4. WebAssembly (WAT) Expression
```wat
(func $gshare_index (param $pc i32) (param $ghr i32) (param $mask i32) (result i32)
  ;; index = (pc ^ ghr) & mask
  local.get $pc
  local.get $ghr
  i32.xor
  local.get $mask
  i32.and
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `sl · xa · mm3` (27 bits)

**Explanation**:
The GShare chain represents a fundamental leap in complexity over Bimodal (`sl · xa · mo`). `sl` shifts the global history, `xa` XOR-mixes it with the current coordinate/PC, but the prediction relies on an `mm3` (Matrix Multiply) state transition rather than a simple modulo saturation. This codonic chain indicates that the Virtual Layer treats global history correlation geometrically, as a matrix projection spanning multiple prior temporal dimensions.
