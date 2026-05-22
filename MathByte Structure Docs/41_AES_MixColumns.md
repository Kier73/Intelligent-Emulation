# Advanced Encryption Standard (AES) - MixColumns

## 1. Mathematical Formula
In the AES encryption algorithm, the MixColumns step is a linear transformation operating on the state column by column. Each column is treated as a four-term polynomial over the Galois field $GF(2^8)$ and multiplied modulo $x^4 + 1$ with a fixed polynomial $c(x) = 3x^3 + x^2 + x + 2$.
In matrix form:
$$
\begin{bmatrix} s'_{0,c} \\ s'_{1,c} \\ s'_{2,c} \\ s'_{3,c} \end{bmatrix}
=
\begin{bmatrix} 2 & 3 & 1 & 1 \\ 1 & 2 & 3 & 1 \\ 1 & 1 & 2 & 3 \\ 3 & 1 & 1 & 2 \end{bmatrix}
\begin{bmatrix} s_{0,c} \\ s_{1,c} \\ s_{2,c} \\ s_{3,c} \end{bmatrix}
$$

Where multiplication is performed in $GF(2^8)$ and addition is bitwise XOR ($\oplus$).

## 2. Notation
*   $s_{r,c}$: The byte at row $r$ and column $c$ of the current state matrix.
*   $s'_{r,c}$: The byte at row $r$ and column $c$ of the new state matrix.
*   The matrix elements $1, 2, 3$ represent polynomials in $GF(2^8)$.

## 3. Python Syntax Expression
```python
def gmul(a: int, b: int) -> int:
    \"\"\"Galois Field multiplication of two bytes.\"\"\"
    p = 0
    for _ in range(8):
        if b & 1:
            p ^= a
        hi_bit_set = a & 0x80
        a <<= 1
        if hi_bit_set:
            a ^= 0x11B # x^8 + x^4 + x^3 + x + 1
        b >>= 1
    return p % 256

def mix_single_column(c: list[int]) -> list[int]:
    \"\"\"Applies the MixColumns matrix to a 4-byte column.\"\"\"
    return [
        gmul(2, c[0]) ^ gmul(3, c[1]) ^ c[2] ^ c[3],
        c[0] ^ gmul(2, c[1]) ^ gmul(3, c[2]) ^ c[3],
        c[0] ^ c[1] ^ gmul(2, c[2]) ^ gmul(3, c[3]),
        gmul(3, c[0]) ^ c[1] ^ c[2] ^ gmul(2, c[3])
    ]
```

## 4. WebAssembly (WAT) Expression
*(WASM utilizing SIMD instructions if available, otherwise bitwise shifts)*
```wat
(func $gmul2 (param $a i32) (result i32)
  ;; Fast multiplication by 2 in GF(2^8)
  local.get $a
  i32.const 1
  i32.shl

  ;; check if MSB was set (a & 0x80)
  local.get $a
  i32.const 0x80
  i32.and

  (if (result i32)
    (then
      i32.const 0x11B
      i32.xor
    )
    (else
      ;; keep shifted value
    )
  )
  i32.const 0xFF
  i32.and
)
```

## 5. Codonic Expression
Based on the Virtual Layer cryptographic primitives:
**Chain**: `gf · xa · sl` (27 bits)

**Explanation**:
The AES MixColumns transformation maps cleanly to `gf` (Galois Field polynomial math), `xa` (XOR accumulation), and `sl` (Shift Left for the multiplication by 2). In the hardware synthesis layer, this structure represents an avalanche generator: a small change in one byte cascades across the entire 32-bit column, diffusing the information perfectly into the address space.
