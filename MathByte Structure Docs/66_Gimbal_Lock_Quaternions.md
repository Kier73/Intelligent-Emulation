# Gimbal Lock (Euler Angles to Quaternions)

## 1. Mathematical Formula
Gimbal lock is the loss of one degree of freedom in a three-dimensional, three-gimbal mechanism that occurs when the axes of two of the three gimbals are driven into a parallel configuration. To avoid this mathematically, rotations are converted from Euler angles (Roll, Pitch, Yaw) into Quaternions.
Given Euler angles $(\phi, \theta, \psi)$, the equivalent unit quaternion $q = w + xi + yj + zk$ is:
$$w = \cos\left(\frac{\phi}{2}\right)\cos\left(\frac{\theta}{2}\right)\cos\left(\frac{\psi}{2}\right) + \sin\left(\frac{\phi}{2}\right)\sin\left(\frac{\theta}{2}\right)\sin\left(\frac{\psi}{2}\right)$$
$$x = \sin\left(\frac{\phi}{2}\right)\cos\left(\frac{\theta}{2}\right)\cos\left(\frac{\psi}{2}\right) - \cos\left(\frac{\phi}{2}\right)\sin\left(\frac{\theta}{2}\right)\sin\left(\frac{\psi}{2}\right)$$
$$y = \cos\left(\frac{\phi}{2}\right)\sin\left(\frac{\theta}{2}\right)\cos\left(\frac{\psi}{2}\right) + \sin\left(\frac{\phi}{2}\right)\cos\left(\frac{\theta}{2}\right)\sin\left(\frac{\psi}{2}\right)$$
$$z = \cos\left(\frac{\phi}{2}\right)\cos\left(\frac{\theta}{2}\right)\sin\left(\frac{\psi}{2}\right) - \sin\left(\frac{\phi}{2}\right)\sin\left(\frac{\theta}{2}\right)\cos\left(\frac{\psi}{2}\right)$$

## 2. Notation
*   $\phi$: Roll angle (rotation around X-axis).
*   $\theta$: Pitch angle (rotation around Y-axis).
*   $\psi$: Yaw angle (rotation around Z-axis).
*   $q$: The resultant 4-dimensional unit quaternion.

## 3. Python Syntax Expression
```python
import math
import numpy as np

def euler_to_quaternion(roll: float, pitch: float, yaw: float) -> np.ndarray:
    \"\"\"
    Converts intrinsic Euler angles to a Quaternion [w, x, y, z].
    \"\"\"
    cr = math.cos(roll * 0.5)
    sr = math.sin(roll * 0.5)
    cp = math.cos(pitch * 0.5)
    sp = math.sin(pitch * 0.5)
    cy = math.cos(yaw * 0.5)
    sy = math.sin(yaw * 0.5)

    w = cr * cp * cy + sr * sp * sy
    x = sr * cp * cy - cr * sp * sy
    y = cr * sp * cy + sr * cp * sy
    z = cr * cp * sy - sr * sp * cy

    return np.array([w, x, y, z])
```

## 4. WebAssembly (WAT) Expression
*(Macro outline of quaternion W component calculation)*
```wat
(func $quat_w (param $cr f64) (param $sr f64) (param $cp f64) (param $sp f64) (param $cy f64) (param $sy f64) (result f64)
  ;; w = cr * cp * cy + sr * sp * sy

  ;; cr * cp * cy
  local.get $cr
  local.get $cp
  f64.mul
  local.get $cy
  f64.mul

  ;; sr * sp * sy
  local.get $sr
  local.get $sp
  f64.mul
  local.get $sy
  f64.mul

  ;; Add
  f64.add
)
```

## 5. Codonic Expression
Based on the Virtual Layer topological base:
**Chain**: `qs2` (8 bits)

**Explanation**:
The `qs2` (Quaternion Slerp/Space) codon represents the native 3D/4D coordinate system of the Virtual Layer Engine. The system actively avoids Euler-angle mathematics because linear operations in angular space inevitably cause the simulation logic to "Gimbal Lock" (crash or diverge). By encoding logic paths purely as quaternions via `qs2`, the hardware ensures that transitions across the execution manifold are always shortest-path and continuous, bypassing software singularities entirely.
