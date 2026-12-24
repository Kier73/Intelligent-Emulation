# TEMP Boolean evidence → Intelligent Emulation Genome

This bridge imports the TEMP `tempsynth.boolean-source-ground.v1` envelope
and compiles its model into an Intelligent Emulation Genome. It does not import
Python source, execute a model-supplied callback, or trust the envelope's
self-reported verification flag.

## Import gates

The importer independently checks:

- canonical SHA-256 envelope and model fingerprints;
- source address identity and the header range receipt;
- each one-byte row's source revision, range coordinates, content digest,
  source-reference fingerprint, and state-to-row address;
- one valid Boolean AST per output bit, with only `var`, `const`, `not`,
  `and`, `or`, and `xor`;
- agreement between every expression and every retained observation;
- unique finite-domain coverage across training and held-out receipts;
- held-out claims and candidate counts.

A matching digest proves integrity relative to the supplied envelope; it does
not independently authenticate the remote source or strengthen its revision
semantics. TEMP's `revision_strength` is preserved as evidence, not upgraded.

## Execution

The compiler lowers the AST into data-only Genome steps. The Genome interpreter
adds strict bitwise primitives (`bit_and`, `bit_or`, `bit_xor`, `bit_not`)
and a bounded state-path copy primitive. These are ordinary allow-listed
operations; no `eval`, dynamic import, or generated Python is used.

Execution is still subject to the existing kernel's atomic state transition,
receipt chaining, and invariant gates. Output and scratch cells are constrained
to integer bits and fixed lengths.

## Scope

The imported model remains a finite-domain transition model. A full truth-table
challenge proves agreement for the declared input width only. It does not
establish generalization to larger widths, causal identity, or equivalence to
an arbitrary external system. The bounded grammar and search budget remain
part of the model's epistemic scope.


## Learning and memory admission

The cross-repository interoperability test sends the imported model fingerprint
to `StructuralMemoryStore` as a zero-residual observation **without** an
independent verifier. It must remain a `HYPOTHESIS`, produce no authoritative
mutation, and append a valid WAL record. This is deliberate: the source-ground
envelope's own held-out claims cannot serve as their own independent witness.
A separate subject-bound verifier must support the exact model digest before
structural memory can promote it.


## Adaptive grammar history

TEMP's adaptive source-ground envelope can include a bounded grammar ladder.
A stage that becomes uniquely identifying is still challenged against the next
unobserved source state. A mismatch is retained as a counterexample and
promoted into the fitting set; the current grammar is refit or the next
declared grammar budget is tried. The final stage is accepted only after the
remaining finite-domain observations agree.

The complete ladder and its counterexample receipt are covered by the outer
envelope fingerprint and retained as provenance. Intelligent Emulation does
not treat the ladder's self-reported outcomes as independent proof: its
importer rechecks the final model fingerprint, source/range identities, every
retained transition, and complete finite-domain coverage before compilation.
The learning trace explains how TEMP arrived at the candidate; the importer
decides whether the resulting artifact satisfies its own execution contract.
