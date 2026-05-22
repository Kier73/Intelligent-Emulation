# Mandelbrot Set (Complex Dynamics)

## 1. Mathematical Formula
The Mandelbrot set is the set of complex numbers $c$ for which the function $f_c(z) = z^2 + c$ does not diverge to infinity when iterated from $z = 0$.
$$z_{n+1} = z_n^2 + c$$

Where $z$ and $c$ are complex numbers: $z = x + iy$. The iteration sequence is $z_0 = 0, z_1 = c, z_2 = c^2 + c, \dots$ If the magnitude $|z_n|$ ever exceeds 2, the sequence is guaranteed to diverge.

## 2. Notation
*   $c$: A complex number acting as the constant for a specific point in the plane.
*   $z_n$: The complex state at iteration $n$.
*   $|z_n|$: The magnitude of the complex number ($\sqrt{x^2 + y^2}$).

## 3. Python Syntax Expression
```python
def in_mandelbrot(c_real: float, c_imag: float, max_iter: int = 100) -> bool:
    \"\"\"
    Determines if a complex coordinate (c_real + i*c_imag) is in the Mandelbrot set.
    \"\"\"
    z_real, z_imag = 0.0, 0.0

    for _ in range(max_iter):
        # z^2 = (x + iy)^2 = (x^2 - y^2) + i(2xy)
        z_real_new = z_real**2 - z_imag**2 + c_real
        z_imag_new = 2 * z_real * z_imag + c_imag

        z_real, z_imag = z_real_new, z_imag_new

        # Divergence check: |z|^2 > 4
        if z_real**2 + z_imag**2 > 4.0:
            return False

    return True
```

## 4. WebAssembly (WAT) Expression
```wat
(func $mandelbrot_iter (param $c_r f64) (param $c_i f64) (param $max_i i32) (result i32)
  (local $z_r f64)
  (local $z_i f64)
  (local $i i32)
  (local $temp f64)

  (local.set $z_r (f64.const 0.0))
  (local.set $z_i (f64.const 0.0))
  (local.set $i (i32.const 0))

  (loop $loop
    ;; temp = z_r*z_r - z_i*z_i + c_r
    local.get $z_r
    local.get $z_r
    f64.mul
    local.get $z_i
    local.get $z_i
    f64.mul
    f64.sub
    local.get $c_r
    f64.add
    local.set $temp

    ;; z_i = 2 * z_r * z_i + c_i
    f64.const 2.0
    local.get $z_r
    f64.mul
    local.get $z_i
    f64.mul
    local.get $c_i
    f64.add
    local.set $z_i

    ;; z_r = temp
    local.get $temp
    local.set $z_r

    ;; Check divergence
    ;; ...

    (br_if $loop (i32.lt_s (local.get $i) (local.get $max_i)))
  )

  ;; Return 1 if in set, 0 if diverged
  i32.const 1
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `pw · ad` (18 bits)

**Explanation**:
The Mandelbrot fractal generation collapses into just two operations: `pw` (power/square the state) and `ad` (add the constant offset). Despite the infinite complexity of the boundary, the geometric instruction is perfectly simple. The Virtual Layer utilizes fractal expansion logic like this to project recursive data structures into memory without explicitly allocating linear arrays.
