# Loop (structured iteration)

## 1. Mathematical Formula
A loop executes a body $B$ while a predicate $\phi$ holds. The semantics are the least fixed point:
$$\text{loop}(\phi, B) = \mu X.\; (\phi \Rightarrow B; X) \cup (\lnot\phi \Rightarrow \text{skip})$$

For a counted loop executing exactly $k$ iterations, the state after completion is $B^k(s_0)$ — $B$ composed with itself $k$ times applied to the initial state $s_0$.

The VL computes $B^k$ via binary exponentiation in $O(\log k)$ compositions (see `anf_power` in `vl_simchip_bgpt.py`).

## 2. Notation
- $\phi$: Loop continuation predicate.
- $B$: Loop body (a state transformation).
- $s_0$: Initial state entering the loop.
- $B^k$: $k$-fold composition of $B$.
- $\mu X$: Least fixed-point operator.

## 3. Python Syntax Expression
```python
from typing import Callable, TypeVar
S = TypeVar('S')

def loop_run(state: S, body: Callable[[S], S], predicate: Callable[[S], bool]) -> S:
    """Standard while-loop abstracted over state."""
    while predicate(state):
        state = body(state)
    return state

def loop_power(state: S, body: Callable[[S], S], k: int) -> S:
    """
    Counted loop via binary exponentiation. O(log k) body compositions.
    Equivalent to running body exactly k times.
    """
    result = state
    base_fn = body
    while k > 0:
        if k & 1:
            result = base_fn(result)
        base_fn = lambda s, f=base_fn: f(f(s))
        k >>= 1
    return result
```

## 4. WebAssembly (WAT) Expression
```wat
(func $counted_loop (param $n i32) (result i32)
  (local $i i32)
  (local $acc i32)
  i32.const 0
  local.set $i
  i32.const 0
  local.set $acc

  (block $exit
    (loop $top
      local.get $i
      local.get $n
      i32.ge_u
      br_if $exit         ;; exit when i >= n

      ;; body: acc += i
      local.get $acc
      local.get $i
      i32.add
      local.set $acc

      local.get $i
      i32.const 1
      i32.add
      local.set $i
      br $top
    )
  )
  local.get $acc
)
```

## 5. Codonic Expression
**Chain**: `lp · br · sl · jp` (32 bits)

**Explanation**:
The loop codon chain `lp · br · sl · jp` encodes the full iteration structure: `lp` initialises the loop cursor, `br · sl` evaluates the predicate and selects continue/exit as a MUX (branch-free), and `jp` returns control to the loop head. For counted loops with known $k$, the VL collapses this chain to the `anf_power` path — binary lifting the body transformation to reach $B^k$ in $O(\log k)$ manifold steps, bypassing per-iteration execution entirely.
