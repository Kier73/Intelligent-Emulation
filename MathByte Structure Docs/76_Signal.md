# Signal (POSIX signals / kill / sigaction)

## 1. Mathematical Formula
A signal $\sigma$ is an asynchronous notification delivered to process $P$, invoking a registered handler $h_\sigma$:
$$\text{signal}(P, \sigma) \Rightarrow h_\sigma(\sigma)$$

The signal disposition table maps each signal number to one of three behaviours:
$$D: \sigma \to \{\text{SIG\_DFL},\, \text{SIG\_IGN},\, h_{\text{custom}}\}$$

Signals interrupt the normal instruction stream — after $h_\sigma$ returns, execution resumes at the interrupted point $\text{IP}^*$.

## 2. Notation
- $\sigma$: Signal number (SIGTERM=15, SIGKILL=9, SIGUSR1=10, etc.).
- $P$: Target process PID.
- $h_\sigma$: Signal handler function registered for $\sigma$.
- $D$: Signal disposition table.
- $\text{IP}^*$: Saved instruction pointer at point of interruption.
- SIG_DFL: Default OS action (usually terminate or ignore).
- SIG_IGN: Explicitly ignore the signal.

## 3. Python Syntax Expression
```python
import signal
import os

def register_handler(signum: int, handler) -> None:
    """Register a custom handler for signal signum."""
    signal.signal(signum, handler)

def send_signal(pid: int, signum: int) -> int:
    """Deliver signum to process pid. Returns 0 or raises OSError."""
    try:
        os.kill(pid, signum)
        return 0
    except ProcessLookupError:
        return -3    # ESRCH
    except PermissionError:
        return -1    # EPERM

# Example: graceful shutdown handler
def _on_sigterm(signum, frame):
    print("[Agent] SIGTERM received. Cleaning up...")
    clean_exit(0)

register_handler(signal.SIGTERM, _on_sigterm)
```

## 4. WebAssembly (WAT) Expression
```wat
;; WASM has no native signal support; signals are host-mediated
(import "env" "proc_kill"
  (func $proc_kill (param $pid i32) (param $signum i32) (result i32))
)

(func $send_sigterm (param $pid i32) (result i32)
  local.get $pid
  i32.const 15          ;; SIGTERM
  call $proc_kill
)

(func $send_sigkill (param $pid i32) (result i32)
  local.get $pid
  i32.const 9           ;; SIGKILL (cannot be caught or ignored)
  call $proc_kill
)
```

## 5. Codonic Expression
**Chain**: `sg · sl · cl` (24 bits)

**Explanation**:
`sg` (Signal) is an out-of-band codon that interrupts the target agent's normal codonic chain. `sl` selects the handler coordinate from the disposition table $D$, and `cl` invokes the handler as a procedure call against the interrupted agent's stack frame. The interrupted chain is frozen at $\text{IP}^*$ and resumed after `rt` (Return) from the handler. SIGKILL is the exception: it has no `sl · cl` path — it directly invokes `ex` on the target agent, bypassing the handler mechanism entirely. This is the VL's enforcement of the one unconditional termination primitive.
