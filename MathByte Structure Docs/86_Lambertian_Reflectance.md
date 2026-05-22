# Lambertian Reflectance (Diffuse Shading)

## 1. Mathematical Formula
Lambert's cosine law dictates that the radiant intensity observed from an ideal diffusely reflecting surface is directly proportional to the cosine of the angle $\theta$ between the direction of the incident light and the surface normal. In vector math, this cosine is computed using the dot product of the normalized light vector $L$ and the normalized surface normal $N$.
$$I_d = k_d \cdot I_l \cdot \max(0, \mathbf{N} \cdot \mathbf{L})$$

## 2. Notation
*   $I_d$: The resulting diffuse light intensity (color).
*   $k_d$: The diffuse reflection coefficient (material color).
*   $I_l$: The intensity/color of the light source.
*   $\mathbf{N}$: The unit surface normal vector.
*   $\mathbf{L}$: The unit direction vector from the surface to the light source.
*   $\max(0, \dots)$: Prevents light originating from behind the surface from illuminating it.

## 3. Python Syntax Expression
```python
import numpy as np

def compute_lambertian_diffuse(N: np.ndarray, L: np.ndarray, base_color: np.ndarray, light_intensity: float) -> np.ndarray:
    \"\"\"
    Computes the Lambertian diffuse shading color.
    N and L must be normalized.
    \"\"\"
    # Calculate N dot L
    n_dot_l = np.dot(N, L)

    # Constrain to >= 0
    diffuse_factor = max(0.0, n_dot_l)

    # Calculate final color
    return base_color * light_intensity * diffuse_factor
```

## 4. WebAssembly (WAT) Expression
```wat
(func $lambertian_factor (param $Nx f64) (param $Ny f64) (param $Nz f64)
                         (param $Lx f64) (param $Ly f64) (param $Lz f64) (result f64)
  ;; N dot L
  local.get $Nx
  local.get $Lx
  f64.mul

  local.get $Ny
  local.get $Ly
  f64.mul
  f64.add

  local.get $Nz
  local.get $Lz
  f64.mul
  f64.add

  ;; max(0, n_dot_l)
  f64.const 0.0
  call $math.max_f64
)
```

## 5. Codonic Expression
Based on the Virtual Layer signal clipping:
**Chain**: `dp2 · lo · mu` (27 bits)

**Explanation**:
Diffuse light rendering relies on `dp2` (Dot Product) combined with `lo` (Logical Max operator) to prevent negative energy overflow, and `mu` (Multiplication to scale the color). In the Codonic architecture, this same logic sequence is used as a ReLU (Rectified Linear Unit) activation function in artificial neural networks. The hardware synthesizer identically constructs light physics and neural activations using this shared 3-codon topology.
