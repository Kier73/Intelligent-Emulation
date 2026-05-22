# File Close (close)

## 1. Mathematical Formula
Closing a file descriptor $fd$ removes it from the process descriptor table $\mathcal{D}$ and decrements the reference count of the underlying kernel file-description:
$$\mathcal{D}' = \mathcal{D} \setminus \{fd\}$$
$$\text{refcount}(\text{desc}) \mathrel{-}= 1$$

When $\text{refcount} = 0$, the kernel releases all associated resources (page cache, locks, inode reference).

## 2. Notation
- $fd$: File descriptor to close.
- $\mathcal{D}, \mathcal{D}'$: Descriptor table before and after close.
- $\text{refcount}$: Reference count of the shared kernel file-description.
- Return: 0 on success, negative errno on error.

## 3. Python Syntax Expression
```python
def close(self, fd: int) -> int:
    """
    Close file descriptor fd.
    Returns 0 on success, -9 (EBADF) if fd is invalid.
    """
    if fd not in self._table:
        return -9   # EBADF
    entry = self._table.pop(fd)
    # Flush any pending writes before closing
    if entry.get('flags', 0) & O_WRONLY:
        self._flush(entry)
    return 0

def _flush(self, entry: dict) -> None:
    """Ensure all buffered data reaches the underlying storage."""
    path = entry.get('path')
    buf  = entry.get('write_buffer', b'')
    if buf and path and not path.startswith('<'):
        with open(path, 'ab') as f:
            f.write(buf)
```

## 4. WebAssembly (WAT) Expression
```wat
(import "wasi_snapshot_preview1" "fd_close"
  (func $wasi_fd_close (param $fd i32) (result i32))
)

(func $close_fd (param $fd i32) (result i32)
  local.get $fd
  call $wasi_fd_close   ;; returns 0 on success, errno otherwise
)
```

## 5. Codonic Expression
**Chain**: `cx · fr` (16 bits)

**Explanation**:
`cx` (Close) is the complement of `op`. It removes the fd coordinate from the active descriptor manifold and calls `fr` (Free) on the associated kernel-description slot when its reference count reaches zero. In the VL model, closing is a structural unbinding: the fd address is returned to the allocable pool and the manifold coordinate it occupied is marked unoccupied. An agent that attempts to use a closed fd will encounter a null-route in the manifold — structurally equivalent to a page fault — rather than a silent use-after-free.
