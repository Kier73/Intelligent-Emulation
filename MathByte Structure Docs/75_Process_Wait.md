# Process Wait (wait / waitpid)

## 1. Mathematical Formula
Wait blocks the calling process until a child process with PID $c$ terminates, then collects its exit status:
$$\text{wait}(c) \to (c, s)$$

where $s$ is the raw wait-status word encoding exit code, signal number, or stop cause:
$$s = \begin{cases} c_{\text{exit}} \ll 8 & \text{normal exit} \\ \text{signum} & \text{killed by signal} \\ (\text{signum} \ll 8) | 0x7f & \text{stopped} \end{cases}$$

WNOHANG flag makes wait non-blocking: returns $(0, 0)$ immediately if no child has exited.

## 2. Notation
- $c$: Child PID to wait for (-1 = any child).
- $s$: Raw status word.
- WNOHANG: Flag — do not block if no child has exited.
- $c_{\text{exit}}$: 8-bit exit code from `exit(c_exit)`.

## 3. Python Syntax Expression
```python
import os

def wait_child(pid: int = -1, flags: int = 0) -> tuple[int, int]:
    """
    Wait for child pid (-1 = any). Returns (pid, exit_code).
    flags=os.WNOHANG for non-blocking poll.
    """
    try:
        child_pid, status = os.waitpid(pid, flags)
    except ChildProcessError:
        return -1, -1

    if child_pid == 0:
        return 0, 0     # WNOHANG and no child exited yet

    if os.WIFEXITED(status):
        return child_pid, os.WEXITSTATUS(status)
    if os.WIFSIGNALED(status):
        return child_pid, -os.WTERMSIG(status)
    return child_pid, status
```

## 4. WebAssembly (WAT) Expression
```wat
;; Wait is a host syscall (WASM has no native process management)
(import "env" "proc_wait"
  (func $proc_wait
    (param $pid i32)
    (param $flags i32)
    (param $status_out i32)   ;; pointer to write status word
    (result i32)              ;; child pid or -1
  )
)

(func $wait_any (result i32 i32)
  (local $status i32)
  i32.const -1              ;; any child
  i32.const 0               ;; blocking
  i32.const 0x300           ;; scratch address for status
  call $proc_wait
  i32.const 0x300
  i32.load                  ;; load status word
)
```

## 5. Codonic Expression
**Chain**: `wt · rd` (16 bits)

**Explanation**:
`wt` (Wait) suspends the calling agent's manifold cursor at a rendezvous coordinate owned by the target child process. When the child executes `ex`, it deposits its exit status at that rendezvous coordinate. `rd` then reads the deposited value and unblocks the waiting agent. The VL rendezvous coordinate is a shared manifold address — the first structural mechanism in this registry that requires two agents to coordinate on a single coordinate simultaneously. It is the foundation of the parent-child synchronisation model.
