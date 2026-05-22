# Memory Free (dealloc / free)

## 1. Mathematical Formula
Freeing a block at address $p$ of size $n$ returns the interval $[p, p+n)$ to the free list $F$.
$$F' = F \cup [p,\, p+n)$$
A well-formed allocator must then merge adjacent free intervals (coalescing):
$$F'' = \text{coalesce}(F') = \{ [a,b) \cup [b,c) \to [a,c) \mid [a,b),[b,c) \in F' \}$$
Double-free is undefined: $p \notin \text{Used} \Rightarrow \perp$

## 2. Notation
- $p$: Base address of the block to free.
- $n$: Size of the block.
- $F, F', F''$: Free lists before free, after free, after coalescing.
- $\perp$: Undefined behaviour (double-free or invalid pointer).

## 3. Python Syntax Expression
```python
def mem_free(addr: int) -> bool:
    """
    Releases a previously allocated block.
    Returns False on double-free or invalid addr.
    """
    if addr not in _heap:
        return False   # double-free guard
    del _heap[addr]
    return True

def _coalesce() -> None:
    """
    Merge adjacent free intervals (simplified buddy-style).
    In production this runs inside the allocator after every free.
    """
    intervals = sorted(_heap.items())
    merged = []
    for base, size in intervals:
        if merged and merged[-1][0] + merged[-1][1] == base:
            merged[-1] = (merged[-1][0], merged[-1][1] + size)
        else:
            merged.append((base, size))
```

## 4. WebAssembly (WAT) Expression
```wat
;; WASM linear memory has no native free; the runtime manages pages.
;; In a VL context, free is a metadata operation on the heap table.

(func $mem_free (param $addr i32) (param $n i32)
  ;; Mark [addr, addr+n) as available in the heap bitmap
  ;; Implementation delegates to host allocator or VL heap manager
  local.get $addr
  local.get $n
  call $vl_heap_release   ;; host-defined import
)
```

## 5. Codonic Expression
**Chain**: `fr` (8 bits)

**Explanation**:
`fr` (Free) is the complement codon to `al`. In the VL manifold, `fr` does not destroy the address — it resets the liveness flag on the interval, returning those coordinates to the navigable pool. This preserves the manifold's structural continuity: a freed region is not a hole, it is an unoccupied coordinate range available for future `al` operations. The VL enforces no double-free at the address level by checking the liveness flag before releasing.
