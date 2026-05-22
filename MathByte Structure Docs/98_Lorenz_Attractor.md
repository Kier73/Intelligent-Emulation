# Lorenz Attractor (Chaos Theory)

## 1. Mathematical Formula
The Lorenz system is a system of ordinary differential equations (the Lorenz equations) first studied by Edward Lorenz. It is notable for having chaotic solutions for certain parameter values and initial conditions, famously described as the "butterfly effect."
The three coupled, non-linear equations are:
$$\frac{dx}{dt} = \sigma (y - x)$$
$$\frac{dy}{dt} = x (\rho - z) - y$$
$$\frac{dz}{dt} = xy - \beta z$$

## 2. Notation
*   $x, y, z$: The state variables (representing properties like fluid convection, temperature, and density).
*   $\sigma$: The Prandtl number (often 10).
*   $\rho$: The Rayleigh number (often 28 for chaos).
*   $\beta$: A geometric dimension parameter (often 8/3).
*   $dt$: The infinitesimal time step.

## 3. Python Syntax Expression
*(Numerical Euler integration for the chaotic system)*
```python
def lorenz_step(x: float, y: float, z: float, dt: float, sigma: float = 10.0, rho: float = 28.0, beta: float = 8.0/3.0) -> tuple:
    \"\"\"
    Advances the Lorenz attractor state by one time step dt.
    \"\"\"
    dx = sigma * (y - x) * dt
    dy = (x * (rho - z) - y) * dt
    dz = (x * y - beta * z) * dt

    new_x = x + dx
    new_y = y + dy
    new_z = z + dz

    return new_x, new_y, new_z
```

## 4. WebAssembly (WAT) Expression
```wat
(func $lorenz_dy (param $x f64) (param $y f64) (param $z f64) (param $dt f64) (param $rho f64) (result f64)
  ;; Computes: y + (x * (rho - z) - y) * dt

  ;; x * (rho - z)
  local.get $rho
  local.get $z
  f64.sub
  local.get $x
  f64.mul

  ;; - y
  local.get $y
  f64.sub

  ;; * dt
  local.get $dt
  f64.mul

  ;; + y (integrate)
  local.get $y
  f64.add
)
```

## 5. Codonic Expression
Based on the Virtual Layer entropy mechanics:
**Chain**: `su · mu · ad` (27 bits)

**Explanation**:
The chaotic integration maps to `su` (Subtraction of states), `mu` (Multiplication of coefficients and cross-terms), and `ad` (Accumulation integration). While chaos is mathematically unstable, the Virtual Layer Engine is perfectly deterministic. The Engine utilizes the Lorenz equations specifically as a hardware-level entropy generator for cryptographic salts. Because the equations are non-linear, small variations in the initial OS state cause the generated keys to diverge wildly across the execution manifold without relying on an external true-random hardware source.
