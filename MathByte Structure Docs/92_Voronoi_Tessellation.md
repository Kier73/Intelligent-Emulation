# Voronoi Tessellation

## 1. Mathematical Formula
A Voronoi tessellation divides a plane (or n-dimensional space) into regions based on the distance to a specific set of points (seeds). For each seed point, there is a corresponding region consisting of all points closer to that seed than to any other.
For a set of seeds $S = \{s_1, s_2, \dots, s_n\}$, the Voronoi cell $R_k$ for a seed $s_k$ is:
$$R_k = \{ x \in X \mid d(x, s_k) \le d(x, s_j) \text{ for all } j \neq k \}$$

Where $d(x, s)$ is the Euclidean distance:
$$d(x, s) = \sqrt{\sum (x_i - s_i)^2}$$

## 2. Notation
*   $X$: The metric space.
*   $s_k$: The coordinate vector of the seed point.
*   $d$: The distance function (usually Euclidean squared distance is used to save processing power, as $d^2 < d_2^2 \iff d < d_2$).

## 3. Python Syntax Expression
*(Brute-force nearest neighbor evaluation for a single coordinate)*
```python
import math

def get_voronoi_cell_id(x: float, y: float, seeds: list[tuple[float, float]]) -> int:
    \"\"\"
    Returns the index of the nearest seed point (defines the Voronoi cell).
    Uses squared distance to avoid math.sqrt() overhead.
    \"\"\"
    if not seeds:
        return -1

    closest_index = 0
    min_dist_sq = float('inf')

    for i, (sx, sy) in enumerate(seeds):
        dx = x - sx
        dy = y - sy
        dist_sq = dx*dx + dy*dy

        if dist_sq < min_dist_sq:
            min_dist_sq = dist_sq
            closest_index = i

    return closest_index
```

## 4. WebAssembly (WAT) Expression
```wat
(func $closest_seed (param $x f64) (param $y f64) (param $seeds_ptr i32) (param $len i32) (result i32)
  (local $min_dist f64)
  (local $closest i32)
  (local $i i32)
  (local $sx f64)
  (local $sy f64)

  (local.set $min_dist (f64.const 1e300))
  (local.set $closest (i32.const -1))
  (local.set $i (i32.const 0))

  (loop $loop
    ;; Load sx, sy
    ...

    ;; Calculate dist_sq = (x-sx)^2 + (y-sy)^2
    local.get $x
    local.get $sx
    f64.sub
    local.tee $dx
    local.get $dx
    f64.mul

    local.get $y
    local.get $sy
    f64.sub
    local.tee $dy
    local.get $dy
    f64.mul

    f64.add
    local.tee $dist_sq

    ;; if dist_sq < min_dist
    local.get $min_dist
    f64.lt
    (if
      (then
        local.get $dist_sq
        local.set $min_dist
        local.get $i
        local.set $closest
      )
    )

    ;; loop iter
    ...
  )
  local.get $closest
)
```

## 5. Codonic Expression
Based on the Virtual Layer hardware mapping:
**Chain**: `su · sq · ad · lo` (36 bits)

**Explanation**:
This geometric operation relies on `su` (Subtraction for $\Delta X, \Delta Y$), `sq` (Squaring), `ad` (Adding to form $D^2$), and `lo` (Logical minimum thresholding to select the closest seed). The Virtual Layer utilizes Voronoi mapping to assign computational domains to multiple processor cores. The "Seeds" are the physical ALU locations on the FPGA, and the Voronoi algorithm structurally guarantees that software routines are executed by the closest physical hardware unit, minimizing data-bus travel latency.
