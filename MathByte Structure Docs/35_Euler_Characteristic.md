# Euler Characteristic (Topology)

## 1. Mathematical Formula
The Euler characteristic $\chi$ is a topological invariant, a number that describes a topological space's shape or structure regardless of the way it is bent. For polyhedra (and planar graphs), Euler's formula states:
$$\chi = V - E + F$$

For surfaces, the Euler characteristic is related to the genus $g$ (the number of "holes"):
$$\chi = 2 - 2g$$

## 2. Notation
*   $\chi$: The Euler characteristic.
*   $V$: The number of vertices (corners).
*   $E$: The number of edges.
*   $F$: The number of faces.
*   $g$: The genus of the surface.

## 3. Python Syntax Expression
```python
def euler_characteristic(vertices: int, edges: int, faces: int) -> int:
    \"\"\"
    Computes the Euler characteristic of a polyhedron.
    \"\"\"
    return vertices - edges + faces

def verify_platonic_solid(V: int, E: int, F: int) -> bool:
    \"\"\"
    For any convex polyhedron (like Platonic solids), chi must equal 2.
    \"\"\"
    return euler_characteristic(V, E, F) == 2

def genus_from_characteristic(chi: int) -> float:
    \"\"\"
    Calculates the number of holes (genus) for a closed orientable surface.
    \"\"\"
    return (2 - chi) / 2
```

## 4. WebAssembly (WAT) Expression
```wat
(func $euler_char (param $V i32) (param $E i32) (param $F i32) (result i32)
  ;; Computes V - E + F
  local.get $V
  local.get $E
  i32.sub
  local.get $F
  i32.add
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `su · ad` (18 bits)

**Explanation**:
This foundational sequence (`su` subtract, `ad` add) maps directly to the $V - E + F$ relation. In the context of the Virtual Layer, this metric is used by the topological engine (`manifold_generator.py`) to understand the shape of the execution graph. If a sub-graph of code has an Euler characteristic that matches an existing hardware fabric block, the Virtual Layer can dynamically synthesize the new software structure into the existing hardware constraints.
