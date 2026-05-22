# Elliptic Curve Point Doubling

## 1. Mathematical Formula
In Elliptic Curve Cryptography, if $P = Q$, point addition fails because the denominator $x_P - x_Q = 0$. Instead, we must find the tangent to the curve at point $P$, known as point doubling ($R = P + P = 2P$).
For the curve $y^2 = x^3 + ax + b \pmod p$, the slope $s$ of the tangent is:
$$s = \frac{3x_P^2 + a}{2y_P} \pmod p$$

The coordinates for $R$ are then calculated using the same reflection formula as addition:
$$x_R = s^2 - 2x_P \pmod p$$
$$y_R = s \cdot (x_P - x_R) - y_P \pmod p$$

## 2. Notation
*   $P$: The starting point $(x_P, y_P)$.
*   $a$: The curve coefficient.
*   $p$: The prime field modulus.
*   $s$: The tangent slope.

## 3. Python Syntax Expression
```python
def modular_inverse(a: int, p: int) -> int:
    return pow(a, p - 2, p)

def ec_point_double(P: tuple, a: int, p: int) -> tuple:
    \"\"\"
    Doubles a point P on the elliptic curve over GF(p).
    \"\"\"
    x_p, y_p = P

    if y_p == 0:
        return (None, None) # Point at infinity

    # Calculate slope: s = (3*x_p^2 + a) / (2*y_p) mod p
    num = (3 * (x_p ** 2) + a) % p
    den = (2 * y_p) % p

    s = (num * modular_inverse(den, p)) % p

    # Calculate R
    x_r = (s**2 - 2*x_p) % p
    y_r = (s * (x_p - x_r) - y_p) % p

    return (x_r, y_r)
```

## 4. WebAssembly (WAT) Expression
*(Macro outline for the tangent slope numerator)*
```wat
(func $ec_double_numerator (param $x_p i64) (param $a i64) (param $p i64) (result i64)
  ;; num = (3 * x_p^2 + a) mod p

  i64.const 3
  local.get $x_p
  local.get $x_p
  i64.mul
  i64.mul

  local.get $a
  i64.add

  local.get $p
  i64.rem_u
)
```

## 5. Codonic Expression
Based on the Virtual Layer primitives:
**Chain**: `pw · ad · dv · mo` (36 bits)

**Explanation**:
Point Doubling requires finding the curve derivative dynamically. This codifies as `pw` (squaring $X$), `ad` (adding coefficient $a$), `dv` (division by $2Y$), and `mo` (modulo reduction). Combined with EC Addition, these two sequences form the basis of the Double-and-Add algorithm for scalar multiplication ($k \cdot P$), the core mechanism ensuring the Virtual Layer's Zero-Knowledge memory states cannot be brute-forced.
