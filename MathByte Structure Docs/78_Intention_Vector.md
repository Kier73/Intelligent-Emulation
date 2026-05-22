# Intention Vector

## 1. Mathematical Formula
An intention vector $\vec{I}$ is the directed difference between the current state geodesic $G_c$ and the goal geodesic $G_*$ in the computational manifold $\mathcal{M}$:
$$\vec{I} = G_* - G_c$$

It is not a destination. It is a **held gradient** -- a persistent directional pressure that exists for as long as the goal has not been reached:
$$\|\vec{I}\| = 0 \iff G_c = G_*$$

Navigation is the process of applying operations that reduce $\|\vec{I}\|$ monotonically:
$$\|G_{c}^{(t+1)} - G_*\| < \|G_{c}^{(t)} - G_*\|$$

## 2. Notation
- $G_c$: Current state geodesic -- the irreducible structural skeleton of the present system state.
- $G_*$: Goal geodesic -- the structural skeleton of the target state.
- $\vec{I}$: Intention vector -- the signed difference field between current and goal.
- $\|\vec{I}\|$: Magnitude of intention -- zero when goal is reached.
- $t$: Navigation step index.

## 3. Python Syntax Expression
```python
import numpy as np
from dataclasses import dataclass

@dataclass
class Geodesic:
    # Compressed structural skeleton of a system state.
    coordinates: np.ndarray   # manifold embedding of the state
    codon_chain: list[str]    # active codon sequence at this state
    depth: int                # structural depth (complexity measure)

def intention_vector(current: Geodesic, goal: Geodesic) -> np.ndarray:
    # Compute the intention vector as the difference in manifold embeddings.
    # Direction indicates which way to move. Magnitude indicates how far.
    return goal.coordinates - current.coordinates

def intention_magnitude(iv: np.ndarray) -> float:
    # Scalar measure of remaining distance to goal.
    return float(np.linalg.norm(iv))

def goal_reached(iv: np.ndarray, tolerance: float = 1e-6) -> bool:
    return intention_magnitude(iv) < tolerance

def intention_direction(iv: np.ndarray) -> np.ndarray:
    # Unit vector -- the pure direction of intention, stripped of magnitude.
    mag = intention_magnitude(iv)
    if mag < 1e-12:
        return np.zeros_like(iv)
    return iv / mag
```

## 4. WebAssembly (WAT) Expression
```wat
;; Intention vector as fixed-point difference of two state embeddings
;; Embeddings stored as i32 arrays at known memory offsets

(func $intention_magnitude (param $current_ptr i32) (param $goal_ptr i32)
                            (param $dims i32) (result f64)
  (local $i i32)
  (local $acc f64)
  (local $diff f64)
  f64.const 0.0
  local.set $acc
  i32.const 0
  local.set $i

  (block $done
    (loop $sum
      local.get $i
      local.get $dims
      i32.ge_u
      br_if $done

      local.get $goal_ptr
      local.get $i
      i32.const 4
      i32.mul
      i32.add
      f64.load
      local.get $current_ptr
      local.get $i
      i32.const 4
      i32.mul
      i32.add
      f64.load
      f64.sub
      local.tee $diff

      local.get $diff
      f64.mul
      local.get $acc
      f64.add
      local.set $acc

      local.get $i
      i32.const 1
      i32.add
      local.set $i
      br $sum
    )
  )
  local.get $acc
  f64.sqrt
)
```

## 5. Codonic Expression
**Chain**: `iv · dv · rd` (24 bits)

**Explanation**:
`iv` (Intention Vector) is computed by `rd`-reading both the current and goal geodesic coordinates and applying the difference operation `dv` (divergence/subtract) across the embedding space. The result is a signed coordinate vector in the manifold -- not a scalar distance but a directed field. Every navigation step begins by recomputing `iv`, making intention a **live quantity** that updates as the system state changes, not a static plan computed once at the start of the operation.
