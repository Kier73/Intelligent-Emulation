# Phong Specular Reflection

## 1. Mathematical Formula
The Phong reflection model extends Lambertian diffuse shading by adding specular highlights (the shiny reflection of light on a surface). The specular intensity relies on the angle between the viewer's eye vector $V$ and the ideal reflection vector $R$ of the light source.
The reflection vector $R$ is calculated as:
$$\mathbf{R} = 2(\mathbf{N} \cdot \mathbf{L})\mathbf{N} - \mathbf{L}$$

The specular intensity is then:
$$I_s = k_s \cdot I_l \cdot \max(0, \mathbf{R} \cdot \mathbf{V})^n$$

Where $n$ (the shininess constant or "Phong exponent") dictates the size and sharpness of the highlight. High $n$ produces small, sharp highlights.

## 2. Notation
*   $\mathbf{L}$: Normalized vector to the light source.
*   $\mathbf{N}$: Normalized surface normal.
*   $\mathbf{R}$: The normalized reflection vector.
*   $\mathbf{V}$: Normalized vector pointing to the viewer/camera.
*   $k_s$: Specular reflection coefficient.
*   $n$: Shininess exponent.

## 3. Python Syntax Expression
```python
import numpy as np

def compute_phong_specular(N: np.ndarray, L: np.ndarray, V: np.ndarray, ks: float, shininess: float) -> float:
    \"\"\"
    Computes the specular intensity multiplier using the Phong model.
    \"\"\"
    n_dot_l = np.dot(N, L)

    # If light is behind the surface, no specular highlight
    if n_dot_l <= 0:
        return 0.0

    # Calculate Reflection vector: R = 2*(N.L)*N - L
    R = 2.0 * n_dot_l * N - L

    # R dot V
    r_dot_v = np.dot(R, V)

    # Constrain and raise to shininess power
    specular_factor = max(0.0, r_dot_v) ** shininess

    return ks * specular_factor
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of the specular constraint and exponentiation)*
```wat
(func $specular_power (param $r_dot_v f64) (param $shininess f64) (result f64)
  ;; max(0, r_dot_v)
  local.get $r_dot_v
  f64.const 0.0
  call $math.max_f64

  ;; Apply shininess power
  local.get $shininess
  call $math.pow
)
```

## 5. Codonic Expression
Based on the Virtual Layer tensor operations:
**Chain**: `dp2 · lo · pw` (27 bits)

**Explanation**:
The core of Phong shading resolves to `dp2` (Dot Product), `lo` (Logical Threshold / Max), and `pw` (Exponentiation). In hardware architecture, this sequence is identical to calculating the Softplus or GELU attention weights in Transformer models. By mapping the exponent `pw` dynamically, the Virtual Layer Synthesizer can transition seamlessly from rendering 3D graphics on the Emulated FPGA to computing attention masks for Large Language Models using the exact same silicon gates.
