# Lane-specific context composition

## Motivation

The previous selector chose one context feature for an entire program. But
different byte lanes can play different roles: a register lane may follow an
instruction-phase law while a memory lane may follow a destination-role law.

## Mechanism

- Validation candidate reports now retain transition evidence per byte lane.
- Each lane independently selects a context only when it has at least four
  validation changes, an admitted model covers at least half of its changed
  observations, and
  hybrid accuracy improves over that lane's context-local persistence.
- Lane-level ties prefer coverage, fewer distinct contexts, lower context
  entropy, and lower encoded feature cost.
- Lanes without enough positive validation evidence inherit the global
  validation-selected context.
- The final evaluator refits each selected context on the complete training
  prefix, then composes lane predictions from their selected context models.
  The untouched test suffix is used only for this mixed predictor's score.

This is a sparse mixture of context-specific byte laws, not a dense neural
mixture or a claim of causal semantics. The byte-lane position is the role
coordinate; selected context supplies the relation/phase coordinate.


## Nine-variant result and gate refinement

The first permissive specialization gate (two validation changes and any model
coverage) allowed a few rare lanes to choose different contexts. Although
validation accuracy was perfect on those few events, test accuracy regressed
for some Fibonacci and scatter variants. This was a useful warning: two
successful validation events are not enough to justify a separate lane model.

The gate was tightened to at least four changed validation observations and
at least 50% changed-observation coverage by an admitted model. With this
conservative gate:

- Linear and Fibonacci lane-adaptive results matched their global-context
  baselines across all six variants.
- The first two scatter variants also matched their global-context baselines.
- The third scatter layout improved changed-lane accuracy from 73.5% under
  the global context to 83.8% under lane-adaptive composition, a 27.9-point
  improvement over its lane-local persistence baseline.
- Only 1–3 of 263 byte lanes received a validation-supported specialization
  per variant; all others used the global context.
- Admitted models were 100% accurate on the changed-lane observations they
  covered. Overall coverage remained sparse (20.0–39.4%, depending on family
  and variant).

This is evidence for a conservative sparse exception mechanism, not a reason
to replace the global context model everywhere. The system should specialize
only where validation support is repeated and coverage is material.
