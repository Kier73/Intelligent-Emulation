# Haversine Formula (Spherical Distance)

## 1. Mathematical Formula
The Haversine formula determines the great-circle distance between two points on a sphere given their longitudes and latitudes. It is critical for geographic and planetary computation where flat-plane Euclidean distances fail.
$$a = \sin^2\left(\frac{\Delta \varphi}{2}\right) + \cos(\varphi_1) \cdot \cos(\varphi_2) \cdot \sin^2\left(\frac{\Delta \lambda}{2}\right)$$
$$c = 2 \cdot \text{atan2}\left(\sqrt{a}, \sqrt{1-a}\right)$$
$$d = R \cdot c$$

## 2. Notation
*   $\varphi_1, \varphi_2$: Latitudes of point 1 and point 2 (in radians).
*   $\lambda_1, \lambda_2$: Longitudes of point 1 and point 2 (in radians).
*   $\Delta \varphi$: Difference in latitude ($\varphi_2 - \varphi_1$).
*   $\Delta \lambda$: Difference in longitude ($\lambda_2 - \lambda_1$).
*   $R$: Radius of the sphere (e.g., Earth's mean radius $\approx 6371$ km).
*   $d$: The calculated distance.

## 3. Python Syntax Expression
```python
import math

EARTH_RADIUS_KM = 6371.0

def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    \"\"\"
    Computes the great-circle distance between two GPS coordinates in km.
    Lat/Lon must be provided in degrees.
    \"\"\"
    # Convert degrees to radians
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    # Calculate a
    a = math.sin(delta_phi / 2.0)**2 + \
        math.cos(phi1) * math.cos(phi2) * \
        math.sin(delta_lambda / 2.0)**2

    # Calculate c
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))

    return EARTH_RADIUS_KM * c
```

## 4. WebAssembly (WAT) Expression
*(Macro outline representing the atan2 fallback execution)*
```wat
(func $compute_c (param $a f64) (result f64)
  ;; c = 2.0 * atan2(sqrt(a), sqrt(1-a))

  ;; y = sqrt(a)
  local.get $a
  f64.sqrt

  ;; x = sqrt(1-a)
  f64.const 1.0
  local.get $a
  f64.sub
  f64.sqrt

  ;; atan2(y, x) (Assuming an external math library call)
  call $math.atan2

  f64.const 2.0
  f64.mul
)
```

## 5. Codonic Expression
Based on the Virtual Layer coordinate geometry constraints:
**Chain**: `pw · sr · fb` (26 bits)

**Explanation**:
The Haversine logic is structurally demanding. In the Virtual Layer, trigonometric relationships in spherical coordinates map identically to Quaternion rotations. `pw` calculates the squares of the sines, `sr` performs the square root, and `fb` (Fibonacci Big / Abstract Exponential) serves as the basis for calculating the continuous angle. The `VirtualLayer` engine favors `qs2` (Slerp) when possible, but raw GPS projection relies on this structural arc measurement.
