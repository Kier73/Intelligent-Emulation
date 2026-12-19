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
