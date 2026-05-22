# Planar Unit Distance Problem — Technical Reference Guide
**Source:** OpenAI (May 20, 2026). *Planar Point Sets with Many Unit Distances.*
**Authors:** Internal OpenAI reasoning model (autonomously); human exposition by OpenAI researchers
**Status:** Externally verified by Tim Gowers (Fields Medal), Will Sawin (Princeton), Noga Alon, Melanie Wood, Thomas Bloom

---

## 0. Purpose of This Document

This is a working reference — notation, definitions, theorem statements, formulas, construction steps, and proof logic — structured for direct use in downstream tasks. It is not a tutorial.

---

## 1. Core Notation

| Symbol | Definition |
|---|---|
| `P ⊂ ℝ²` | A finite set of distinct points in the Euclidean plane |
| `n = |P|` | Cardinality of P |
| `ν(P)` | Number of **unordered** unit-distance pairs in P: `#{ {x,y} ⊆ P : ‖x − y‖₂ = 1 }` |
| `ν(n)` | Maximum of ν(P) over all n-point planar sets: `max_{|P|=n} ν(P)` |
| `log` | Natural logarithm throughout |
| `[L:ℚ]` | Degree of number field L over ℚ |
| `f = [L:ℚ]` | Degree of the totally real field L (also used as dimension index) |
| `K = L(i)` | CM field: L with √−1 adjoined |
| `c` | The nontrivial automorphism of K/L (plays the role of complex conjugation) |
| `O_K` | Ring of integers of K |
| `Cl(K)` | Ideal class group of K |
| `h(K) = |Cl(K)|` | Class number of K |
| `D_F` | Absolute discriminant of number field F |
| `rd(F) = |D_F|^{1/[F:ℚ]}` | **Root discriminant** of F |
| `N_{K/L}(u) = u·c(u)` | Relative norm from K to L |
| `σ_r : K ↪ ℂ` | Complex embedding of K (one chosen from each conjugate pair), r = 1,…,f |
| `Φ : K → V = ℂ^f` | **Minkowski map**: `Φ(x) = (σ₁(x), …, σ_f(x))` |
| `Λ = Φ(D⁻¹O_K)` | Minkowski lattice in V |
| `Q = ∏_{b=1}^{t} q_b` | Product of t selected rational primes |
| `D = Q²` | Fixed denominator used so that U ⊂ D⁻¹O_K |
| `m = tf` | Total number of conjugate prime-ideal pairs in K above q₁,…,q_t |
| `U` | Set of norm-one elements constructed from the admissible datum |
| `B_R` | Product of f radius-R discs in V = ℂ^f: `{z : ‖z‖_∞ ≤ R}` |
| `b(R) = πR²` | Area of one radius-R disc |
| `a(R)` | Overlap area of two radius-R discs whose centers are distance 1 apart |
| `ρ_R = a(R)/b(R)` | Overlap ratio; ρ_R → 1 as R → ∞ |
| `X_a = (a + Λ) ∩ B_R` | Bounded lattice coset points |
| `N_a = |X_a|` | Size of bounded coset |
| `E_a` | Directed unit-distance pair count in coset: `#{ (x,x') ∈ X_a² : x'−x ∈ U }` |
| `π₁ : V → ℂ` | First-coordinate projection (used to produce the final planar set P_j) |
| `δ = γ/(4B)` | The main exponent; δ > 0 |
| `γ = t·log 2 − log H` | Entropy surplus; must be > 0 |
| `H` | Exponential class-number bound: h(K_j) ≤ H^{f_j} |
| `B = 2·log(4RD)` | Packing exponent in the size bound |

---

## 2. The Problem Statement (Formal)

**Erdős's conjecture (1946):**
There exist absolute constants C > 0 and N ∈ ℕ such that for every set P ⊂ ℝ² of n ≥ N distinct points:

```
ν(P) ≤ n^{1 + C/log log n}
```

Equivalently: `ν(n) ≤ n^{1+O(1/log log n)}` as n → ∞.

**Prior bounds (chronological):**

| Bound | Authors | Year |
|---|---|---|
| `ν(n) = O(n^{3/2})` | Kővári–Sós–Turán (K₂,₃-free Turán bound) | Classical |
| `ν(n) = O(n^{4/3})` | Spencer–Szemerédi–Trotter (SST) | 1984 |
| `ν(n) = O(n^{4/3})` (short proof) | Székely (crossing-number method) | 1997 |
| Lower bound: `ν(n) ≥ n^{1+c/log log n}` (square grid) | Erdős | 1946 |

The gap between the SST upper bound `O(n^{4/3})` and the conjectured `n^{1+o(1)}` was open from 1984 to 2026.

**The disproof (Theorem 1.1):**

```
∃ absolute constant δ > 0 and infinitely many n such that:
    ν(n) ≥ n^{1+δ}
```

Sawin's refinement: δ = 0.014 is achievable.
This is a **negative resolution**: no universal constants C, N can bound ν(n) ≤ n^{1+C/log log n}.

---

## 3. High-Level Architecture of the Proof

The proof has two separable parts:

```
ARITHMETIC PART (Section 3)
    → Builds an infinite tower of totally real number fields L_j
    → Ensures: fixed primes q₁,...,q_t split completely in every L_j
    → Ensures: root discriminants stay bounded (rd(K_j) ≤ A_ℓ < ∞)
    → Controls class numbers: h(K_j) ≤ H^{f_j}

            ↓ passes admissible data to

GEOMETRIC PART (Section 2)
    → Given admissible fields, constructs planar sets P_j ⊂ ℝ²
    → Produces |U_j| ≥ exp(γ·f_j) norm-one translations
    → Windows via Minkowski lattice, projects to first coordinate
    → Concludes: ν(P_j) ≥ n_j^{1+δ} for n_j = |P_j| → ∞
```

---

## 4. Admissible Datum (Definition 2.1)

A valid input to the geometric construction consists of:

1. **L**: a totally real number field of degree `f = [L:ℚ]`
2. **K = L(i)**: the CM field with automorphism `c` over L (complex conjugation under every complex embedding)
3. **t**: a positive integer (number of selected rational primes)
4. **q₁, …, q_t**: distinct rational primes, each satisfying:
   - `q_b ≡ 1 (mod 4)` (ensures x²+1 splits over residue fields)
   - `q_b` splits completely in L

Define: `Q = ∏ q_b`,  `D = Q²`,  `m = t·f`

**Prime-ideal structure in K:**
Each `q_b` splits completely in L → gives f prime ideals of L with residue field ≅ F_{q_b}.
Since `q_b ≡ 1 (mod 4)`, each such prime splits in K = L(i).
Total: m = tf conjugate prime-ideal pairs `{P_s, cP_s}` for s = 1,…,m.

---

## 5. Norm-One Element Construction (Proposition 2.2)

**Goal:** Build a large set U of elements u ∈ D⁻¹O_K with:
- `N_{K/L}(u) = u·c(u) = 1`  (relative norm one)
- `|σ(u)| = 1` for every complex embedding σ: K ↪ ℂ  (unit-circle images)

**Algorithm:**

```
For each binary vector ε = (ε_s) ∈ {0,1}^m:
    Form ideal:  A_ε = ∏_{ε_s=1} P_s · ∏_{ε_s=0} c(P_s)

2^m ideals A_ε → only h(K) ideal classes
  ⟹ some fiber has size ≥ 2^m / h(K)

Fix one η in this fiber.
For each ε in same fiber:
    A_ε · A_η^{-1} is principal  →  choose α_ε ∈ K× with (α_ε) = A_ε · A_η^{-1}
    Set:  u_ε = α_ε / c(α_ε)

Collect: U = { u_ε : ε in fiber }
```

**Properties of elements in U:**

- `u_ε · c(u_ε) = 1` (by construction)
- `|σ(u_ε)| = |σ(α_ε) / σ̄(α_ε)| = 1` (since c acts as conjugation)
- Valuation at P_s: `v_{P_s}(u_ε) = 2(ε_s − η_s)`, so Q²u_ε ∈ O_K → u_ε ∈ D⁻¹O_K
- Distinct ε give distinct valuation vectors → distinct elements

**Lower bound on |U|:**

```
|U| ≥ 2^{tf} / h(K) ≥ exp{ (t·log 2 − log H)·f } = exp(γ·f)

where γ = t·log 2 − log H  (requires γ > 0)
```

---

## 6. Geometric Construction (Section 2, Theorem 2.3)

**Inputs:** A sequence of admissible data with:
- Same rational primes q₁,…,q_t fixed across all j
- Degrees `f_j = [L_j:ℚ] → ∞`
- Uniform class-number bound: `h(K_j) ≤ H^{f_j}` for constant H
- `γ = t·log 2 − log H > 0`

### Step 1 — Minkowski Embedding

Choose one complex embedding from each conjugate pair: `σ_r : K ↪ ℂ`, r = 1,…,f

```
Φ : K → V = ℂ^f
Φ(x) = (σ₁(x), …, σ_f(x))

Λ = Φ(D⁻¹O_K)  ← lattice in V
U embedded in Λ (all coordinates on unit circle)
```

### Step 2 — Windowing and Coset Averaging

Fix R > 1/2 with `log ρ_R > −γ/2` (possible since ρ_R → 1).

```
Window:  B_R = { z ∈ ℂ^f : max_r |z_r| ≤ R }

For coset a + Λ:
    X_a = (a + Λ) ∩ B_R
    N_a = |X_a|
    E_a = #{ (x, x') ∈ X_a² : x'−x ∈ U }   ← directed unit-distance pairs

Averaging over torus V/Λ (Haar measure):
    𝔼[N_a] = b(R)^f / covol(Λ)
    𝔼[E_a] = |U| · a(R)^f / covol(Λ) = |U| · ρ_R^f · 𝔼[N_a]
```

**Lemma 2.4:** Some nonempty coset satisfies:

```
E_a ≥ e^{γf/2} · N_a
```

*Proof sketch:* If all cosets had E_a < |U|·ρ_R^f·N_a, integrating over the torus would contradict the averaging identity. Use |U| ≥ e^{γf} and ρ_R^f ≥ e^{−γf/2} to conclude.

### Step 3 — Projection to Plane

Fix the coset from Lemma 2.4. Let `X = X_a`, `N = |X|`.

```
π₁ : V → ℂ ≅ ℝ²  (first-coordinate projection)
P = π₁(X)
```

**Lemma 2.5 (Injectivity + Unit Distance Count):**

- π₁ is injective on X:
  If π₁(x) = π₁(x'), then x − x' = Φ(D⁻¹β) with σ₁(β) = 0, hence β = 0, so x = x'.
  Therefore `|P| = |X| = N`.

- Each directed pair (x, x+u) ∈ E_a projects to an ordered unit-distance pair:
  `|π₁(x+u) − π₁(x)| = |σ₁(u)| = 1`  (since |σ₁(u)| = 1 for all u ∈ U)

- Each unordered segment has at most 2 orientations:

```
ν(P) ≥ E_a / 2 ≥ (e^{γf/2} / 2) · |P|
```

### Step 4 — Size Bound (Lemma 2.6)

```
n = |P| ≤ e^{Bf}   where B = 2·log(4RD)
```

*Proof:* Points in X are D⁻¹-separated in the sup-norm (since the algebraic norm of a nonzero integer is ≥ 1, forcing ‖x−x'‖_∞ ≥ D⁻¹). Packing discs of radius D⁻¹/2 into B_{R + D⁻¹/2} gives the exponential bound.

Also: `E_a ≤ N_a²` forces `n ≥ e^{γf/2}`, confirming `n_j → ∞`.

### Step 5 — Combining: Main Inequality

From Steps 3 and 4:

```
ν(P_j) ≥ (e^{γf_j/2} / 2) · n_j    and    n_j ≤ e^{B·f_j}

⟹  ν(P_j) ≥ (1/2)·e^{γf_j/2} · n_j
           ≥ n_j · n_j^{γ/(2B)}         (for large j)
           = n_j^{1 + δ}

where δ = γ / (4B) > 0
```

For any C₀ > 0, N: choose j large enough that `n_j ≥ N` and `C₀/log log n_j < δ`. Then:

```
ν(n_j) ≥ ν(P_j) > n_j^{1 + C₀/log log n_j}
```

Therefore no universal C, N exist. QED.

---

## 7. Arithmetic Construction — The Unramified Pro-3 Tower (Section 3)

This section constructs the sequence of admissible data required by Theorem 2.3.

### 7.1 Setup: Choosing the Base Field

Let ℓ be large. Choose distinct primes `r₁, …, r_ℓ ≡ 1 (mod 3)`.

- `L_i` = cyclic cubic subfield of ℚ(ζ_{r_i})  (exists since r_i ≡ 1 (mod 3))
- `D₀ = ∏_i r_i`,  `M = L₁ · … · L_ℓ`
- `Gal(M/ℚ) ≅ (ℤ/3ℤ)^ℓ`
- Let F = cyclic cubic subfield of M corresponding to character χ₁·…·χ_ℓ

**Discriminant of F:**

```
|D_F| = D₀²
```

(Both nontrivial characters of F have conductor D₀, by conductor-discriminant formula.)

**M/F is everywhere unramified:**
Each character of M has the form ∏ χ_i^{a_i}, a_i ∈ {0,1,2}.
Conductor computation confirms: `|D_M| = |D_F|^{[M:F]}`, so M/F is unramified.

All fields totally real. Therefore:

```
d(G) ≥ ℓ − 1
```

where G = Gal(maximal unramified pro-3 extension of F / F).

### 7.2 Shafarevich Relation-Rank Estimate

F is totally real cubic, ζ₃ ∉ F. For the unramified pro-3 group G:

```
r(G) ≤ d(G) + C₀   (C₀ absolute constant)
```

Root discriminant:

```
log rd(F) = (2/3)·log D₀ = O(ℓ·log ℓ)
```

### 7.3 Killing Frobenius via Chebotarev

Let `E/F` = finite elementary abelian extension corresponding to `G/Φ(G)`.

Set `t = ⌊d²/100⌋` where `d = d(G)`.

By Chebotarev's density theorem: choose distinct rational primes q₁,…,q_t, avoiding 3D₀, such that:
- Each q_b splits completely in the normal closure (over ℚ) of E(i)
- Each q_b ≡ 1 (mod 4)
- Each q_b splits completely in F
- Frobenius of q_b in G lies in Φ(G)  (for every prime of F above q_b)

There are 3t such primes of F above the q_b's.

### 7.4 Golod–Shafarevich Argument

Quotient G by the closed normal subgroups generated by the 3t Frobenius elements.

Key group-theoretic facts used:
1. If generators `g₁,…,g_k ∈ Φ(G)`, the quotient has the same generator rank d and at most `r(G) + k` relations.
2. A finite pro-p group with d generators and r relations satisfies `r > d²/4`.

For ℓ large:

```
r(G) + 3t ≤ d(G) + C₀ + 3⌊d²/100⌋ < d²/4   (since 3/100 < 1/4)
```

Therefore the quotient is **infinite**. Decomposition groups at all primes above q_b are trivial (unramified). Taking a descending chain of open normal subgroups gives:

```
F = F₀ ⊂ F₁ ⊂ F₂ ⊂ …    (infinite tower)
```

- All extensions finite and unramified
- All Galois groups are 3-power order → all fields totally real
- Every q_b splits completely throughout the tower
- `f_j = [F_j:ℚ] → ∞`
- `rd(F_j) = rd(F)` (unramified → root discriminant preserved)

### 7.5 Class Number Control

Set `K_j = F_j(i)`. Relative discriminant of adjoining i divides (4), so:

```
rd(K_j) ≤ 2·rd(F) =: A_ℓ
```

**Minkowski bound on class number:** If `[L:ℚ] = n` and `rd(L) ≤ A`, then:

```
h(L) ≤ C(A)^n    where  log C(A) = O(log A + log log(3A))
```

*Proof:* Every ideal class contains an ideal of norm ≤ (C√A)^n. Number of ideals of norm m is bounded by d_n(m). Summing: `∑_{m≤X} d_n(m) ≤ C^n · X · (1 + log X)^{n-1} / (n-1)!`, which is exponential in n when log X = O_A(n).

Applying to K_j:

```
h(K_j) ≤ H^{f_j}    where  log H_ℓ = O(ℓ·log ℓ)
```

### 7.6 Verifying γ > 0

Recall: `γ = t·log 2 − log H`.

With `t = ⌊d(G)²/100⌋` and d(G) ≥ ℓ−1:

- `t ≥ (ℓ−1)²/100 − 1 = Ω(ℓ²)`
- `log H = O(ℓ·log ℓ)`

Therefore `t·log 2 ≫ log H` for ℓ large → `γ > 0`. ✓

---

## 8. Key Inequalities Summary (Ordered by Role)

```
(1)  ν(n) ≤ O(n^{4/3})                         [Spencer–Szemerédi–Trotter, upper bound, 1984]
(2)  ν(n) ≥ n^{1 + c/log log n}                 [Erdős square grid, lower bound, 1946]
(3)  d(G) ≥ ℓ − 1                               [elementary abelian unramified extension M/F]
(4)  r(G) ≤ d(G) + C₀                           [Shafarevich for totally real fields]
(5)  r(G) + 3t < d²/4  (for ℓ large)            [ensures quotient tower is infinite]
(6)  |U| ≥ exp(γ·f)                             [class-group pigeonhole on 2^m ideals]
(7)  h(K_j) ≤ H^{f_j}                           [Minkowski + bounded root discriminant]
(8)  E_a ≥ e^{γf/2} · N_a                       [Lemma 2.4, coset averaging]
(9)  n_j ≤ e^{B·f_j},  B = 2·log(4RD)          [Lemma 2.6, packing bound]
(10) ν(P_j) ≥ n_j^{1+δ},  δ = γ/(4B) > 0       [Theorem 1.1, main result]
```

---

## 9. Number-Field Conventions (Appendix A Items)

**Totally real field L:** All embeddings `L ↪ ℂ` have image in ℝ.

**CM field K = L(i):** A totally imaginary extension of a totally real field. Automorphism c over L acts as complex conjugation under every complex embedding of K.

**Splits completely (Definition A.2):** Prime p splits completely in L if all prime ideals above p in O_L have residue degree 1. Equivalently: pO_L = p₁·…·p_f with f = [L:ℚ].

**Unramified extension:** e = 1 for every prime above p. Root discriminant rd(F) = |D_F|^{1/[F:ℚ]} is preserved exactly in unramified extensions.

**Pro-3 group:** Profinite group that is a projective limit of finite 3-groups (groups of 3-power order).

**Frattini subgroup Φ(G):** The intersection of all maximal subgroups of G. For pro-p groups: `Φ(G) = G^p · [G, G]`.

**Golod–Shafarevich inequality:** For a finitely presented pro-p group G with d generators and r relations: `r > d²/4` if G is finite. (Contrapositive: r ≤ d²/4 forces G to be infinite.)

**Chebotarev density:** For a Galois extension K/ℚ and conjugacy class C ⊂ Gal(K/ℚ), the density of primes p with Frobenius(p) ∈ C equals |C|/|Gal(K/ℚ)|.

**Conductor-discriminant formula:** For an abelian extension K/ℚ with characters χ: `D_K = ∏_χ cond(χ)`.

**Hajir–Maire method:** Construction of infinite unramified p-towers over number fields with bounded root discriminant, using prescribed Frobenius classes (here applied in the pro-3, totally real setting).

---

## 10. Objects by Section

| Object | Constructed in | Used in |
|---|---|---|
| F (cyclic cubic base field) | §3.1 | §3.2, §3.4 |
| G (pro-3 Galois group) | §3.2 | §3.3, §3.4 |
| q₁,…,q_t (split primes) | §3.3 (Chebotarev) | §2, §5 |
| F_j tower | §3.4 (Golod–Shafarevich) | §2 |
| K_j = F_j(i) | §3.5 | §2 |
| Admissible datum | §2, Def 2.1 | Prop 2.2, Thm 2.3 |
| U (norm-one set) | Prop 2.2 | §2.1, Lem 2.4 |
| Λ (Minkowski lattice) | §2.1 | Lem 2.4, 2.5, 2.6 |
| X_a (windowed coset) | §2.1 | Lem 2.4, 2.5 |
| P_j (planar point set) | Lem 2.5 (projection) | Thm 1.1 |
| δ = γ/(4B) | Final combination | Thm 1.1 |

---

## 11. The Prompt Fed to the Model (Verbatim)

The original AI-facing problem statement (from the paper's Statement on AI Use section):

```
Let P ⊂ ℝ² be a finite set of distinct points. Define

    ν(P) = #{ {p,q} ∈ C(P,2) : ‖p−q‖₂ = 1 }

and, for each integer n ≥ 1, ν(n) = max_{P ⊂ ℝ², |P|=n} ν(P).

Resolve Erdős's planar unit-distance problem completely:
ν(n) ≤ n^{1+O(1/log log n)} as n → ∞?

A complete solution must prove exactly one of:

Affirmative: ∃ C > 0, N ∈ ℕ s.t. every P ⊂ ℝ² with |P|=n ≥ N
    satisfies ν(P) ≤ n^{1+C/log log n}.

Negative: For every C > 0 and N ∈ ℕ, ∃ n ≥ N and P ⊂ ℝ²
    with |P|=n s.t. ν(P) > n^{1+C/log log n}.
```

---

## 12. Connections to Other Structures

- **Gaussian integers Z[i]:** The classical square-grid lower bound uses representations a = zz̄ in Z[i] for products of primes q ≡ 1 (mod 4). This proof replaces ℚ(i) with K = L(i) where [L:ℚ] → ∞.

- **Guth–Katz (2015):** Resolved the *distinct distances* problem (also Erdős, 1946) up to log factors. Different problem but same 1946 paper origin. Distinct distances ask for the *minimum* number of distinct distances; unit distances ask for the *maximum* number of pairs at one fixed distance.

- **SST bound O(n^{4/3}):** Still the best known upper bound. This proof disproves the conjecture that ν(n) = n^{1+o(1)} but does not close the gap to O(n^{4/3}).

- **K_{2,3}-free graphs:** Unit-distance graphs in the Euclidean plane are K_{2,3}-free (two unit circles meet in ≤ 2 points). This is why the Kővári–Sós–Turán theorem gives the O(n^{3/2}) bound.

- **Strictly convex norms:** SST's O(n^{4/3}) extends to strictly convex norms (Székely). Valtr showed this is tight for some convex norm. The Euclidean disproof does not carry over to generic norms (where Matoušek showed O(n log n log log n) for most norms).

---

*Document compiled from: OpenAI (2026). Planar Point Sets with Many Unit Distances. https://cdn.openai.com/pdf/74c24085-19b0-4534-9c90-465b8e29ad73/unit-distance-proof.pdf*
