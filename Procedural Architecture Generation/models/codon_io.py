import numpy as np
import torch
import torch.nn as nn
from typing import Iterable

"""
Codonic Encoder/Decoder (Procedural I/O)
Groups raw bytes into 'Intelligent Patches' based on
codonic patterns and hardware-trace entropy.
"""

class CodonicEncoder(nn.Module):
    def __init__(self, d_model=512, registered_codon_ids: Iterable[int] = ()):
        super().__init__()
        # Math: encoder basis E splits byte ids into codon subspace C and raw
        # byte subspace B, both embedded in R^d.
        self.d_model = d_model
        # Mapping for known Codon IDs to latent space
        self.codon_embedding = nn.Embedding(256, d_model)
        self.raw_embedding = nn.Embedding(256, d_model)
        ids = sorted({int(codon_id) & 0xFF for codon_id in registered_codon_ids})
        self.register_buffer("registered_codon_ids", torch.tensor(ids, dtype=torch.long))

    @classmethod
    def from_registry(cls, registry, d_model=512):
        """Create an encoder initialized with MathByte registry codon IDs."""
        # Math: the registry defines the subset C of byte values that are not
        # generic bytes but operation coordinates in the codonic alphabet.
        return cls(d_model=d_model, registered_codon_ids=registry.codon_byte_ids())

    def forward(self, byte_ids):
        """
        Scans for codonic patterns and encodes accordingly.
        """
        raw = self.raw_embedding(byte_ids)
        if self.registered_codon_ids.numel() == 0:
            return raw

        # Math: embedding selects E_codon(b) for b in registry image C and
        # E_raw(b) otherwise, creating a typed byte manifold without tokenizers.
        codon_ids = self.registered_codon_ids.to(byte_ids.device)
        codon_mask = (byte_ids.unsqueeze(-1) == codon_ids.view(*([1] * byte_ids.dim()), -1)).any(dim=-1)
        codonic = self.codon_embedding(byte_ids)
        return torch.where(codon_mask.unsqueeze(-1), codonic, raw)

class CodonicDecoder(nn.Module):
    def __init__(self, d_model=512):
        super().__init__()
        # Math: decoder is the affine map logits = zW^T+b from latent manifold
        # coordinates back to the 256-byte simplex.
        self.d_model = d_model
        self.head = nn.Linear(d_model, 256)

    def forward(self, x):
        """Maps latent manifold points back to byte-space."""
        # Math: p(byte=i|x) is obtained after softmax(head(x)); this function
        # returns logits so downstream losses can choose the normalization.
        return self.head(x)

def get_entropy_boundary(byte_seq: bytes) -> list[int]:
    """
    Identifies patch boundaries by finding high-entropy 'hinge' points.
    Matches the BLT dynamic patching philosophy.
    """
    # Math: a boundary is emitted where the indicator I[b_i>127] changes,
    # approximating a two-class entropy discontinuity in byte space.
    boundaries = [0]
    # Simple heuristic: change in byte-class (e.g. ASCII -> Binary)
    for i in range(1, len(byte_seq)):
        if (byte_seq[i] > 127) != (byte_seq[i-1] > 127):
            boundaries.append(i)
    return boundaries
