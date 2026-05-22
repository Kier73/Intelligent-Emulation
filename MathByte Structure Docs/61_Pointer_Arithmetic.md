# Pointer Arithmetic

## 1. Mathematical Formula
A pointer $p$ is an element of the address space $\mathbb{A} = \mathbb{Z}_{2^w}$ (integers modulo $2^w$ for word-width $w$).

Pointer arithmetic advances $p$ by $k$ elements of type $T$ (stride $s = \text{sizeof}(T)$):
$$p' = (p + k \cdot s) \mod 2^w$$

Pointer difference (two pointers into the same allocation):
$$\Delta = \frac{p_2 - p_1}{s} \in \mathbb{Z}$$

## 2. Notation
- $p, p'$: Original and advanced pointer values.
- $k$: Number of elements to advance (signed).
- $s$: Stride — size of one element in bytes.
- $w$: Bit width of the address space (32 or 64).
- $\Delta$: Signed element-distance between two pointers.

## 3. Python Syntax Expression
```python
from dataclasses import dataclass

@dataclass
class Pointer:
    addr: int
    stride: int = 1    # sizeof(T) in bytes
    mask: int = 0xFFFFFFFF  # 32-bit address space

    def advance(self, k: int) -> 'Pointer':
        """Move forward k elements."""
        return Pointer((self.addr + k * self.stride) & self.mask, self.stride, self.mask)

    def diff(self, other: 'Pointer') -> int:
        """Element-distance between two pointers of the same type."""
        assert self.stride == other.stride
        return (self.addr - other.addr) // self.stride

    def deref_read(self, width: int = None) -> int:
        return mem_read(self.addr, width or self.stride)

    def deref_write(self, value: int, width: int = None) -> None:
        mem_write(self.addr, value, width or self.stride)
```

## 4. WebAssembly (WAT) Expression
```wat
(func $ptr_advance (param $base i32) (param $k i32) (param $stride i32) (result i32)
  ;; p' = base + k * stride
  local.get $k
  local.get $stride
  i32.mul
  local.get $base
  i32.add
)

(func $ptr_diff (param $p2 i32) (param $p1 i32) (param $stride i32) (result i32)
  ;; delta = (p2 - p1) / stride
  local.get $p2
  local.get $p1
  i32.sub
  local.get $stride
  i32.div_s
)
```

## 5. Codonic Expression
**Chain**: `pt · ad` (16 bits)

**Explanation**:
Pointer arithmetic in VL is structurally `pt` (pointer base register) composed with `ad` (add/offset). The `pt` codon carries the stride metadata alongside the address, so the manifold always knows the type-width of what is being navigated. This makes pointer arithmetic stride-aware at the address level — the VL never performs a raw byte offset without knowing the element size, preventing misaligned access faults from being expressible in the codonic layer.
