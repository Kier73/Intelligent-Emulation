# Fermat's Little Theorem (Modular Inverse)

## 1. Mathematical Formula
Fermat's Little Theorem states that if $p$ is a prime number, then for any integer $a$ not divisible by $p$:
$$a^{p-1} \equiv 1 \pmod p$$

By multiplying both sides by $a^{-1}$, we get the formula for the modular multiplicative inverse:
$$a^{-1} \equiv a^{p-2} \pmod p$$

This allows division in finite fields (like $GF(p)$ used in cryptography) to be computed purely via modular exponentiation, without needing the Extended Euclidean Algorithm.

## 2. Notation
*   $p$: A prime modulus.
*   $a$: An integer where $0 < a < p$.
*   $a^{-1}$: The modular inverse such that $(a \cdot a^{-1}) \pmod p = 1$.

## 3. Python Syntax Expression
```python
def modular_inverse_fermat(a: int, p: int) -> int:
    \"\"\"
    Computes the modular inverse of 'a' modulo 'p' using Fermat's Little Theorem.
    'p' MUST be prime for this to work.
    \"\"\"
    if a == 0:
        raise ValueError("0 has no modular inverse.")

    # Python's built-in pow() handles efficient modular exponentiation
    # equivalent to: (a ** (p - 2)) % p
    return pow(a, p - 2, p)

# Example check:
# If a = 3, p = 11. a^-1 = 3^(9) mod 11 = 4.
# Check: (3 * 4) % 11 = 12 % 11 = 1.
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of a modular exponentiation loop)*
```wat
(func $mod_exp (param $base i64) (param $exp i64) (param $mod i64) (result i64)
  (local $res i64)
  (local.set $res (i64.const 1))

  (local.set $base (i64.rem_u (local.get $base) (local.get $mod)))

  (loop $loop
    ;; if (exp & 1): res = (res * base) % mod
    local.get $exp
    i64.const 1
    i64.and
    (if
      (then
        local.get $res
        local.get $base
        i64.mul
        local.get $mod
        i64.rem_u
        local.set $res
      )
    )

    ;; exp >>= 1
    local.get $exp
    i64.const 1
    i64.shr_u
    local.set $exp

    ;; base = (base * base) % mod
    local.get $base
    local.get $base
    i64.mul
    local.get $mod
    i64.rem_u
    local.set $base

    ;; continue if exp > 0
    local.get $exp
    i64.const 0
    i64.gt_u
    br_if $loop
  )
  local.get $res
)
```

## 5. Codonic Expression
Based on the Virtual Layer computational primitives:
**Chain**: `pw · mo` (17 bits)

**Explanation**:
The substitution of algorithmic division with deterministic modular exponentiation is a hardware lifesaver. The sequence `pw` (Power/Exponent) and `mo` (Modulo) replaces complex recursive software state. Because `mo` limits bit-growth organically, the Virtual Layer Synthesizer can guarantee that the logic will never overflow the ALU registers on the FPGA, satisfying the `verify_no_bounds_violation` check in `dhs_engine.py`.
