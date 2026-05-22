# Newton's Law of Universal Gravitation

## 1. Mathematical Formula
Newton's law states that every particle attracts every other particle in the universe with a force directly proportional to the product of their masses and inversely proportional to the square of the distance between their centers.
$$F = G \frac{m_1 m_2}{r^2}$$

Where $G$ is the gravitational constant ($6.67430 \times 10^{-11} \text{ N}\cdot\text{m}^2/\text{kg}^2$).

## 2. Notation
*   $F$: The magnitude of the gravitational force.
*   $G$: The gravitational constant.
*   $m_1, m_2$: The masses of the two interacting bodies.
*   $r$: The distance between the centers of the masses.

## 3. Python Syntax Expression
```python
import math

# Gravitational Constant (m^3 kg^-1 s^-2)
G = 6.67430e-11

def gravitational_force(m1: float, m2: float, r: float) -> float:
    \"\"\"
    Computes the gravitational force between two masses.
    \"\"\"
    if r == 0:
        raise ValueError("Distance cannot be zero.")
    return G * (m1 * m2) / (r ** 2)

def gravitational_vector(pos1: list, pos2: list, m1: float, m2: float) -> list:
    \"\"\"
    Computes the 3D force vector on m1 exerted by m2.
    \"\"\"
    dx = pos2[0] - pos1[0]
    dy = pos2[1] - pos1[1]
    dz = pos2[2] - pos1[2]

    r_squared = dx**2 + dy**2 + dz**2
    r = math.sqrt(r_squared)

    force_mag = G * m1 * m2 / r_squared

    # Vector components
    fx = force_mag * (dx / r)
    fy = force_mag * (dy / r)
    fz = force_mag * (dz / r)

    return [fx, fy, fz]
```

## 4. WebAssembly (WAT) Expression
```wat
(func $gravitational_force (param $m1 f64) (param $m2 f64) (param $r f64) (result f64)
  ;; Computes: G * m1 * m2 / (r * r)

  (local $G f64)
  (local.set $G (f64.const 6.67430e-11))

  ;; Numerator: G * m1 * m2
  local.get $G
  local.get $m1
  f64.mul
  local.get $m2
  f64.mul

  ;; Denominator: r * r
  local.get $r
  local.get $r
  f64.mul

  ;; Divide
  f64.div
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry framework:
**Chain**: `mu · mu · mu · sq · dv` (45 bits)

**Explanation**:
This chain explicitly evaluates the N-body interaction parameters. The `mu` sequence scales the gravitational constant with the respective mass matrices, while `sq` squares the distance vector magnitude. The final `dv` applies the inverse-square geometric drop-off. In highly-parallel Codonic emulation (like Barnes-Hut octrees), the `sq` and `dv` codons are often fused into a Fast Inverse Square Root approximation for scale.
