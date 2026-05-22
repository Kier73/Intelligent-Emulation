# Feistel Network Round

## 1. Mathematical Formula
A Feistel network is a symmetric structure used in the construction of block ciphers. It splits the input block into two halves, $L$ (Left) and $R$ (Right), and applies multiple rounds of encryption. The state transition for round $i$ is:
$$L_{i+1} = R_i$$
$$R_{i+1} = L_i \oplus F(R_i, K_i)$$

Because the $F$ function is only used inside an XOR ($\oplus$) operation, the $F$ function itself does not need to be invertible. Decryption is achieved by simply applying the subkeys $K_i$ in reverse order.

## 2. Notation
*   $L_i$: The left half of the block prior to round $i$.
*   $R_i$: The right half of the block prior to round $i$.
*   $K_i$: The subkey applied during round $i$.
*   $F$: The non-linear round function.
*   $\oplus$: The Bitwise XOR operation.

## 3. Python Syntax Expression
```python
def feistel_round(L: int, R: int, K: int, F: callable) -> tuple[int, int]:
    \"\"\"
    Executes a single round of a Feistel cipher.
    \"\"\"
    # L_{i+1} = R_i
    next_L = R

    # R_{i+1} = L_i ^ F(R_i, K_i)
    next_R = L ^ F(R, K)

    return next_L, next_R
```

## 4. WebAssembly (WAT) Expression
```wat
(func $feistel_round (param $L i32) (param $R i32) (param $K i32) (result i32 i32)
  ;; Push R to stack, this will become L_{i+1}
  local.get $R

  ;; Calculate new R: L ^ F(R, K)
  local.get $L

  local.get $R
  local.get $K
  call $F_function

  i32.xor

  ;; Stack now contains: R, (L ^ F(R, K))
  ;; Returns (next_L, next_R)
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `fe2` (single round) or `f4` (4-round Feistel)

**Explanation**:
In the Virtual Layer framework, the Feistel-4 (`f4`) codon acts as the "generative fetch" primitive: $G(s,a) = \text{Feistel}_4(s \oplus a)$. This allows the deterministic projection of continuous geometry into the discrete address space. `xa` (XOR) is intimately linked to this, as XOR is the core mixing primitive for all Feistel operations.
