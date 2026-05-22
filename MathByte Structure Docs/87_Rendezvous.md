# Rendezvous (multi-agent goal sharing)

## 1. Mathematical Formula
A rendezvous is a shared manifold coordinate $R$ at which two or more agents synchronise their goal geodesics:
$$R = G_{*}^{(1)} \cap G_{*}^{(2)} \cap \cdots \cap G_{*}^{(n)}$$

The intersection $R$ is the **common structural commitment** -- the set of relations all agents agree must hold. Each agent may pursue $R$ through a different trajectory in the manifold.

Rendezvous is complete when all agents have reached $R$:
$$\forall i: \text{CKA}(G_c^{(i)}, R) \geq 1 - \epsilon$$

## 2. Notation
- $R$: Rendezvous coordinate -- the shared goal intersection.
- $G_{*}^{(i)}$: Goal geodesic of agent $i$.
- $G_c^{(i)}$: Current geodesic of agent $i$.
- $n$: Number of participating agents.
- Intersection: Only the commonly required relations are committed.

## 3. Python Syntax Expression
```python
import threading
import numpy as np

class Rendezvous:
    def __init__(self, goal, agent_ids: list[str]):
        self.goal = goal
        self._arrivals: dict[str, bool] = {aid: False for aid in agent_ids}
        self._lock = threading.Lock()
        self._complete = threading.Event()

    def report_arrival(self, agent_id: str, geodesic: np.ndarray,
                       tolerance: float = 0.999) -> bool:
        d = navigation_progress(geodesic, self.goal.coordinates)
        with self._lock:
            if d >= tolerance:
                self._arrivals[agent_id] = True
            if all(self._arrivals.values()):
                self._complete.set()
                return True
        return False

    def wait(self, timeout: float = None) -> bool:
        return self._complete.wait(timeout=timeout)

    def status(self) -> dict[str, bool]:
        with self._lock:
            return dict(self._arrivals)
```

## 4. WebAssembly (WAT) Expression
```wat
(memory (import "env" "shared") 1 shared)

(func $rendezvous_arrive (param $counter_addr i32) (result i32)
  local.get $counter_addr
  i32.const -1
  i32.atomic.rmw.add
  i32.const 1
  i32.eq
)

(func $rendezvous_wait (param $counter_addr i32)
  (block $done
    (loop $poll
      local.get $counter_addr
      i32.atomic.load
      i32.const 0
      i32.eq
      br_if $done
      br $poll
    )
  )
)
```

## 5. Codonic Expression
**Chain**: `wt · cm · sg` (24 bits)

**Explanation**:
Rendezvous uses `wt` (Wait) extended from `75_Process_Wait` -- but here the wait coordinate is a **shared goal coordinate** rather than a process PID. `cm` evaluates each arriving agent's geodesic against the rendezvous coordinate. `sg` (Signal) fires when all agents have arrived, unblocking any process waiting on completion. The rendezvous is the multi-agent generalisation of `wt · rd` from process synchronisation -- the same structural pattern, scaled from two processes to $n$ agents navigating toward a common structural commitment through independent paths on the manifold.
