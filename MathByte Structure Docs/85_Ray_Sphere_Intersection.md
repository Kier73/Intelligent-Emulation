# Ray-Sphere Intersection

## 1. Mathematical Formula
In 3D Computer Graphics and Ray Tracing, calculating the intersection between a linear ray and a sphere is done by substituting the ray equation into the sphere equation, yielding a quadratic formula.
Ray Equation: $\mathbf{P}(t) = \mathbf{O} + t\mathbf{D}$
Sphere Equation: $||\mathbf{P} - \mathbf{C}||^2 = r^2$

Substituting and expanding yields $at^2 + bt + c = 0$, where:
$$a = \mathbf{D} \cdot \mathbf{D} = 1 \quad \text{(if D is normalized)}$$
$$b = 2 \mathbf{D} \cdot (\mathbf{O} - \mathbf{C})$$
$$c = (\mathbf{O} - \mathbf{C}) \cdot (\mathbf{O} - \mathbf{C}) - r^2$$

The discriminant $\Delta = b^2 - 4ac$ determines intersection:
*   $\Delta < 0$: Ray misses sphere.
*   $\Delta \ge 0$: Ray hits sphere. The intersection distance is $t = \frac{-b \pm \sqrt{\Delta}}{2a}$.

## 2. Notation
*   $\mathbf{O}$: Ray origin coordinate vector.
*   $\mathbf{D}$: Ray direction vector (normalized).
*   $\mathbf{C}$: Sphere center coordinate vector.
*   $r$: Sphere radius.
*   $t$: Distance along the ray.
*   $\cdot$: Vector Dot Product.

## 3. Python Syntax Expression
```python
import math
import numpy as np

def intersect_ray_sphere(O: np.ndarray, D: np.ndarray, C: np.ndarray, r: float) -> float:
    \"\"\"
    Calculates the nearest intersection distance t.
    Returns float('inf') if no intersection.
    \"\"\"
    oc = O - C

    a = np.dot(D, D) # Should be 1.0 if normalized
    b = 2.0 * np.dot(oc, D)
    c = np.dot(oc, oc) - r*r

    discriminant = b*b - 4*a*c

    if discriminant < 0:
        return float('inf')

    sqrt_disc = math.sqrt(discriminant)

    # Calculate nearest t (smallest positive root)
    t1 = (-b - sqrt_disc) / (2.0 * a)
    t2 = (-b + sqrt_disc) / (2.0 * a)

    if t1 > 0: return t1
    if t2 > 0: return t2
    return float('inf')
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of discriminant evaluation)*
```wat
(func $sphere_discriminant (param $b f64) (param $a f64) (param $c f64) (result f64)
  ;; disc = b*b - 4*a*c
  local.get $b
  local.get $b
  f64.mul

  f64.const 4.0
  local.get $a
  f64.mul
  local.get $c
  f64.mul

  f64.sub
)
```

## 5. Codonic Expression
Based on the Virtual Layer geometric rendering:
**Chain**: `dp2 · su · sr` (26 bits)

**Explanation**:
Ray tracing logic utilizes a specific geometric trace in the hardware: `dp2` (Dot Product) handles the coefficients $a, b, c$. The discriminant is processed via `su` (Subtraction), followed by `sr` (Square Root) to find the exact boundary points. The Virtual Layer engine applies Ray-Sphere intersection not just for UI graphics, but to evaluate spatial hardware constraints, ensuring execution paths do not "collide" with allocated memory domains in the $S^3$ hypersphere.
