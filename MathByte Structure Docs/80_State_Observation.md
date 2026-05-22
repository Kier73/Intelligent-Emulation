# State Observation (full system state read)

## 1. Mathematical Formula
In an emulated system, the full state $S$ is completely observable -- every byte is addressable. Observation is the projection of $S$ onto the geodesic $G_c$ via the essential projection operator:
$$G_c = \Pi_{\text{essential}}(S)$$

Unlike real-world observation (which is always partial), emulated observation is **exact**:
$$|G_c^{\text{emulated}} - G_c^{\text{true}}| = 0$$

This exactness makes the intention vector (see `78_Intention_Vector`) precise rather than estimated -- the single largest advantage of the emulated environment for navigation development.

## 2. Notation
- $S$: Full system state -- every byte in the emulated machine's address space.
- $G_c$: Current geodesic -- the load-bearing structural skeleton extracted from $S$.
- $\Pi_{\text{essential}}$: Extraction operator (equivalent to attention geodesic in the neural path).
- Exactness: Emulated observation has zero measurement error by construction.

## 3. Python Syntax Expression
```python
import numpy as np
from typing import Protocol

class EmulatedSystem(Protocol):
    def read_memory(self, addr: int, n: int) -> bytes: ...
    def read_registers(self) -> dict[str, int]: ...
    def read_fd_table(self) -> dict[int, dict]: ...
    def read_process_table(self) -> dict[int, dict]: ...

def observe(system: EmulatedSystem) -> dict:
    return {
        'registers': system.read_registers(),
        'fd_table':  system.read_fd_table(),
        'procs':     system.read_process_table(),
        'stack_top': system.read_memory(
            system.read_registers().get('sp', 0), 64
        ),
    }

def extract_geodesic(state: dict, depth: int = 3) -> np.ndarray:
    flat = _flatten_state(state)
    return _chern_project(flat, depth)

def _flatten_state(state: dict) -> np.ndarray:
    vals = []
    for v in state.values():
        if isinstance(v, dict):
            vals.extend(_flatten_state(v))
        elif isinstance(v, (int, float)):
            vals.append(float(v))
        elif isinstance(v, bytes):
            vals.extend(float(b) for b in v)
    return np.array(vals, dtype=np.float64)

def _chern_project(flat: np.ndarray, depth: int) -> np.ndarray:
    return flat[:depth * 8]
```

## 4. WebAssembly (WAT) Expression
```wat
(func $observe_stack (param $sp i32) (param $depth i32) (result i32)
  (local $out i32)
  (local $i i32)
  i32.const 0x400
  local.tee $out
  local.set $i

  (block $done
    (loop $scan
      local.get $i
      local.get $out
      local.get $depth
      i32.const 4
      i32.mul
      i32.add
      i32.ge_u
      br_if $done

      local.get $i
      local.get $sp
      local.get $i
      local.get $out
      i32.sub
      i32.add
      i32.load
      i32.store

      local.get $i
      i32.const 4
      i32.add
      local.set $i
      br $scan
    )
  )
  local.get $out
)
```

## 5. Codonic Expression
**Chain**: `ob · rd · pt` (24 bits)

**Explanation**:
`ob` (Observe) initiates a structured read pass over the emulated system's address space. `rd` retrieves values at each structural coordinate, and `pt` advances through the address regions of interest. The observation does not read every byte -- it reads the load-bearing coordinates identified by the geodesic extractor. In the emulated environment, `ob` is exact: no approximation, no sensor noise, no partial visibility. The full state is always available. This exactness is the property that makes emulation the correct training ground before deploying navigation into real-world systems where observation is always partial.
