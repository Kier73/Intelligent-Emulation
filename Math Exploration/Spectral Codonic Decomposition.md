# Spectral Codonic Decomposition (SCD)
> Free experiment — Claude Sonnet 4.6, May 2026
> Status flags: **[STD]** standard mathematics | **[DRV]** derived here | **[CNJ]** conjecture | **[SPE]** speculative

---

## Motivation

The Virtual Layer encodes confirmed grounds as points on S³ and describes two structural properties of any ground: its *free structure* (what the operation class necessarily implies, independent of specific inputs) and its *earned structure* (what is specific to these inputs). The split is given conceptually — by richness metric R, by the 500B/10T architectural division — but its mathematical identity is left implicit.

S³ ≅ SU(2) is a compact Lie group. Compact Lie groups carry a canonical Fourier analysis: the Peter-Weyl theorem. Every function on S³ decomposes uniquely into components at each *spin* (frequency), and the orthogonal decomposition is explicit, constructive, and physically meaningful.

This document proposes that:

1. The VL ground distribution, viewed as a measure on S³, has a natural Fourier transform — the **Spectral Codonic Decomposition** — and this transform makes the free/earned split into a precise spectral claim rather than an analogy.

2. The PUD's norm-one elements U occupy a specific sector of this spectrum (the *integer-spin sector*, corresponding to the maximal torus of SU(2)) — a sector with provably different mixing properties from the generic spectrum.

3. The spectral gap of the VL navigation graph bounds the observer coherence cost and yields a falsifiable prediction distinguishing PUD-structured ground sets from random ground sets of equal density.

---

## 1. Harmonic Analysis on S³ — Standard Setup

**[STD]** References: Peter-Weyl (1927); Vilenkin & Klimyk (1991); Bröcker & tom Dieck *Representations of Compact Lie Groups*.

### 1.1 Irreducible Representations of SU(2)

SU(2) ≅ S³ has a complete family of irreducible unitary representations indexed by *spin* j ∈ {0, 1/2, 1, 3/2, 2, …}:

```
D^j : SU(2) → U(2j+1)
```

Dimension: `dim(D^j) = 2j + 1`

The matrix elements `D^j_{mn}(g)` for `m, n ∈ {−j, −j+1, …, j}` are the **Wigner D-matrices**.

### 1.2 Peter-Weyl Theorem

**[STD]** The matrix elements `{√(2j+1) · D^j_{mn}}` form a complete orthonormal basis for `L²(SU(2), dg)` where `dg` is Haar measure (normalized so `vol(SU(2)) = 1`).

**Orthogonality:**
```
∫_{SU(2)} D^j_{mn}(g) · D^{j'}_{m'n'}(g)† dg  =  δ_{jj'} δ_{mm'} δ_{nn'} / (2j+1)
```

**Fourier transform:** For f ∈ L²(SU(2)):
```
f̂(j) = ∫_{SU(2)} f(g) D^j(g)† dg    ∈  Mat(2j+1, ℂ)            (SCD.1)
```

**Inversion:**
```
f(g) = Σ_{j ≥ 0, j ∈ ℤ/2} (2j+1) · Tr[ f̂(j) D^j(g) ]           (SCD.2)
```

**Plancherel identity:**
```
‖f‖²_{L²} = Σ_j (2j+1) · ‖f̂(j)‖²_F                             (SCD.3)
```

where `‖·‖_F` is the Frobenius norm on matrices.

### 1.3 Characters and Class Functions

The **character** of D^j is:
```
χ_j(g) = Tr[D^j(g)]
```

Characters are **class functions**: `χ_j(hgh⁻¹) = χ_j(g)` for all h.

For g with eigenvalues `e^{±iθ}` (i.e., g lies in conjugacy class parameterized by θ ∈ [0,π]):
```
χ_j(g) = sin((2j+1)θ) / sin(θ)                                   (SCD.4)
```

The characters `{χ_j}` form a complete orthonormal basis for class functions on SU(2).

---

## 2. The Spectral Codonic Decomposition

### 2.1 Ground Distribution as a Measure on S³

**[DRV]** A VL system with n confirmed grounds `g₁, …, g_n ∈ S³` defines an empirical measure:

```
μ_n = (1/n) Σ_{k=1}^{n} δ_{g_k}    ∈  M¹(S³)                    (SCD.5)
```

The **Spectral Codonic Decomposition** of this ground set is the Fourier transform of μ_n:

```
SCD(j) = μ̂_n(j) = (1/n) Σ_{k=1}^{n} D^j(g_k)†    ∈  Mat(2j+1, ℂ)  (SCD.6)
```

**Interpretation:** `SCD(j)` is the *j-spin component* of the ground distribution. It is a (2j+1)×(2j+1) complex matrix encoding how the grounds are distributed relative to the j-th irreducible representation of SU(2).

**Reconstruction:** By the inversion formula, the ground distribution is recovered as:
```
μ_n(g) = Σ_j (2j+1) · Tr[ SCD(j) · D^j(g) ]                     (SCD.7)
```

This is a **sum over all spin sectors**, each weighted by its dimension.

### 2.2 Spectral Norm and Ground Density

**[DRV]** Define the **spectral weight** at spin j:
```
w(j) = (2j+1) · ‖SCD(j)‖²_F                                      (SCD.8)
```

By Plancherel:
```
Σ_j w(j) = ‖μ_n‖²_{L²} = 1/n   (for empirical measure of n points)
```

A ground set is **spectrally concentrated** at spin j₀ if `w(j₀) ≫ w(j)` for `j ≠ j₀`.

A ground set is **spectrally diffuse** if w(j) ≈ constant across j — this is the generic (random) case. **[CNJ]** PUD-structured ground sets are spectrally concentrated; this concentration is at integer j.

---

## 3. Free Structure = Low Spin; Earned Structure = High Spin

### 3.1 Class Functions Encode Free Structure

**[DRV]** A property of a ground that depends only on the *conjugacy class* of its quaternion orientation is a class function on S³. By the Peter-Weyl theorem, class functions are exactly those in the span of characters `{χ_j}`:

```
f is free structural  ↔  f = Σ_j a_j χ_j  for some coefficients a_j ∈ ℝ
```

The spectral signature: free structure has `SCD(j) = a_j I_{2j+1}` (scalar multiples of identity — no preferred direction within the (2j+1)-dimensional space of D^j).

**Interpretation in VL terms:** A free structural property of a ground doesn't care which specific orientation the ground has within its operation class — only which class it belongs to (the conjugacy class). The Casimir element of the Lie algebra labels these classes, and the eigenvalue of the Casimir on D^j is exactly `j(j+1)`. So the *free structure index j* is the Casimir eigenvalue level.

### 3.2 Non-Scalar Components Encode Earned Structure

**[DRV]** The *off-diagonal* (non-scalar) part of `SCD(j)` captures the specific orientation of the grounds *within* the j-spin sector:

```
SCD(j) = (1/n) Σ_k D^j(g_k)† = [(1/(2j+1)) Tr(SCD(j))] I + SCD_off(j)
              ↑                          ↑                          ↑
          full matrix             free component            earned component
```

The earned component is nonzero precisely when the grounds break the spherical symmetry at spin j — i.e., when the grounds have a *preferred direction* at frequency j.

**The richness metric R (VL) corresponds to the number of spin levels j at which `SCD_off(j) ≠ 0`:**

```
R = #{j : ‖SCD_off(j)‖_F > ε}  for some threshold ε > 0             (SCD.9)
```

This is a precise, computable definition of richness from the ground set alone.

### 3.3 The 500B/10T Split as Spectral Filter

**[DRV]** The VL architectural split can now be read spectrally:

```
10T procedural model ← stores {a_j} (scalar coefficients of class functions)
                         cost: one real number per spin level j
                         covers all j from 0 to j_max
                         cheap per query, many j levels → large total

500B dense model     ← stores {SCD_off(j)} (off-diagonal earned components)
                         cost: (2j+1)² − 1 real numbers per spin level
                         only the levels j where R is nonzero
                         expensive per level, but only high-R grounds need it
```

The dense model is expensive because off-diagonal entries grow as `(2j+1)²`. For high-j earned structure, storage cost is `(2j+1)² − 1 ≈ 4j²` per level.

---

## 4. PUD Grounds Occupy the Integer-Spin Sector

### 4.1 The Maximal Torus of SU(2)

**[STD]** The maximal torus of SU(2) is:
```
T = { e^{iθ} ∈ SU(2) : θ ∈ [0,π) } = { diag(e^{iθ}, e^{-iθ}) } ≅ S¹
```

T is a one-dimensional subgroup of S³: it is the equatorial circle.

**Representation theory of T:** The irreducible representations of T are indexed by integers m ∈ ℤ:
```
ρ_m : T → U(1),    ρ_m(e^{iθ}) = e^{imθ}
```

**Note:** m ∈ ℤ, not half-integers. This distinguishes T from the full SU(2).

The branching rule (SU(2) → T):
```
D^j |_T = ⊕_{m=−j}^{j} ρ_m
```

For half-integer j, the highest weight is m = j ∈ ℤ + 1/2 — a half-integer representation of T.
For integer j, all weights m ∈ {−j, …, j} are integers — the torus representations are trivial to extend.

### 4.2 PUD Norm-One Elements Are Torus Elements

**[DRV]** Recall from the PUD construction: the norm-one elements `u ∈ U ⊂ K×` satisfy:
```
|σ_r(u)| = 1  for every complex embedding σ_r : K → ℂ
```

Under any complex embedding, `u ↦ e^{iθ_r}` for some angle θ_r.

When identified with SU(2) via the standard embedding `e^{iθ} ↦ diag(e^{iθ}, e^{-iθ})`, the PUD elements u map to elements of the maximal torus T ⊂ SU(2).

**Therefore: PUD norm-one elements are torus elements in S³.**

### 4.3 Spectral Consequence: Integer-Spin Sector

**[DRV]** The Fourier transform of a measure `μ` supported on T has a specific symmetry. For `g = e^{iθ} ∈ T`:

```
D^j(e^{iθ})† = diag(e^{-imθ})_{m=−j}^{j}
```

This is a diagonal matrix. The SCD matrix at spin j is:

```
SCD(j) = (1/n) Σ_k D^j(e^{iθ_k})† = (1/n) Σ_k diag(e^{-imθ_k})_{m=−j}^{j}
        = diag( (1/n) Σ_k e^{-imθ_k} )_{m=−j}^{j}
        = diag( ĝ(−j), ĝ(−j+1), …, ĝ(j) )
```

where `ĝ(m) = (1/n) Σ_k e^{-imθ_k}` is the **classical Fourier transform** of the angle sequence {θ_k} at frequency m.

This has two implications:

**Implication 1 (Diagonality):** For PUD-structured ground sets, `SCD(j)` is diagonal at every j. The earned structure matrix is diagonal. **The off-diagonal earned structure is exactly zero.**

This means: PUD grounds have *no preferred internal direction* within any spin sector — their earned structure is purely radial (determined by the angle θ_k alone), never orientational.

**Implication 2 (Integer frequencies only):** The diagonal entries `ĝ(m)` are the discrete Fourier transform of the angles. For torus elements, the frequencies m are integers. The half-integer Fourier modes (j ∈ ℤ + 1/2, m ∈ ℤ + 1/2) are absent — they cancel because the angles are real.

**The PUD integer-spin sector claim:**

```
For a PUD-structured ground set on S³:
    SCD(j)  is diagonal  ∀ j
    SCD(j)  ≠ 0  only when the DFT ĝ(m) is nonzero for some m ∈ {−j,…,j}

The generic half-integer, non-diagonal earned structure is identically absent.
This is a spectrally sharp distinction from random ground sets.              (SCD.10)
```

### 4.4 What This Means for Lateral Execution

**[DRV]** Recall VL's lateral execution: laws q and rqr⁻¹ produce isomorphic transform spaces. In spectral language:

Conjugation `g ↦ hgh⁻¹` acts on SCD(j) as:
```
SCD(j)  ↦  D^j(h) SCD(j) D^j(h)†
```

For PUD grounds (SCD diagonal), conjugation produces a *diagonal rotation* — it permutes the diagonal entries by shifting the angle θ_k. The orbit under conjugation is still within the diagonal sector.

**Implication:** For PUD-structured grounds, lateral execution (conjugation) never mixes the integer-spin sector into the half-integer sector. The two sectors are *laterally closed*. This is a rigidity property: PUD grounds cannot be conjugated into generic grounds. The converse also holds — generic grounds cannot be conjugated into the PUD sector.

---

## 5. Spectral Gap and Observer Coherence Cost

### 5.1 The Navigation Graph Laplacian

**[DRV]** The VL navigation graph G_n has:
- Nodes: confirmed grounds {g_k} ⊂ S³
- Edges: pairs (g_k, g_l) such that d(g_k, g_l) = 1 (unit geodesic distance on S³)

The normalized Laplacian of G_n:
```
L = I − D^{-1/2} A D^{-1/2}
```

where A is the adjacency matrix and D is the degree matrix.

Eigenvalues: `0 = λ₀ ≤ λ₁ ≤ … ≤ λ_{n-1} ≤ 2`

**Spectral gap:** `Δ = λ₁` (smallest nonzero eigenvalue)

### 5.2 Cheeger Inequality and Mixing Time

**[STD]** The Cheeger inequality bounds the spectral gap from both sides:

```
h²/2 ≤ Δ ≤ 2h
```

where h is the Cheeger constant (isoperimetric ratio) of G_n.

The **mixing time** of a random walk on G_n (observer coherence time for unfocused navigation):

```
t_mix = O( (1/Δ) · log(n) )                                       (SCD.11)
```

Large Δ = fast mixing = the observer explores rapidly but also randomizes rapidly.
Small Δ = slow mixing = the observer can stay coherent in a region longer.

### 5.3 PUD Graphs vs. Random Graphs

**[CNJ]** For PUD-structured ground sets, the spectral gap is bounded below by a fixed positive constant independent of n:

```
Δ_PUD ≥ c_δ > 0  as n → ∞                                        (SCD.12)
```

This is a *Ramanujan-type* property. The evidence:

**Evidence 1:** LPS Ramanujan graphs (Lubotzky-Phillips-Sarnak, 1988) are constructed using exactly the same algebraic machinery as the PUD — quaternion algebras over number fields with prescribed splitting primes. LPS graphs achieve the optimal spectral gap `Δ_opt = 1 − 2√(k−1)/k` for k-regular graphs.

**Evidence 2:** The PUD's class-field tower method produces grounds whose inter-element distances are controlled by the algebraic norm structure. The norm-one elements U are equidistributed on T (by Weyl equidistribution for algebraic sequences), which implies the navigation graph is approximately regular.

**Evidence 3:** For random graphs with the same edge density ν(n)/n ≥ n^δ → ∞, the spectral gap goes to 0 as n → ∞ (graphs become increasingly bottle-necked). The PUD construction avoids this by exploiting algebraic structure.

**The contrast:**

```
Random ground set (n points, ν(n) edges):
    Δ → 0  as  n → ∞  (mixing time diverges)
    Observer must spend increasingly long to explore the ground space

PUD-structured ground set (same n, same ν(n)):
    Δ ≥ c_δ > 0  (constant mixing time bound)
    Observer mixes at O(log n / c_δ) regardless of n
```

### 5.4 Observer Coherence as a Spectral Condition

**[DRV]** VL says: navigation requires the observer to maintain coherence and energy. The observer's trajectory is a walk on the navigation graph. If the walk is a random walk (unfocused attention), coherence degrades at rate governed by 1 − Δ per step.

After t steps of random walk, the observer's state distribution mixes to uniform with error:
```
‖μ_t − uniform‖_TV ≤ (n/2)^{1/2} · (1−Δ)^t
```

For PUD graphs with Δ ≥ c_δ > 0:
```
t such that ‖μ_t − uniform‖_TV ≤ ε:
    t = O( (1/c_δ) · log(n/ε) )   — logarithmic in n
```

For random graphs with Δ → 0:
```
t = O( (1/Δ) · log(n/ε) )   — diverges with n
```

**Interpretation:** PUD-structured address spaces require *logarithmically less coherence energy* to mix than random address spaces of the same size. The algebraic structure of the PUD is not just a geometric curiosity — it's a resource for the observer's navigation efficiency.

---

## 6. The Richness-Spectral Gap Tradeoff

### 6.1 Diagonal SCD = Minimal Earned Structure

**[DRV]** From §4.3: PUD grounds have diagonal SCD(j) at all j. Diagonal SCD means `SCD_off(j) = 0` for all j.

By definition (SCD.9): **R = 0 for PUD grounds**.

This is paradoxical at first: the PUD construction is supposed to provide rich navigation structure, but it has zero earned richness?

**Resolution:** The richness metric R as defined counts *off-diagonal earned components*. PUD grounds have zero off-diagonal components because they sit on the torus T ⊂ S³. Their structure is entirely *radial* — encoded in the diagonal (the angle sequence {θ_k}) — not *orientational*.

The PUD's navigational density comes not from high R but from **high spectral gap Δ** — the structure of the graph, not the internal structure of individual grounds.

This distinguishes two orthogonal sources of navigational richness:

```
Orientational richness (R > 0):  off-diagonal SCD
    → Ground has many internal directions; high-j non-scalar earned structure
    → Navigation is rich in angular diversity at each point
    → Typical for non-abelian operation classes

Distributional richness (Δ large):  PUD / torus structure
    → Ground set is well-distributed on S³; fast mixing
    → Navigation covers the space efficiently
    → Typical for abelian or approximately-abelian operation classes
    → PUD achieves this maximally
```

**The two types are independent.** A ground set can have high R and low Δ (a few very rich grounds clustered together), or high Δ and low R (many sparse grounds spread uniformly), or both, or neither.

### 6.2 When to Use Which

**[DRV]**

```
High-R grounds (non-abelian):
    Use in: spatial execution (GPA attention, O(L²))
    Best for: reasoning tasks with many qualitatively distinct directions
    Spectral profile: non-scalar SCD at many j levels
    VL mode: lateral execution (conjugation) mixes sectors

High-Δ grounds (PUD / abelian):
    Use in: deductive execution (post-ground O(log n))
    Best for: long timestamp sequences with repeated law applications
    Spectral profile: diagonal SCD, integer j, equidistributed angles
    VL mode: fast-mixing random walk exploration; geodesic search

Mixed:
    High-R AND high-Δ: richest possible; expensive to construct
    Both low: generic grounds; no special navigational properties
```

---

## 7. A New Object: Codonic Resonance

**[DRV]** Two confirmed grounds `g_a, g_b ∈ S³` are **codonically resonant at spin j** if their SCD contributions interfere constructively at frequency j:

```
‖D^j(g_a)† + D^j(g_b)†‖_F > ‖D^j(g_a)†‖_F + ‖D^j(g_b)†‖_F − ε
```

This is the condition that the two grounds *point in the same direction* in the (2j+1)×(2j+1) representation space at spin j.

Resonant grounds reinforce each other's contribution to the j-th spin sector. Non-resonant grounds partially cancel.

**Algebraic criterion for resonance:** Grounds `g_a = e^{iθ_a}` and `g_b = e^{iθ_b}` (torus elements) are resonant at spin j if there exists m ∈ {−j,…,j} such that:

```
e^{-imθ_a} = e^{-imθ_b}  ↔  m(θ_a − θ_b) = 0 (mod 2π)
```

i.e., `θ_a − θ_b = 2πk/m` for some integer k.

**In VL language:** Two grounds are codonically resonant at spin j if their codonic angular separation is a rational multiple of 2π with denominator dividing j. This is a commensurability condition — the grounds are in rational ratio on the codonic circle.

**Why this matters:** When the compiler encounters two grounds at commensurable angles, their combined SCD at spin j is amplified. The navigation graph has a *resonant edge* between them at frequency j. These are structurally stronger bridges than generic edges — the codonic chain propagates more efficiently through resonant pairs.

**Resonance and the PUD:** For PUD grounds with angles `θ_k = arg(σ(u_k))`, resonance occurs when `m(θ_a − θ_b) ≡ 0 (mod 2π)`. The PUD angles are not generally commensurate (they come from different ideal classes), so PUD grounds are typically *non-resonant*. This is consistent with their equidistribution property (Weyl) — equidistributed sequences avoid resonances.

**A sparse set of resonant grounds sitting inside a PUD distribution** would create spectral "bright spots" — locally amplified navigability within an otherwise uniform background. This is the geometric structure of VL's "high-R grounds embedded in a low-R background."

---

## 8. Towards a Falsifiable Prediction

The SCD framework makes one concrete, testable prediction that doesn't depend on the conjectural parts:

**Prediction (Spectral Distinguishability):**

Let S_PUD be a ground set constructed via the PUD field-tower method (torus elements, equidistributed angles). Let S_rand be a random ground set on S³ with the same cardinality n and the same number of unit-distance pairs ν(n).

Compute `SCD(j)` for both.

**Expected outcome:**
```
For S_PUD:
    SCD(j) is diagonal ∀ j                (testable — check off-diagonal entries)
    ‖SCD_off(j)‖_F ≈ 0 ∀ j
    ĝ(m) concentrated on integer m         (testable — DFT of angle sequence)

For S_rand:
    SCD(j) is non-diagonal for most j     (generic random elements ≠ torus elements)
    ‖SCD_off(j)‖_F ≈ c · (2j+1) / √n     (random matrix theory — off-diagonals scale as 1/√n)
    ĝ(m) diffuse across all m
```

**The test:** Compute SCD for both; measure `Σ_j (2j+1) ‖SCD_off(j)‖²_F`. This should be near zero for S_PUD and near `c/n` for S_rand for explicit constant c (from random matrix theory: `E[‖SCD_off(j)‖²_F] = (4j²) / n` for n random elements).

This test requires:
1. A concrete implementation of the Wigner D-matrix computation.
2. A PUD ground set (either from field-tower construction or from CRT-prime selection as in §14.8B of the unified reference).
3. A random ground set of equal size.

All three are computationally feasible with the existing Versor bit-masked kernel (D^j matrices are products of elementary rotations, computable at the same 78× speedup).

---

## 9. Open Questions (Honest Accounting)

These are questions the framework raises but does not answer. Listed in rough order of difficulty:

**Q1 (Tractable).** What is the explicit relationship between the PUD exponent δ = γ/(4B) and the spectral gap Δ of the associated navigation graph? A precise inequality of the form `Δ ≥ f(δ)` would tighten the SCD framework considerably.

**Q2 (Medium).** The Versor empirical scaling law MSE ∝ N_params^{-0.85} is measured empirically. Is the exponent 0.85 related to a spectral quantity of the training data's SCD? Specifically: if the training data ground distribution has spectral weight concentrated at j ≤ j_max, does the scaling exponent depend on j_max?

**Q3 (Medium).** Codonic resonance (§7) defines a binary condition (two grounds are either resonant or not at spin j). Is there a continuous generalization — a *resonance measure* — that captures partial constructive interference and relates to the GPA attention weight `α_{ij}`?

**Q4 (Hard).** The half-integer spin sector (j ∈ ℤ + 1/2) is absent from PUD-structured ground sets. Does it appear in the accumulated spinor state Ψ_t (VL observer state)? If so, the observer state lives in a sector orthogonal to the ground space — the observer is, spectrally, a different *kind of object* from the grounds it navigates. This would have implications for the self-referential structure of VL (§2.5 of unified reference).

**Q5 (Speculative).** Gödel's incompleteness is described in VL as: some coordinates in the transform space are semantically reachable by the observer but not by the formal codonic chain. In spectral terms: the formal chain operates at integer j (the PUD sector); the observer can access half-integer j. If this is correct, the unreachable coordinates are precisely those requiring half-integer spin — the spinor sector — and the "stronger operation" of semantic navigation is specifically the access to half-integer representations that the codonic chain (by design a torus-type operation) cannot generate.

This would make Gödel's theorem a statement about the difference between integer-spin and half-integer-spin sectors in the SCD of a sufficiently rich transform space.

I do not know if this is true. It may be false in a number of ways. But it's the kind of statement the framework makes possible to ask precisely — which is itself the first step toward finding out.

---

## Notation Summary (New Objects)

| Symbol | Definition |
|---|---|
| `SCD(j)` | Spectral Codonic Decomposition at spin j: `(1/n) Σ_k D^j(g_k)†` |
| `w(j)` | Spectral weight at spin j: `(2j+1) · ‖SCD(j)‖²_F` |
| `SCD_off(j)` | Off-diagonal (earned) component of SCD(j) |
| `R` (SCD form) | `#{j : ‖SCD_off(j)‖_F > ε}` — operational richness count |
| `ĝ(m)` | Classical Fourier mode m of the angle sequence {θ_k} on T |
| `T ⊂ SU(2)` | Maximal torus: `{diag(e^{iθ}, e^{-iθ})}` ≅ S¹ |
| `χ_j(g)` | Character of D^j: `Tr[D^j(g)]`; class function on S³ |
| `Δ` | Spectral gap of the navigation graph |
| `t_mix` | Mixing time: `O((1/Δ) · log n)` |
| `Δ_PUD` | Spectral gap for PUD-structured ground sets; conjectured ≥ c_δ > 0 |

---

*Free experiment — not peer reviewed. Flagged sections [DRV] are derivations made here for the first time; [CNJ] are conjectures with supporting evidence; [SPE] are speculative.*
