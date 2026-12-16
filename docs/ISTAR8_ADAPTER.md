# I_Star (I*)^8 seal descriptor adapter

**Upstream:** [Kier73/I_Star](https://github.com/Kier73/I_Star)  
**Descriptor source:** `istar-subos/python/receipt_utils.py`  
**Wire source:** `istar-subos/c11/istar_lane8.h`  
**Schema tag:** `istar8_2i_u64`

The adapter validates the canonical zero-float descriptor for an eight-lane packed non-Abelian holonomy word.

## Wire semantics

The descriptor represents eight independent 7-bit lanes packed into one 64-bit word:
- lanes 0–119 are elements of the binary icosahedral group (2I subset SU(2));
- lanes 120–127 are absorbing fail-closed trap codes;
- the identity is zero;
- each byte's high bit is reserved and must be zero.

The adapter checks the exact descriptor fields, eight-byte/eight-lane dimensions, group identifier, identity encoding, trap range, pinned canonical table digest, lowercase 64-bit word representation, reserved bits, and the computed sticky-trap projection.

## Capsule binding

`bind_istar8_descriptor_to_capsule` can bind a validated VL Key State Capsule to an IStar8 descriptor when the capsule declares `seal_tag="istar8_2i_u64"`.

This is a schema-family binding only. The current Key State Capsule v1 schema does not define a direct cryptographic or semantic relation between `state_digest` and `holonomy8_hex`; the adapter explicitly does not claim one.

A valid descriptor with a trap lane is still structurally supported, but `continuation_allowed` is false. This preserves the difference between a validly encoded trapped state and a state that may continue execution.

## Verification boundary

The table SHA-256 is pinned to the audited I_Star v0.2 canonical table. This adapter does not regenerate the full Cayley table, re-prove all group axioms, or validate the transaction history that produced the holonomy word. Those remain responsibilities of the upstream I_Star verification suite or a separately imported execution receipt.
