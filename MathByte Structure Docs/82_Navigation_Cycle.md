# Navigation Cycle (Observe -> Compare -> Select -> Commit)

## 1. Mathematical Formula
The navigation cycle is the fundamental unit of intentional operation. At each step $t$, the agent:

$$\text{Observe}: G_c^{(t)} = \Pi_{\text{essential}}(S^{(t)})$$
$$\text{Compare}: \vec{I}^{(t)} = G_* - G_c^{(t)}, \quad d^{(t)} = \text{CKA}(G_c^{(t)}, G_*)$$
$$\text{Select}: \mathcal{C}^{(t)} = \arg\min_{\mathcal{C} \in \text{Registry}} \|G_* - \Pi_{\mathcal{C}}(G_c^{(t)})\|$$
$$\text{Commit}: S^{(t+1)} = \mathcal{C}^{(t)}(S^{(t)})$$

The cycle terminates when $d^{(t)} \geq 1 - \epsilon$ (goal reached) or when no $\mathcal{C}$ reduces distance (stuck).

## 2. Notation
- $G_c^{(t)}$: Current geodesic at step $t$.
- $G_*$: Goal geodesic (held constant).
- $\vec{I}^{(t)}$: Intention vector at step $t$.
- $d^{(t)}$: CKA distance to goal.
- $\mathcal{C}$: Codon chain selected from the registry.
- $\Pi_{\mathcal{C}}$: Predicted geodesic after applying codon chain $\mathcal{C}$.

## 3. Python Syntax Expression
```python
from typing import Callable

class NavigationCycle:
    def __init__(self, registry: dict[str, Callable], goal,
                 tolerance: float = 0.999):
        self.registry = registry
        self.goal = goal
        self.tolerance = tolerance
        self._history: list[float] = []

    def run(self, system, max_steps: int = 1000) -> bool:
        for step in range(max_steps):
            state = observe(system)
            g_current = extract_geodesic(state)
            d = navigation_progress(g_current, self.goal.coordinates)
            self._history.append(d)
            if d >= self.tolerance:
                return True

            best_chain, best_d = None, d
            for name, chain_fn in self.registry.items():
                predicted_state = chain_fn(state, dry_run=True)
                predicted_g = extract_geodesic(predicted_state)
                predicted_d = navigation_progress(predicted_g, self.goal.coordinates)
                if predicted_d > best_d:
                    best_d = predicted_d
                    best_chain = chain_fn

            if best_chain is None:
                return False

            best_chain(system)
        return False

    @property
    def progress_history(self) -> list[float]:
        return list(self._history)
```

## 4. WebAssembly (WAT) Expression
```wat
(func $navigation_cycle
  (param $goal_ptr i32) (param $max_steps i32) (result i32)
  (local $step i32)
  (local $d f64)
  (local $best_chain i32)

  i32.const 0  local.set $step

  (block $done
    (loop $cycle
      local.get $step  local.get $max_steps  i32.ge_u  br_if $done

      call $observe_system
      call $extract_geodesic
      local.get $goal_ptr
      call $cka_distance
      local.tee $d
      f64.const 0.999
      f64.ge
      br_if $done

      call $select_best_chain
      local.tee $best_chain
      i32.const -1
      i32.eq
      br_if $done

      local.get $best_chain
      call $commit_chain

      local.get $step  i32.const 1  i32.add  local.set $step
      br $cycle
    )
  )
  local.get $d
  f64.const 0.999
  f64.ge
  i32.trunc_f64_u
)
```

## 5. Codonic Expression
**Chain**: `ob · cm · sl · cl` (32 bits)

**Explanation**:
The navigation cycle is the master codon chain from which all intentional operation derives. `ob` observes, `cm` compares, `sl` selects the best next chain, `cl` commits it. An agent operating a spreadsheet, a supply chain system, or a network socket runs the same `ob · cm · sl · cl` cycle regardless of the substrate. The substrate determines which chains are available in `sl`'s selection space. The cycle itself is substrate-neutral.
