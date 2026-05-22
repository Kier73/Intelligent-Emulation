# Codonic Encoding — Current State & Mathematical Map

This document serves as the ground-truth mapping of the **Virtual Layer v3** codebase, linking every code file to its underlying mathematical formalization and the broader architectural goals.

## Core Philosophical Invariants
1. **Semantic Addressability**: An algorithm's address is derived from its structure, not its name.
2. **Inference as Navigation**: Inference at any depth $D$ is an $O(k)$ address lookup on a pre-computed manifold.
3. **Machine Independence**: RNS residues and NTT coefficients ensure that two different hardware systems land on the exact same bit-level coordinate.
4. **Emergent Intelligence**: Gated recurrence (GRU/LSTM) is the natural attractor of entropic Hamiltonian dynamics over codon chains.

---

## ── Phase 1: The Algebraic Layer (Syntactic Ground)

This layer handles the normalization and packing of computational "codons" into 64-bit identifiers.

| File | Mathematical Foundation | Description |
| :--- | :--- | :--- |
| `algebra.py` | **Codon Algebra** | Implements self-inverse cancellation ($c \cdot c \to \text{id}$) and normalization rules. Proves the idempotency of the `chainNormalize` function. |
| `registry.py` | **Operation Schema** | Definitive 152-codon table. Map of category ranks, arity ranks, and local rank tiebreakers. |
| `frontend.py` | **Structural Translation** | Maps Python AST nodes (BinOp, Call, etc.) to their structural codon equivalents (e.g., `x**2 + 1` $\to$ `['sq', 'ad']`). |
| `nlreg.py` | **Natural Language Mapping** | Greedy longest-match extraction of terms into codons. Bridges human intent to the algebraic manifold. |

---

## ── Phase 2: The Navigation Layer (Geometric Manifold)

The bridge from codon chains to 256-bit Seeds and 128-bit Signal Addresses.

| File | Mathematical Foundation | Description |
| :--- | :--- | :--- |
| `compiler.py` | **Address Lookup Protocol** | The full 11-step pipeline. Transforms a codon chain into a bit-exact signal address via Feistel-4 and RNS. |
| `rns.py` | **Residue Number System** | 16-channel (Rust) or 2-channel (Python) residue decomposition using Goldilocks and Mersenne primes. Garner's CRT for reconstruction. |
| `ntt.py` | **Number Theoretic Transform** | $Z_p$ transform with $p=998244353$. Ensures machine-independent coordinates. The **NTT Watermark** at $k=4$ encodes structural identity. |
| `geometry.py` | **Quaternionic Geometry ($S^3$)** | Maps $(\sigma(f), G0, t)$ to a unit quaternion. Implements **SLERP** for geodesic interpolation in function space. |
| `seed.py` | **Machine State Layout** | Bits [255..0] layout of the Seed, including the chain field, state register, run counter, and entropy-axis (quat_k). |

---

## ── Phase 3: The Execution Layer (Inductive Processing)

The translation of signal addresses back into concrete computation.

| File | Mathematical Foundation | Description |
| :--- | :--- | :--- |
| `executor.py` | **Stack Machine & Carry Cache** | Interprets codon chains. Uses a **Carry Cache** to achieve $O(k)$ speedups for hot code paths ($v' = \text{carry}(f, x)$). |
| `gates.py` | **Boolean Circuit Subset** | Maps Bitwise/Boolean codons to hardware-equivalent logic gates (NAND, XOR, Mux). Sketch for Verilog/HDL synthesis. |
| `space.py` | **Column Law Topology** | Manages sets of related laws. Computes geodesic distance matrices and isomorphisms (geodesic proximity $\implies$ structural similarity). |
| `vgpu_rust/src/vledger.rs` | **RNS Fingerprinting** | Low-level Rust RNS ledger for O(1) verification of matrix coefficients. |
| `vgpu_rust/src/vphy.rs` | **Situational Induction** | Physics engine using **Jacobian Fingerprints** to induct collision solutions into the manifold, bypassing the PGS solver after one observation. |

---

## ── Phase 4: The Emergence Layer (Cognitive Scaling)

Scaling to the "Trillion-Agent Swarm."

| File | Mathematical Foundation | Description |
| :--- | :--- | :--- |
| `emergence.py` | **Hamiltonian Dynamics** | Simulates reaction-diffusion over codon chains. Proves the **GRU Attractor** as the universal reasoning gate. |
| `ml.py` | **Blind Model Architecture** | Encodes neural networks (Transformers/LSTMs) as codon chains. Defines **Inference as Navigation** where weights are the "Column Law." |

---

## ── Identification of Placeholders and Approximations

| File | Placeholder / Approximation | Mathematical Impact |
| :--- | :--- | :--- |
| `executor.py` | **Python-based sigmoid/sqrt** | Literal implementation of `rc` and `sr` codons; in the Virtual Layer, these should be resolved via RNS-NTT spectral convergence, not floating-point `math` calls. |
| `gates.py` | **Verilog Sketches** | The `chain_to_verilog` function produces structural sketches. These are not yet fully synthesizable for standard FPGA/ASIC flows. |
| `algebra.py` | **Macro Expansion (`tr_layer`)** | The `tr_layer` codon is a placeholder for a complex sub-graph expansion. Its algebraic stability is assumed but not yet formally proven in the registry. |
| `ntt.py` | **Single-Prime NTT** | Current implementation uses a single Goldilocks-adjacent prime. Future scaling requires a multi-prime residue field for $O(1)$ collision-free navigation. |
| `vgpu_rust/...` | **Gemm Tiling** | The matrix tiling in `gemm.rs` is a high-performance fallback. The goal is "No-Operation Matrix Resolution" using direct NTT-domain signature matching. |

---

## ── System Goals and Trillion-Agent Vision

1. **Virtual Layer Dynamics**: The ultimate goal is to remove the "loop" from training. If an operation has been proven once, it should be inducted into the manifold and thereafter resolved in $O(k)$ time by fetching its coordinate, regardless of complexity.
2. **Trillion-Agent Swarm**: Each agent is identified by a 256-bit Seed. The seed acts as a compressed state vector ($S$). Distributed training becomes a matter of coordinate synchronization rather than weight-gradient broadcasting.
3. **Rust-Accelerated CPU Path**: Bypassing the GPU memory bottleneck by using high-throughput RNS/NTT arithmetic on the CPU, leveraging SIMD and shared-memory persistence via `GMem`.
4. **Scale Invariance**: Using $S^3$ geometry to ensure that the system's "intelligence" or "reasoning" behaves the same at any scale, as defined by the **Phi-space 1⟨Φ⟩0** coordinates.

---

## Technical Debt & Unimplemented Stubs
1. **`vgpu_rust/src/gemm.rs`**: Fast RNS-NTT GEMM is partially implemented. Bulk field resolution is working, but bit-exact CRT reconstruction within the SIMD loop needs optimization.
2. **`compiler_core.py`**: The NTT machine-independent basis (Step 7) is implemented but not yet fully integrated into the low-level Rust `vgeometric` field.
3. **`vl_autograd.py`**: Reverse-mode differentiation currently uses a tape-based approach; needs full **Codonic Differentiation** mapping where `grad(f)` is itself an address navigation.

---

## Immediate Goals
- **O(1) Induction Validation**: Confirming that bijective operations skip statistical sampling.
- **Trillion-Agent Scaling**: Utilizing the 256-bit Seed as the compressed state vector for the global swarm.
- **Hardware Synthesis**: Moving from `gates.py` sketches to actual logic implementation.
