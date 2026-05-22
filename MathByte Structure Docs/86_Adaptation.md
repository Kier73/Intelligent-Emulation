# Adaptation (Goal Update Under Live Operation)

## 1. Mathematical Formula
Adaptation is the operation of replacing the current goal geodesic $G_*$ with a new one $G_{*}'$ while the navigation cycle is running, without interrupting or restarting the cycle:
$$G_* \leftarrow G_{*}' \quad \text{while} \quad \text{cycle running}$$

The new intention vector is immediately:
$$\vec{I}' = G_{*}' - G_c^{(t)}$$

Adaptation is **not retraining**. The navigation mechanism itself does not change. Only the goal coordinate changes.

The stability condition for adaptation:
$$\text{rank}(G_{*}') \leq k \quad (\text{goal is within the registry's span})$$

## 2. Notation
- $G_*$: Current goal geodesic.
- $G_{*}'$: New goal geodesic (after adaptation).
- $k$: Registry complexity budget.
- $\vec{I}'$: Updated intention vector after goal change.
- Stability: The new goal must be expressible in the current registry's span.

## 3. Python Syntax Expression
```python
import threading

class AdaptiveNavigator:
    def __init__(self, registry: dict):
        self.registry = registry
        self._goal_lock = threading.Lock()
        self._current_goal = None
        self._running = False
        self._steps = 0

    def set_goal(self, goal) -> None:
        with self._goal_lock:
            self._current_goal = goal

    def _get_goal(self):
        with self._goal_lock:
            return self._current_goal

    def run(self, system, max_steps: int = 10000) -> None:
        self._running = True
        for _ in range(max_steps):
            if not self._running:
                break
            goal = self._get_goal()
            if goal is None:
                continue

            state     = observe(system)
            g_current = extract_geodesic(state)
            d         = navigation_progress(g_current, goal.coordinates)

            if d >= 0.999:
                self._current_goal = None
                continue

            best_chain = self._select(g_current, goal)
            if best_chain:
                best_chain(system)
            self._steps += 1

    def stop(self) -> None:
        self._running = False

    def _select(self, g_current, goal):
        best, best_d = None, navigation_progress(g_current, goal.coordinates)
        for fn in self.registry.values():
            predicted = extract_geodesic(fn({'state': g_current}, dry_run=True))
            d = navigation_progress(predicted, goal.coordinates)
            if d > best_d:
                best_d, best = d, fn
        return best
```

## 4. WebAssembly (WAT) Expression
```wat
(global $goal_ptr (mut i32) (i32.const 0))

(func $set_goal (param $new_goal_ptr i32)
  local.get $new_goal_ptr
  global.set $goal_ptr
)

(func $get_current_goal (result i32)
  global.get $goal_ptr
)
```

## 5. Codonic Expression
**Chain**: `ap · iv · gd` (24 bits)

**Explanation**:
`ap` (Adapt) replaces the goal coordinate in the intention vector computation. `iv` immediately recomputes the intention vector from the new goal geodesic `gd`. Because the navigation mechanism is goal-independent -- it only follows the intention vector, not the specific goal -- adaptation is instantaneous at the structural level. There is no retraining, no recompilation, no restart. The cycle was already running. The target simply moved. This is the architectural property that allows a single agent to operate a spreadsheet, then a supply chain interface, then a communication platform, without reconfiguration.
