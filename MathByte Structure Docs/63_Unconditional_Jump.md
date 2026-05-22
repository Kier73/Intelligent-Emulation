# Unconditional Jump (JMP / branch-always)

## 1. Mathematical Formula
A jump relocates the instruction pointer $\text{IP}$ to a target address $t$ unconditionally:
$$\text{IP}' = t$$

In a structured control-flow graph $G = (V, E)$, an unconditional jump is a directed edge with no guard predicate:
$$e = (v_{\text{src}}, v_{\text{dst}}, \top)$$

where $\top$ is the always-true predicate.

## 2. Notation
- $\text{IP}$: Instruction pointer (program counter).
- $t$: Jump target — an absolute address or PC-relative offset.
- $\top$: Tautological (unconditional) guard.
- $G$: Control-flow graph of the program.

## 3. Python Syntax Expression
```python
class CPU:
    def __init__(self, program: list):
        self.ip = 0
        self.program = program
        self.running = True

    def jmp(self, target: int) -> None:
        """Unconditionally set the instruction pointer to target."""
        if not (0 <= target < len(self.program)):
            raise ValueError(f"Jump to invalid address: {target}")
        self.ip = target

    def step(self) -> None:
        instr = self.program[self.ip]
        if instr[0] == 'JMP':
            self.jmp(instr[1])
        else:
            self.ip += 1
```

## 4. WebAssembly (WAT) Expression
```wat
(func $loop_demo
  (block $exit
    (loop $top
      ;; ... work ...
      br $top     ;; unconditional backward branch = jump to $top
    )
  )
)

;; For forward unconditional jump: br $target_block
(func $skip_block
  (block $skip
    br $skip      ;; jump past the block body entirely
    ;; unreachable code below
    unreachable
  )
)
```

## 5. Codonic Expression
**Chain**: `jp` (8 bits)

**Explanation**:
`jp` (Jump) sets the VL execution cursor to an absolute manifold coordinate. Because VL addresses encode structural position in the computation graph, `jp` is a teleportation within the manifold — the cursor moves from its current coordinate to $t$ without traversing intermediate nodes. This is the basis for O(log k) power iteration: `jp` combined with binary-lifted composition addresses allows the navigator to reach the state after $2^n$ steps in a single manifold hop.
