# Transform capability selection through explicit algebraic contracts

**Date:** 2026-12-31  
**Status:** architecture proposal; no automatic selection or execution path enabled.

## Motivation

The new exact Fourier result shows that a transform can have a substantially smaller linear-circuit realization than the familiar butterfly network. It does not follow that the new circuit is always faster in a concrete runtime, nor that every operation described as spectral or Fourier-like should use it.

Intelligent Emulation should therefore select computational representations from explicit contracts and measured cost, not from names or asymptotic claims alone.

## Proposed capability contract

A transform capability should declare:

- input dimension and indexing convention;
- algebraic structure (for example, Boolean cube, cyclic group, or finite abelian group);
- scalar domain and characteristic;
- forward/inverse and normalization convention;
- exactness or approximation status;
- coefficient-generation and denominator requirements;
- circuit construction cost and execution cost;
- memory and data-movement cost;
- supported sizes and resource bounds;
- independent reference and validation procedure;
- evidence/receipt schema and version.

A backend is eligible only if its preconditions are proven for the actual request. Ineligible backends must be refused, not silently coerced.

## Candidate selection policy

The eventual selector may compare:

1. sparse direct construction when the requested output is sparse;
2. rank-bounded or low-rank methods when the structure provides a proven reduction;
3. ordinary butterfly FFT/WHT when its regularity and practical constants dominate;
4. an optimal-size linear-circuit backend when the exact construction is available and its setup/execution cost wins;
5. exact rational evaluation where coefficient growth remains bounded and justified;
6. finite-field specialization only after all rational denominators are proven invertible modulo the target characteristic.

The selector must include setup amortization. A circuit that is optimal in gate count can lose in wall-clock time if it is expensive to synthesize or if its coefficients are large.

## Proof-carrying execution

A completed transform should be able to emit a receipt containing:

- canonical input digest and shape;
- selected algebra and scalar domain;
- backend identifier and version;
- circuit digest and gate count;
- coefficient digest, maximum numerator/denominator bit lengths;
- denominator-admissibility proof or certificate;
- normalization convention;
- output digest;
- independent verification result;
- measured setup, execution, and peak-memory costs;
- fallback/refusal reason, if applicable.

The verifier should recompute the transform from the source contract or an independent oracle. It must not trust the backend's cached output or its own claimed matrix.

## First implementation boundary

The new In-Formation-Space `linear_circuit.py` is a small exact rational circuit representation and modular evaluator. It supplies:

- topological wire validation;
- exact rational evaluation and matrix extraction;
- modular evaluation with explicit refusal for noninvertible denominators;
- a conventional butterfly circuit as an independent \(O(N\log N)\) baseline.

It is a verification substrate, not the optimal-size algorithm. The next implementation must import or reconstruct a circuit from the published construction and pass exact matrix equality before any selector can admit it.

## Non-goals

- No global replacement of existing FFT/WHT routines.
- No dense transform for sparse spectral data.
- No assumption that rational coefficients are valid in every finite field.
- No claim that the asymptotic circuit bound implies faster practical execution.
- No automatic transformation of nonlinear or externally effectful programs.


## Additional exact modular backend: finite-field lookup WHT

The selector should include the distinct lookup-table WHT of Alman (SOSA 2023) for a fixed-size finite field. It achieves \(O(N\log N/\log\log N)\) bit operations by precomputing transforms of a carefully sized small block and applying them through a Kronecker/Yates decomposition. Unlike the 2026 rational/complex optimal-size circuit, this algorithm operates directly in the finite field and does not require rational coefficient denominators to be invertible.

The In-Formation-Space TCN-014 implementation provides a bounded-memory prototype with exact modular parity checks, a configurable table cap, and butterfly fallback. The selector should admit it only when the field is in the supported fixed-size regime, table construction fits the memory budget, and measured setup-plus-execution cost beats the baseline. It must not infer the theorem's fixed-field asymptotics for a family where the field size grows with the transform length.


## Exact DFT coefficient domain

The all-length DFT path needs an explicit algebraic coefficient domain, not an unqualified machine-complex type. For prime length p, TCN-015 in In-Formation-Space represents \(\mathbb Q(\zeta_{4p})\) using \(\Phi_p(-x^2)\), which contains both the p-th root of unity and i. It can embed finite IEEE complex inputs as exact binary-rational real and imaginary parts and provides a quadratic-size reference circuit.

This is an oracle for transform semantics and future optimized-circuit verification, not a speed backend. The selector must distinguish:
- exact cyclotomic arithmetic (correctness oracle, potentially high coefficient cost);
- floating FFT execution (fast baseline, numerical error/stability contract);
- imported optimal linear circuits (only after exact matrix parity and coefficient-domain compatibility);
- finite-field lookup WHT (fixed-field modular backend).

For general composite transform lengths, the coefficient field and root-order construction must be derived from the actual cyclic decomposition; do not assume the prime-length \(\mathbb Q(\zeta_{4p})\) representation generalizes unchanged.
