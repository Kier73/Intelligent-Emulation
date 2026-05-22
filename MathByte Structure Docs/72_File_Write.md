# File Write (write / fwrite)

## 1. Mathematical Formula
Writing to file descriptor $fd$ transfers $n$ bytes from buffer $B$ to the file at offset $\sigma$:
$$\text{file}'[\sigma .. \sigma+n) \leftarrow B[0..n)$$
$$\sigma' = \sigma + n$$

Returns $n$ bytes written (or fewer on partial write / error).

For append-mode ($\text{O\_APPEND}$), the offset $\sigma$ is atomically set to end-of-file before each write:
$$\sigma_{\text{write}} = \text{EOF}(\text{file})$$

## 2. Notation
- $fd$: Open file descriptor (must include write permission).
- $B$: Source buffer of $n$ bytes.
- $n$: Bytes to write.
- $\sigma$: Current file offset (advances by $n$).
- $\text{file}'$: Updated file contents.

## 3. Python Syntax Expression
```python
def write(self, fd: int, data: bytes) -> int:
    """
    Write data to fd at current offset.
    Returns number of bytes written.
    """
    entry = self.get(fd)
    if not (entry['flags'] & (O_WRONLY | O_RDWR)):
        raise OSError("fd not open for writing")
    path   = entry['path']
    offset = entry['offset']
    mode   = 'r+b' if os.path.exists(path) else 'wb'
    with open(path, mode) as f:
        f.seek(offset)
        f.write(data)
    entry['offset'] += len(data)
    return len(data)

def write_all(self, fd: int, data: bytes) -> None:
    """Write entire buffer, retrying on partial write."""
    sent = 0
    while sent < len(data):
        n = self.write(fd, data[sent:])
        if n <= 0:
            raise IOError("Write failed")
        sent += n
```

## 4. WebAssembly (WAT) Expression
```wat
(import "wasi_snapshot_preview1" "fd_write"
  (func $wasi_fd_write
    (param $fd i32)
    (param $iovs i32)
    (param $iovs_len i32)
    (param $nwritten i32)
    (result i32)
  )
)

(func $simple_write (param $fd i32) (param $buf i32) (param $n i32) (result i32)
  ;; Build iovec at scratch offset 0x200
  i32.const 0x200
  local.get $buf
  i32.store
  i32.const 0x204
  local.get $n
  i32.store
  local.get $fd
  i32.const 0x200
  i32.const 1
  i32.const 0x208
  call $wasi_fd_write
)
```

## 5. Codonic Expression
**Chain**: `wr · pt · ad` (24 bits)

**Explanation**:
File write mirrors file read exactly: `wr` (memory write) through `pt` (pointer) advanced by `ad` (offset). The VL treats the file's byte sequence as a writable manifold region. `wr · pt · ad` embeds the source buffer's bytes into the file manifold at coordinate $\sigma$ and advances the cursor. Stdout (fd=1) and stderr (fd=2) are special file manifold regions whose `wr` codon routes to the human-readable output boundary — the only point in the architecture where byte sequences become visible to a human consumer.
