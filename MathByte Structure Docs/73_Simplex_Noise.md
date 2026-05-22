# Simplex Noise (Perlin Math)

## 1. Mathematical Formula
Simplex noise is a method for constructing an n-dimensional noise function. It improves upon Perlin noise by dividing the space into a simplicial grid (triangles in 2D, tetrahedra in 3D) rather than a hypercubic grid, reducing computational complexity from $O(2^n)$ to $O(n^2)$ and preventing directional artifacts.
The noise value at a point is the sum of contributions from the corners of the simplex containing the point:
$$N(\mathbf{x}) = \sum_i \max(0, 0.5 - d_i^2)^4 \cdot (\mathbf{g}_i \cdot \mathbf{v}_i)$$

## 2. Notation
*   $\mathbf{x}$: The input coordinate vector.
*   $i$: The index of the simplex vertices (3 vertices in 2D).
*   $d_i$: The distance vector from the input point to vertex $i$.
*   $\mathbf{g}_i$: The pseudorandom gradient vector assigned to vertex $i$.
*   $\mathbf{v}_i$: The distance vector un-skewed back to the Cartesian plane.
*   $\mathbf{g}_i \cdot \mathbf{v}_i$: The dot product of the gradient and distance.

## 3. Python Syntax Expression
*(Macro extraction of the core gradient contribution logic in 2D)*
```python
def calculate_corner_contribution(dx: float, dy: float, grad_x: float, grad_y: float) -> float:
    \"\"\"
    Calculates the contribution of a single simplex corner.
    \"\"\"
    # Calculate distance squared from corner
    t = 0.5 - (dx*dx + dy*dy)

    if t < 0:
        return 0.0

    # t^4 * (gradient dot distance)
    t_squared = t * t
    t_fourth = t_squared * t_squared

    dot_product = (dx * grad_x) + (dy * grad_y)

    return t_fourth * dot_product

# Simplex noise would skew input coordinates, find the enclosing triangle,
# and sum the calculate_corner_contribution() for all 3 corners.
```

## 4. WebAssembly (WAT) Expression
```wat
(func $simplex_corner (param $dx f64) (param $dy f64) (param $gx f64) (param $gy f64) (result f64)
  (local $t f64)

  ;; t = 0.5 - (dx^2 + dy^2)
  f64.const 0.5
  local.get $dx
  local.get $dx
  f64.mul
  local.get $dy
  local.get $dy
  f64.mul
  f64.add
  f64.sub
  local.tee $t

  ;; if t < 0 return 0
  f64.const 0.0
  f64.lt
  (if
    (then
      f64.const 0.0
      return
    )
  )

  ;; Return t^4 * (dx*gx + dy*gy)
  local.get $t
  local.get $t
  f64.mul
  local.tee $t ;; t^2
  local.get $t
  f64.mul      ;; t^4

  local.get $dx
  local.get $gx
  f64.mul
  local.get $dy
  local.get $gy
  f64.mul
  f64.add      ;; dot product

  f64.mul
)
```

## 5. Codonic Expression
Based on the Virtual Layer generative geometries:
**Chain**: `dp2 · ad` (17 bits)

**Explanation**:
In contrast to the LCG procedural noise sequence (`mu · ad · mo`), Simplex noise represents continuous physical field generation. The execution resolves simply to `dp2` (Dot Product) and `ad` (Accumulate). The Virtual Layer utilizes this math inherently to generate gradient descent topologies where the $S^3$ geometry organically forces data paths to act like fluids traversing a randomized, non-repeating manifold.
