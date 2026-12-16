# E-CPU navigable computation checkpoint adapter

**Source format:** `mailcpu-navigable-computation-checkpoint-v1`  
**Normalized schema:** `intelligent_emulation.ecpu-navigable-checkpoint.v1`

The adapter imports E-CPU's route-aware checkpoint as a data artifact. It verifies the canonical SHA-256 digest of the state and enforces the exact versioned field sets for state versions 1, 2 and 3.

It preserves:
- receiver/session state;
- client request and response channel cursors;
- evidence-path catalogue;
- route request and non-authoritative route result;
- exact retry event identity;
- optional computation DAG frontier;
- capture mode (legacy quiescent, inflight, or v3 quiescent).

## Route and authority boundary

A saved route result is explicitly non-authoritative. The adapter refuses a checkpoint that claims otherwise or whose route is not `found`.

This is only a structural admission check. Before actual restoration, E-CPU's native restore path must:
- bind replacement transports and require them to be empty;
- reconstruct the receiver and its current capability table;
- re-authorize the exact retry event;
- re-run the evidence-path resolver against the restored live receiver;
- compare the newly resolved route with the saved route projection;
- verify the retry event against the optional ready computation DAG frontier.

The adapter reports `integrity-verified-only`; it cannot restore a TransitComputeSession, reauthorize a receiver, or make a route authoritative.

## Why the full state is retained

The session, channel, catalogue, route, retry and DAG structures are kept intact rather than flattened into a generic task description. Their native invariants are coupled: changing a channel identity, retry request, route target or DAG frontier can invalidate the whole continuation.

The adapter therefore provides an integrity-bound interchange surface while leaving semantic reconstruction to the E-CPU implementation that owns those types.
