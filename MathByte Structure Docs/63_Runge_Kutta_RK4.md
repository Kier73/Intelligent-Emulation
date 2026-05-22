# Runge-Kutta 4th Order (RK4) Integration

## 1. Mathematical Formula
The RK4 method is a highly accurate iterative technique for solving ordinary differential equations (ODEs) of the form $\frac{dy}{dt} = f(t, y)$.
It calculates four slopes ($k_1, k_2, k_3, k_4$) and takes a weighted average to advance the state:
$$k_1 = f(t_n, y_n)$$
$$k_2 = f(t_n + \frac{h}{2}, y_n + \frac{h}{2} k_1)$$
$$k_3 = f(t_n + \frac{h}{2}, y_n + \frac{h}{2} k_2)$$
$$k_4 = f(t_n + h, y_n + h k_3)$$
$$y_{n+1} = y_n + \frac{h}{6}(k_1 + 2k_2 + 2k_3 + k_4)$$

## 2. Notation
*   $y$: The state variable (scalar or vector).
*   $t$: Time.
*   $h$: The time step size $\Delta t$.
*   $f(t, y)$: The derivative function defining the system physics.

## 3. Python Syntax Expression
```python
import numpy as np

def rk4_step(func: callable, t: float, y: np.ndarray, h: float) -> np.ndarray:
    \"\"\"
    Advances a differential equation by one timestep using RK4.
    \"\"\"
    k1 = func(t, y)
    k2 = func(t + 0.5*h, y + 0.5*h*k1)
    k3 = func(t + 0.5*h, y + 0.5*h*k2)
    k4 = func(t + h, y + h*k3)

    return y + (h / 6.0) * (k1 + 2*k2 + 2*k3 + k4)

# Example ODE: dy/dt = -0.5 * y
def exponential_decay(t, y):
    return -0.5 * y
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of the Fused Multiply-Add steps)*
```wat
(func $rk4_aggregate (param $y f64) (param $h f64)
                     (param $k1 f64) (param $k2 f64) (param $k3 f64) (param $k4 f64)
                     (result f64)
  ;; Computes: y + (h/6) * (k1 + 2*k2 + 2*k3 + k4)

  ;; sum = k1 + k4
  local.get $k1
  local.get $k4
  f64.add

  ;; k2 + k3
  local.get $k2
  local.get $k3
  f64.add
  f64.const 2.0
  f64.mul

  ;; Total sum
  f64.add

  ;; * (h/6)
  local.get $h
  f64.const 6.0
  f64.div
  f64.mul

  ;; + y
  local.get $y
  f64.add
)
```

## 5. Codonic Expression
Based on the Virtual Layer execution sequences:
**Chain**: `fma · fma · fma · fma` (36 bits)

**Explanation**:
The RK4 method is heavily utilized in physics engines (like molecular dynamics or astrophysics simulations). The Virtual Layer translates this into a repeating sequence of `fma` (Fused Multiply-Add) codons. Because $y + h \cdot k$ does not need intermediate rounding, the `fma` instruction preserves exact precision, allowing the deterministic virtual hardware to integrate continuous spaces identically across any physical substrate.
