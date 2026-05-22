# Virtual Layer — Formally Verified Compiler Properties

This Lean 4 project provides machine-verified proofs of the core mathematical
properties underlying the Virtual Layer's codonic encoding compiler (v3.0).

## Files

### `CodonAlgebra.lean` — Chain Algebra (14 theorems)
Formalizes codon chains as lists of symbols with self-inverse reduction rules.

| Theorem | Statement |
|---------|-----------|
| `self_inverse_cancels` | `[c, c] → []` for any self-inverse codon c |
| `triple_reduces_to_single` | `[c, c, c] → [c]` (one pair cancels, one remains) |
| `navseed_reduction` | `[xa, xa, xa] → [xa]` (NavSeed = single XOR) |
| `chainNormalize_idempotent` | Normalization is a fixpoint operation |
| `non_self_inverse_irreducible` | Non-self-inverse codons never cancel |
| `insert_self_inverse_pair_equiv` | Inserting `[c,c]` anywhere doesn't change normal form |
| `chainEquiv_refl/symm/trans` | Chain equivalence is an equivalence relation |
| `chainNormalize_cons_step` | Single reduction in tail preserves normalization |
| `chainNormalize_cons_normalize` | Normalization is compositional (key structural lemma) |

### `CRTVerification.lean` — RNS/CRT Address System (6 theorems)

| Theorem | Statement |
|---------|-----------|
| `M₁_M₂_coprime` | Goldilocks prime and Mersenne-63 are coprime |
| `rns_crt_roundtrip` | RNS decompose → CRT reconstruct = identity |
| `address_space_large` | M₁ · M₂ ≥ 2¹²⁶ (vast address space) |
| `nat_xor_self` | x ⊕ x = 0 (foundation of xa · xa → []) |
| `nat_xor_cancel` | (x ⊕ y) ⊕ y = x (Feistel invertibility basis) |
| `nat_xor_assoc` | XOR is associative (NavSeed composition) |

### `FeistelInvertibility.lean` — Generative Fetch (6 theorems)

| Theorem | Statement |
|---------|-----------|
| `feistel_round_invertible` | Single round: forward ∘ inverse = id |
| `feistel_round_invertible'` | Single round: inverse ∘ forward = id |
| `feistel4_invertible` | 4-round Feistel: encrypt then decrypt = identity |
| `feistel4_invertible'` | 4-round Feistel: decrypt then encrypt = identity |
| `feistel4_injective` | Distinct inputs → distinct outputs |
| `xor_feistel_invertible` | XOR scattering preserves invertibility |

### `QuaternionNavigation.lean` — S³ Navigation (4 theorems)

| Theorem | Statement |
|---------|-----------|
| `quat_conj_self_inverse` | star(star q) = q (qc2 · qc2 → []) |
| `chained_traversal` | (qh·qg⁻¹)·(qg·qf⁻¹) = qh·qf⁻¹ (waypoint cancellation) |
| `quat_noncommutative` | ∃ p q, p·q ≠ q·p (operation order matters) |
| `quat_normSq_mul` | ‖p·q‖² = ‖p‖²·‖q‖² (unit preservation) |

## What This Proves

These 30 theorems collectively verify the mathematical foundations of the
Virtual Layer compiler:

1. **Chain algebra is sound**: Self-inverse cancellation terminates, produces
   unique normal forms, and the equivalence relation it induces is well-behaved.

2. **Address space is correct**: The Goldilocks and Mersenne-63 primes are
   coprime, the CRT reconstruction is lossless, and the address space is vast.

3. **Generative fetch is lossless**: The Feistel network is a bijection for
   ANY round function — invertibility is structural, not cipher-specific.

4. **Quaternion navigation is consistent**: Conjugate self-cancels, traversals
   compose by waypoint elimination, and norms are multiplicative.

## Building

```
lake build
```

Requires Lean 4 and Mathlib (v4.28.0).
