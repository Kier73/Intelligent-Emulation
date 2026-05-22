# Linear Congruential Generator (LCG)

## 1. Mathematical Formula
An LCG is one of the oldest and most well-known pseudorandom number generator algorithms. It yields a sequence of pseudo-randomized numbers calculated with a discontinuous piecewise linear equation.
$$X_{n+1} = (a \cdot X_n + c) \pmod m$$

## 2. Notation
*   $X_n$: The current state / pseudorandom value.
*   $X_{n+1}$: The next state.
*   $m$: The modulus ($m > 0$).
*   $a$: The multiplier ($0 < a < m$).
*   $c$: The increment ($0 \le c < m$).

## 3. Python Syntax Expression
*(As extracted directly from `quine_engine.py` in the Virtual Layer codebase)*
```python
def lcg_step(x: int, a: int, c: int, p: int) -> int:
    \"\"\"
    Advances the Linear Congruential Generator state.
    Used for deterministic noise generation in the address space.
    \"\"\"
    # Evaluates: (a * x + c) % p
    return (a * x + c) % p
```

## 4. WebAssembly (WAT) Expression
```wat
(func $lcg_step (param $x i64) (param $a i64) (param $c i64) (param $p i64) (result i64)
  ;; Computes (a * x + c) % p using 64-bit integer math

  local.get $a
  local.get $x
  i64.mul      ;; a * x

  local.get $c
  i64.add      ;; + c

  local.get $p
  i64.rem_u    ;; modulo p (unsigned)
)
```

## 5. Codonic Expression
Based on the Virtual Layer logic parameters:
**Chain**: `mu · ad · mo` (27 bits)

**Explanation**:
This math is crucial for the "procedural noise" that the Observer collapses in the Virtual Layer. The operations execute linearly: `mu` (multiply by $a$), `ad` (add $c$), and `mo` (modulo $p$). Because it operates strictly on integers, it maintains perfect determinism across any hardware architecture, satisfying the "Authentic Execution" requirement.
