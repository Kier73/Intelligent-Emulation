# Linear Interpolation (LERP)

## 1. Mathematical Formula
Linear interpolation finds a point between two given points $a$ and $b$ based on a parameter $t$.
$$y = a + t(b - a)$$
or equivalently:
$$y = (1 - t)a + tb$$

## 2. Notation
*   $a$: The starting value (at $t = 0$).
*   $b$: The ending value (at $t = 1$).
*   $t$: The interpolation factor, where $t \in [0, 1]$.
*   $y$: The interpolated result.

## 3. Python Syntax Expression
```python
def lerp(a: float, b: float, t: float) -> float:
    \"\"\"
    Linearly interpolates between a and b by factor t.
    \"\"\"
    return a + t * (b - a)

# Vectorized equivalent (NumPy)
# y = a + t * (b - a)
```

## 4. WebAssembly (WAT) Expression
```wat
;; LERP function in WebAssembly Text Format
(func $lerp (param $a f64) (param $b f64) (param $t f64) (result f64)
  ;; Computes: a + t * (b - a)
  local.get $a
  local.get $t
  local.get $b
  local.get $a
  f64.sub           ;; (b - a)
  f64.mul           ;; t * (b - a)
  f64.add           ;; a + t * (b - a)
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `ad · mu` (18 bits)
**Hex Address Base**: `0x001` + `0x003`

**Explanation**:
The chain `ad · mu` represents the geometric projection of $(1-t)a + tb$. In the Virtual Layer architecture, this is the most fundamental interpolation sequence, though it is not unit-preserving (unlike SLERP). It operates linearly within the finite field address space.
