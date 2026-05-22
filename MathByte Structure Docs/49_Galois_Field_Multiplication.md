# Galois Field Multiplication (GF(2^8))

## 1. Mathematical Formula
Multiplication in the finite field $GF(2^8)$ is used heavily in cryptography (like AES) and error-correcting codes (like Reed-Solomon). It involves multiplying two polynomials with coefficients in $GF(2)$ (modulo 2, meaning addition and subtraction are equivalent to bitwise XOR), and taking the remainder modulo an irreducible polynomial $P(x)$ of degree 8.
For AES, $P(x) = x^8 + x^4 + x^3 + x + 1$ (which maps to hex `0x11B`).

$$a(x) \cdot b(x) \pmod{P(x)}$$

## 2. Notation
*   $a(x), b(x)$: 8-bit bytes interpreted as polynomials up to degree 7.
*   $P(x)$: The irreducible polynomial.
*   $\pmod{P(x)}$: Polynomial long division, keeping the remainder.

## 3. Python Syntax Expression
```python
def gf_multiply(a: int, b: int) -> int:
    \"\"\"
    Multiplies two bytes in GF(2^8) using peasant multiplication.
    \"\"\"
    result = 0
    # AES irreducible polynomial: x^8 + x^4 + x^3 + x + 1
    poly = 0x11B

    for _ in range(8):
        # If the lowest bit of b is 1, add a to the result
        if (b & 1) != 0:
            result ^= a

        # Shift a to the left (multiply polynomial by x)
        carry = a & 0x80
        a = (a << 1) & 0xFF

        # If the highest bit was 1, we overflowed degree 7, must reduce
        if carry != 0:
            a ^= poly

        # Shift b to the right (move to the next polynomial term)
        b >>= 1

    return result
```

## 4. WebAssembly (WAT) Expression
```wat
(func $gf_mul (param $a i32) (param $b i32) (result i32)
  (local $result i32)
  (local $i i32)

  (local.set $result (i32.const 0))
  (local.set $i (i32.const 0))

  (loop $loop
    ;; if (b & 1) result ^= a
    local.get $b
    i32.const 1
    i32.and
    (if
      (then
        local.get $result
        local.get $a
        i32.xor
        local.set $result
      )
    )

    ;; shift and reduce a
    ... (simulating the python block) ...

    ;; b >>= 1
    local.get $b
    i32.const 1
    i32.shr_u
    local.set $b

    ;; loop condition
    local.get $i
    i32.const 1
    i32.add
    local.tee $i
    i32.const 8
    i32.lt_u
    br_if $loop
  )
  local.get $result
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `gf` (8 bits)
**Hex Address**: `0x0B1`

**Explanation**:
Because finite-field multiplication is so critical and loops are inefficient in the Virtual Layer, this entire operation is collapsed into a single irreducible Codon: `gf`. By assigning it to an 8-bit primitive, the Virtual Synthesizer bypasses the "peasant multiplication" loop and maps the operation directly to hardware Lookup Tables (LUTs) in the Emulated FPGA, executing the polynomial math instantly in $O(1)$ gate time.
