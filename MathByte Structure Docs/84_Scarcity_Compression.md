# Scarcity Compression (deliberate constraint as design tool)

## 1. Mathematical Formula
In information-abundant environments, the space of possible operations $\mathcal{O}$ is effectively unbounded. Scarcity compression imposes a deliberate budget constraint $k$ on the operation space:
$$\mathcal{O}_k = \{o \in \mathcal{O} \mid \text{rank}(o) \leq k\}$$

where $\text{rank}(o)$ is the structural complexity of operation $o$ (measured in bits, gates, or codonic depth).

The compression ratio $\rho$ measures how much of the full space is retained:
$$\rho = \frac{|\mathcal{O}_k|}{|\mathcal{O}|} \ll 1$$

The key claim: **a well-chosen $\mathcal{O}_k$ is sufficient for navigation of all systems whose goal geodesics can be expressed in its span.**

## 2. Notation
- $\mathcal{O}$: Full unbounded operation space.
- $k$: Complexity budget (the scarcity parameter).
- $\mathcal{O}_k$: Compressed registry of rank-$\leq k$ operations.
- $\rho$: Compression ratio -- small means aggressive carving.
- $\text{rank}(o)$: Structural complexity of operation $o$.

## 3. Python Syntax Expression
```python
from dataclasses import dataclass

@dataclass
class CodonEntry:
    name: str
    chain: list[str]
    bit_width: int
    domain: str

class ScarceRegistry:
    def __init__(self, budget_bits: int = 64):
        self.budget_bits = budget_bits
        self._entries: dict[str, CodonEntry] = {}

    def register(self, entry: CodonEntry) -> bool:
        if entry.bit_width > self.budget_bits:
            return False
        if self._is_redundant(entry):
            return False
        self._entries[entry.name] = entry
        return True

    def _is_redundant(self, entry: CodonEntry) -> bool:
        existing_atoms = set()
        for e in self._entries.values():
            existing_atoms.update(e.chain)
        return all(atom in existing_atoms for atom in entry.chain)

    def span(self) -> set[str]:
        atoms = set()
        for e in self._entries.values():
            atoms.update(e.chain)
        return atoms
```

## 4. WebAssembly (WAT) Expression
```wat
(table $registry 256 funcref)

(func $registry_dispatch (param $codon_id i32) (param $state_ptr i32) (result i32)
  local.get $state_ptr
  local.get $codon_id
  call_indirect (type $state_transform)
)
```

## 5. Codonic Expression
**Chain**: `sc · sl · cm` (24 bits)

**Explanation**:
`sc` (Scarcity) is the meta-codon that enforces budget during registry construction. `sl` selects which operations survive the compression budget, and `cm` verifies that the compressed set spans the required goal geodesics. In the information-abundant environment of virtual systems, scarcity is not found -- it is manufactured. The carving is what makes the registry useful. An unconstrained registry is not general intelligence -- it is a search problem with no solution.
