# Algorithm and Logic Factory

Status: executable v1 inside `Math Exploration`

Primary code:

```text
Math Exploration/algorithm_logic_factory.py
```

The factory is an active theorem-class discovery system. It proposes probes,
tests them against known local mathematics, emits receipts, replays receipts,
and builds a structural-equivalence graph only when a witness exists.

## Governing Equation

```text
candidate law -> invariant probe -> executable witness -> receipt
```

A receipt is accepted only by replay:

```text
same_outcome_digest = H(outcome_recorded) = H(outcome_replayed)
```

where:

```text
outcome = (status, proof, witness, counterexamples, failure_vector)
```

The receipt digest itself is:

```text
receipt_digest = H(receipt_without_receipt_digest)
```

## Active Theorem Lanes

### 1. Affine Post-Ground Navigation

The confident ground is:

```text
f(x) = a*x + b mod m
x_g = f^g(x0)
x_t = f^(t-g)(x_g)
f^(t-g)(f^g(x0)) = f^t(x0)
```

Composition:

```text
(a_o,b_o) o (a_i,b_i) = (a_o*a_i, a_o*b_i+b_o) mod m
```

The factory proves this internally and also calls `A_Infra/post_ground_compute.py`
when available.

### 2. Affine Structural Conjugacy

Translation:

```text
h_c(x) = x + c mod m
```

Transported law:

```text
h_c o f o h_c^-1(x) = a*x + (b+c-a*c) mod m
```

The commuting diagram is checked:

```text
h_c(f(x)) = f'(h_c(x))
```

### 3. GF(2) LFSR Matrix Navigation

Packed binary state:

```text
s_t in GF(2)^n
s_(t+1) = A*s_t
```

Navigation theorem:

```text
A^(t-g) A^g s0 = A^t s0
```

The matrix is built from a Galois LFSR transition:

```text
s_(t+1) = (s_t >> 1) XOR (poly if LSB(s_t)=1 else 0)
```

### 4. Antipodal GF(2) Conjugacy

Antipodal map:

```text
C(s) = s XOR (2^n-1)
C = C^-1
```

Transported affine law:

```text
C T C^-1(u) = A*u XOR (A*mask XOR mask)
```

The factory accepts this only when the commuting diagram replays.

### 5. Byte-Trace Recurrence

The factory generates affine byte lanes:

```text
b_i(t) = alpha_i*t + beta_i mod 256
```

and routes them through `A_Infra/bit_predict_expansion.py` when available.

### 6. Bounded ARX Candidate Lane

Local ARX map:

```text
F(x) = rotr((x+k+w) mod 2^bits, r) XOR y
F^-1(z) = rotl(z XOR y, r) - k - w mod 2^bits
```

This is exact for bounded local probes, but the factory marks it as
`candidate`, not `proven`, because it is not yet a full ARX/SHA schedule theorem.

## Commands

Run the high-ambition suite:

```powershell
python "Math Exploration\algorithm_logic_factory.py" run --state-root "Math Exploration\algorithm_logic_factory_state" --ambition high --seed 23
```

Route an informal claim:

```powershell
python "Math Exploration\algorithm_logic_factory.py" route "affine modular laws and GF(2) conjugacy"
```

Replay a receipt:

```powershell
python "Math Exploration\algorithm_logic_factory.py" replay <receipt_digest> --state-root "Math Exploration\algorithm_logic_factory_state"
```

Run internal invariants:

```powershell
python "Math Exploration\algorithm_logic_factory.py" self-test
```

## Latest Local Run

Command:

```powershell
python "Math Exploration\algorithm_logic_factory.py" run --state-root "Math Exploration\algorithm_logic_factory_state" --ambition high --seed 23 --claim "discover structural equivalence between affine modular navigation, GF(2) byte laws, antipodal conjugacy, and bounded ARX maps"
```

Result:

```text
receipt_count: 35
proven: 29
candidate: 6
replay_verified: true
equivalence_edge_count: 4
summary_digest: 946ec5955f2287a944a7549ee961995313a3f0075a93ffec4e905562a6c3e128
```

The candidate receipts are the bounded ARX probes. They are intentionally not
promoted.

## Output Artifacts

```text
Math Exploration/algorithm_logic_factory_state/algorithm_logic_factory/
    factory_summary.json
    receipt_index.json
    equivalence_graph.json
    counterexamples.jsonl
    receipts/<digest-prefix>/<digest-prefix>/<receipt>.json
```

## Extension Frontier

Concrete next theorem lanes:

```text
TC_linear_recurrence_matrix_power:
    v_t = A^t v_0 over Z/mZ or a field

TC_piecewise_affine_regions:
    guard_i(x) => f_i(x)=a_i*x+b_i mod m

TC_arx_carry_state_lift:
    lift ARX into (xor-plane, carry-plane) product space

TC_spectral_s3_signature:
    finite Peter-Weyl/S3 signatures as candidate equivalence filters

TC_graph_forbidden_substructure:
    graph claims with K_{2,3}-free or spectral invariants
```

The rule remains:

```text
similarity is not equivalence without a replayable witness
```
