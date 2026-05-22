# Theorem Class Index Seed

Status: seed index for the Mathematical Discovery Proof Engine
Scope: initial theorem classes mined from local Intelligent Emulation resources

This index is a small starting library. Each class records its governing
mathematics, what can be verified now, what needs formalization, and how the
class helps structural equivalence recognition.

## 1. TC_affine_mod

Local anchors:

```text
A_Infra/post_ground_compute.py
A_Infra/POST_GROUND_COMPUTE_PROOF.md
MathByte Structure Docs/26_Linear_Congruential_Generator.md
```

Law:

```text
f(x) = a*x + b mod m
```

Composition:

```text
(a_o,b_o) o (a_i,b_i) = (a_o*a_i, a_o*b_i + b_o) mod m
```

Ground theorem:

```text
f^(t-g)(f^g(x0)) = f^t(x0)
```

Current verifier:

```text
Executable receipt in navigate_post_ground(...)
```

Formalization target:

```text
Affine self-map monoid over Z/mZ.
```

Structural equivalence witness:

```text
Two affine laws are equivalent when their induced monoid actions are conjugate:
    h o f_A = f_B o h
```

Failure boundary:

```text
Non-affine byte laws do not belong to this class unless piecewise affine regions
are explicitly detected and each region carries its own guard predicate.
```

## 2. TC_modular_exponentiation

Local anchor:

```text
MathByte Structure Docs/28_Modular_Exponentiation.md
```

Law:

```text
c = m^e mod n
```

Composition:

```text
m^(a+b) = m^a * m^b
(m^a)^b = m^(a*b)
```

Verifier:

```text
Executable finite check with pow(m,e,n)
```

Formalization target:

```text
Monoid exponentiation in Z/nZ, with special group results when gcd(m,n)=1.
```

Structural equivalence witness:

```text
Exponent laws transport across monoid homomorphisms phi:
    phi(x^e) = phi(x)^e
```

Failure boundary:

```text
Division or inverse steps require unit conditions such as gcd(x,n)=1.
```

## 3. TC_linear_recurrence_daemon

Local anchors:

```text
VL_Continuity/VL_D.md
General Bit Predict/living_atlas.py
```

Law:

```text
a(n) = c1*a(n-1) + c2*a(n-2)
M(c1,c2) = [[c1,c2],[1,0]]
v_n = M^(n-1) v_1
```

Daemon identity:

```text
chi_M(x) = x^2 - c1*x - c2
lambda, mu = roots(chi_M)
```

Resurrection theorem:

```text
Four consecutive terms generically determine (c1,c2,A,B).
```

Verifier:

```text
Executable recurrence replay for bounded windows; formal target for exact proof.
```

Formalization target:

```text
Companion matrix recurrence theorem and 4-term recovery under nonzero determinant.
```

Structural equivalence witness:

```text
M_B = R M_A R^-1
```

Failure boundary:

```text
Degenerate windows with determinant zero require separate repeated-root or
constant-sequence handling.
```

## 4. TC_matrix_conjugacy

Local anchors:

```text
VL_Continuity/VL_D.md
Math Exploration/Chaotic VL CPU Exploration.md
Structural_Equivalence_Protocol.md
```

Law:

```text
M_B = R M_A R^-1
```

Invariant:

```text
det(xI - M_B) = det(xI - M_A)
```

Verifier:

```text
Symbolic matrix equality for small dimensions; proof assistant target for general theorem.
```

Formalization target:

```text
Similarity preserves characteristic polynomial, trace, determinant, and eigenvalues.
```

Structural equivalence witness:

```text
R invertible AND M_B R = R M_A
```

Failure boundary:

```text
Sharing eigenvalues is sufficient for conjugacy only under additional hypotheses
such as diagonalizability over an algebraically closed field with matching Jordan
structure. Otherwise it is only an invariant match.
```

## 5. TC_s3_rotor_navigation

Local anchors:

```text
VL_Continuity/vl_geometry.py
VL_Continuity/vl_map.py
Math Exploration/VL_Versor_unified_reference.md
```

Law:

```text
q in S3, ||q||^2 = 1
r(theta) = cos(theta) + u*sin(theta)
q_t = r(t)*q0       left chirality
q_t = q0*r(t)       right chirality
```

Distance:

```text
d_S3(q,p) = arccos(<q,p>)
```

Verifier:

```text
Executable S3 replay and Living Map evidence receipts.
```

Formalization target:

```text
Unit quaternion multiplication preserves norm; rotor timestamp formula remains
on S3 for all t.
```

Structural equivalence witness:

```text
q_B = r q_A r^-1
```

Failure boundary:

```text
Nearness in S3 is a retrieval cue, not a proof of equivalence.
```

## 6. TC_spectral_codonic_decomposition

Local anchor:

```text
Math Exploration/Spectral Codonic Decomposition.md
MathByte Structure Docs/75_Fourier_Series_Expansion.md
```

Law:

```text
SCD(j) = (1/n) * sum_k D^j(g_k)^*
w(j) = (2j+1) * ||SCD(j)||_F^2
```

Class-function/free component:

```text
SCD_free(j) = (Tr(SCD(j))/(2j+1)) * I
```

Earned component:

```text
SCD_earned(j) = SCD(j) - SCD_free(j)
```

Verifier:

```text
Numeric spectral replay up to j_max.
```

Formalization target:

```text
Peter-Weyl decomposition on compact groups, with finite-mode truncation bounds
when used computationally.
```

Structural equivalence witness:

```text
SCD_B(j) = U_j SCD_A(j) U_j^-1 for each checked j.
```

Failure boundary:

```text
Finite j_max agreement is not full spectral equality without a theorem bounding
the omitted tail.
```

## 7. TC_topological_invariant

Local anchor:

```text
MathByte Structure Docs/35_Euler_Characteristic.md
VL_Versor_unified_reference.md Section 9
```

Law:

```text
chi = V - E + F
chi = 2 - 2g for closed orientable surfaces
```

Verifier:

```text
Executable finite graph/surface count where cell complex is explicit.
```

Formalization target:

```text
Euler characteristic invariance under subdivision/homeomorphism for selected
finite complexes.
```

Structural equivalence witness:

```text
Cell-complex isomorphism preserving incidence relations.
```

Failure boundary:

```text
Equal Euler characteristic does not imply homeomorphism.
```

## 8. TC_least_squares_svd

Local anchor:

```text
MathByte Structure Docs/12_Singular_Value_Decomposition.md
```

Law:

```text
A = U Sigma V^T
x* = V Sigma^+ U^T b
```

Optimization theorem:

```text
x* = argmin_x ||A x - b||_2^2
```

Verifier:

```text
Numeric check: normal equation residual and reconstruction error.
```

Formalization target:

```text
Pseudoinverse least-squares theorem under rank assumptions.
```

Structural equivalence witness:

```text
Orthogonal changes of basis preserve singular values:
    A' = Q A P  =>  singular_values(A') = singular_values(A)
```

Failure boundary:

```text
Floating-point SVD receipts are numerical evidence, not formal proof, unless
paired with exact rational interval certificates.
```

## 9. TC_gradient_navigation

Local anchor:

```text
MathByte Structure Docs/46_Gradient_Descent.md
Math Exploration/VL compressed theory.md
Math Exploration/VL_Versor_unified_reference.md
```

Law:

```text
theta_n = theta_(n-1) - alpha * grad J(theta_(n-1))
```

Navigation interpretation:

```text
intention vector = -grad J(theta)
```

Verifier:

```text
Executable descent check for convex/quadratic objectives.
```

Formalization target:

```text
For L-smooth convex J and 0 < alpha <= 1/L:
    J(theta_{n+1}) <= J(theta_n)
```

Structural equivalence witness:

```text
Coordinate transform preserving gradient flow:
    theta' = P theta,  grad' J' = P^-T grad J
```

Failure boundary:

```text
Non-convex descent can increase loss; such events are curvature evidence, not
proof failure by themselves unless monotonic descent was claimed.
```

## 10. Index Use

Routing a new claim:

```text
TC* = argmax_TC score(TC | ClaimGraph)
```

where:

```text
score = alpha*operator_match
      + beta*invariant_match
      + gamma*available_verifier
      + delta*prior_receipts
      - rho*known_failure_risk
```

The selected class must still pass its verifier. This index only narrows the
search; it never certifies the result.
