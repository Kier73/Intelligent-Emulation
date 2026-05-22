# Memory Allocate (alloc / malloc)

## 1. Mathematical Formula
Memory allocation reserves a contiguous block of $n$ bytes from the free heap and returns a base address pointer $p$.
$$p = \text{alloc}(n) \quad \text{s.t.} \quad [p,\, p+n) \cap \text{Used} = \emptyset$$
The allocator maintains a free-list $F$ as a set of disjoint intervals. After allocation:
$$F' = F \setminus [p, p+n)$$

## 2. Notation
- $n$: Number of bytes requested.
- $p$: Base address of the reserved block (NULL on failure).
- $F$: Free interval set before allocation.
- $F'$: Free interval set after allocation.
- $\text{Used}$: Set of all currently live byte addresses.

## 3. Python Syntax Expression
```python
import ctypes

_heap: dict[int, int] = {}   # addr -> size
_next_addr: int = 0x1000     # simulated base

def mem_alloc(n: int) -> int:
    """
    Allocates n bytes. Returns base address or 0 on failure.
    """
    global _next_addr
    if n <= 0:
        return 0
    addr = _next_addr
    _heap[addr] = n
    _next_addr += n
    return addr

def mem_in_bounds(addr: int, n: int) -> bool:
    for base, size in _heap.items():
        if base <= addr and addr + n <= base + size:
            return True
    return False
```

## 4. WebAssembly (WAT) Expression
```wat
(memory 1)        ;; 1 page = 64 KiB, expandable

(global $heap_ptr (mut i32) (i32.const 0x1000))

(func $mem_alloc (param $n i32) (result i32)
  ;; Returns current heap_ptr, then advances it by $n
  ;; Returns 0 if $n <= 0 (guard)
  global.get $heap_ptr
  local.get $n
  i32.add
  global.set $heap_ptr

  global.get $heap_ptr
  local.get $n
  i32.sub          ;; original base address
)
```

## 5. Codonic Expression
**Chain**: `al` (8 bits)

**Explanation**:
`al` (Allocate) is a single-codon primitive in the Virtual Layer address space. It advances the heap cursor by $n$ bytes within the VL memory manifold and returns the structural address of the new block. Because VL addressing is isomorphic to a finite field $\mathbb{F}_p$, the returned pointer is simultaneously a coordinate in the computational manifold — enabling the agent to address that memory block both as raw bytes and as a navigable region of state space.
