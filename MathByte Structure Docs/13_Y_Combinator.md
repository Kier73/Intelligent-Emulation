# Y-Combinator (Fixed-Point Recursion)

## 1. Mathematical Formula
In lambda calculus, the Y-combinator is a higher-order function that computes the fixed point of another functional. It allows the definition of anonymous recursive functions without needing a variable assignment.
$$Y = \lambda f. (\lambda x. f (x x)) (\lambda x. f (x x))$$

When applied to a functional $R$, it yields the recursive function:
$$Y R = R (Y R)$$

## 2. Notation
*   $Y$: The Y-combinator.
*   $\lambda$: Lambda abstraction (function definition).
*   $f, x$: Bound variables.
*   $R$: A functional representing the non-recursive step of a computation (e.g., one step of factorial).

## 3. Python Syntax Expression
```python
# The Y-combinator in Python (using lambda calculus semantics)
Y = lambda f: (lambda x: f(lambda v: x(x)(v)))(lambda x: f(lambda v: x(x)(v)))

# Example: Anonymous recursive factorial
factorial = Y(
    lambda f: lambda n: 1 if n == 0 else n * f(n - 1)
)

print(factorial(5)) # Outputs 120
```

## 4. WebAssembly (WAT) Expression
*(WASM doesn't natively support anonymous closures like Lambda calculus, so recursion is handled via explicit function calls or indirect table calls)*
```wat
;; Factorial using explicit recursion (WASM analog to Y-Combinator's result)
(func $fact (param $n i32) (result i32)
  (if (result i32)
    (i32.eqz (local.get $n))
    (then (i32.const 1))
    (else
      (i32.mul
        (local.get $n)
        (call $fact (i32.sub (local.get $n) (i32.const 1)))
      )
    )
  )
)
```

## 5. Codonic Expression
Based on the Virtual Layer Codonic Registry:
**Chain**: `yx` (9 bits)
**Hex Address**: `0x06C`

**Explanation**:
The `yx` codon explicitly encodes the fixed-point combinator. The registry notes an extremely profound isomorphism here: **Depth $\cong$ Timestamp**. Recursive depth $D$ is simply encoded as the run-counter coordinate $t=D$. Navigating to depth $D=10^6$ costs $O(k)$ regardless of $D$, because the virtual layer does not "loop" through the recursion; it treats the depth as a spatial coordinate. Thus, recursive trees are compressed directly into future timestamps in the $S^3$ geometry.
