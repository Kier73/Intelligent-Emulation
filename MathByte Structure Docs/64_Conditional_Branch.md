# Conditional Branch (JZ / JNZ / CMP+JMP)

## 1. Mathematical Formula
A conditional branch selects the next instruction pointer from two candidates based on a boolean predicate $\phi$:
$$\text{IP}' = \begin{cases} t_{\text{true}} & \phi(\text{flags}) = 1 \\ t_{\text{false}} & \phi(\text{flags}) = 0 \end{cases}$$

In the VL branch-free formulation (preferred), both paths evaluate simultaneously and the MUX selects the result:
$$\text{IP}' = (t_{\text{true}} \cdot \phi) \mathbin{|} (t_{\text{false}} \cdot (1 - \phi))$$

## 2. Notation
- $\phi$: Boolean predicate on CPU flags (zero, carry, sign, overflow).
- $t_{\text{true}}, t_{\text{false}}$: Branch targets for each outcome.
- $\text{flags}$: Condition code register set by preceding comparison.

## 3. Python Syntax Expression
```python
def branch(ip: int, predicate: bool, t_true: int, t_false: int) -> int:
    """
    Branch-free conditional branch using integer masking.
    Equivalent to: if predicate: ip = t_true else: ip = t_false
    but without a Python if-statement at the logical level.
    """
    mask = -int(predicate)          # 0xFFFF...FF if true, 0x0 if false
    return (t_true & mask) | (t_false & ~mask)

# Structured form (readable)
def cmp_branch(a: int, b: int, ip_eq: int, ip_ne: int) -> int:
    """Branch on equality of a and b."""
    return branch(0, a == b, ip_eq, ip_ne)
```

## 4. WebAssembly (WAT) Expression
```wat
(func $cond_branch (param $a i32) (param $b i32)
                   (param $target_true i32) (param $target_false i32)
                   (result i32)
  ;; Returns selected target address — actual IP update is host-side
  local.get $target_true
  local.get $target_false
  local.get $a
  local.get $b
  i32.eq           ;; predicate: a == b
  select           ;; MUX: returns target_true if predicate != 0
)
```

## 5. Codonic Expression
**Chain**: `br · sl` (16 bits)

**Explanation**:
`br` (Branch) computes the predicate and presents both target coordinates to `sl` (Select). The VL never speculatively executes — it evaluates both branches concurrently as separate manifold trajectories and uses `sl` to commit to one. This eliminates branch misprediction at the architectural level: there is no prediction to miss. The `br · sl` chain is the codonic normalisation of all `if/else` constructs in higher-level languages.
