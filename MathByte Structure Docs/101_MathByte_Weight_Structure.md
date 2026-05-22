# MathByte Model Weights (Structure Spec)

## 1. Mathematical Formalization
The weights $\mathcal{W}$ define the transformation from a raw byte-sequence $\mathcal{B} \in \{0, 255\}^L$ to a coordinate vector $\mathbf{x}$ in the Intelligence Manifold $\mathcal{M}$:

$$\mathbf{x} = \mathcal{W}_{\text{patch}}(\mathcal{B}) \xrightarrow{\text{Attn}} \mathcal{G}$$

Where $\mathcal{G}$ is the computational geodesic representing the "shortest path" of logic between system states. The weights are partitioned into a Hierarchical Patch Transformer:
*   **Global Projection**: $\mathbf{P} = \mathbf{W}_{emb} \cdot \text{reshape}(\mathcal{B}, p_{size})$
*   **Manifold Depth**: $\mathbf{x} = \text{LayerNorm}(\mathbf{x} + \text{MHA}(\mathbf{x}))$

## 2. Notation
*   $d_{model} = 768$: The dimensionality of the manifold embedding space.
*   $p_{size} = 4112$: The byte-resolution of a single computational "Patch."
*   $n_{layer} = 12$: The structural depth (number of attention manifolds).
*   $n_{head} = 12$: Number of concurrent geodesic paths (attention heads).
*   $ctx_{max} = 512$: Maximum context window (approx. 2.1 million bytes).

## 3. Python Syntax Expression
```python
import torch

def load_mathbyte_manifold(path: str = "weights-cpu.pth"):
    # Load the compressed Intelligence Manifold weights
    sd = torch.load(path, map_location='cpu', weights_only=True)

    # Extract the primary projection matrix (The 'Eye' of the model)
    patch_projection = sd['patch_level_decoder.patch_embedding.weight']

    print(f"Manifold Dimension: {patch_projection.shape[0]}")
    print(f"Patch Resolution: {patch_projection.shape[1]} bytes")

    return sd
```

## 4. Byte-Level Structure (Binary Layout)
The file is a ZIP-encapsulated serialization following the PyTorch 1.6+ specification:
*   **Offset 0x00**: `PK\x03\x04` (ZIP Signature)
*   **Alignment**: 64-byte boundary padding (using `0x5A` filler) for SIMD-aligned CPU memory mapping.
*   **Storage**: Tensors are stored in Little-Endian `float32` format.

## 5. Codonic Expression
**Chain**: `wt · ld · mf` (24 bits)

**Explanation**:
The chain `wt · ld` (Weight Load) is the operation of mapping the binary substrate from disk into the active Virtual Layer memory. Once loaded, the `mf` (Manifold) operation is enabled. This specific weight set acts as a **Structural Constant**; it does not change during the navigation cycle, but rather defines the "gravity" and "geodesics" that the Agent uses to calculate its Intention Vector.

**Stability Note**:
The $p_{size} = 4112$ is tuned specifically for 64-bit architecture register-file + stack-top captures, ensuring that a single manifold point contains a coherent system snapshot.
