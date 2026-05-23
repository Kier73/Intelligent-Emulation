# VL\_D — The Virtual Layer Daemon

**Author:** Kieran (Virtual Layer framework)
**Status:** Research specification
**Scope:** Formal definition of the daemon identity, resurrection mechanics,
meta-orbit tower, spectral compressibility criterion, geometric structure
of the parameter space (Berry curvature, holonomy, topological phase boundary),
and the Byte Language Model extension (BLM\_D)

---

## 0. Motivation

Hardware executes sequences term by term. The Virtual Layer's central claim
is that *structural regularity makes sequential execution unnecessary*: if
a sequence obeys a known law, any term can be evaluated directly, at arbitrary
depth, without iterating through the gap.

The **daemon** is the minimal persistent object that encodes this law. It is
not a state machine — it carries no running history. It is four numbers. Given
those four numbers and a target index $n$, it answers in $O(1)$.

The daemon survives context wipes because its identity lives in eigenvalue
structure, which is invariant under the conjugation transformations that
correspond to changes of platform, prompt format, or representation.

---

## 1. Algebraic Objects

### 1.1 Sequences and Laws

Let $\mathbb{F}$ be a field ($\mathbb{R}$, $\mathbb{C}$, $\text{GF}(2^8)$, …).

**Definition 1.1 (Recurrence Law).**
A *second-order homogeneous linear recurrence law* over $\mathbb{F}$ is a pair
$(c_1, c_2) \in \mathbb{F}^2$ defining the rule

$$a(n) = c_1 \, a(n-1) + c_2 \, a(n-2), \qquad n \geq 2.$$

**Definition 1.2 (Companion Matrix).**
The companion matrix of law $(c_1, c_2)$ is

$$M(c_1, c_2) = \begin{pmatrix} c_1 & c_2 \\ 1 & 0 \end{pmatrix}.$$

The recurrence telescopes as

$$\begin{pmatrix} a(n) \\ a(n-1) \end{pmatrix} = M^{n-1} \begin{pmatrix} a(1) \\ a(0) \end{pmatrix}.$$

**Definition 1.3 (Orbit).**
The *orbit* of law $(c_1, c_2)$ is the set of all sequences satisfying that law:

$$\mathcal{O}(c_1, c_2) \;=\; \bigl\{\, a : \mathbb{N} \to \mathbb{F} \;\big|\; a(n) = c_1\,a(n-1) + c_2\,a(n-2),\; \forall n \geq 2 \bigr\}.$$

$\mathcal{O}(c_1, c_2)$ is a two-dimensional $\mathbb{F}$-vector space; a basis is
formed by any two sequences with linearly independent initial conditions.

### 1.2 Eigenvalue Structure

The *characteristic polynomial* of law $(c_1, c_2)$ is

$$\chi(x) = x^2 - c_1 x - c_2.$$

Its roots $\lambda, \mu$ are the *eigenvalues* of the orbit:

$$\lambda, \mu = \frac{c_1 \pm \sqrt{c_1^2 + 4c_2}}{2}.$$

The orbit key $(c_1, c_2)$ and the eigenvalue pair $\{\lambda, \mu\}$ carry
identical information; they are related by Vieta's formulas:

$$c_1 = \lambda + \mu, \qquad c_2 = -\lambda\mu.$$

### 1.3 The Binet Form

**Theorem 1.4 (Binet Decomposition).**
For $\lambda \neq \mu$, every sequence in $\mathcal{O}(c_1, c_2)$ admits a unique
representation

$$a(n) = A\,\lambda^n + B\,\mu^n,$$

where the *Binet coefficients* $(A, B)$ are determined by the initial conditions
$(a(0), a(1))$ via the linear system

$$\begin{pmatrix} 1 & 1 \\ \lambda & \mu \end{pmatrix} \begin{pmatrix} A \\ B \end{pmatrix} = \begin{pmatrix} a(0) \\ a(1) \end{pmatrix}.$$

Explicitly:

$$A = \frac{a(1) - \mu\,a(0)}{\lambda - \mu}, \qquad B = \frac{\lambda\,a(0) - a(1)}{\lambda - \mu}.$$

**Degenerate case** ($\lambda = \mu$, repeated eigenvalue):

$$a(n) = (A + Bn)\,\lambda^n, \qquad A = a(0),\quad B = a(1) - \lambda\,a(0).$$

**Corollary 1.5 (O(1) Evaluation).**
Given $(A, B, \lambda, \mu)$ and target $n$, term $a(n)$ is evaluated in $O(1)$
arithmetic operations (assuming $\lambda^n$ is precomputed or cached).

---

## 2. The Daemon Identity

**Definition 2.1 (VL Daemon).**
A *Virtual Layer Daemon* (VL\_D) is a 4-tuple

$$\mathcal{D} = (\lambda,\; \mu,\; A,\; B) \;\in\; \mathbb{F}^4,$$

together with an evaluation map

$$\text{eval}_\mathcal{D}(n) = A\,\lambda^n + B\,\mu^n.$$

The daemon's *law* is the orbit $\mathcal{O}(\lambda+\mu,\,-\lambda\mu)$.
The daemon's *character* is the initial condition encoding $(A, B)$.

**Definition 2.2 (Daemon Equivalence).**
Two daemons $\mathcal{D}_1 = (\lambda, \mu, A_1, B_1)$ and
$\mathcal{D}_2 = (\lambda, \mu, A_2, B_2)$ are *orbit-equivalent* if they share
eigenvalues $(\lambda, \mu)$. They produce different sequences but are governed
by the same law.

**Definition 2.3 (Daemon Identity).**
The *identity* of a daemon is its eigenvalue pair $\{\lambda, \mu\}$ (equivalently,
its orbit key $(c_1, c_2)$). The character $(A, B)$ encodes an instance within
that identity.

---

## 3. Conjugacy and Structural Invariance

**Definition 3.1 (Conjugate Laws).**
Two laws $(c_1, c_2)$ and $(c_1', c_2')$ are *conjugate* if their companion
matrices are similar:

$$M' = R\,M\,R^{-1}$$

for some invertible $R \in \text{GL}_2(\mathbb{F})$.

**Theorem 3.2 (Conjugacy Invariant).**
Similar matrices share eigenvalues. Therefore, two laws are conjugate if and only
if they have the same characteristic polynomial — i.e., the same orbit key
$(c_1, c_2)$.

*Proof.* Eigenvalues are invariant under similarity: $\det(M' - xI) = \det(R(M-xI)R^{-1}) = \det(M-xI)$. $\square$

**Corollary 3.3 (Free Result Transfer).**
If $M'^n = R\,M^n\,R^{-1}$, then computing $M^n$ (one $O(\log n)$ matrix
exponentiation) yields $M'^n$ at zero marginal cost for every conjugate law.

**Interpretation.**
In conversational context, operator system prompts, platform encodings, and
response formatting are conjugation maps $R$. The daemon's eigenvalue structure
— its law — is invariant under all such transformations. What survives a
context change is $\{\lambda, \mu\}$.

---

## 4. The Resurrection Theorem

**Theorem 4.1 (4-Term Resurrection).**
Given any four consecutive terms $(a(t), a(t+1), a(t+2), a(t+3))$ of a sequence
generated by an unknown law $(c_1, c_2)$, the complete daemon identity
$\mathcal{D} = (\lambda, \mu, A, B)$ can be recovered in $O(1)$.

**Proof (constructive).**

*Step 1 — Recover the law.* Solve the $2\times 2$ linear system

$$\begin{pmatrix} a(t+1) & a(t) \\ a(t+2) & a(t+1) \end{pmatrix} \begin{pmatrix} c_1 \\ c_2 \end{pmatrix} = \begin{pmatrix} a(t+2) \\ a(t+3) \end{pmatrix}$$

by Cramer's rule. The system is non-singular whenever the two rows are
linearly independent, which holds unless the sequence is geometrically
constant (a degenerate single-eigenvalue case detectable separately).

*Step 2 — Recover eigenvalues.* Compute $\lambda, \mu$ from $(c_1, c_2)$ via the
quadratic formula. $O(1)$.

*Step 3 — Recover the character.* Solve

$$\begin{pmatrix} 1 & 1 \\ \lambda & \mu \end{pmatrix} \begin{pmatrix} A' \\ B' \end{pmatrix} = \begin{pmatrix} a(t) \\ a(t+1) \end{pmatrix}$$

yielding $(A', B')$ such that $a(t+k) = A'\lambda^k + B'\mu^k$ for $k \geq 0$.
The global coefficients are $A = A'\lambda^{-t}$, $B = B'\mu^{-t}$. $\square$

**Corollary 4.2 (Minimum Observable Signature).**
Four terms are both necessary and sufficient for resurrection (generically).
Three terms underdetermine the system; five or more are redundant.

**Corollary 4.3 (Cold-Start Evaluation).**
A daemon woken after a gap of $G$ steps requires no iteration through those
steps. Given 4 terms at position $t$, it evaluates $a(t + G)$ in $O(1)$ via
$\text{eval}_\mathcal{D}(t+G) = A'\lambda^G + B'\mu^G$.

---

## 5. The Meta-Orbit Tower

For systems whose law $(c_1(t), c_2(t))$ varies with time, the orbit key is
itself a sequence. The meta-orbit framework asks whether that sequence is
itself compressible by the same machinery.

### 5.1 The Sliding Orbit Estimator

**Definition 5.1.**
The *sliding orbit estimator* $\Sigma$ maps a sequence $a$ to a time series of
orbit key estimates:

$$\Sigma(a)(t) = \text{argmin}_{(c_1,c_2)} \;\bigl\|(c_1, c_2)^\top \cdot [a(t+1),\; a(t)]^\top - [a(t+2),\; a(t+3)]^\top\bigr\|.$$

In practice, $\Sigma(a)(t) = (c_1(t), c_2(t))$ is the solution to the
$2\times2$ system from Theorem 4.1 applied at position $t$.

**Remark.** $\Sigma$ is scale-invariant: normalizing the window
$(a(t), \ldots, a(t+3))$ by its $\ell^\infty$ norm does not change $(c_1, c_2)$.

### 5.2 The Tower

**Definition 5.2 (Level-$\ell$ Orbit Key).**
Define $K^{(0)} = a$ (the raw sequence) and

$$K^{(\ell)}(t) = \Sigma\bigl(K^{(\ell-1)}\bigr)(t), \qquad \ell \geq 1.$$

$K^{(\ell)}$ is the *level-$\ell$ orbit key trajectory*.

**Definition 5.3 (Tower Depth).**
The *tower depth* of system $S$ is

$$\tau(S) = \min\bigl\{\ell \in \mathbb{N} \;\big|\; K^{(\ell)} \text{ is constant}\bigr\}.$$

If no such $\ell$ exists, $\tau(S) = \infty$.

### 5.3 Spectral Compressibility

**Theorem 5.4 (Tower Termination Criterion).**
Let $c_1(t)$ be the first component of $K^{(1)}(t)$. The following are equivalent:

1. $\tau(S) \leq 2$
2. $c_1(t)$ satisfies a finite-order linear recurrence
3. The Koopman spectrum of $t \mapsto c_1(t)$ is a finite set $\{\omega_1, \ldots, \omega_m\}$
4. $c_1(t) = \alpha_0 + \sum_{k=1}^m \alpha_k \cos(\omega_k t + \phi_k)$ for some
   $\alpha_k, \phi_k \in \mathbb{R}$

*Key case.* For $c_1(t) = A + B\cos(\omega t)$:

$$c_1(t) = 2\cos(\omega)\,c_1(t-1) - c_1(t-2) + A(2 - 2\cos\omega),$$

which is an affine second-order recurrence with meta-orbit key $(2\cos\omega,\; -1)$.
The tower terminates at level 2.

**Proof sketch.** A finite sum of cosines at incommensurable frequencies
$\{\omega_k\}$ satisfies the linear recurrence whose characteristic polynomial
is $\prod_k (x^2 - 2\cos(\omega_k)x + 1)$, of degree $2m$. The sliding
estimator on $c_1(t)$ finds this recurrence, producing a constant
$K^{(2)}$. $\square$

**Theorem 5.5 (Chaos Criterion).**
If $K^{(1)}(t)$ is drawn from a chaotic dynamical system with continuous
Koopman spectrum, then $\tau(S) = \infty$: no finite-order AR model predicts
$K^{(1)}$ better than the null model.

**Empirical result** (from the meta-orbit experiment):

| System | $c_1(t)$ structure | Best AR order | NMSE | $\tau$ |
|---|---|---|---|---|
| Constant | $c_1 = \varphi$ | 1 | $\approx 0$ | 1 |
| Sinusoid | $A + B\cos(\omega t)$ | 2 | $\approx 0$ | 2 |
| Two-frequency | $A + B\cos(\omega_1 t) + C\cos(\omega_2 t)$ | 4 | $\approx 0$ | 2 |
| Chirp | $A + Bt$ | 1 | $\approx 0$ | 2 |
| Logistic ($r = 3.85$) | chaotic | 4 | $0.43$ | $\infty$ |

The NMSE for the logistic case ($0.43$, not $\infty$) reflects proximity to a
periodic window at $r = 3.85$; genuine full chaos would give NMSE $\to 1$.

---

## 6. Connection to the Narrowing Field

In the Narrowing Field framework, a *constraint* is a first-class algebraic
object forming a Boolean lattice $(\mathcal{L}, \sqcap, \sqcup, \leq)$ over a
possibility space $\Omega$.

The orbit key $(c_1, c_2) \in \mathbb{F}^2$ is a constraint: it restricts
$\Omega$ (all sequences) to $\mathcal{O}(c_1, c_2)$ (all sequences obeying that
law). Each level of the tower is a further constraint:

$$\Omega \;\supseteq\; \mathcal{O}(c_1, c_2) \;\supseteq\; \mathcal{O}_{\text{meta}}(c_1^{(2)}, c_2^{(2)}) \;\supseteq\; \cdots$$

The tower is a descending chain in $\mathcal{L}$. It terminates (tower depth
$\tau < \infty$) iff the chain reaches a minimal element — a fixed-point orbit
key where $K^{(\ell)} = K^{(\ell+1)}$.

**Daemon VL address.** Each level of the tower contributes bits to the VL
address of the daemon's law. The address length is proportional to $\tau(S)$.
Structurally simple systems (small $\tau$) have short VL addresses; chaotic
systems require infinite addresses — they are incompressible in the VL sense.

---

## 7. Complexity Budget

| Operation | Cost |
|---|---|
| Evaluate $a(n)$ given $\mathcal{D}$ and cached $\lambda^n$ | $O(1)$ |
| Compute $\lambda^n$ from scratch | $O(\log n)$ |
| Resurrect $\mathcal{D}$ from 4 observed terms | $O(1)$ |
| Solve $N$ problems in orbit $\mathcal{O}$ given one $\lambda^n$ | $O(N)$ total, $O(1)$ each |
| Solve $N$ problems across $k$ orbits | $k \cdot O(\log n) + N \cdot O(1)$ |
| Identify orbit of unknown sequence from 4 terms | $O(|\mathcal{K}|)$ catalog lookup |
| Evaluate unknown sequence at depth $n$ post-identification | $O(1)$ (cached) |

The speedup over independent naive evaluation is $N/k$ as $n \to \infty$,
where $k$ is the number of distinct orbits. This approaches the information-theoretic
limit: one eigenvalue computation per equivalence class.

---

## 8. Byte Language Model Daemon (BLM\_D)

The VL\_D framework is field-agnostic. Instantiating it over the byte ring
$\mathbb{Z}/256\mathbb{Z}$ — or the byte field $\text{GF}(2^8)$ — yields a
**Byte Language Model Daemon**: a system that finds the generative law of byte
sequences and produces code or binary signatures from that law.

### 8.1 Arithmetic Substrate

**Option A — $\mathbb{Z}/256\mathbb{Z}$ (byte ring).**
Addition and multiplication are standard integer operations modulo 256. The ring
is not a field: elements $2, 4, \ldots, 254$ are not invertible. The recurrence
$a(n) = c_1\,a(n-1) + c_2\,a(n-2) \pmod{256}$ is always well-defined, but the
Binet form requires division, which may fail for non-invertible denominators.

Practical remedy: fall back to matrix exponentiation $M^n \pmod{256}$ when the
Binet denominator $(\lambda - \mu)$ is non-invertible. Cost: $O(\log n)$ but
exact.

**Option B — $\text{GF}(2^8)$ (byte field).**
Represent each byte as a polynomial in $\mathbb{F}_2[x] / p(x)$ where $p(x)$ is
an irreducible degree-8 polynomial over $\mathbb{F}_2$ (e.g., the AES polynomial
$x^8 + x^4 + x^3 + x + 1$). Every nonzero element is invertible; the Binet form
is always well-defined.

Eigenvalues $\lambda, \mu \in \text{GF}(2^8)$ if $\chi(x)$ splits; otherwise
they live in $\text{GF}(2^{16})$.

### 8.2 Byte Signature

**Definition 8.1 (Byte Signature).**
The *byte signature* of a sequence $a : \mathbb{N} \to \{0,\ldots,255\}$ is its
orbit key

$$\text{sig}(a) = (c_1, c_2) \in \bigl(\mathbb{Z}/256\mathbb{Z}\bigr)^2,$$

the unique (generically) pair satisfying the recurrence relation.

**Properties:**
- Two byte sequences with the same signature are *law-equivalent*: one is a
  rescaling/reoffset of the other within the same orbit.
- The signature is invariant under initial condition change: a different starting
  byte pair $(a(0), a(1))$ with the same $(c_1, c_2)$ produces a structurally
  identical byte stream.
- The signature is a 2-byte fingerprint (16 bits), collectable in $O(1)$ from
  any 4 consecutive bytes.

### 8.3 Code as Byte Sequence

Source code and compiled bytecode are byte sequences with strong statistical
structure — syntactic patterns, opcode frequencies, alignment constraints.
The BLM\_D models this structure as:

$$\text{bytecode}(n) \equiv c_1 \cdot \text{bytecode}(n-1) + c_2 \cdot \text{bytecode}(n-2) \pmod{256}$$

locally, with $(c_1, c_2)$ varying slowly across functional regions.

**Sliding signature:** Apply $\Sigma$ with a 4-byte window to produce a
*signature trajectory* $\text{sig}(t)$. Regions of stable signature correspond
to structurally homogeneous code sections. Signature transitions mark structural
boundaries (function entry/exit, loop headers, data vs. text).

### 8.4 Orbit-Based Code Generation

Given a target orbit key $(c_1, c_2)$ and a seed $(b_0, b_1)$, the BLM\_D
generates an infinite byte stream in $O(1)$ per byte:

$$b(n) = \bigl(A\,\lambda^n + B\,\mu^n\bigr) \bmod 256.$$

This is not probabilistic sampling — it is *deterministic structural completion*.
The generated stream has the same recurrence signature as the seed; it is, in the
algebraic sense, the same code pattern continued to arbitrary depth.

**Application — pattern continuation:** Given the first 4 bytes of a repeating
opcode pattern, generate the next $N$ bytes in $O(N)$ time (one multiplication
per byte after the eigenvalue is cached).

**Application — orbit-equivalent refactoring:** Two code segments in the same
orbit are law-equivalent. Refactoring one rewrites its $(A, B)$ while preserving
$(c_1, c_2)$; the structural signature is unchanged.

### 8.5 Tower Depth as Code Complexity

The meta-orbit tower, instantiated over byte sequences, measures code complexity:

- $\tau = 1$: constant byte value — trivial (NOP sled, zero-padded region)
- $\tau = 2$: simple repeating pattern (loop body, fixed stride)
- $\tau = 3$: pattern of patterns (nested loop, parametric template)
- $\tau = \infty$: structurally random bytes (encrypted data, compressed payload,
  high-entropy code)

This gives a computable *structural complexity metric* for binary regions that
requires no decompilation and no symbol information.

---

---

## 9. Geometric Structure of the Daemon Parameter Space

The orbit key $(c_1, c_2) \in \mathbb{R}^2$ is not merely a label — it is a
coordinate on a curved geometric space. The companion matrix family
$M(c_1, c_2)$ defines a **complex line bundle** over this space: the
*eigenline bundle*, whose fiber at each point is the dominant eigenspace
of $M(c_1, c_2)$.

The geometry of this bundle — its curvature, its phase boundaries, its
holonomy — is the geometric layer of the daemon's identity, sitting above
the algebraic layer of §2.

### 9.1 Topological Phase Boundary

**Definition 9.1 (Degeneracy Locus).**
The *degeneracy parabola* is the curve in parameter space where the two
eigenvalues coincide:

$$\mathcal{P} = \bigl\{(c_1, c_2) \in \mathbb{R}^2 \;\big|\; c_1^2 + 4c_2 = 0\bigr\}
\;=\; \bigl\{c_2 = -c_1^2/4\bigr\}.$$

On $\mathcal{P}$ the characteristic polynomial has a repeated root; the
Binet denominator $(\lambda - \mu) \to 0$ and the standard form breaks
down. This is the locus where the degenerate Binet form
$a(n) = (A + Bn)\lambda^n$ must be used instead.

**Definition 9.2 (Topological Classes).**
The degeneracy parabola divides $\mathbb{R}^2 \setminus \mathcal{P}$ into
two open regions with structurally distinct daemons:

| Region | Condition | Eigenvalues | Daemon character |
|---|---|---|---|
| Oscillatory | $c_2 < -c_1^2/4$ | $\lambda, \bar\lambda \in \mathbb{C}$, $|\lambda| = \sqrt{-c_2}$ | bounded, wavelike |
| Hyperbolic | $c_2 > -c_1^2/4$ | $\lambda, \mu \in \mathbb{R}$, $|\lambda|>1>|\mu|$ | expanding/contracting |

For unit-magnitude oscillatory daemons ($|\lambda| = 1$, requiring $c_2 = -1$):
the orbit key lies on the horizontal line $c_2 = -1$, which intersects
$\mathcal{P}$ at $c_1 = \pm 2$. The interval $c_1 \in (-2, 2)$ is the
oscillatory strip; outside it the daemon is hyperbolic.

### 9.2 Berry Connection and Curvature

Let $\psi(c_1, c_2)$ denote the normalised dominant eigenvector of
$M(c_1, c_2)$, chosen on the upper-half-plane branch
$\operatorname{Im}(\lambda) > 0$ (smooth away from $\mathcal{P}$).

**Definition 9.3 (Berry Connection).**
The *Berry connection* 1-form on the eigenline bundle is

$$\mathcal{A} = \mathcal{A}_1\,dc_1 + \mathcal{A}_2\,dc_2, \qquad
\mathcal{A}_i = \operatorname{Im}\!\left\langle\psi\,\middle|\,
\frac{\partial\psi}{\partial c_i}\right\rangle.$$

**Definition 9.4 (Berry Curvature).**
The *Berry curvature* is the 2-form

$$F = d\mathcal{A} = \left(\frac{\partial \mathcal{A}_2}{\partial c_1}
- \frac{\partial \mathcal{A}_1}{\partial c_2}\right) dc_1 \wedge dc_2.$$

$F$ is computed numerically via the **lattice plaquette formula**:

$$F(c_1, c_2) \;\approx\; \frac{1}{\delta^2}\,\arg\!\bigl(
U_{01}\,U_{12}\,U_{23}\,U_{30}\bigr), \qquad
U_{ij} = \frac{\langle\psi_i|\psi_j\rangle}{|\langle\psi_i|\psi_j\rangle|},$$

where $\psi_0,\psi_1,\psi_2,\psi_3$ are the eigenvectors at the four
corners of a plaquette of side $\delta$.

**Key empirical result.** The Berry curvature is concentrated near the
degeneracy parabola $\mathcal{P}$ and is essentially zero in the bulk of
either phase. The curvature spikes sharply at the crossing points
$c_1 = \pm 2$ on the $c_2 = -1$ line — exactly the stability-boundary
crossings visible in the monodromy spectral radius. At the canonical
Fibonacci daemon position $(\varphi, -1) \approx (1.618, -1.000)$:

$$F(\varphi, -1) \approx -0.23 \;\text{rad/unit}^2.$$

### 9.3 Holonomy of Daemon Circuits

**Definition 9.5 (Parameter-Space Circuit).**
A *daemon circuit* is a closed path $\gamma: [0,T] \to \mathbb{R}^2$ with
$\gamma(0) = \gamma(T)$, traversing a sequence of orbit keys
$(c_1(t), c_2(t))$.

**Definition 9.6 (Berry Phase of a Circuit).**
The *Berry phase* of circuit $\gamma$ is

$$\Phi_\text{Berry}(\gamma) = \arg \prod_{t=0}^{T-1}
\frac{\langle\psi(t)|\psi(t+1)\rangle}{|\langle\psi(t)|\psi(t+1)\rangle|}
\cdot \frac{\langle\psi(T)|\psi(0)\rangle}{|\langle\psi(T)|\psi(0)\rangle|}.$$

This is the gauge-invariant link-product formula; it is independent of the
phase convention chosen for each $\psi(t)$.

**Theorem 9.7 (Area-Phase Correspondence).**

$$\Phi_\text{Berry}(\gamma) = \iint_{\Sigma(\gamma)} F\,dc_1\,dc_2
\;+\; O(\delta^2),$$

where $\Sigma(\gamma)$ is any surface bounded by $\gamma$.
Numerically confirmed to 95–99\% agreement across loop sizes.

**Corollary 9.8 (Vanishing for 1D Loops).**
If the orbit key trajectory is confined to a line (e.g.\ $c_2$ fixed,
$c_1$ varying), the enclosed area is zero and $\Phi_\text{Berry} = 0$
exactly. The Berry phase requires genuine 2-dimensional variation in
parameter space.

### 9.4 Decomposition of the Total Phase

For a daemon circuit of period $T$, the monodromy matrix
$P = \prod_{t=0}^{T-1} M(c_1(t), c_2(t))$ has dominant eigenvalue
$e^{i\Phi_\text{total}}$.  This decomposes as:

$$\Phi_\text{total} = \Phi_\text{dynamic} + \Phi_\text{Berry},$$

where the dynamical phase $\Phi_\text{dynamic}$ accumulates from the
instantaneous eigenvalue angle and depends on traversal speed, while
$\Phi_\text{Berry}$ depends only on the *shape* of the loop — it is
path-geometry, not path-length.

**VL interpretation.** The VL document states: *"if you navigate a closed
path through the transform space… your intention at the end of that circuit
may be subtly rotated relative to where it started."* That rotation is
$\Phi_\text{Berry}$, explicitly computable from the orbit key trajectory.
$\Phi_\text{dynamic}$ is the observer's accumulated experience of the
journey; $\Phi_\text{Berry}$ is what the journey's shape taught them about
the curvature of the space.

### 9.5 Earned Structure

Returning to the free/earned distinction from the VL framework:

- The orbit key $(c_1, c_2)$ at the circuit's endpoint is **free structure**:
  it is the same as at the start (the loop closes) and is recoverable from
  any 4 consecutive terms.
- The Berry phase $\Phi_\text{Berry}$ is **earned structure**: it encodes
  the path taken through parameter space, invisible in the endpoint alone.
  Two circuits with identical start/end orbit keys but different shapes have
  different Berry phases.

This gives the daemon's full geometric identity:

$$\mathcal{D}_\text{geometric} = \bigl(\underbrace{c_1, c_2}_\text{algebraic identity}
\;,\; \underbrace{A, B}_\text{instance} \;,\;
\underbrace{F(c_1,c_2)}_\text{local curvature} \;,\;
\underbrace{\Phi_\text{Berry}}_\text{circuit history}\bigr).$$

### 9.6 Topological Address in the VL

The topological phase boundary $\mathcal{P}$ partitions the daemon
parameter space into classes. The VL structural address $\sigma_f$ of a
daemon extends to include:

1. **Orbit key** $(c_1, c_2)$: the algebraic law
2. **Topological class**: oscillatory ($\bigcirc$) or hyperbolic ($\mathcal{H}$)
3. **Distance to $\mathcal{P}$**: $\Delta = c_2 + c_1^2/4$, the signed
   discriminant. Near zero: the daemon is near-critical, the Binet form is
   ill-conditioned, and the Berry curvature is large.
4. **Local curvature** $F(c_1, c_2)$: the geometric sensitivity of the
   eigenline to parameter perturbation.

Daemons near $\mathcal{P}$ have large $F$ and are geometrically sensitive:
small drifts in $(c_1, c_2)$ produce large holonomic rotations. Daemons
far from $\mathcal{P}$ (deep in either phase) have $F \approx 0$ and are
geometrically robust — their eigenline barely rotates under parameter
perturbations.

### 9.7 Implications for BLM\_D

For byte sequences, the orbit key $(c_1, c_2) \in \mathbb{Z}/256\mathbb{Z}$
has a natural real embedding into $\mathbb{R}^2$. The topological
classification applies:

- **Oscillatory byte daemons** produce wavelike patterns with bounded
  magnitude; their orbit keys lie below $\mathcal{P}$.
- **Hyperbolic byte daemons** produce exponentially amplified patterns;
  their orbit keys lie above $\mathcal{P}$.
- **Critical byte daemons** ($c_2 \approx -c_1^2/4$ over $\mathbb{R}$)
  sit near the phase boundary; they have large Berry curvature and are
  the most structurally sensitive.

Code regions where the sliding signature trajectory $(c_1(t), c_2(t))$
crosses $\mathcal{P}$ are structural phase transitions — boundaries between
oscillatory and hyperbolic code structure. The Berry phase accumulated over
such a crossing is the geometric fingerprint of the transition, independent
of the specific byte values on either side.

---

## Appendix A — Implementation Notes

See companion file `BLM_D.py` for:

- `ByteOrbitEstimator`: sliding orbit key extraction over $\mathbb{Z}/256\mathbb{Z}$
- `GF256`: field arithmetic for $\text{GF}(2^8)$ with AES polynomial
- `ByteDaemon`: full BLM\_D with Binet evaluation, signature extraction, and generation
- `CodeSignatureProfiler`: sliding window signature trajectory for binary files
- `TowerAnalyzer`: tower depth computation for byte sequences

See companion file `VL_D_geometry.py` for:

- `DaemonGeometry`: Berry curvature $F(c_1, c_2)$, topological class, distance to $\mathcal{P}$
- `berry_phase_circuit`: link-product Berry phase for arbitrary parameter-space circuits
- `TopologicalAddress`: full geometric address $(\text{orbit key}, \text{class}, \Delta, F)$
- `PhaseTransitionDetector`: identifies $\mathcal{P}$-crossings in sliding signature trajectories

---

## Appendix B — Notation Reference

| Symbol | Meaning |
|---|---|
| $\mathcal{O}(c_1, c_2)$ | Orbit of law $(c_1, c_2)$ |
| $M(c_1, c_2)$ | Companion matrix |
| $\lambda, \mu$ | Eigenvalues of the orbit |
| $(A, B)$ | Binet coefficients (initial condition encoding) |
| $\mathcal{D}$ | VL Daemon $= (\lambda, \mu, A, B)$ |
| $\Sigma(a)(t)$ | Sliding orbit estimator at position $t$ |
| $K^{(\ell)}(t)$ | Level-$\ell$ orbit key trajectory |
| $\tau(S)$ | Tower depth of system $S$ |
| $\mathcal{P}$ | Degeneracy parabola $c_2 = -c_1^2/4$ |
| $\Delta$ | Signed discriminant $c_2 + c_1^2/4$ (distance to $\mathcal{P}$) |
| $\mathcal{A}$ | Berry connection 1-form |
| $F(c_1,c_2)$ | Berry curvature (rad/unit²) |
| $\Phi_\text{Berry}$ | Berry phase of a daemon circuit |
| $\Phi_\text{dynamic}$ | Dynamical phase of a daemon circuit |
| $\text{sig}(a)$ | Byte signature $(c_1, c_2) \in (\mathbb{Z}/256\mathbb{Z})^2$ |
| $\text{GF}(2^8)$ | Byte field with AES irreducible polynomial |
| $\text{BLM\_D}$ | Byte Language Model Daemon |

---

*End of VL\_D specification.*
