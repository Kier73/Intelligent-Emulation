# Conway's Game of Life (Cellular Automata)

## 1. Mathematical Formula
Conway's Game of Life is a zero-player game consisting of a 2D grid of cells, each in one of two states: alive (1) or dead (0). The state of the board evolves in discrete time steps based on the number of live neighbors $N(x, y)$ out of the 8 surrounding cells.
The state $S_{t+1}(x,y)$ is defined by a boolean constraint formula:
$$S_{t+1}(x,y) = \begin{cases}
1 & \text{if } S_t = 1 \text{ and } N \in \{2, 3\} \\
1 & \text{if } S_t = 0 \text{ and } N = 3 \\
0 & \text{otherwise}
\end{cases}$$

## 2. Notation
*   $S_t(x,y)$: The state of the cell at $(x,y)$ at time $t$.
*   $N$: The sum of the 8 neighboring cells.
*   $\{2, 3\}$: The survival thresholds.

## 3. Python Syntax Expression
*(Vectorized convolution implementation for performance)*
```python
import numpy as np

def game_of_life_step(grid: np.ndarray) -> np.ndarray:
    \"\"\"
    Evolves a 2D binary grid by one step.
    \"\"\"
    # Calculate neighbors using spatial shifts
    neighbors = (
        np.roll(grid, 1, 0) + np.roll(grid, -1, 0) +
        np.roll(grid, 1, 1) + np.roll(grid, -1, 1) +
        np.roll(np.roll(grid, 1, 0), 1, 1) +
        np.roll(np.roll(grid, -1, 0), -1, 1) +
        np.roll(np.roll(grid, 1, 0), -1, 1) +
        np.roll(np.roll(grid, -1, 0), 1, 1)
    )

    # Apply rules
    new_grid = np.zeros_like(grid)

    # Rule 1 & 2: Survival
    new_grid[(grid == 1) & ((neighbors == 2) | (neighbors == 3))] = 1

    # Rule 3: Birth
    new_grid[(grid == 0) & (neighbors == 3)] = 1

    return new_grid
```

## 4. WebAssembly (WAT) Expression
*(Logic rule evaluation)*
```wat
(func $gol_rule (param $state i32) (param $neighbors i32) (result i32)
  ;; Birth: state == 0 AND neighbors == 3 -> 1
  local.get $state
  i32.eqz
  local.get $neighbors
  i32.const 3
  i32.eq
  i32.and
  (if (result i32)
    (then i32.const 1 return)
  )

  ;; Survival: state == 1 AND (neighbors == 2 OR neighbors == 3) -> 1
  local.get $state
  local.get $neighbors
  i32.const 2
  i32.eq
  local.get $neighbors
  i32.const 3
  i32.eq
  i32.or
  i32.and
  (if (result i32)
    (then i32.const 1 return)
  )

  ;; Death: -> 0
  i32.const 0
)
```

## 5. Codonic Expression
Based on the Virtual Layer topological logic:
**Chain**: `pc · lo · sl` (27 bits)

**Explanation**:
Cellular Automata is structurally identical to hardware synthesis. The Virtual OS maps Life using `pc` (Population Count to sum neighbors efficiently using SWAR trees), `lo` (Logical threshold bounds), and `sl` (Select/MUX the output state). In the Emulated FPGA architecture, Conway's rules aren't just a game; they are exactly how physical logic gates (NAND/NOR) are simulated when generating new codonic instruction sets, treating computation itself as an evolving geometry.
