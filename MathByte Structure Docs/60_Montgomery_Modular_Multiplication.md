# Montgomery Modular Multiplication

## 1. Mathematical Formula
Montgomery multiplication is a method for computing $A \cdot B \pmod N$ quickly. Instead of performing a standard multiplication followed by an expensive division step, it shifts the numbers into a special "Montgomery space" using a radix $R$ (typically a power of 2, like $2^{32}$) that is co-prime to $N$.
The core reduction (REDC) algorithm computes:
$$\text{REDC}(T) = T \cdot R^{-1} \pmod N$$

If inputs $A$ and $B$ are in Montgomery form ($A' = A \cdot R \pmod N$), their product is:
$$\text{REDC}(A' \cdot B') = (A \cdot R) \cdot (B \cdot R) \cdot R^{-1} \pmod N = (A \cdot B) \cdot R \pmod N$$
Which perfectly yields the product still in Montgomery form.

## 2. Notation
*   $N$: The modulus (an odd integer).
*   $R$: The radix, chosen such that $R > N$ and $\gcd(R, N) = 1$.
*   $N'$: A precomputed constant such that $R \cdot R^{-1} - N \cdot N' = 1$.
*   $T$: The integer to be reduced ($T = A \cdot B$).

## 3. Python Syntax Expression
*(Testable implementation of the REDC algorithm)*
```python
def xgcd(a: int, b: int) -> tuple[int, int, int]:
    \"\"\"Extended Euclidean Algorithm.\"\"\"
    x0, x1, y0, y1 = 1, 0, 0, 1
    while b != 0:
        q, a, b = a // b, b, a % b
        x0, x1 = x1, x0 - q * x1
        y0, y1 = y1, y0 - q * y1
    return a, x0, y0

def montgomery_reduction(T: int, R: int, N: int, N_prime: int) -> int:
    \"\"\"
    Computes T * R^-1 mod N using bitwise shifts instead of division.
    Assuming R is a power of 2 (e.g., 2**32), modulo R is a bitwise AND,
    and division by R is a bitwise right-shift.
    \"\"\"
    mask = R - 1

    # m = ((T mod R) * N') mod R
    m = ((T & mask) * N_prime) & mask

    # t = (T + m * N) / R
    t = (T + m * N) >> (R.bit_length() - 1)

    if t >= N:
        return t - N
    return t

# Example Setup:
# R = 256, N = 233
# _, R_inv, N_prime_neg = xgcd(R, N)
# N_prime = -N_prime_neg % R
```

## 4. WebAssembly (WAT) Expression
*(Macro outline representing the avoidance of `i32.rem_u`)*
```wat
(func $montgomery_redc (param $T i64) (param $N i64) (param $N_prime i64) (result i64)
  ;; Assuming R = 2^32, so mod R is (value & 0xFFFFFFFF)
  ;; and div R is (value >> 32)

  (local $m i64)
  (local $t i64)

  ;; m = ( (T & 0xFFFFFFFF) * N_prime ) & 0xFFFFFFFF
  local.get $T
  i64.const 0xFFFFFFFF
  i64.and
  local.get $N_prime
  i64.mul
  i64.const 0xFFFFFFFF
  i64.and
  local.set $m

  ;; t = (T + m * N) >> 32
  local.get $T
  local.get $m
  local.get $N
  i64.mul
  i64.add
  i64.const 32
  i64.shr_u
  local.tee $t

  ;; if t >= N: return t - N
  local.get $N
  i64.ge_u
  (if
    (then
      local.get $t
      local.get $N
      i64.sub
      return
    )
  )

  local.get $t
)
```

## 5. Codonic Expression
Based on the Virtual Layer cryptographic routines:
**Chain**: `mg` (8 bits)

**Explanation**:
The `mg` (Montgomery) codon is the heavy-lifting optimization behind the `authenticity_proof.py` ZK-SNARK generation. Standard modular division (`mo`) is too slow for the million-step iteration required to generate a State Proof. By converting the Virtual Machine state coordinates into Montgomery Space, the engine uses pure multiplication and bitwise shifting (`mg`) to compute cryptographically secure modular exponents in a fraction of the hardware footprint.
