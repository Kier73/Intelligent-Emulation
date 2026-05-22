# Elliptic Curve Point Addition

## 1. Mathematical Formula
In Elliptic Curve Cryptography (ECC), the geometric addition of two distinct points $P = (x_P, y_P)$ and $Q = (x_Q, y_Q)$ on a curve defined by $y^2 = x^3 + ax + b \pmod p$ yields a third point $R = (x_R, y_R)$.
First, the slope $s$ of the line connecting $P$ and $Q$ is computed over the finite field:
$$s = \frac{y_P - y_Q}{x_P - x_Q} \pmod p$$

Then, the coordinates of $R$ are found by reflecting the intersection point:
$$x_R = s^2 - x_P - x_Q \pmod p$$
$$y_R = s \cdot (x_P - x_R) - y_P \pmod p$$

## 2. Notation
*   $P, Q, R$: Points on the elliptic curve.
*   $p$: A large prime number (the field modulus).
*   $s$: The slope of the secant line.
*   Modular division $\frac{A}{B} \pmod p$ is computed as $A \cdot B^{-1} \pmod p$.

## 3. Python Syntax Expression
```python
def modular_inverse(a: int, p: int) -> int:
    \"\"\"Computes a^-1 mod p using Fermat's Little Theorem.\"\"\"
    return pow(a, p - 2, p)

def ec_point_add(P: tuple, Q: tuple, p: int) -> tuple:
    \"\"\"
    Adds two distinct points P and Q on an elliptic curve over GF(p).
    Assumes P != Q and neither is the point at infinity.
    \"\"\"
    x_p, y_p = P
    x_q, y_q = Q

    # Calculate slope: s = (y_p - y_q) / (x_p - x_q) mod p
    num = (y_p - y_q) % p
    den = (x_p - x_q) % p

    if den == 0:
        raise ValueError("Points share X coordinate; requires point doubling or yields infinity.")

    s = (num * modular_inverse(den, p)) % p

    # Calculate R
    x_r = (s**2 - x_p - x_q) % p
    y_r = (s * (x_p - x_r) - y_p) % p

    return (x_r, y_r)
```

## 4. WebAssembly (WAT) Expression
*(Macro outline representing modular arithmetic logic)*
```wat
(func $ec_add_x (param $x_p i64) (param $x_q i64) (param $s i64) (param $p i64) (result i64)
  ;; x_r = (s*s - x_p - x_q) mod p

  local.get $s
  local.get $s
  i64.mul

  local.get $x_p
  i64.sub
  local.get $x_q
  i64.sub

  ;; Handle negative modulo safely
  local.get $p
  i64.rem_s

  ;; if result < 0: result += p
  local.tee $result
  i64.const 0
  i64.lt_s
  (if
    (then
      local.get $result
      local.get $p
      i64.add
      local.set $result
    )
  )
  local.get $result
)
```

## 5. Codonic Expression
Based on the Virtual Layer cryptographic bounds:
**Chain**: `su · dv · mo · pw` (36 bits)

**Explanation**:
The Elliptic Curve point addition abstracts to `su` (coordinate subtraction), `dv` (division/inverse), `mo` (modulo field mapping), and `pw` (squaring the slope). The Codonic engine uses ECC geometry intrinsically for creating the `authenticity_proof.py` tokens. Virtual Machine execution states are encoded as points on an elliptic curve, and software execution represents an unpredictable walk across the curve, verified mathematically by checking the final geometric point constraint.
