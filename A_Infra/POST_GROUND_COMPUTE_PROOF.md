# Post-Ground Compute Proof

The Virtual Layer thesis is not that hardware disappears. It is that hardware
should pay for a ground once, then structured future states should be reached by
navigation whenever the operation law is known.

This file records the executable proof now exposed as:

```text
compute.post_ground_navigate
```

## Theorem Class

Let the state live in the finite byte ring `Z/mZ`, or in a vector product
`(Z/mZ)^d`. Let the operation law be affine:

```text
f(x) = a*x + b mod m
```

where `a` is a scalar multiplier and `b` is either a scalar or a vector
increment. If hardware confirms a ground:

```text
x_g = f^g(x_0)
```

then for any target timestamp `t >= g`:

```text
x_t = f^(t-g)(x_g)
```

and by associativity of function composition:

```text
f^(t-g)(f^g(x_0)) = (f^(t-g) o f^g)(x_0) = f^t(x_0)
```

The powered law `f^n` is computed by exponentiation by squaring under affine
composition:

```text
(a_o,b_o) o (a_i,b_i) = (a_o*a_i, a_o*b_i + b_o) mod m
```

So a sequential hardware path that costs `O(t-g)` ticks after the ground becomes
an algebraic navigation path that costs `O(log(t-g))` compositions.

## What This Proves

For this theorem class, the Virtual Layer can replace repeated hardware
iteration after the ground is paid. The proof is exact, not statistical:

- the ground is produced by sequential recurrence up to `ground_timestamp`
- the delta law is powered algebraically
- the composed law `f^(t-g) o f^g` is checked against `f^t`
- bounded target runs can also be checked by exact iteration
- the result, ground, law, and event chain are digest-addressed

This is the smallest executable form of the broader theory:

```text
ground -> operation law -> transform space -> navigation -> proof receipt
```

## Evidence

Smoke reproducible proof now includes `post_ground_repeated_add_jump`,
closed-form training, byte-trace prediction, finite-cycle navigation, and the
byte-task runtime.

Latest local run:

```text
python A_Infra/reproducible_proof_benchmark.py --profile smoke --output-root .benchmarks/byte_task_runtime_builtin_probe --state-root .benchmarks/byte_task_runtime_builtin_state
```

Result: `15` workloads passed, `0` failed, functional evidence digest
`56d483b07ad65e5df0e95fc53ed4d63718892f3dd153cd29466ff29113804e13`.

Focused integration:

```text
python -m pytest A_Infra\Tests\test_post_ground_compute.py A_Infra\Tests\test_reproducible_proof_benchmark.py A_Infra\Tests\test_virtual_layer_service.py A_Infra\Tests\test_x402_service.py -q
```

Result: `40` passed.

Smoke market proof with a direct `compute.post_ground_navigate` event:

```text
python A_Infra/agent_market_proof_campaign.py --profile smoke --output-root .benchmarks/post_ground_market_proof --state-root .benchmarks/post_ground_market_state
```

Result: `27` passed, `0` failed, evidence digest
`8ea9af2177fe825ce9298891fe00d351ac6996561450030a000bc0be15b33ac4`.

## Example

```python
response = api.call(
    "compute.post_ground_navigate",
    {
        "operation": "repeated_add_mod",
        "bits": 64,
        "initial": 7,
        "increment": 3,
        "ground_timestamp": 32,
        "target_timestamp": 1_000_000_000_000,
    },
)
```

This pays `32` exact grounding ticks and replaces `999999999968` remaining
sequential ticks with logarithmic affine-law navigation.

## Boundary

This does not prove every possible byte operation is navigable. It proves a
nontrivial, useful family where the replacement is exact. The next build step is
to widen the theorem classes: linear recurrences, matrix powers, FFT/NTT kernels,
state machines with discovered affine regions, Feistel/quaternion key schedules,
and agent-submitted operation graphs that can be factored into navigable laws.

See also [UNIVERSAL_COMPUTE_FRONTIER.md](UNIVERSAL_COMPUTE_FRONTIER.md), which
adds `compute.universal_frontier`, `training.closed_form_adapter`,
`bitpredict.byte_trace_expand`, and `compute.byte_task_runtime` as the
machine-readable boundary, training, trace-navigation, and OS/app runtime
surfaces.
