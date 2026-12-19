# Bit prediction: from lane extrapolation to witnessed transition laws

**Status:** first bounded implementation on `revival/bit-prediction-ground`

## Why this layer exists

The byte trace model is deliberately conservative, but it models each byte lane independently. The historical 8-bit and General Bit Predict experiments explored a broader set of ideas: CPU-state prediction, bit recurrences, modular orbit laws, geometric coordinates and ISA-specific traces. The missing bridge is clear: a lane-level forecast is not yet a system emulator.

This change adds an explicit bit-level model family without replacing the byte model or treating every bitstream as a recurrence.

## Cross-repository synthesis

### E-CPU: exact orbit navigation

E-CPU's GF(2) recurrence and finite-orbit navigation provide the mathematical substrate for bit-valued state. A fitted recurrence can be evaluated at a distant coordinate through a bounded matrix jump rather than replaying every intervening bit. The useful transfer is not merely speed: the law has an explicit order, coefficients, seed, coordinate and admission boundary.

### In-Formation-Space: prediction is not observation

The pixel-token work separates current appearance from future transition evidence. Identical current observations can have different successors under `tick` or `reveal`. Bit prediction must preserve the same distinction: a predicted bit is a candidate value, not an acquired observation. A model that forecasts one trace correctly has not established that it captures the target's hidden control state.

### Structural Vision and observer algebra

A bit is a projection selected by an observer. Different bit projections may hide distinctions that matter to future transitions. The next stage should bind each bit stream to a source, state projection, observer intention and revision. Cross-bit dependencies should be represented as explicit features or transition relations, not silently folded into one opaque recurrence.

### E-CPU execution and recovery

A prediction must not become an execution receipt. Durable records should distinguish source observations, fitted law, predicted coordinate, verification result and any later acquired observation. Recovery should resume from the last verified prefix and revalidate when the source revision or observer contract changes.

## First implementation

`intelligent_emulation.bit_prediction` implements three candidate families:

1. constant bits;
2. bounded periodic sequences;
3. linear recurrences over GF(2).

For a recurrence of order k:

\[b_n = c_1 b_{n-1} \oplus c_2 b_{n-2} \oplus \cdots \oplus c_k b_{n-k}.\]

The coefficient system is solved with exact Gaussian elimination over GF(2). A recurrence is admitted only when the training equations identify one unique coefficient vector. The held-out suffix is then predicted exactly. Random-access evaluation uses exponentiation of a packed companion matrix, with work logarithmic in the requested coordinate for fixed order.

This is intentionally a narrow first layer. It does not yet infer cross-lane coupling, nonlinear recurrences, variable bit boundaries, conditional control flow or a complete ISA state.



## Second layer: coupled nonlinear Boolean observable flow

The new `intelligent_emulation.boolean_flow` module accepts a fully declared
finite Boolean transition map and a scalar Boolean observer, both encoded as
algebraic normal forms (ANFs). Monomial masks use bit i for variable x_i and
mask zero for the constant one. Products use the Boolean quotient identity
x_i^2 = x_i; polynomial addition is symmetric difference over GF(2).

For transition F and observer h, define pullback U(p) = p composed with F.
Although F may be nonlinear, U is linear over GF(2). The implementation
generates h, U(h), U²(h), ... and finds the first exact coefficient dependency

`U^r(h) = c_0 h + c_1 U(h) + ... + c_(r-1) U^(r-1)(h)`.

It then evaluates z^t modulo the resulting scalar recurrence polynomial and
combines the retained basis observations. This predicts the selected observer
at an arbitrary logical coordinate without stepping the source machine.

Unlike a trajectory-fitted recurrence, this layer starts from a declared
transition law. It exhaustively verifies every basis transition identity and
the final recurrence over all 2^width source states before returning a model.
The current admission profile deliberately caps width (default 10), rank,
ANF terms and discovery work. It is an exact small-Ground tool, not yet a
large-state symbolic proof-certificate importer.

The first nonlinear fixture includes a product term in a coupled 3-bit
transition. The carry fixture expresses a 4-bit incrementer as Boolean
polynomials. A deliberately difficult increment closure tests honest rank
refusal: the implementation must not claim compactness when observable
closure grows exponentially.

### Important boundary from E-CPU PFG-001

E-CPU's PFG-001 demonstrates a stronger symbolic route: exact ANF pullback
closure with independent coefficient expansion, capable of handling a
25-bit nonlinear source without enumerating its joint state space. It also
documents a counterexample where scalar closure rank grows exponentially.
This implementation ports the core observable-flow idea into Python, but
uses exhaustive all-state admission only for small widths. It does not claim
PFG-001's larger symbolic proof envelope or its execution evidence.

The next extension should be a versioned portable certificate containing the
source transition digest, observer/intention identity, recurrence polynomial,
retained ANF basis, proof method and budgets. A receiver should independently
reconstruct and verify the certificate before importing it as a Ground.



### Observer-specific state reconstruction

`infer_boolean_state_flow` composes multiple scalar observable laws into a
packed state predictor. Each output lane receives its own observer-specific
minimal recurrence; the lanes do not have to share one recurrence polynomial
or rank. If a lane exceeds its proof budget, the state prediction carries an
explicit unknown bit in `known_mask`. It never substitutes a held-last value.
This makes whole-state completeness measurable and prevents strong per-bit
scores from concealing missing state.



## Legacy byte-daemon correction

The historical `8bit Predict/byte_daemon_predict.py` inferred a recurrence from
the first four samples, then used the same full snapshot series to calculate
its match rate. That was retrospective fit, not independent predictive
evidence. The revived branch now reserves a disjoint suffix during ingestion:
the first four samples identify the candidate, the remaining prefix supplies
training diagnostics, and only the untouched suffix supplies the admission
match rate. Traces too short to contain both a four-sample fit and a holdout
are left unmodeled. Fallback bytes remain excluded from modeled accuracy.

## Required next composition

The next meaningful extension is a coupled bit-block predictor:

- acquire a bounded state window with exact source/revision identity;
- choose bit projections and groups of related lanes;
- infer a small GF(2) transition map over the observed feature vector;
- compare its successor against an independent reference transition;
- use transition-congruence tests to decide whether two projected states may share one model state;
- retain competing hypotheses when observations do not uniquely identify a law;
- choose new observations or interventions that distinguish those hypotheses;
- emit a typed prediction receipt that cannot be confused with an observed transition or committed operation.

A fitted GF(2) recurrence is a useful subroutine, not the final architecture.

## Evaluation contract

Every experiment should report training and held-out ranges, recurrence order, coefficient uniqueness/rank, exact held-out matches, random-access cost, source/observer identity, unknown or conflicting lanes, and independent reference parity. Score whole-state correctness separately from per-bit accuracy. Never count hold-last placeholders as predictions.

## Promotion boundary

A bit law may be labelled `HELD_OUT_VERIFIED` for its observed trace and declared coordinate range. It becomes a target-corresponding transition model only after independent reference comparison over the declared actions and states. Extrapolation beyond that scope remains a hypothesis, even when the algebraic evaluator is exact.
