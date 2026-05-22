# Newton-Raphson Method

## 1. Mathematical Formula
The Newton-Raphson method is a powerful root-finding algorithm that produces successively better approximations to the roots (or zeroes) of a real-valued function.
Given a function $f(x)$ and its derivative $f'(x)$, an initial guess $x_0$ is iteratively updated by:
$$x_{n+1} = x_n - \frac{f(x_n)}{f'(x_n)}$$

## 2. Notation
*   $x_n$: The current approximation of the root.
*   $x_{n+1}$: The next approximation.
*   $f(x_n)$: The function evaluated at the current approximation.
*   $f'(x_n)$: The derivative of the function evaluated at the current approximation.

## 3. Python Syntax Expression
```python
def newton_raphson(func: callable, deriv: callable, x0: float, tolerance: float = 1e-7, max_iter: int = 100) -> float:
    \"\"\"
    Finds the root of func(x) = 0 using the Newton-Raphson method.
    \"\"\"
    x_n = x0

    for _ in range(max_iter):
        f_val = func(x_n)

        # Stop if within tolerance
        if abs(f_val) < tolerance:
            return x_n

        f_prime = deriv(x_n)

        if f_prime == 0:
            raise ZeroDivisionError("Derivative is zero; Newton-Raphson fails.")

        # Update step
        x_n = x_n - (f_val / f_prime)

    raise ValueError("Did not converge within max_iter.")
```

## 4. WebAssembly (WAT) Expression
```wat
(func $newton_step (param $x_n f64) (param $f_val f64) (param $f_prime f64) (result f64)
  ;; Computes: x_n - (f_val / f_prime)

  local.get $x_n

  local.get $f_val
  local.get $f_prime
  f64.div

  f64.sub
)
```

## 5. Codonic Expression
Based on the Virtual Layer root-finding heuristics:
**Chain**: `su · dv` (17 bits)

**Explanation**:
The update step fundamentally encodes to `su` (Subtraction) and `dv` (Division). In the context of hardware synthesis (like calculating Fast Inverse Square Roots), the Newton-Raphson iteration is heavily favored. The Virtual Layer engine often pre-compiles division into an initial hardware-look-up-table guess, followed by a single Newton-Raphson `su · dv` iteration, granting highly accurate floating-point math without the physical transistor overhead of a full division ALU.
