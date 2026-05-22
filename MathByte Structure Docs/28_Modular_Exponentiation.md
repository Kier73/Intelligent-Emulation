# Modular Exponentiation (Cryptographic Proofs)

## 1. Mathematical Formula
Modular exponentiation is a type of exponentiation performed over a modulus. It is the fundamental operation in public-key cryptography algorithms like RSA and Diffie-Hellman, and is used to generate Zero-Knowledge state proofs.
$$c \equiv m^e \pmod n$$

This calculates the remainder when an integer $m$ is raised to the power $e$, divided by a positive integer $n$.

## 2. Notation
*   $c$: The resulting ciphertext or cryptographic proof.
*   $m$: The base message or state.
*   $e$: The exponent (e.g., the public key).
*   $n$: The modulus.
*   $\equiv \pmod n$: Congruence modulo $n$.

## 3. Python Syntax Expression
*(As extracted directly from `authenticity_proof.py` in the Virtual Layer codebase)*
```python
def generate_proof_state(x: int, e: int, N: int) -> int:
    \"\"\"
    Generates a cryptographic proof of state for the Virtual Machine.
    \"\"\"
    # Python natively uses an optimized C implementation for pow(base, exp, mod)
    # The native math is equivalent to: (x ** e) % N
    return pow(x, e, N)

def verify_proof(y_pow: int, g_pow: int, p: int) -> int:
    \"\"\"
    Combines exponentiated states for signature verification.
    \"\"\"
    return (y_pow * g_pow) % p
```

## 4. WebAssembly (WAT) Expression
*(WASM lacks a native modular exponentiation opcode, so it requires an explicit "Exponentiation by Squaring" loop)*
```wat
(func $mod_pow (param $base i64) (param $exp i64) (param $mod i64) (result i64)
  (local $result i64)
  (local.set $result (i64.const 1))

  ;; base = base % mod
  local.get $base
  local.get $mod
  i64.rem_u
  local.set $base

  (loop $loop
    ;; if exp % 2 == 1: result = (result * base) % mod
    ...

    ;; exp = exp >> 1
    ...

    ;; base = (base * base) % mod
    ...

    ;; branch back if exp > 0
  )
  local.get $result
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `fb · mo` (17 bits)

**Explanation**:
The `fb` (Fibonacci Big / Exponentiation) codon combined with `mo` (Modulo) forms the basis of the `authenticity_proof.py` system. The Virtual Layer uses this to compress long histories of execution into single cryptographic signatures. Because repeating a loop thousands of times can be represented as an exponent, the Virtual Layer collapses time (loops) into geometry (modular exponentiation).
