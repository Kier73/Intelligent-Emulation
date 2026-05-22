# Process Exit (exit / _exit / ExitProcess)

## 1. Mathematical Formula
Exit terminates the calling process, releasing all resources and delivering a status code $c$ to the parent:
$$\text{exit}(c) : \mathcal{S} \to \emptyset$$

The status code is an 8-bit value conveyed through the wait mechanism:
$$c \in \{0, 1, \dots, 255\}$$

Convention: $c = 0$ signals success; $c > 0$ signals failure (specific values are program-defined).

Exit is the only operation that is truly irreversible in process semantics — there is no "return" from exit.

## 2. Notation
- $c$: Exit status code.
- $\mathcal{S}$: Process state.
- $\emptyset$: Empty state — all resources released.
- Parent: Receives $c$ via `wait()` / `waitpid()`.

## 3. Python Syntax Expression
```python
import os
import atexit

_exit_handlers: list = []

def register_exit_handler(fn) -> None:
    """Register a function to run at clean exit (like atexit)."""
    _exit_handlers.append(fn)

def clean_exit(code: int = 0) -> None:
    """
    Run all registered handlers, flush stdio, then exit.
    Equivalent to C's exit() — handlers fire in LIFO order.
    """
    for handler in reversed(_exit_handlers):
        try:
            handler()
        except Exception:
            pass
    os._exit(code)

def fast_exit(code: int = 0) -> None:
    """
    Immediate exit — no handlers, no flushing.
    Equivalent to C's _exit() / POSIX _Exit().
    """
    os._exit(code)
```

## 4. WebAssembly (WAT) Expression
```wat
(import "wasi_snapshot_preview1" "proc_exit"
  (func $wasi_proc_exit (param $code i32))
)

(func $exit_success
  i32.const 0
  call $wasi_proc_exit
)

(func $exit_failure (param $code i32)
  local.get $code
  call $wasi_proc_exit
)
```

## 5. Codonic Expression
**Chain**: `ex` (8 bits)

**Explanation**:
`ex` (Exit) is a terminal codon — it has no successor in the codonic chain. In the VL manifold, `ex` dissolves the agent's cursor, releasing all coordinates it held (memory, fd addresses, locks) back to the allocable pool. The exit code $c$ is deposited at the parent's `wt` (Wait) rendezvous coordinate before dissolution. `ex` is the only VL operation that permanently removes a cursor from the manifold. All other operations, including `fr` and `cx`, release coordinates without removing the agent itself.
