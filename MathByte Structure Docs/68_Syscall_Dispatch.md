# Syscall Dispatch (INT 0x80 / SYSCALL / SVC)

## 1. Mathematical Formula
A syscall is a controlled transfer of execution from user space to kernel space. It is a function call across a privilege boundary:
$$\text{syscall}(n, \vec{a}) = K_n(\vec{a})$$

where $n$ is the syscall number, $\vec{a}$ is the argument vector, and $K_n$ is the kernel handler registered for $n$ in the syscall table $T$:
$$T: \mathbb{N} \to \text{KernelFunction}$$

## 2. Notation
- $n$: Syscall number (OS-defined index into $T$).
- $\vec{a}$: Argument vector (typically 6 registers: rdi, rsi, rdx, r10, r8, r9 on x86-64).
- $K_n$: Kernel handler function for syscall $n$.
- $T$: Syscall dispatch table.
- Return value: placed in rax (x86-64 convention); negative = errno.

## 3. Python Syntax Expression
```python
from typing import Callable

class SyscallTable:
    def __init__(self):
        self._table: dict[int, Callable] = {}

    def register(self, n: int, handler: Callable) -> None:
        self._table[n] = handler

    def dispatch(self, n: int, *args) -> int:
        """
        Execute syscall n with args. Returns result (negative = error).
        """
        if n not in self._table:
            return -38    # ENOSYS — function not implemented
        try:
            return self._table[n](*args)
        except PermissionError:
            return -1     # EPERM
        except FileNotFoundError:
            return -2     # ENOENT

# Example registrations
syscalls = SyscallTable()
syscalls.register(1,  lambda fd, buf, n: _do_write(fd, buf, n))   # SYS_write
syscalls.register(60, lambda code: _do_exit(code))                 # SYS_exit
```

## 4. WebAssembly (WAT) Expression
```wat
;; In WASM, syscalls are host imports — the boundary is import/export table

(import "env" "sys_write" (func $sys_write (param i32 i32 i32) (result i32)))
(import "env" "sys_exit"  (func $sys_exit  (param i32)))

(func $do_syscall (param $n i32) (param $a0 i32) (param $a1 i32) (param $a2 i32)
                  (result i32)
  ;; Dispatch table implemented via select chain (see 57_ALU_Multiplexer)
  ;; For 2-syscall example:
  local.get $n
  i32.const 1
  i32.eq
  if (result i32)
    local.get $a0
    local.get $a1
    local.get $a2
    call $sys_write
  else
    i32.const -38    ;; ENOSYS
  end
)
```

## 5. Codonic Expression
**Chain**: `sk · sl · cl` (24 bits)

**Explanation**:
`sk` (Syscall) is the privilege-crossing codon. It elevates the VL execution context to the kernel manifold layer, passes the argument vector, and uses `sl` to select the correct kernel handler from the dispatch table $T$. `cl` executes the handler as a standard procedure call at the elevated privilege level. The VL's syscall layer is the formal boundary between the emulated-machine manifold and the host-hardware manifold — the only point where the two coordinate systems must synchronise.
