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
