# Process Spawn / Fork (fork / execve / CreateProcess)

## 1. Mathematical Formula
Fork creates a child process as a near-identical copy of the parent. Let $\mathcal{S}$ be the full process state:
$$\mathcal{S}_{\text{child}} = \mathcal{S}_{\text{parent}} \setminus \{\text{pid}, \text{fds}_{\text{CLOEXEC}}\}$$

In the parent, fork returns the child's PID $c > 0$. In the child, fork returns 0.

Exec replaces the current process image with a new program:
$$\text{exec}(\text{path}, \vec{\text{argv}}, \vec{\text{env}}) : \mathcal{S} \to \mathcal{S}_{\text{new}}$$

Spawn = fork + exec, the standard way to create a new, independent process.

## 2. Notation
- $\mathcal{S}$: Complete process state (memory, registers, fd table, signal handlers).
- $\text{pid}$: Process identifier.
- $\vec{\text{argv}}$: Argument vector for the new program.
- $\vec{\text{env}}$: Environment variable vector.
- CLOEXEC: File descriptors marked close-on-exec (not inherited).

## 3. Python Syntax Expression
```python
import subprocess
import os

def spawn(path: str, argv: list[str], env: dict = None) -> int:
    """
    Spawn a child process. Returns child PID.
    Equivalent to fork() + execve() at the OS level.
    """
    proc = subprocess.Popen(
        [path] + argv,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return proc.pid

def fork_and_exec(path: str, argv: list[str]) -> int:
    """Low-level POSIX fork+exec."""
    pid = os.fork()
    if pid == 0:
        # Child
        os.execv(path, [path] + argv)
        # execv does not return on success
        os._exit(1)
    # Parent: return child PID
    return pid
```

## 4. WebAssembly (WAT) Expression
```wat
;; WASM is single-process; spawn is a host import
(import "env" "proc_spawn"
  (func $proc_spawn
    (param $path_ptr i32) (param $path_len i32)
    (param $argv_ptr i32) (param $argc i32)
    (result i32)           ;; returns child PID or -1
  )
)

(func $do_spawn (param $path i32) (param $plen i32)
                (param $args i32) (param $nargs i32)
                (result i32)
  local.get $path
  local.get $plen
  local.get $args
  local.get $nargs
  call $proc_spawn
)
```

## 5. Codonic Expression
**Chain**: `sp · al · cl` (24 bits)

**Explanation**:
`sp` (Spawn) allocates a new process context (`al`) and initiates execution at the target program entry point (`cl`). In the VL multi-agent model, `sp` creates a new independent manifold cursor — a new agent — positioned at the entry coordinate of the spawned program. The parent agent retains its own cursor. The child's initial manifold state is a structural copy of the parent's at the moment of spawn, minus the CLOEXEC resources. This is how the VL scales to multi-agent operation: each agent is a cursor navigating the same manifold independently.
