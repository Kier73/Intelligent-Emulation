# Virtual Memory Mapping (mmap / page table)

## 1. Mathematical Formula
Virtual memory is a bijection (within live pages) between virtual address space $\mathcal{V}$ and physical frames $\mathcal{P}$, mediated by a page table $\Pi$:
$$\Pi: \mathcal{V}_{\text{page}} \to \mathcal{P}_{\text{frame}} \cup \{\perp\}$$
where $\perp$ indicates an unmapped (fault-triggering) page.

A virtual address $v$ resolves as:
$$\text{phys}(v) = \Pi\!\left[\left\lfloor \frac{v}{P} \right\rfloor\right] \cdot P + (v \mod P)$$

where $P$ is the page size (typically $4096$ bytes).

## 2. Notation
- $\mathcal{V}, \mathcal{P}$: Virtual and physical address spaces.
- $\Pi$: Page table (virtual page number → physical frame number).
- $P$: Page size in bytes.
- $\perp$: Page fault — address is valid virtually but not backed by physical memory.

## 3. Python Syntax Expression
```python
PAGE_SIZE = 4096

class PageTable:
    def __init__(self):
        self._map: dict[int, int] = {}   # vpn -> pfn
        self._frames: bytearray = bytearray(0x100000)   # 1 MiB physical

    def map_page(self, vpn: int, pfn: int) -> None:
        """Map virtual page number to physical frame number."""
        self._map[vpn] = pfn

    def translate(self, vaddr: int) -> int:
        """Translate virtual address to physical address. Raises on fault."""
        vpn = vaddr // PAGE_SIZE
        offset = vaddr % PAGE_SIZE
        if vpn not in self._map:
            raise MemoryError(f"Page fault: vaddr=0x{vaddr:08X}")
        return self._map[vpn] * PAGE_SIZE + offset

    def read(self, vaddr: int, width: int = 1) -> int:
        paddr = self.translate(vaddr)
        raw = self._frames[paddr:paddr + width]
        return int.from_bytes(raw, 'little')
```

## 4. WebAssembly (WAT) Expression
```wat
;; WASM uses a flat linear memory model; page-level mapping
;; is managed by the host runtime via memory.grow / memory.size.

(func $virt_page_count (result i32)
  memory.size      ;; returns current page count (each page = 64KiB in WASM)
)

(func $virt_grow (param $n_pages i32) (result i32)
  local.get $n_pages
  memory.grow      ;; returns previous size, or -1 on failure
)
```

## 5. Codonic Expression
**Chain**: `al · pt · sl` (24 bits)

**Explanation**:
Virtual mapping is codonic composition: `al` allocates a frame, `pt` registers the pointer (establishing the VPN→PFN relationship), and `sl` selects the physical backing at translation time. In the VL manifold, this triple represents a coordinate indirection — the virtual address is a first-class manifold coordinate that resolves through the page table to a second manifold coordinate (physical). Page faults are structurally expressed as `sl` returning the null branch, which the VL OS layer intercepts and services before re-executing the codon chain.
