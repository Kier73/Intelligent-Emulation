# SHA-256 (Sigma Functions)

## 1. Mathematical Formula
The SHA-256 cryptographic hash function relies on message schedule and state register mutations using specific boolean functions involving right rotations (circular shifts) and right shifts.
For the state registers (upper case Sigma):
$$\Sigma_0(x) = \text{ROTR}^{2}(x) \oplus \text{ROTR}^{13}(x) \oplus \text{ROTR}^{22}(x)$$
$$\Sigma_1(x) = \text{ROTR}^{6}(x) \oplus \text{ROTR}^{11}(x) \oplus \text{ROTR}^{25}(x)$$

For the message schedule (lower case sigma):
$$\sigma_0(x) = \text{ROTR}^{7}(x) \oplus \text{ROTR}^{18}(x) \oplus \text{SHR}^{3}(x)$$
$$\sigma_1(x) = \text{ROTR}^{17}(x) \oplus \text{ROTR}^{19}(x) \oplus \text{SHR}^{10}(x)$$

## 2. Notation
*   $x$: A 32-bit word.
*   $\text{ROTR}^n$: Right rotation (circular shift) by $n$ bits.
*   $\text{SHR}^n$: Logical right shift by $n$ bits.
*   $\oplus$: Bitwise XOR.

## 3. Python Syntax Expression
```python
def rotr(x: int, n: int) -> int:
    return ((x >> n) | (x << (32 - n))) & 0xFFFFFFFF

def shr(x: int, n: int) -> int:
    return x >> n

def sigma0_lower(x: int) -> int:
    \"\"\"Lower case sigma 0 for SHA-256 message schedule.\"\"\"
    return rotr(x, 7) ^ rotr(x, 18) ^ shr(x, 3)

def sigma1_upper(x: int) -> int:
    \"\"\"Upper case Sigma 1 for SHA-256 state update.\"\"\"
    return rotr(x, 6) ^ rotr(x, 11) ^ rotr(x, 25)
```

## 4. WebAssembly (WAT) Expression
```wat
(func $sigma0_lower (param $x i32) (result i32)
  ;; ROTR(x, 7) ^ ROTR(x, 18) ^ SHR(x, 3)

  local.get $x
  i32.const 7
  i32.rotr

  local.get $x
  i32.const 18
  i32.rotr

  i32.xor

  local.get $x
  i32.const 3
  i32.shr_u

  i32.xor
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `ro · xa · sr` (27 bits)

**Explanation**:
The SHA-256 inner loop is expressed as `ro` (Rotate Right), `xa` (XOR accumulation), and `sr` (Shift Right). Because the codonic address space treats hardware logic natively, the Virtual Layer engine does not need to compute these bitwise shifts sequentially; it synthesizes the wiring structurally, meaning a SHA-256 round evaluates in $O(1)$ gate latency via hardware permutation rather than CPU cycles.
