# Memory Read / Write (load / store)

## 1. Mathematical Formula
A memory system is a mapping $M: \mathbb{A} \to \mathbb{B}$ from addresses to byte values.

**Read**: $v = M[p]$ — retrieves the $w$-byte value at address $p$.

**Write**: $M'[p] \leftarrow v$ — produces an updated memory map $M'$ identical to $M$ except at $p$.

Formally:
$$M'[a] = \begin{cases} v & a = p \\ M[a] & a \neq p \end{cases}$$

## 2. Notation
- $M$: Memory state (total function from address to byte).
- $p$: Target address.
- $v$: Value read or written ($w$ bytes wide).
- $w$: Word width in bytes (1, 2, 4, 8).
- $M'$: Updated memory state after write.

## 3. Python Syntax Expression
```python
_mem: bytearray = bytearray(0x10000)   # 64 KiB flat address space

def mem_read(addr: int, width: int = 1) -> int:
    """Read width bytes from addr, little-endian."""
    raw = _mem[addr:addr + width]
    result = 0
    for i, b in enumerate(raw):
        result |= b << (8 * i)
    return result

def mem_write(addr: int, value: int, width: int = 1) -> None:
    """Write value into width bytes at addr, little-endian."""
    for i in range(width):
        _mem[addr + i] = (value >> (8 * i)) & 0xFF
```

## 4. WebAssembly (WAT) Expression
```wat
(memory 1)

(func $mem_read32 (param $addr i32) (result i32)
  local.get $addr
  i32.load          ;; 4-byte little-endian load
)

(func $mem_write32 (param $addr i32) (param $val i32)
  local.get $addr
  local.get $val
  i32.store         ;; 4-byte little-endian store
)

(func $mem_read8 (param $addr i32) (result i32)
  local.get $addr
  i32.load8_u       ;; zero-extended byte read
)
```

## 5. Codonic Expression
**Chain**: `rd` (read, 8 bits) / `wr` (write, 8 bits)

**Explanation**:
`rd` and `wr` are conjugate codon primitives. In VL terms, `rd` projects a manifold coordinate back into a scalar value; `wr` embeds a scalar value into a manifold coordinate. Together they form the bidirectional bridge between the structural address space and the byte-value domain. All higher-level codonic operations that consume or produce data pass through `rd`/`wr` as their boundary layer.
