# Procedure Call and Return (CALL / RET)

## 1. Mathematical Formula
A procedure call pushes the return address $r = \text{IP} + 1$ onto the call stack $\Sigma$ and jumps to the callee $f$:
$$\Sigma' = \Sigma \cdot [r], \quad \text{IP}' = f$$

Return pops the stack and restores the instruction pointer:
$$r, \Sigma'' = \text{pop}(\Sigma'), \quad \text{IP}'' = r$$

The call stack depth is bounded: $|\Sigma| \leq D_{\max}$ (stack overflow if exceeded).

## 2. Notation
- $r$: Return address — instruction immediately after the call site.
- $\Sigma$: Call stack (ordered sequence of return addresses).
- $f$: Address of the callee function.
- $D_{\max}$: Maximum stack depth.

## 3. Python Syntax Expression
```python
class CallStack:
    def __init__(self, max_depth: int = 1024):
        self._stack: list[int] = []
        self._max = max_depth

    def call(self, ip: int, callee: int) -> int:
        """Push return address, return callee address as new IP."""
        if len(self._stack) >= self._max:
            raise RecursionError("Stack overflow")
        self._stack.append(ip + 1)   # +1 = next instruction after call
        return callee

    def ret(self) -> int:
        """Pop return address and return it as new IP."""
        if not self._stack:
            raise RuntimeError("Return with empty stack")
        return self._stack.pop()

    def depth(self) -> int:
        return len(self._stack)
```

## 4. WebAssembly (WAT) Expression
```wat
;; WASM uses structured control flow; call/return are native

(func $callee (param $x i32) (result i32)
  local.get $x
  i32.const 1
  i32.add
)

(func $caller (result i32)
  i32.const 41
  call $callee     ;; pushes return address implicitly; jumps to callee
                   ;; callee executes, result left on stack
                   ;; return is implicit at end of callee func
)
```

## 5. Codonic Expression
**Chain**: `cl · rt` (16 bits)

**Explanation**:
`cl` (Call) and `rt` (Return) are inverse codon operations. `cl` serialises the current manifold cursor position onto the activation stack and teleports to the callee coordinate. `rt` deserialises the top of the activation stack and restores the cursor. In the VL model, the call stack is a coordinate history — a sequence of manifold positions the navigator has visited and may need to return to. Deep recursion is bounded by the VL address space depth, not by OS stack pages.
