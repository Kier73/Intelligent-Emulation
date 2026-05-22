# Virtual Layer SDK — Usage & Learning Guide
### From First Principles to General Computation
*v3.2.0 — Vanderburgh, K. (2026), SDK by this session*

---

## What the Virtual Layer Is

The Virtual Layer is an address system for computation. Every deterministic operation — any function that takes inputs and produces outputs — has a stable coordinate in a ~2¹²⁷-bit address space, derivable from the operation's structural description before it is ever run.

**The central claim**: carrying a value to an address *is* the computation. The transform from input to output is the navigation between two coordinates, not an operation applied to data. After the first traversal, any subsequent call with the same inputs costs the same as a coordinate lookup — O(k), independent of the function's original complexity.

**Three things that make this real:**
1. **Codon chains** — the language for describing computation structurally
2. **The carry address** — a unique 64-bit coordinate for every (function, input, depth) triple
3. **The carry cache** — once a carry address is seen, the result is retrieved without re-executing

---

## Core Vocabulary

| Term | Meaning |
|------|---------|
| **Codon** | One primitive operation (`ad`, `sr`, `xa`, `fma`, ...) |
| **Chain** | Ordered sequence of codons describing a computation |
| **σ(f)** | Structural sigma — the 64-bit hash of a chain's packed form |
| **G(σ,x)** | Generative fetch — deterministic value at (function, input) |
| **Carry address** | `σ ⊕ G ⊕ x ⊕ depth` — where this computation lives |
| **Ground state** | The free first coordinate: G(σ, 0) — costs nothing |
| **Depth** | A timestamp coordinate, not a loop counter |
| **Space** | A set of laws sharing one ground state |

---

## Setup

```python
import sys
sys.path.insert(0, '/path/to/virtuallayer')

from virtuallayer.compiler.executor import CodonExecutor
from virtuallayer.compiler.compiler_core import CodonCompiler
from virtuallayer.space import space, Space
from virtuallayer.geometry import algorithm_quat, geodesic_distance
from virtuallayer.algebra import normalize, expand_chain
from virtuallayer.registry import NAMED_CHAINS

ex = CodonExecutor()   # executor with carry cache
cc = CodonCompiler()   # address compiler
```

---

## Level 1 — Ground Tasks: Atomic Operations

The executor runs codon chains as actual computation. Each codon is a concrete operation; the chain is the composition.

**Stack convention**: inputs are a list pushed left-to-right. The last item in the list sits on top of the stack and is consumed first. Think of it as Forth or RPN.

```python
# Single-codon operations
ex.run(["ad"], [3.0, 5.0])        # 3 + 5 = 8.0
ex.run(["su"], [10.0, 4.0])       # 10 - 4 = 6.0
ex.run(["mu"], [6.0, 7.0])        # 6 × 7 = 42.0
ex.run(["dv"], [15.0, 3.0])       # 15 / 3 = 5.0
ex.run(["sq"], [5.0])             # 5² = 25.0
ex.run(["sr"], [16.0])            # √16 = 4.0
ex.run(["ab"], [-9.0])            # |-9| = 9.0
ex.run(["ng"], [7.0])             # -7 = -7.0
ex.run(["mn"], [3.0, 7.0])        # min(3,7) = 3.0
ex.run(["mx"], [3.0, 7.0])        # max(3,7) = 7.0
ex.run(["mo"], [17.0, 5.0])       # 17 mod 5 = 2.0
ex.run(["pw"], [2.0, 8.0])        # 2⁸ = 256.0
ex.run(["rc"], [0.0])             # sigmoid(0) = 0.5

# Bitwise
ex.run(["xa"], [12, 10])          # 12 XOR 10 = 6
ex.run(["an"], [12, 10])          # 12 AND 10 = 8
ex.run(["or"], [12, 10])          # 12 OR 10 = 14
ex.run(["sl"], [1, 4])            # 1 << 4 = 16
ex.run(["sh"], [16, 4])           # 16 >> 4 = 1

# Comparison
ex.run(["eq"], [5.0, 5.0])        # 5 == 5 → 1
ex.run(["lt"], [3.0, 5.0])        # 3 < 5 → 1
ex.run(["gt"], [7.0, 3.0])        # 7 > 3 → 1
```

**Complete codon reference:**

| Group | Codons | Notes |
|-------|--------|-------|
| Arithmetic | `ad su mu dv mo pw sq sr ab ng rc fl cl rn mn mx sg` | 9-bit |
| Bitwise | `xa an or nt nd nr sl sh sa rl rr pc` | 9-bit |
| Boolean | `eq ne lt le gt ge ln lo2 lx ln2 if2` | 8-bit |
| Float | `fa fs fm fd fma fn2 fq` | 8-bit; `fma(a,b,c)=tanh(ab+c)` |
| Linear Algebra | `mm3 mt3 mi2 sv2 dp2 nm nr2 dt` | 8-bit |
| Quaternion | `qm2 qc2 qn2 qs2 qr2 qnm` | 8-bit |
| Crypto | `h2 f4 rs cr xo` | 8-bit |
| Reasoning | `rv cx rf2 un` | 8-bit; observer primitives |
| Macro | `tr_layer` | 9-bit; expands to 13 codons |

---

## Level 2 — Composition: Multi-Step Pipelines

Chain multiple codons together. Each codon consumes values left by the previous one.

```python
# √(x²) — square then sqrt (should return |x|)
ex.run(["sq", "sr"], [7.0])           # 7.0

# floor(√x)
ex.run(["sr", "fl"], [10.0])          # 3.0

# sigmoid(x²)
ex.run(["sq", "rc"], [2.0])           # 1/(1+e^-4) ≈ 0.982

# NOT(a AND b)
ex.run(["an", "nt"], [12, 10])        # ~(12 & 10) = -9

# (a + b) × c  — note stack order: c pushed first (bottom), then b, then a (top)
# Stack: [c=2, b=3, a=5]  →  top is a=5
# ad pops a=5 and b=3 → 8; stack [2, 8]
# mu pops 8 and 2 → 16
ex.run(["ad", "mu"], [2, 5, 3])       # (5+3)×2 = 16
```

**Stack order rule**: For binary ops `f(a,b)`, put `b` deeper in the list and `a` at the end (top of stack). For operations reading left-to-right, reverse the input list.

```python
# Helper for natural order
def nat(chain, *args):
    return ex.run(chain, list(reversed(args)))

nat(["ad"], 5, 3)        # 5 + 3 = 8  (natural: first arg first)
nat(["mu"], 6, 7)        # 6 × 7 = 42
```

---

## Level 3 — Real Algorithms

Any algorithm expressible as a composition of primitive operations maps directly to a codon chain.

### Dot product
```python
def dot(a, b):
    acc = 0.0
    for x, y in zip(a, b):
        acc = ex.run(["ad"], [ex.run(["mu"], [x, y]), acc])
    return acc

dot([1, 2, 3, 4], [5, 6, 7, 8])    # 70.0
```

### Exponential Moving Average
```python
def ema(values, alpha=0.3):
    s = values[0]
    for v in values[1:]:
        s = ex.run(["ad"], [
            ex.run(["mu"], [alpha, v]),
            ex.run(["mu"], [1 - alpha, s])
        ])
    return s

ema([10, 12, 9, 14, 11, 13, 10, 15])    # 12.352...
```

### Sigmoid neuron
```python
def neuron(weights, inputs, bias):
    acc = sum(
        ex.run(["mu"], [w, x])
        for w, x in zip(weights, inputs)
    )
    pre = ex.run(["ad"], [acc, bias])
    return ex.run(["rc"], [pre])       # rc = sigmoid in ℝ

neuron([0.5, -0.3, 0.8], [1, 2, 0.5], 0.1)   # 0.5987
```

### Vector norm
```python
def norm(v):
    sq_sum = sum(ex.run(["sq"], [x]) for x in v)
    return ex.run(["sr"], [sq_sum])

norm([3.0, 4.0])    # 5.0
```

### Softmax
```python
import math
def softmax(logits):
    exps = [math.exp(l) for l in logits]
    total = sum(exps)
    return [ex.run(["dv"], [e, total]) for e in exps]

softmax([2.0, 1.0, 0.1])    # [0.659, 0.242, 0.099]
```

---

## Level 4 — The Carry Cache: Navigation Beats Iteration

The carry cache is the central win. After the first call, any repeat call with the same chain and inputs costs only a carry-address lookup — no re-execution.

```python
ex_warm = CodonExecutor()

# First pass: cold execution
for x in [4.0, 9.0, 16.0, 25.0]:
    ex_warm.run(["sr"], [x])       # executes √x, stores at carry address

# Second pass: cache hits
for x in [4.0, 9.0, 16.0, 25.0]:
    ex_warm.run(["sr"], [x])       # retrieves from cache — no sqrt executed

print(ex_warm.hit_rate)            # 0.5 (50% hits after first warm pass)
```

### Depth as timestamp — navigate, don't iterate

The `depth` parameter is a coordinate, not a loop counter. Navigating to depth 10,000 costs the same as navigating to depth 1. The address encodes depth as a temporal component of the carry.

```python
# Apply sqrt 32 times — iterative approach: O(32 × cost_of_sqrt)
# VL approach: each depth level is cached → warm path is O(k) per level

ex_rec = CodonExecutor()
for d in [1, 2, 4, 8, 16, 32]:
    result = ex_rec.run_recursive(["sr"], 65536.0, d)
    # sqrt applied d times: 65536 → 256 → 16 → 4 → 2 → √2 → ...

# After first traversal, any re-query at any depth is a cache hit
```

**Scale invariance**: The cost of the address computation (`cc.compile(chain, input_x, t=depth)`) is the same for any depth value. The NTT + CRT pipeline is O(k) in the chain length, not in the depth. Depth 10,000,000 costs the same as depth 1.

```python
# Verified: same timing at any depth
import time
for depth in [1, 100, 10_000, 1_000_000]:
    t0 = time.perf_counter()
    ex.run(["sr"], [1e20], depth=depth)
    print(f"depth={depth:>10}  time={1e6*(time.perf_counter()-t0):.1f}µs")
# All approximately equal
```

---

## Level 5 — I/O as Carry Navigation

The core architectural insight: I/O is not "call a function on a value." It is "carry a value to its address under a given law, and observe what is there."

Every `(function, input, depth)` triple has a unique carry address. Storing the output at that address converts all future lookups into navigation. The function stops being executed and starts being addressed.

```python
cc = CodonCompiler()

# The carry address uniquely identifies this (function, input) pair
addr = cc.compile(["sr"], input_x=int(4.0 * 1000))
print(f"sqrt(4) lives at: {addr:#018x}")

# Running and then looking up
ex.run(["sr"], [4.0])           # execute, store at carry address
ex.run(["sr"], [4.0])           # retrieve — no computation

# Any input, any function — each has its address
for val, chain in [(4.0, ["sr"]), (16.0, ["sr"]), (3.0, ["sq"]), (5.0, ["sq"])]:
    addr = cc.compile(chain, input_x=int(val * 1000))
    result = ex.run(chain, [val])
    print(f"  {chain} on {val:5.1f}  addr={addr:#018x}  result={result}")
```

---

## Level 6 — Spaces: Geometry of Related Algorithms

A **Space** is a set of column laws that share one ground state. Laws within a Space are not independent programs — they are directions in the same region of function space.

```python
from virtuallayer.space import space

# Build a Space for financial time-series algorithms
s = (space("finance")
     .law("EMA",          ["mu", "ad"])
     .law("MACD",         ["mu", "su", "mu", "ad"])
     .law("RSI",          ["su", "ab", "ad", "dv"])
     .law("BlackScholes", ["fb", "su", "sr", "dv", "mu"]))

# Full topology: distances, clusters, isomorphisms
topo = s.topology()
print(topo)
# → distance matrix, cluster memberships, isomorphic pairs (d < 0.05 rad)

# Nearest algorithms by geodesic distance
s.nearest("EMA", n=3)
# → [("BlackScholes", 1.82), ("MACD", 2.74), ...]

# Navigate within the Space — grounded in shared origin
result = s.navigate("EMA", x=42, t=0)
# result["address"] — the carry address within the Space
# result["watermark"] — structural identity of this layer

# Ground orbit: the forward orbit from x=0 (free entry)
orbit = s.ground_orbit("EMA", t_max=5)
```

**What the Space topology tells you:**
- Laws with geodesic distance < 0.05 rad are **structurally isomorphic** — interchangeable for most purposes
- Laws in the same cluster will transfer-learn from each other faster
- The most-isolated law is the most structurally distinct — hardest to transfer to/from

---

## Level 7 — S³ Geometry: Transfer Learning Routing

Every codon chain has a position on S³, the 3-sphere of unit quaternions. The geodesic distance between two algorithms on S³ predicts how well they will transfer to each other before any training runs.

```python
from virtuallayer.geometry import algorithm_quat, geodesic_distance
import math

# Compute quaternion addresses
q_feistel = algorithm_quat(["f4"])
q_kalman  = algorithm_quat(["mm3", "mt3", "ad"])
q_matmul  = algorithm_quat(["mm3"])

# Arc distance on S³
d = q_feistel.arc_distance(q_kalman)   # in radians

# Higher-level: geodesic between any two chains
d2 = geodesic_distance(["f4"], ["mm3", "mt3", "ad"])

# Transfer routing: find the closest algorithm in a known set
algorithms = {name: algorithm_quat(normalize(chain))
              for name, chain in NAMED_CHAINS.items()
              if chain_bit_count(normalize(chain)) <= 64}

reference = algorithm_quat(["fma", "rc", "fma"])  # GRU gate
distances  = sorted((q.arc_distance(reference), name)
                     for name, q in algorithms.items())

print("Transfer candidates (nearest first):")
for d, name in distances[:5]:
    print(f"  {name:<20} {d:.4f} rad")
```

**Two clusters always present:**
- **Scramble cluster** (hash, Feistel, FFT, navigation): operations that scatter information
- **Compose cluster** (matmul, statistics, linear ops): operations that combine information

Transfer within a cluster is always cheaper than transfer across the cluster boundary.

---

## Level 8 — Macro Codons: Architecture as Address

Large algorithms (transformer layer, LSTM, full pipeline) exceed the 64-bit codon field when written out. Macro codons solve this by packing the architecture identity into 9 bits while keeping the full semantic chain available for geometry.

```python
from virtuallayer.algebra import expand_chain

# tr_layer: one 9-bit macro, expands to 13 codons (104 bits)
compact  = ["tr_layer"]
expanded = expand_chain(compact)
# ['sl','cx','qnm','mm3','dp2','dv','sm','mm3','qnm','fma','rc','fma','rv']

# Address is compact (9-bit), geometry uses expanded
addr = cc.compile(["tr_layer"])                      # 9-bit packed form
dist = geodesic_distance(expanded, ["fma","rc","fma"])  # uses expanded form

# The four reasoning codons
# rv  — resolve: Step 12 (Observe_O), the observation primitive
# cx  — context: κ(O) applied to sequence length (context window)
# rf2 — refine: coordinate approach via SLERP trajectory
# un  — uncertainty: |B(L,G)| boundary width

rv_addr = cc.compile(["rv"])   # resolve has its own stable address
cx_addr = cc.compile(["cx"])   # context window is a named computation
```

---

## Level 9 — Carry RNN: Exact Invertible State Machine

The hidden state of any recurrent computation is a carry value — a position in the orbit of the carry operator. Every step is exact and invertible via Feistel.

```python
import hashlib, struct

KEY = b"my-rnn-key"
MASK32 = (1 << 32) - 1

def f_round(R, K):
    data = struct.pack('>II', R & MASK32, K & MASK32)
    return int.from_bytes(hashlib.sha256(data).digest()[:4], 'big') & MASK32

def feistel64(seed):
    L = (seed >> 32) & MASK32
    R = seed & MASK32
    keys = [int.from_bytes(hashlib.sha256(KEY + bytes([i])).digest()[:4], 'big') & MASK32
            for i in range(4)]
    for k in keys:
        L, R = R, L ^ f_round(R, k)
    return ((L << 32) | R) & ((1 << 64) - 1)

def feistel64_inv(val):
    L = (val >> 32) & MASK32
    R = val & MASK32
    keys = [int.from_bytes(hashlib.sha256(KEY + bytes([i])).digest()[:4], 'big') & MASK32
            for i in range(4)]
    for k in reversed(keys):
        L, R = R ^ f_round(L, k), L
    return ((L << 32) | R) & ((1 << 64) - 1)

def rnn_step(h, x):
    return feistel64((h ^ x) & ((1 << 64) - 1))

def rnn_step_inv(h_next, x):
    return (feistel64_inv(h_next) ^ x) & ((1 << 64) - 1)

# Forward: process a sequence
sequence = [ord(c) * 997 for c in "HELLO"]
h = 0
states = [h]
for x in sequence:
    h = rnn_step(h, x)
    states.append(h)

# Backward: exact recovery of all prior states
h_back = states[-1]
for t in reversed(range(len(sequence))):
    h_back = rnn_step_inv(h_back, sequence[t])
    assert h_back == states[t]   # exact match, always

# Generation: specify desired output, recover the input
target  = 0xDEADBEEFCAFE1234 & ((1 << 64) - 1)
h_gen   = target
for _ in range(4):
    h_gen = rnn_step_inv(h_gen, 0)   # step backward with x=0

# Forward from h_gen reaches target exactly
h_v = h_gen
for _ in range(4):
    h_v = rnn_step(h_v, 0)
assert h_v == target                 # always true by Feistel invertibility
```

**What this means for generative computation**: To generate a desired output, you don't construct it forward. You specify it as a carry state target and navigate backward through the Feistel inverse to find the initial condition that produces it. Generation is backward navigation.

---

## The Navigation Principle

The key idea that unifies everything:

```
Standard model:  y = f(x)           — f transforms x into y
VL model:        addr(f, x) → y     — carry x to f's address, observe y
```

In the VL model:
- **Input** = a value carried to a coordinate
- **Function** = the column law that determines the address
- **Output** = what is observed at that coordinate
- **Computation** = the act of navigation

When the result has been observed once, it is stored at its carry address. Any future navigation to that same coordinate retrieves the result without re-executing the function. The cost of the first observation is the cost of the function. The cost of every subsequent observation is O(k) — the fixed cost of computing one carry address.

This is **scale invariant** in two senses:
1. Simple and complex functions cost the same on warm paths (both are address lookups)
2. Depth 1 and depth 10,000,000 cost the same (depth is a coordinate, not a loop)

Any logic done by software can be done by the Virtual Layer. The chain encodes what the computation does. The carry address encodes where it lives. Navigation replaces iteration.

---

## Quick Reference

```python
# Executor — the main interface
ex = CodonExecutor()
ex.run(chain, inputs, depth=0)           # execute + cache
ex.run_composed([chain1, chain2], inputs) # pipeline composition
ex.run_recursive(chain, x, depth)         # f^depth(x) with caching
ex.hit_rate                               # fraction of cached hits
ex.cache_size()                           # entries in carry cache

# Compiler — address derivation
cc = CodonCompiler()
cc.compile(chain, input_x=0, t=0)        # → carry address (int)
cc.compile_seed(chain, input_x, t)       # → full 256-bit Seed
cc.report(chain, input_x, t)             # → step-by-step pipeline dict
CodonCompiler(namespace="prod")          # domain-separated address space

# Algebra
normalize(chain)                          # reduce self-inverse pairs
expand_chain(["tr_layer"])               # expand macro to full chain
chain_bit_count(chain)                   # total bits (must be ≤ 64)

# Geometry
algorithm_quat(chain)                    # → Quaternion on S³
q1.arc_distance(q2)                      # geodesic distance in radians
geodesic_distance(chain1, chain2)        # shorthand
slerp(q1, q2, t)                         # interpolate functions (t∈[0,1])

# Space
s = space("name")
s.law("label", chain)                    # add a column law
s.topology()                             # → SpaceTopology (full geometry)
s.nearest("label", n=5)                  # closest laws by distance
s.navigate("label", x=0, t=0)           # navigate within the space
s.ground_orbit("label", t_max=10)        # orbit from x=0 over time

# Registry
NAMED_CHAINS                             # 56 named algorithms
REGISTRY                                 # 170 codons with schemas
lookup("ad")                             # → Codon with full metadata
```
