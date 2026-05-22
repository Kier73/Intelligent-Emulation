# Barycentric Coordinates

## 1. Mathematical Formula
Barycentric coordinates are a coordinate system in which the location of a point is specified by reference to a simplex (e.g., a triangle). Given a triangle defined by vertices $A, B, C$, any point $P$ inside the triangle can be written as:
$$P = uA + vB + wC$$

Subject to the constraints $u + v + w = 1$ and $u, v, w \ge 0$.
The coordinates $(u, v, w)$ can be computed using cross-product/dot-product areas:
$$v = \frac{(A_x - P_x)(C_y - A_y) - (A_y - P_y)(C_x - A_x)}{(A_x - B_x)(C_y - A_y) - (A_y - B_y)(C_x - A_x)}$$
$$w = \frac{(B_x - A_x)(P_y - A_y) - (B_y - A_y)(P_x - A_x)}{(A_x - B_x)(C_y - A_y) - (A_y - B_y)(C_x - A_x)}$$
$$u = 1 - v - w$$

## 2. Notation
*   $A, B, C$: The $(x,y)$ coordinates of the triangle vertices.
*   $P$: The $(x,y)$ coordinate of the point being tested.
*   $u, v, w$: The Barycentric weights.

## 3. Python Syntax Expression
```python
def compute_barycentric(P: tuple, A: tuple, B: tuple, C: tuple) -> tuple:
    \"\"\"
    Computes the (u, v, w) barycentric coordinates of point P
    relative to triangle ABC.
    \"\"\"
    Px, Py = P
    Ax, Ay = A
    Bx, By = B
    Cx, Cy = C

    # Denominator (Area of triangle ABC)
    denominator = (Ax - Bx) * (Cy - Ay) - (Ay - By) * (Cx - Ax)

    if denominator == 0:
        raise ValueError("Triangle is degenerate (points are collinear).")

    # Numerator for v (Area of triangle CAP)
    v_num = (Ax - Px) * (Cy - Ay) - (Ay - Py) * (Cx - Ax)

    # Numerator for w (Area of triangle ABP)
    w_num = (Bx - Ax) * (Py - Ay) - (By - Ay) * (Px - Ax)

    v = v_num / denominator
    w = w_num / denominator
    u = 1.0 - v - w

    return (u, v, w)

def is_point_in_triangle(u: float, v: float, w: float) -> bool:
    \"\"\"If all weights are >= 0, the point is inside the triangle.\"\"\"
    return u >= 0 and v >= 0 and w >= 0
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of calculating the determinant/area)*
```wat
(func $triangle_area (param $Ax f64) (param $Ay f64)
                     (param $Bx f64) (param $By f64)
                     (param $Cx f64) (param $Cy f64) (result f64)
  ;; Computes (Ax - Bx) * (Cy - Ay) - (Ay - By) * (Cx - Ax)
  local.get $Ax
  local.get $Bx
  f64.sub

  local.get $Cy
  local.get $Ay
  f64.sub

  f64.mul

  ;; --- Subtract ---

  local.get $Ay
  local.get $By
  f64.sub

  local.get $Cx
  local.get $Ax
  f64.sub

  f64.mul

  f64.sub
)
```

## 5. Codonic Expression
Based on the Virtual Layer rendering engine logic:
**Chain**: `mm3 · dv` (17 bits)

**Explanation**:
Calculating barycentric coordinates is structurally a matrix inversion problem. The `mm3` (Matrix Multiply) codon handles the dense cross-product combinations, followed by `dv` (Division) to normalize the space. In the Virtual Layer architecture, Barycentric coordinates are used not just for graphics rasterization, but for memory interpolation: if a Virtual Machine state lies "between" three known verified states, the OS can interpolate its behavior securely.
