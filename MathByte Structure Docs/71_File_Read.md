# File Read (read / fread)

## 1. Mathematical Formula
Reading from file descriptor $fd$ transfers at most $n$ bytes from the current file offset $\sigma$ into buffer $B$:
$$r = \min(n,\, \text{available}(\sigma, \text{file}))$$
$$B[0..r) \leftarrow \text{file}[\sigma .. \sigma + r)$$
$$\sigma' = \sigma + r$$

Returns $r$ bytes read, 0 at end-of-file, or negative errno.

## 2. Notation
- $fd$: Open file descriptor.
- $n$: Maximum bytes to read.
- $B$: Destination buffer.
- $\sigma$: Current file offset (advances by $r$ after read).
- $r$: Bytes actually transferred.

## 3. Python Syntax Expression
```python
def read(self, fd: int, n: int) -> bytes:
    """
    Read up to n bytes from fd at current offset.
    Returns bytes object (empty = EOF).
    """
    entry = self.get(fd)
    if entry['flags'] & O_WRONLY:
        raise OSError("fd not open for reading")
    path   = entry['path']
    offset = entry['offset']
    with open(path, 'rb') as f:
        f.seek(offset)
        data = f.read(n)
    entry['offset'] += len(data)
    return data

# Low-level byte-by-byte variant used by agents
def read_exact(self, fd: int, n: int) -> bytes:
    buf = b''
    while len(buf) < n:
        chunk = self.read(fd, n - len(buf))
        if not chunk:
            break    # EOF
        buf += chunk
    return buf
```

## 4. WebAssembly (WAT) Expression
```wat
(import "wasi_snapshot_preview1" "fd_read"
  (func $wasi_fd_read
    (param $fd i32)
    (param $iovs i32)       ;; pointer to iovec array
    (param $iovs_len i32)   ;; number of iovecs
    (param $nread i32)      ;; pointer to u32 receiving bytes read
    (result i32)
  )
)

(func $simple_read (param $fd i32) (param $buf i32) (param $n i32) (result i32)
  (local $iov i32)
  ;; Build iovec {buf, n} in linear memory at scratch offset
  i32.const 0x200         ;; scratch area
  local.tee $iov
  local.get $buf
  i32.store               ;; iov.buf = buf
  local.get $iov
  i32.const 4
  i32.add
  local.get $n
  i32.store               ;; iov.len = n
  local.get $fd
  local.get $iov
  i32.const 1
  i32.const 0x208         ;; nread output
  call $wasi_fd_read
)
```

## 5. Codonic Expression
**Chain**: `rd · pt · ad` (24 bits)

**Explanation**:
File read in VL is `rd` (memory read) applied through `pt` (pointer) advanced by `ad` (offset arithmetic). The file offset $\sigma$ is a pointer into the file's byte manifold; each read advances it by $r$ bytes. The VL treats file I/O and memory I/O identically at the codonic level — both are `rd` operations against different manifold regions. The distinction is in the address space: memory addresses resolve to RAM frames, file addresses resolve through the VFS layer to storage blocks.
