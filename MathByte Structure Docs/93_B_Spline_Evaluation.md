# B-Spline Evaluation (De Boor's Algorithm)

## 1. Mathematical Formula
De Boor's algorithm is a fast and numerically stable method for evaluating B-spline curves. It generalizes the De Casteljau algorithm for Bézier curves. It iteratively computes the curve point $S(x)$ at parameter $x$ by repeatedly linearly interpolating between control points $P_i$.
Given a degree $p$ and a knot vector $t$, the interpolated points at level $k$ are:
$$P_i^{[k]} = (1 - \alpha_i^{[k]}) P_{i-1}^{[k-1]} + \alpha_i^{[k]} P_i^{[k-1]}$$

Where the interpolation factor $\alpha$ is:
$$\alpha_i^{[k]} = \frac{x - t_i}{t_{i+p+1-k} - t_i}$$

## 2. Notation
*   $p$: The degree of the B-spline (e.g., 3 for cubic).
*   $t_i$: The knots (non-decreasing sequence of parameters).
*   $P_i$: The control points.
*   $x$: The evaluation parameter (time).
*   $k$: The current iteration depth (from 1 to $p$).

## 3. Python Syntax Expression
```python
def de_boor_algorithm(k: int, x: float, t: list[float], c: list[float], p: int) -> float:
    \"\"\"
    Evaluates the B-spline using De Boor's algorithm.
    k: Index of knot interval that contains x (t[k] <= x < t[k+1])
    c: Control points
    p: Degree of B-spline
    \"\"\"
    d = [c[j + k - p] for j in range(0, p + 1)]

    for r in range(1, p + 1):
        for j in range(p, r - 1, -1):
            alpha = (x - t[j + k - p]) / (t[j + 1 + k - r] - t[j + k - p])
            d[j] = (1.0 - alpha) * d[j - 1] + alpha * d[j]

    return d[p]
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of the alpha interpolation)*
```wat
(func $de_boor_alpha (param $x f64) (param $t_start f64) (param $t_end f64)
                     (param $d_prev f64) (param $d_curr f64) (result f64)
  (local $alpha f64)

  ;; alpha = (x - t_start) / (t_end - t_start)
  local.get $x
  local.get $t_start
  f64.sub

  local.get $t_end
  local.get $t_start
  f64.sub

  f64.div
  local.set $alpha

  ;; Result: (1 - alpha)*d_prev + alpha*d_curr
  f64.const 1.0
  local.get $alpha
  f64.sub
  local.get $d_prev
  f64.mul

  local.get $alpha
  local.get $d_curr
  f64.mul

  f64.add
)
```

## 5. Codonic Expression
Based on the Virtual Layer signal logic:
**Chain**: `ad · mu · su` (27 bits)

**Explanation**:
De Boor's algorithm represents the recursive nesting of LERP operators, resolving strictly to `ad` (Addition), `mu` (Multiplication for the $\alpha$ ratio), and `su` (Subtraction for $1 - \alpha$). The Virtual Layer relies heavily on B-Splines for clock-cycle prediction and CPU emulation throttling. Rather than tracking execution linearly, the engine uses control points (past execution metrics) to seamlessly smooth the Emulated CPU clock, avoiding harsh instruction pipeline stalls.
