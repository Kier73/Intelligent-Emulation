# Structural Equivalence Protocol

Status: companion protocol for `Mathematical_Discovery_Proof_Engine.md`

The purpose of this protocol is to prevent a common failure mode in AI
mathematics: treating two problems as the same because their surface text or
embedding vectors are close. In this system, structural equivalence requires a
mathematical witness.

## 1. Equivalence Principle

Two problems `A` and `B` are equivalent only if there exists a structure
preserving map:

```text
Phi: A -> B
```

such that the governing relations commute:

```text
Phi(L_A(x)) = L_B(Phi(x))
```

This is the commuting diagram:

```text
A --L_A--> A
|          |
Phi        Phi
v          v
B --L_B--> B
```

If the diagram does not commute, the relationship is an analogy, not an
equivalence.

## 2. Witness Families

### 2.1 Matrix Conjugacy

Use for recurrence laws, linear transforms, and daemon identities.

Witness:

```text
M_B = R M_A R^-1
```

Invariant:

```text
det(xI - M_A) = det(xI - M_B)
```

Proof obligation:

```text
R invertible AND M_B R = R M_A
```

This avoids explicitly computing `R^-1` when formalizing.

### 2.2 Graph Isomorphism

Use for unit-distance graphs, dependency graphs, proof-state graphs, and
operation graphs.

Witness:

```text
phi: V_A -> V_B
```

Proof obligation:

```text
phi bijective
AND for all u,v in V_A:
    edge_A(u,v) iff edge_B(phi(u),phi(v))
```

For labeled graphs:

```text
label_A(v) = label_B(phi(v))
```

### 2.3 Group-Action Conjugacy

Use for quaternion laws, rotors, symmetry actions, and lateral execution.

Witness:

```text
q_B = r q_A r^-1
```

Proof obligation:

```text
||r|| = 1
AND q_B*r = r*q_A
```

For S3:

```text
d_S3(q_A,q_B) = arccos(|<q_A,q_B>|)
```

Small distance proposes a witness; it does not prove one.

### 2.4 Type-Theoretic Transport

Use for proof assistants.

Witness:

```text
Phi(Context_A) = Context_B
Phi(Goal_A) = Goal_B
```

Proof obligation:

```text
typecheck(Context_B)
AND typecheck(Phi(Goal_A))
AND checker(Context_B, Phi(Proof_A)) = true
```

Transported proofs are candidates until checked.

### 2.5 Spectral Equivalence

Use for distributions of grounds and SCD claims.

Witness:

```text
SCD_A(j) = U_j SCD_B(j) U_j^-1
```

for each tested spin level `j`, or a weaker norm-preserving condition:

```text
||SCD_A(j)||_F = ||SCD_B(j)||_F
```

Proof obligation:

```text
for all j <= j_max, replay_spectral_check(j) = true
```

Spectral equality over finite `j <= j_max` is empirical unless formal bounds
prove that higher modes are irrelevant.

## 3. Equivalence Score

Similarity is a routing signal:

```text
d_total(A,B) =
    w1*d_S3(q_A,q_B)
  + w2*(1 - J(I_A,I_B))
  + w3*||SCD_A - SCD_B||_F
  + w4*d_graph(A,B)
  + w5*d_type(A,B)
```

where:

```text
J(I_A,I_B) = |I_A intersect I_B| / |I_A union I_B|
```

Decision rule:

```text
if d_total < epsilon and witness_replays:
    status = equivalent
elif d_total < epsilon and not witness_replays:
    status = analogy
else:
    status = unrelated_or_unknown
```

## 4. Receipt Fields

Each equivalence claim emits:

```json
{
  "schema": "intelligent_emulation.structural_equivalence.v1",
  "source_digest": "",
  "target_digest": "",
  "map_type": "",
  "distance": {},
  "witness": {},
  "witness_digest": "",
  "replay": {
    "commuting_diagram": false,
    "invariants_preserved": false,
    "target_checker_accepts": false
  },
  "status": "candidate"
}
```

Accepted equivalence requires:

```text
commuting_diagram
AND invariants_preserved
AND target_checker_accepts
```

## 5. Failure Types

```text
no_witness:
    similarity exists but no map Phi was found

non_commuting:
    Phi exists as a function but Phi(L_A(x)) != L_B(Phi(x))

invariant_break:
    a claimed invariant is not preserved

type_transport_fail:
    transported formal statement does not typecheck

checker_rejects:
    transported proof fails in target verifier

spectral_truncation:
    SCD match is known only up to j_max
```

Each failure remains a map coordinate. It tells future searches where not to
claim equivalence without stronger evidence.
