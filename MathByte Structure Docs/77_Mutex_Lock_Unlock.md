# Mutex Lock / Unlock (pthread_mutex / CRITICAL_SECTION)

## 1. Mathematical Formula
A mutex $m$ has state $\in \{\text{FREE}, \text{HELD}\}$ and an owner field. Lock and unlock are:

**Lock**: Atomically transition from FREE to HELD, recording the caller as owner.
$$\text{lock}(m) : m.\text{state} = \text{FREE} \to m.\text{state} = \text{HELD},\; m.\text{owner} = \text{self}$$

If $m.\text{state} = \text{HELD}$, the caller blocks until the current owner releases.

**Unlock**: Transition HELD → FREE and wake one waiting agent.
$$\text{unlock}(m) : m.\text{state} = \text{HELD},\; m.\text{owner} = \text{self} \to m.\text{state} = \text{FREE}$$

Ownership invariant: only the locking agent may unlock. Violation is undefined behaviour.

## 2. Notation
- $m$: Mutex object (state + owner + wait queue).
- $\text{self}$: Current agent / thread identifier.
- FREE / HELD: Binary mutex state.
- Wait queue: Ordered set of agents blocked on $m$.

## 3. Python Syntax Expression
```python
import threading

class Mutex:
    def __init__(self):
        self._lock = threading.Lock()
        self._owner = None

    def lock(self) -> None:
        """Block until mutex is acquired. Records owner."""
        self._lock.acquire()
        self._owner = threading.current_thread().ident

    def unlock(self) -> None:
        """Release mutex. Only the owning thread may call this."""
        if self._owner != threading.current_thread().ident:
            raise RuntimeError("Unlock by non-owner")
        self._owner = None
        self._lock.release()

    def try_lock(self) -> bool:
        """Non-blocking acquire. Returns True on success."""
        acquired = self._lock.acquire(blocking=False)
        if acquired:
            self._owner = threading.current_thread().ident
        return acquired

    def __enter__(self): self.lock(); return self
    def __exit__(self, *_): self.unlock()
```

## 4. WebAssembly (WAT) Expression
```wat
;; Mutex implemented via atomic CAS on a shared memory word
;; 0 = FREE, 1 = HELD
(memory (import "env" "shared_mem") 1 shared)

(func $mutex_lock (param $addr i32)
  (block $acquired
    (loop $spin
      ;; CAS(addr, 0 -> 1): if addr==0, set to 1 and return
      local.get $addr
      i32.const 0          ;; expected: FREE
      i32.const 1          ;; desired:  HELD
      i32.atomic.rmw.cmpxchg
      i32.const 0
      i32.eq
      br_if $acquired      ;; CAS succeeded — lock acquired
      ;; CAS failed — spin (production: use memory.atomic.wait32)
      br $spin
    )
  )
)

(func $mutex_unlock (param $addr i32)
  local.get $addr
  i32.const 0
  i32.atomic.store         ;; atomically write FREE
)
```

## 5. Codonic Expression
**Chain**: `lk · rd · sl · wr` (32 bits)

**Explanation**:
`lk` (Lock) wraps the `rd · sl · wr` CAS chain (see `67_Atomic_Compare_And_Swap`) with the additional semantics of ownership recording and wait-queue management. The VL mutex is a special manifold coordinate that carries three sub-fields: state bit, owner id, and wait-list address. `lk` atomically tests the state bit (via CAS) and, if the mutex is already HELD, suspends the agent's cursor at the wait-list address — structurally equivalent to `wt` on that coordinate. Unlock (`lk` applied in the inverse direction) releases the state bit and resumes the first cursor in the wait list.
