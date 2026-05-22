# Mathematical Discovery Proof Engine

Status: design build inside Math Exploration
Purpose: use Intelligent Emulation mathematics to move from informal insight to
formally checkable proof while detecting structural equivalence between problems.

Executable factory now lives at:

```text
Math Exploration/algorithm_logic_factory.py
Math Exploration/Algorithm_Logic_Factory.md
```

Latest high-ambition local run produced `35` receipts: `29` proven, `6`
bounded candidates, `0` replay failures. The bounded candidates are ARX local
chunk probes and are intentionally not promoted to proven theorem classes.

This document treats mathematical discovery as a Virtual Layer navigation
problem. A candidate theorem is not accepted because it sounds plausible. It is
accepted only when it has a ground, a formal target, a checked proof, and a
receipt that records exactly what was proven and what failed.

## 1. External Task Boundary

Humanity's live task in AI mathematics is no longer only "solve more problems".
The harder task is:

```text
informal insight -> exact statement -> formal theorem -> checked proof
```

while also recognizing that two different-looking problems may have the same
underlying shape.

External anchors:

- OpenAI First Proof: research-level proof attempts remain hard because long
  arguments, abstraction choice, ambiguity, and expert scrutiny expose failures:
  https://openai.com/index/first-proof-submissions
- DARPA expMath: the explicit goal is an AI co-author that proposes and proves
  useful abstractions:
  https://www.darpa.mil/research/programs/expmath-exponential-mathematics
- Formal Mathematical Reasoning: formal theorem proving and autoformalization
  remain bottlenecks for AI4Math:
  https://arxiv.org/abs/2412.16075
- MIT MathNet: structural retrieval tests whether systems recognize problems
  with the same underlying mathematics:
  https://news.mit.edu/2026/mit-scientists-build-worlds-largest-collection-olympiad-level-math-problems-open-0424

## 2. Local Resources Used

The engine is assembled from existing Intelligent Emulation resources:

```text
Math Exploration/VL compressed theory.md
    ground, operation law, timestamp navigation, free/earned structure

Math Exploration/Chaotic VL CPU Exploration.md
    invariants, cobordism, holonomy, chaotic programs as trajectories

Math Exploration/Spectral Codonic Decomposition.md
    SCD(j), Peter-Weyl decomposition, spectral distinguishability

Math Exploration/planar_unit_distance_reference.md
    proof architecture: arithmetic structure -> geometry -> projection -> bound

Math Exploration/VL_Versor_unified_reference.md
    rotor/versor correspondence, stability, cost model, PUD integration

A_Infra/post_ground_compute.py
    executable theorem class:
    f^(t-g)(f^g(x0)) = f^t(x0)

A_Infra/POST_GROUND_COMPUTE_PROOF.md
    receipt-backed proof boundary for affine laws over Z/mZ

A_Infra/receipt_tools.py
    replay and compare proof receipts by digest coordinates

VL_Continuity/VL_D.md
    recurrence daemon, companion matrix, 4-term resurrection, conjugacy

VL_Continuity/vl_map.py
    Living Map, ground evidence, S3 nearest-neighbor retrieval

VL_Continuity/vl_geometry.py
    quaternion S3 geometry, Feistel coordinates, temporal daemon

General Bit Predict/living_atlas.py
    S3 atlas of structural laws and cross-architecture equivalence

MathByte Structure Docs/
    catalogue of formula-governed transformations to mine for theorem classes
```

## 3. Core Objects

### 3.1 Discovery Ground

A discovery ground is:

```text
G = (S_NL, S_F, I, E, W, P, R)
```

where:

- `S_NL` is the informal natural-language statement.
- `S_F` is the formal statement in a proof assistant language.
- `I` is free structure: invariants implied by the operation class.
- `E` is earned structure: facts specific to this instance.
- `W` is a witness bundle: examples, counterexamples, diagrams, computations,
  citations, or local receipts.
- `P` is the proof artifact.
- `R` is the receipt binding all digests and verification outcomes.

The ground is confirmed only if:

```text
confirmed(G) = statement_equivalent(S_NL, S_F)
            AND proof_checker(S_F, P) = true
            AND receipt_verified(R) = true
```

Failure of any conjunct is a real failure, not a soft success.

### 3.2 Operation Law

Each claim is mapped to an operation law:

```text
L = (domain, operators, invariants, rewrite_rules, verifier)
```

Examples:

- Affine modular law: `f(x) = a*x + b mod m`
- Linear recurrence law: `v_n = M^n v_0`
- Graph law: `G = (V,E)` with adjacency, forbidden subgraphs, spectral data
- Group action law: `x -> g.x`, equivalence under conjugation
- Proof-assistant law: a theorem statement plus typechecking context

The law supplies the geometry of the search space.

### 3.3 Discovery Coordinate

A candidate theorem receives a coordinate:

```text
C(T) = (q, tau, I_hash, E_hash, SCD, H, verifier_id)
```

where:

- `q in S3` is the quaternion address of the claim or proof state.
- `tau` is the timestamp, exponent, proof depth, or transformation count.
- `I_hash` names free structure.
- `E_hash` names earned structure.
- `SCD` is the spectral signature of the ground distribution.
- `H` is accumulated holonomy along the proof/discovery path.
- `verifier_id` names the formal checker.

For S3:

```text
d_S3(q1,q2) = arccos(|<q1,q2>|)
```

For receipts:

```text
addr(x) = Digest(CanonicalJSON(x))
```

The address is not the proof. It is the stable coordinate of the proof object.

## 4. Engine Architecture

```text
Informal insight
    -> claim parse
    -> invariant extraction
    -> theorem-class routing
    -> structural equivalence search
    -> formal statement synthesis
    -> proof search / proof repair
    -> proof assistant check
    -> receipt emission
    -> living map update
```

### 4.1 Claim Parse

Input:

```text
S_NL = informal problem, conjecture, proof sketch, or analogy
```

Output:

```text
ClaimGraph = (Objects, Relations, Quantifiers, Goal)
```

Governing mathematics:

```text
S_NL is translated into a typed hypergraph H = (V,E,type)
```

where objects become vertices, relations become hyperedges, and quantifiers
become scope constraints.

Gate:

```text
If two parses H_1,H_2 disagree on quantifier scope, mark ambiguous.
```

No formalization is trusted until quantifier scope is stable.

### 4.2 Invariant Extraction

The invariant extractor computes:

```text
I(L) = intersection over all valid instances x of properties preserved by L(x)
```

For a transformation `T: X -> X`, an invariant is:

```text
I(T) = { phi : X -> A | phi(T(x)) = phi(x) for all x in X }
```

Examples:

- Modular affine law preserves ring closure in `Z/mZ`.
- Recurrence laws preserve characteristic polynomial.
- Unit-distance graphs preserve edge length constraints.
- Quaternion/rotor laws preserve unit norm.
- Formal proof states preserve type correctness under valid tactics.

Gate:

```text
If a proposed invariant fails on a generated witness, demote it to conjecture.
```

### 4.3 Theorem-Class Routing

Each claim is routed to the smallest known theorem class whose verifier can
check it.

Current local classes:

```text
TC_affine_mod:
    law: f(x)=a*x+b mod m
    theorem: f^(t-g)(f^g(x0)) = f^t(x0)
    verifier: A_Infra/post_ground_compute.py

TC_linear_recurrence:
    law: v_n = M^n v_0
    theorem: M^(a+b)=M^a M^b
    verifier target: Lean/Coq/Isabelle plus executable finite checks

TC_conjugacy:
    law: M' = R M R^-1
    theorem: chi_M(x)=chi_M'(x)
    verifier target: linear algebra formalization

TC_spectral_ground:
    law: mu_hat(j) = integral f(g)D^j(g)^* dg
    theorem: spectral sector claims about ground distributions
    verifier target: numeric falsification plus formal assumptions

TC_unit_distance_template:
    law: norm-one translations in algebraic fields
    theorem: arithmetic data -> graph density lower bound
    verifier target: theorem-prover outline plus cited human proof
```

Routing score:

```text
score(TC | H) = alpha*coverage(H,TC)
              + beta*invariant_match(I_H,I_TC)
              + gamma*verifier_strength(TC)
              - rho*risk(TC)
```

The chosen class is:

```text
TC* = argmax_TC score(TC | H)
```

but only if `score(TC*)` exceeds a threshold. Otherwise the claim remains a
candidate.

### 4.4 Structural Equivalence Search

Equivalence is not embedding similarity alone. It needs a witness.

Candidate problems `A` and `B` are structurally equivalent only when at least
one witness family is present:

```text
graph isomorphism:      exists phi: V_A -> V_B with (u,v) in E_A iff (phi(u),phi(v)) in E_B
matrix conjugacy:       M_B = R M_A R^-1
group-action conjugacy: g_B = r g_A r^-1
recurrence identity:    chi_A(x) = chi_B(x)
proof-state transport:  context_B = Phi(context_A), goal_B = Phi(goal_A)
```

Distance channels:

```text
d_total(A,B) =
    w1*d_S3(q_A,q_B)
  + w2*(1 - J(I_A,I_B))
  + w3*||SCD_A - SCD_B||_F
  + w4*d_graph(A,B)
  + w5*d_type(A,B)
```

with:

```text
J(I_A,I_B) = |I_A intersect I_B| / |I_A union I_B|
```

Gate:

```text
If d_total is small but no witness exists, report "analogy", not equivalence.
```

This is the MathNet-facing center of the system: recognize same shape, then
prove the map.

### 4.5 Formal Statement Synthesis

The formalizer proposes:

```text
S_F = Formalize(S_NL, H, I, TC*)
```

It is accepted only under a bidirectional consistency test:

```text
NL_to_Formal(S_NL) = S_F
Formal_to_NL(S_F) ~= S_NL
```

and under witness preservation:

```text
for each witness w in W:
    eval_NL(S_NL,w) = eval_Formal(S_F,w)
```

For false conjectures, negation search is mandatory:

```text
counterexample(S_F) = exists x such that assumptions(x) AND not conclusion(x)
```

Gate:

```text
If S_F typechecks but witness preservation fails, the system reports
"formalization drift".
```

### 4.6 Proof Search

Proof search is navigation over proof states:

```text
P_0 -> P_1 -> ... -> P_n
```

Each proof state has coordinate:

```text
C(P_i) = (context_i, goal_i, tactic_i, digest_i, q_i)
```

The tactic transition is a partial function:

```text
tau_i : State_i -> State_{i+1}
```

A proof is valid only if:

```text
checker(P_n) = no_goals
```

Search priority:

```text
priority(P_i) =
    a*invariant_progress(P_i)
  + b*equivalence_reuse(P_i)
  + c*local_goal_reduction(P_i)
  - d*branch_entropy(P_i)
  - e*unverified_claims(P_i)
```

The engine is allowed to use informal proof sketches as intention vectors, but
not as proof certificates.

### 4.7 Receipt Emission

A proof receipt binds:

```text
R = {
  statement_digest,
  formal_statement_digest,
  proof_digest,
  verifier_id,
  verifier_version,
  theorem_class,
  equivalence_witness_digest,
  proof_status,
  failure_vector,
  previous_receipt_digest
}
```

Receipt verification:

```text
verified(R) =
    Digest(R without self_digest) = self_digest
    AND checker(S_F,P) = true when proof_status = proven
    AND all claimed equivalence maps replay
```

This follows the local pattern in `post_ground_compute.py` and
`receipt_tools.py`: claims live or die by replayable proof coordinates.

### 4.8 Living Map Update

When a theorem is proven, the Living Map gains:

```text
row = (ground_id, q, I_hash, E_hash, theorem_class, verifier, receipt_digest)
```

When it fails, the Living Map still gains:

```text
row = (candidate_id, q, blocker_type, failed_gate, evidence_digest)
```

Failure rows are valuable because they mark boundaries of the currently
navigable proof space.

Nearest-neighbor retrieval:

```text
nearest(T) = argmin_i d_total(T, row_i)
```

Conjugate proof reuse:

```text
If goal_B = Phi(goal_A) and proof_A checks,
then proof_B candidate = transport(Phi, proof_A)
```

but `proof_B` is accepted only after the target verifier checks it.

## 5. Reliability Gates

The engine has six non-negotiable gates.

### Gate 1: Ground Gate

```text
grounded = independent_evidence_count >= m
        OR formal_checker(statement, proof) = true
        OR executable_theorem_receipt.proven = true
```

Anything else is a candidate.

### Gate 2: Statement Gate

```text
statement_safe = typechecks(S_F)
              AND witness_preserving(S_NL,S_F,W)
              AND quantifier_scope_stable(S_NL)
```

If this fails, no proof search result is meaningful.

### Gate 3: Equivalence Gate

```text
equivalent(A,B) = close(A,B) AND exists witness Phi with replay(Phi)=true
```

Embedding similarity alone is not enough.

### Gate 4: Proof Gate

```text
proven = proof_assistant_accepts(S_F,P)
```

No amount of narrative confidence changes this bit.

### Gate 5: Receipt Gate

```text
receipt_valid = digest_chain_valid AND verifier_replay_valid
```

This makes proof memory durable.

### Gate 6: Failure Gate

```text
failed = not proven
```

The system reports the exact failing gate:

```text
parse_ambiguous
invariant_false
no_theorem_class
equivalence_no_witness
formalization_drift
counterexample_found
proof_checker_rejects
receipt_replay_failed
```

No failing test may be patched into a green result.

## 6. Discovery Modes

### 6.1 Deductive Discovery

Use when the law is algebraic and the target is a timestamp/exponent.

Formula:

```text
f^(t-g)(f^g(x0)) = f^t(x0)
```

This is already executable locally for affine laws.

### 6.2 Recurrence Discovery

Use when a sequence or proof state appears governed by a companion matrix.

Formula:

```text
v_n = M^n v_0
M(c1,c2) = [[c1,c2],[1,0]]
chi_M(x) = x^2 - c1*x - c2
```

Conjugacy invariant:

```text
M' = R M R^-1  =>  chi_M = chi_M'
```

This is the daemon-resurrection route from `VL_D.md`.

### 6.3 Spectral Discovery

Use when the object is a distribution of grounds.

Formula:

```text
SCD(j) = (1/n) * sum_k D^j(g_k)^*
w(j) = (2j+1) * ||SCD(j)||_F^2
```

Free structure is the scalar/class-function component. Earned structure is the
non-scalar or instance-specific component.

### 6.4 Cobordism Discovery

Use when the system mixes incompatible algebraic regimes.

Example from SHA-256 exploration:

```text
a + b = a XOR b XOR 2*carry(a,b)
```

The carry vector parameterizes the transition between `GF(2)^32` and
`Z/2^32Z`.

Reliability rule:

```text
If the coordinate is groundable in one ring but not another, report the ring.
```

### 6.5 Lateral Discovery

Use when a solved problem can transport to another by a structure-preserving
map.

Formula:

```text
q' = r q r^-1
result(q') = r result(q) r^-1
```

For proof assistants, the analogous map is a theorem-context transport:

```text
Phi: Context_A -> Context_B
Phi(Goal_A) = Goal_B
```

The transported proof is a candidate until checked.

## 7. Concrete First Build Targets

### Target A: Formalize Existing Post-Ground Theorem

Formal theorem:

```text
For any monoid action f under composition:
    f^(t-g)(f^g(x0)) = f^t(x0)
```

Specialize to:

```text
f(x)=a*x+b mod m
compose((ao,bo),(ai,bi)) = (ao*ai, ao*bi+bo) mod m
```

This should be the first Lean or Coq formalization because the codebase already
has executable receipts and tests.

### Target B: Formalize Daemon Conjugacy

Formal theorem:

```text
M' = R M R^-1 => det(xI-M') = det(xI-M)
```

This supports structural equivalence detection.

### Target C: Build a Theorem-Class Index

Index each MathByte document by:

```text
(domain, law, invariants, verifier_target, known_receipts)
```

This turns the MathByte catalogue into a theorem-class library.

### Target D: Add Equivalence Receipts

For any claimed problem equivalence, require:

```text
equivalence_witness = {
  map_type: graph_isomorphism | conjugacy | recurrence_identity | type_transport,
  source_digest,
  target_digest,
  witness_digest,
  replay_status
}
```

This directly addresses the MathNet structural-retrieval challenge.

## 8. Failure Accounting

The system must preserve negative evidence.

Examples:

- A proof sketch with no formal statement is not proven.
- A Lean statement that typechecks but does not match the informal claim is
  formalization drift.
- Two problems with high embedding similarity but no isomorphism witness are
  analogical neighbors, not equivalent grounds.
- A theorem class with only numerical tests is empirically supported, not
  formally proven.
- A transported proof that fails the checker is useful counter-geometry, not a
  near pass.

This follows the rule:

```text
failure_information > fake_success
```

## 9. Scale Design

The engine is designed for order-of-magnitude growth:

```text
N = number of candidate theorem grounds
K = number of theorem classes
M = number of formal proof states
```

Expected scaling:

```text
theorem-class routing: O(K * feature_cost)
S3 nearest retrieval:  O(log N) with KD/BVH; O(N) fallback
equivalence witness:   class-specific; only run after retrieval narrowing
proof search:          exponential worst case, bounded by verifier feedback
receipt replay:        O(size(proof) + size(witness))
```

The architecture keeps expensive proof search downstream of cheap structural
filters. Similarity proposes candidates; witnesses and proof checkers decide.

## 10. Minimal Viable System

The first working version should do only this:

1. Accept an informal theorem or problem.
2. Parse it into a typed claim graph.
3. Extract candidate invariants.
4. Route to `TC_affine_mod`, `TC_linear_recurrence`, or `TC_conjugacy`.
5. Search the Living Map for equivalent prior grounds.
6. Generate a formal statement skeleton.
7. Run a proof assistant or executable verifier.
8. Emit a receipt with explicit failure vector.

This is enough to become useful because it creates durable proof memory. Every
attempt either confirms a ground or sharpens the map of where the current
formulation fails.

## 11. Honest Boundary

This document does not claim that Intelligent Emulation already solves arbitrary
frontier mathematics. The present exact executable theorem class is narrow:
affine modular post-ground navigation.

What it does build is the correct reliability shape:

```text
informal insight
  -> mathematical coordinate
  -> theorem class
  -> equivalence witness
  -> formal checker
  -> receipt
  -> living map
```

That shape is the missing bridge between creative mathematical navigation and
trustworthy proof.
