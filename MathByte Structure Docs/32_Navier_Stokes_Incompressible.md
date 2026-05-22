# Navier-Stokes Equations (Incompressible Flow)

## 1. Mathematical Formula
The Navier-Stokes equations describe the motion of viscous fluid substances. For an incompressible fluid (constant density), the momentum equation is expressed as:
$$\rho \left(\frac{\partial \mathbf{u}}{\partial t} + \mathbf{u} \cdot \nabla \mathbf{u}\right) = -\nabla p + \mu \nabla^2 \mathbf{u} + \mathbf{f}$$

Accompanied by the continuity equation for incompressibility:
$$\nabla \cdot \mathbf{u} = 0$$

## 2. Notation
*   $\mathbf{u}$: The velocity vector field.
*   $p$: The pressure field.
*   $\rho$: The fluid density (constant).
*   $\mu$: The dynamic viscosity.
*   $\mathbf{f}$: External body forces (e.g., gravity).
*   $\nabla$: The del operator (gradient).
*   $\nabla^2$: The Laplace operator.

## 3. Python Syntax Expression
*(Discretized solver step for the velocity field in a grid-based fluid simulation)*
```python
import numpy as np

def compute_velocity_step(u: np.ndarray, v: np.ndarray, p: np.ndarray,
                          dx: float, dy: float, dt: float, rho: float, mu: float):
    \"\"\"
    A simplified explicit finite-difference step for 2D Navier-Stokes.
    \"\"\"
    un = u.copy()
    vn = v.copy()

    # Advection (u * du/dx + v * du/dy) and Diffusion (Laplacian)
    u[1:-1, 1:-1] = (un[1:-1, 1:-1] -
                     un[1:-1, 1:-1] * dt / dx * (un[1:-1, 1:-1] - un[1:-1, 0:-2]) -
                     vn[1:-1, 1:-1] * dt / dy * (un[1:-1, 1:-1] - un[0:-2, 1:-1]) -
                     dt / (2 * rho * dx) * (p[1:-1, 2:] - p[1:-1, 0:-2]) +
                     mu * (dt / dx**2 * (un[1:-1, 2:] - 2 * un[1:-1, 1:-1] + un[1:-1, 0:-2]) +
                           dt / dy**2 * (un[2:, 1:-1] - 2 * un[1:-1, 1:-1] + un[0:-2, 1:-1])))

    return u
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of the stencil computation loop)*
```wat
(func $ns_diffusion_step (param $grid_ptr i32) (param $width i32) (param $height i32)
                         (param $mu f64) (param $dt f64)
  ;; Iterate over all inner cells
  (loop $y_loop
    (loop $x_loop
      ;; Fetch neighbors: Top, Bottom, Left, Right
      ;; Apply discrete Laplacian: (T + B + L + R - 4*Center)
      ;; Scale by (mu * dt / dx^2)
      ;; Add to current velocity
      ...
    )
  )
)
```

## 5. Codonic Expression
Based on the Virtual Layer tensor operations:
**Chain**: `mm3 · su · mu · ad` (36 bits)

**Explanation**:
Solving Partial Differential Equations (PDEs) in the Virtual Layer is handled structurally via Convolution matrices. The `mm3` (Matrix Multiply) codon acts as the discrete Laplacian operator $\nabla^2$ applying the spatial stencil. `su` subtracts the pressure gradients, `mu` scales by viscosity and time-step factors, and `ad` accumulates the integrated velocity changes. Fluid simulations in this model run by projecting continuous space PDEs into massive sparse matrix multiplications.
