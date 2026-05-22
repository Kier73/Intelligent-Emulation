# Atomic Compare-And-Swap (CAS / cmpxchg)

## 1. Mathematical Formula
CAS is an atomic read-modify-write that succeeds only if the current value matches an expected value:
$$\text{CAS}(p, e, v) = \begin{cases} (\text{true},\, M'[p]=v) & M[p] = e \\ (\text{false},\, M[p]\text{ unchanged}) & M[p] \neq e \end{cases}$$

Atomicity is the critical constraint: no other agent can observe $M[p]$ between the read and the write. This makes CAS the universal primitive for lock-free data structures.

## 2. Notation
- $p$: Memory address of the target word.
- $e$: Expected (old) value.
- $v$: Desired (new) value to write on success.
- $M, M'$: Memory state before and after CAS.
- Atomicity: The operation is indivisible with respect to all concurrent agents.

## 3. Python Syntax Expression
```python
import threading

class AtomicWord:
    def __init__(self, value: int = 0):
        self._value = value
        self._lock = threading.Lock()   # simulates hardware atomicity

    def load(self) -> int:
        with self._lock:
            return self._value

    def store(self, v: int) -> None:
        with self._lock:
            self._value = v

    def cas(self, expected: int, desired: int) -> tuple[bool, int]:
        """
        Returns (success, actual_value).
        On success: memory updated to desired.
        On failure: memory unchanged, actual value returned for retry.
        """
        with self._lock:
            actual = self._value
            if actual == expected:
                self._value = desired
                return True, desired
            return False, actual
```

## 4. WebAssembly (WAT) Expression
```wat
;; WASM threads proposal provides atomic operations

(func $cas_i32 (param $addr i32) (param $expected i32) (param $desired i32)
               (result i32)
  ;; i32.atomic.rmw.cmpxchg: atomically compare-and-swap
  ;; Returns the *old* value. Caller checks if old == expected to detect success.
  local.get $addr
  local.get $expected
  local.get $desired
  i32.atomic.rmw.cmpxchg
)
```

## 5. Codonic Expression
**Chain**: `rd · sl · wr` (atomic, 24 bits)

**Explanation**:
CAS in the VL is the `rd · sl · wr` chain executed as an indivisible transaction. `rd` loads the current value, `sl` tests it against the expected value and selects desired vs. unchanged, and `wr` commits the result. The VL serialises this triple at the address-level locking layer: no other codon chain can interleave with a CAS transaction on the same address. This is the foundation for all multi-agent coordination in the emulated machine — mutex, semaphore, and queue primitives all reduce to `rd · sl · wr` chains at their core.
