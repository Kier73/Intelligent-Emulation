# File Open (open / openat)

## 1. Mathematical Formula
Opening a file creates a file descriptor $fd$ — an integer handle that maps to a kernel file-description object:
$$fd = \text{open}(\text{path}, \text{flags}, \text{mode})$$

The kernel maintains a file descriptor table $\mathcal{D}$ per process:
$$\mathcal{D}: \text{fd} \to (\text{inode}, \text{offset}, \text{flags})$$

$fd$ is the smallest non-negative integer not currently in $\mathcal{D}$.

## 2. Notation
- $\text{path}$: Null-terminated byte string naming the file.
- $\text{flags}$: Bitmask — O_RDONLY=0, O_WRONLY=1, O_RDWR=2, O_CREAT=64, O_TRUNC=512.
- $\text{mode}$: Permission bits (used only when O_CREAT is set).
- $fd$: Returned file descriptor (≥0) or negative errno on failure.
- $\text{inode}$: Kernel-internal file identity node.

## 3. Python Syntax Expression
```python
import os

O_RDONLY = 0
O_WRONLY = 1
O_RDWR   = 2
O_CREAT  = 64
O_TRUNC  = 512

class FileDescriptorTable:
    def __init__(self):
        self._table: dict[int, dict] = {
            0: {'path': '<stdin>',  'offset': 0, 'flags': O_RDONLY},
            1: {'path': '<stdout>', 'offset': 0, 'flags': O_WRONLY},
            2: {'path': '<stderr>', 'offset': 0, 'flags': O_WRONLY},
        }

    def open(self, path: str, flags: int = O_RDONLY, mode: int = 0o644) -> int:
        fd = max(self._table.keys()) + 1
        # Validate path exists if not creating
        if not (flags & O_CREAT) and not os.path.exists(path):
            return -2   # ENOENT
        self._table[fd] = {'path': path, 'offset': 0, 'flags': flags}
        return fd

    def get(self, fd: int) -> dict:
        if fd not in self._table:
            raise OSError(f"Bad file descriptor: {fd}")
        return self._table[fd]
```

## 4. WebAssembly (WAT) Expression
```wat
;; File open is a host syscall — exposed as an import

(import "wasi_snapshot_preview1" "path_open"
  (func $wasi_path_open
    (param $dirfd i32)
    (param $dirflags i32)
    (param $path i32) (param $path_len i32)
    (param $oflags i32)
    (param $fs_rights_base i64)
    (param $fs_rights_inheriting i64)
    (param $fdflags i32)
    (param $fd_out i32)
    (result i32)
  )
)
```

## 5. Codonic Expression
**Chain**: `op · al` (16 bits)

**Explanation**:
`op` (Open) allocates a file-description slot in the kernel descriptor table and returns a VL-addressed handle. The descriptor is `al`-allocated from the fd integer space. In the VL agent model, `op` is the entry point for all I/O: the agent does not navigate to a file by path at runtime — it resolves the path once to a VL address (the fd) and all subsequent operations use that address. Path resolution is a one-time manifold lookup; thereafter the fd is a stable structural coordinate.
