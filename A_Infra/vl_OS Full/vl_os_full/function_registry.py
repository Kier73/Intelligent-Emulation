from __future__ import annotations

"""VL Function Registry â€” A Library of Navigable Intents.

This module contains a massive list of deterministic Python functions
pre-formatted for the Virtual Layer. These functions are intended to be:
1. Registered with the AlgorithmTransformEngine.
2. Synthesized with Auto-VL into bit-exact FPGA fabrics.
3. Navigated at O(1) across temporal and parametric axes.

Categories:
- Bitwise Primitives (Hamming, Popcount, Gray)
- Arithmetic (GCD, Fibonacci, Factorial)
- Signal Processing (Moving Average, PID, Butterworth)
- Crypto Primitives (S-Box, Rotations, Permutations)
- Coding Theory (Base64, Parity, CRC)
"""

import math
from typing import Any, Callable, Mapping

# ---------------------------------------------------------------------------
# 1. Bitwise Primitives
# ---------------------------------------------------------------------------

def bit_popcount(x: int, params: dict = None, t: int = 0) -> int:
    """Number of set bits (Hamming Weight)."""
    count = 0
    while x:
        x &= (x - 1)
        count += 1
    return count

def bit_reverse(x: int, params: dict = None, t: int = 0) -> int:
    """Reverse the bits of an 8-bit integer."""
    res = 0
    for i in range(8):
        res = (res << 1) | ((x >> i) & 1)
    return res

def bit_gray_encode(x: int, params: dict = None, t: int = 0) -> int:
    """Binary to Gray code conversion."""
    return x ^ (x >> 1)

def bit_gray_decode(x: int, params: dict = None, t: int = 0) -> int:
    """Gray code to Binary conversion."""
    mask = x >> 1
    while mask != 0:
        x ^= mask
        mask >>= 1
    return x

def bit_hamming_distance(x: int, params: dict, t: int = 0) -> int:
    """Distance between x and params['y']."""
    y = params.get("y", 0)
    return bit_popcount(x ^ y)


# ---------------------------------------------------------------------------
# 2. Arithmetic & Sequences
# ---------------------------------------------------------------------------

def math_gcd(x: int, params: dict, t: int = 0) -> int:
    """Euclidean algorithm for Greatest Common Divisor."""
    y = params.get("y", 1)
    while y:
        x, y = y, x % y
    return x

def math_fibonacci(x: int, params: dict, t: int = 0) -> int:
    """Fibonacci step: (n-1, n) -> (n, n+n-1). x=n, params['prev']=n-1."""
    prev = params.get("prev", 0)
    new_val = x + prev
    params["prev"] = x
    return new_val

def math_collatz(x: int, params: dict = None, t: int = 0) -> int:
    """One step of the Collatz sequence."""
    if x <= 1: return 1
    return (x // 2) if (x % 2 == 0) else (3 * x + 1)

def math_factorial(x: int, params: dict = None, t: int = 0) -> int:
    """Factorial via iterative multiplication."""
    res = 1
    for i in range(2, x + 1):
        res *= i
    return res


# ---------------------------------------------------------------------------
# 3. Signal Processing & Control
# ---------------------------------------------------------------------------

def dsp_moving_average(x: int, params: dict, t: int = 0) -> int:
    """Moving average of window size params['w']."""
    history = params.get("history", [])
    w = params.get("w", 4)
    history.append(x)
    if len(history) > w:
        history.pop(0)
    params["history"] = history
    return sum(history) // len(history)

def dsp_pid_step(x: int, params: dict, t: int = 0) -> int:
    """One step of a PID controller. x = error."""
    kp = params.get("kp", 1.0)
    ki = params.get("ki", 0.0)
    kd = params.get("kd", 0.0)
    integral = params.get("integral", 0.0) + x
    prev_error = params.get("prev_error", 0.0)
    derivative = x - prev_error
    params["integral"] = integral
    params["prev_error"] = x
    return int(kp * x + ki * integral + kd * derivative)


# ---------------------------------------------------------------------------
# 4. Cryptographic Primitives (Fixed-width logic)
# ---------------------------------------------------------------------------

def crypto_sha256_ch(x: int, params: dict, t: int = 0) -> int:
    """SHA-256 Ch function: (x AND y) XOR (NOT x AND z)."""
    y = params.get("y", 0)
    z = params.get("z", 0)
    return (x & y) ^ ((~x) & z)

def crypto_sha256_maj(x: int, params: dict, t: int = 0) -> int:
    """SHA-256 Maj function: (x AND y) XOR (x AND z) XOR (y AND z)."""
    y = params.get("y", 0)
    z = params.get("z", 0)
    return (x & y) ^ (x & z) ^ (y & z)

def crypto_ror(x: int, params: dict, t: int = 0) -> int:
    """Rotate Right x by params['n'] bits (assume 32-bit)."""
    n = params.get("n", 0)
    bits = params.get("bits", 32)
    return ((x >> n) | (x << (bits - n))) & ((1 << bits) - 1)


# ---------------------------------------------------------------------------
# 5. Encodings & Checksums
# ---------------------------------------------------------------------------

def code_parity(x: int, params: dict = None, t: int = 0) -> int:
    """Return 1 if number of set bits is odd, else 0."""
    return bit_popcount(x) % 2

def code_crc8_step(x: int, params: dict, t: int = 0) -> int:
    """One step of CRC-8 with polynomial params['poly']."""
    poly = params.get("poly", 0x07)
    crc = params.get("crc", 0x00)
    crc ^= x
    for _ in range(8):
        if crc & 0x80:
            crc = (crc << 1) ^ poly
        else:
            crc <<= 1
    params["crc"] = crc & 0xFF
    return params["crc"]


# ---------------------------------------------------------------------------
# Registry Map
# ---------------------------------------------------------------------------

VL_FUNCTION_REGISTRY: dict[str, Callable] = {
    "bit_popcount": bit_popcount,
    "bit_reverse": bit_reverse,
    "bit_gray_encode": bit_gray_encode,
    "bit_gray_decode": bit_gray_decode,
    "bit_hamming_distance": bit_hamming_distance,
    "math_gcd": math_gcd,
    "math_fibonacci": math_fibonacci,
    "math_collatz": math_collatz,
    "math_factorial": math_factorial,
    "dsp_moving_average": dsp_moving_average,
    "dsp_pid_step": dsp_pid_step,
    "crypto_sha256_ch": crypto_sha256_ch,
    "crypto_sha256_maj": crypto_sha256_maj,
    "crypto_ror": crypto_ror,
    "code_parity": code_parity,
    "code_crc8_step": code_crc8_step,
}

def get_registry_summary() -> dict[str, list[str]]:
    categories = {}
    for name in VL_FUNCTION_REGISTRY:
        cat = name.split("_")[0]
        categories.setdefault(cat, []).append(name)
    return categories
