# Goal Geodesic Encoding

## 1. Mathematical Formula
A goal is encoded as a geodesic $G_*$ -- the minimal structural skeleton of the target state in the manifold $\mathcal{M}$. It is not a full state description but a **load-bearing projection**:
$$G_* = \Pi_{\text{essential}}(S_*)$$

where $\Pi_{\text{essential}}$ is the projection operator that discards all non-load-bearing structure from target state $S_*$, retaining only the relations that must hold for the goal to be considered reached.

The goal is satisfied by any state $S$ whose geodesic matches:
$$\text{goal\_satisfied}(S) \iff \Pi_{\text{essential}}(S) = G_*$$

This makes goals **substrate-neutral**: many different full states may satisfy the same geodesic.

## 2. Notation
- $S_*$: Full specification of the desired target state.
- $G_*$: Goal geodesic -- the essential structural projection of $S_*$.
- $\Pi_{\text{essential}}$: Projection onto load-bearing relations only.
- Substrate-neutrality: Multiple concrete states may satisfy $G_*$.

## 3. Python Syntax Expression
```python
from dataclasses import dataclass, field
from typing import Any

@dataclass
class GoalGeodesic:
    # A goal encoded as a set of required structural relations,
    # not a full state description. Substrate-neutral by construction.
    required_relations: dict[str, Any]
    tolerance: dict[str, float] = field(default_factory=dict)
    codon_signature: list[str] = field(default_factory=list)

    def satisfied_by(self, state: dict) -> bool:
        for relation, required in self.required_relations.items():
            actual = state.get(relation)
            if actual is None:
                return False
            tol = self.tolerance.get(relation, 0.0)
            if isinstance(required, (int, float)):
                if abs(actual - required) > tol:
                    return False
            else:
                if actual != required:
                    return False
        return True

goal = GoalGeodesic(
    required_relations={
        'file_exists': True,
        'file_size_gt': 0,
        'process_exit_code': 0,
    },
    codon_signature=['wr', 'ex']
)
```

## 4. WebAssembly (WAT) Expression
```wat
(func $goal_satisfied (param $goal_ptr i32) (param $goal_len i32)
                      (param $state_ptr i32) (result i32)
  (local $i i32)
  (local $rel_id i32)
  (local $required f64)
  (local $actual f64)
  (local $tol f64)

  i32.const 0
  local.set $i

  (block $fail
    (loop $check
      local.get $i
      local.get $goal_len
      i32.ge_u
      br_if $fail

      local.get $actual
      local.get $required
      f64.sub
      f64.abs
      local.get $tol
      f64.gt
      br_if $fail

      local.get $i
      i32.const 1
      i32.add
      local.set $i
      br $check
    )
  )
  i32.const 1
  return
  i32.const 0
)
```

## 5. Codonic Expression
**Chain**: `gd · sl · cm` (24 bits)

**Explanation**:
`gd` (Geodesic) encodes the goal as a minimal relation set. `sl` projects away non-essential structure (the substrate-neutrality operation). `cm` (Compare) evaluates whether the current state's projection matches the goal projection. The critical architectural property: the goal geodesic is defined **once** at intention-setting time and then held constant while the navigation cycle runs. It does not recompute. The navigation cycle computes the current geodesic on every step and measures it against the stable goal. The goal is the fixed point; the current state is what moves.
