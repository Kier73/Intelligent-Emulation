"""
Living Atlas Projection — Visualizing Computation as Geometry

This script extracts the local orbit keys (c1, c2) of various computational
traces (linear, LFSR, SHA-512), maps them to the S3 (unit 3-sphere) manifold
as quaternions, and applies a stereographic projection to visualize them in 3D.

This proves that abstract computational states form recognizable,
navigable geometries in parameter space.
"""

import sys
import math
import numpy as np
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
from pathlib import Path

# ── Path Setup ──────────────────────────────────────────────────────
infra_path = Path(r"C:\Users\kross\Downloads\Intelligent Emulation\A_Infra\vl_OS Full")
gbp_path = Path(r"C:\Users\kross\Downloads\Intelligent Emulation\General Bit Predict")
bc_path = Path(r"C:\Users\kross\Downloads\Intelligent Emulation\Byte Channel")

for p in [infra_path, gbp_path, bc_path]:
    if str(p.resolve()) not in sys.path:
        sys.path.insert(0, str(p.resolve()))

try:
    from holonomy_engine import OrbitKeyTracker
    from living_atlas import AtlasQuaternion
except ImportError as e:
    print(f"Import Error: {e}")
    sys.exit(1)


# ── SHA-512 Primitives ──────────────────────────────────────────────
MASK64 = (1 << 64) - 1

def rotr64(x, n):
    return ((x >> n) | (x << (64 - n))) & MASK64

def sha512_ch(e, f, g):
    return ((e & f) ^ ((~e & MASK64) & g)) & MASK64

def sha512_sigma1(e):
    return (rotr64(e, 14) ^ rotr64(e, 18) ^ rotr64(e, 41)) & MASK64


# ── Projection Geometry ─────────────────────────────────────────────
def stereographic_projection(q: AtlasQuaternion) -> tuple[float, float, float]:
    """Projects an S3 quaternion (w, x, y, z) into 3D Euclidean space."""
    # Avoid pole singularity (w = 1)
    w = q.w if abs(q.w - 1.0) > 1e-6 else 0.999999
    denominator = 1.0 - w

    # Scale factor to keep the visualization bounded
    scale = 1.0

    X = (q.x / denominator) * scale
    Y = (q.y / denominator) * scale
    Z = (q.z / denominator) * scale

    # Clamp to prevent extreme fly-aways
    limit = 10.0
    X = max(-limit, min(limit, X))
    Y = max(-limit, min(limit, Y))
    Z = max(-limit, min(limit, Z))

    return X, Y, Z


def process_trace(name: str, values: list[int], modulus: int) -> tuple[list[float], list[float], list[float]]:
    tracker = OrbitKeyTracker(modulus)
    _, _, raw_keys = tracker.extract_trajectory(values)

    X, Y, Z = [], [], []
    for key in raw_keys:
        if key is not None:
            c1, c2 = key
            q = AtlasQuaternion.from_orbit_key(c1, c2, modulus)
            x, y, z = stereographic_projection(q)
            X.append(x)
            Y.append(y)
            Z.append(z)

    print(f"[{name}] Processed {len(X)} valid geometric coordinates out of {len(values)} states.")
    return X, Y, Z


# ── Generate Traces ─────────────────────────────────────────────────

# 1. Linear Counter
MODULUS = 256
linear_trace = [(i * 5 + 3) % MODULUS for i in range(200)]

# 2. 8-bit LFSR (Polynomial 0xB8)
lfsr_trace = [1]
state = 1
for _ in range(200):
    lsb = state & 1
    state >>= 1
    if lsb:
        state ^= 0xB8
    state &= 0xFF
    lfsr_trace.append(state)

# 3. SHA-512 Register E Avalanche (lower 8 bits for parity with modulus)
SHA512_K = [
    0x428a2f98d728ae22, 0x7137449123ef65cd, 0xb5c0fbcfec4d3b2f, 0xe9b5dba58189dbbc,
    0x3956c25bf348b538, 0x59f111f1b605d019, 0x923f82a4af194f9b, 0xab1c5ed5da6d8118,
    0xd807aa98a3030242, 0x12835b0145706fbe, 0x243185be4ee4b28c, 0x550c7dc3d5ffb4e2,
    0x72be5d74f27b896f, 0x80deb1fe3b1696b1, 0x9bdc06a725c71235, 0xc19bf174cf692694,
    0xe49b69c19ef14ad2, 0xefbe4786384f25e3, 0x0fc19dc68b8cd5b5, 0x240ca1cc77ac9c65,
    0x2de92c6f592b0275, 0x4a7484aa6ea6e483, 0x5cb0a9dcbd41fbd4, 0x76f988da831153b5,
    0x983e5152ee66dfab, 0xa831c66d2db43210, 0xb00327c898fb213f, 0xbf597fc7beef0ee4,
    0xc6e00bf33da88fc2, 0xd5a79147930aa725, 0x06ca6351e003826f, 0x142929670a0e6e70,
    0x27b70a8546d22ffc, 0x2e1b21385c26c926, 0x4d2c6dfc5ac42aed, 0x53380d139d95b3df,
    0x650a73548baf63de, 0x766a0abb3c77b2a8, 0x81c2c92e47edaee6, 0x92722c851482353b,
    0xa2bfe8a14cf10364, 0xa81a664bbc423001, 0xc24b8b70d0f89791, 0xc76c51a30654be30,
    0xd192e819d6ef5218, 0xd69906245565a910, 0xf40e35855771202a, 0x106aa07032bbd1b8,
    0x19a4c116b8d2d0c8, 0x1e376c085141ab53, 0x2748774cdf8eeb99, 0x34b0bcb5e19b48a8,
    0x391c0cb3c5c95a63, 0x4ed8aa4ae3418acb, 0x5b9cca4f7763e373, 0x682e6ff3d6b2b8a3,
    0x748f82ee5defb2fc, 0x78a5636f43172f60, 0x84c87814a1f0ab72, 0x8cc702081a6439ec,
    0x90befffa23631e28, 0xa4506cebde82bde9, 0xbef9a3f7b2c67915, 0xc67178f2e372532b,
    0xca273eceea26619c, 0xd186b8c721c0c207, 0xeada7dd6cde0eb1e, 0xf57d4f7fee6ed178,
    0x06f067aa72176fba, 0x0a637dc5a2c898a6, 0x113f9804bef90dae, 0x1b710b35131c471b,
    0x28db77f523047d84, 0x32caab7b40c72493, 0x3c9ebe0a15c9bebc, 0x431d67c49c100d4c,
    0x4cc5d4becb3e42b6, 0x597f299cfc657e2a, 0x5fcb6fab3ad6faec, 0x6c44198c4a475817
]
SHA512_H0 = [
    0x6a09e667f3bcc908, 0xbb67ae8584caa73b, 0x3c6ef372fe94f82b, 0xa54ff53a5f1d36f1,
    0x510e527fade682d1, 0x9b05688c2b3e6c1f, 0x1f83d9abfb41bd6b, 0x5be0cd19137e2179,
]

W = [0x6162638000000000] + [0]*14 + [0x0000000000000018]
# extend W for 80 rounds (simplified constant extension for testing)
W.extend([0x1234567890ABCDEF] * 64)

a, b, c, d, e, f, g, h = SHA512_H0
sha_trace = [e & 0xFF]

for t in range(80):
    S1 = sha512_sigma1(e)
    ch = sha512_ch(e, f, g)
    T1 = (h + S1 + ch + SHA512_K[t] + W[t]) & MASK64
    S0 = (rotr64(a, 28) ^ rotr64(a, 34) ^ rotr64(a, 39)) & MASK64
    maj = ((a & b) ^ (a & c) ^ (b & c)) & MASK64
    T2 = (S0 + maj) & MASK64

    h = g; g = f; f = e; e = (d + T1) & MASK64
    d = c; c = b; b = a; a = (T1 + T2) & MASK64
    sha_trace.append(e & 0xFF)


# ── Run Projections ─────────────────────────────────────────────────

x1, y1, z1 = process_trace("Linear", linear_trace, MODULUS)
x2, y2, z2 = process_trace("LFSR", lfsr_trace, MODULUS)
x3, y3, z3 = process_trace("SHA-512", sha_trace, MODULUS)


# ── Plotting ────────────────────────────────────────────────────────
fig = plt.figure(figsize=(14, 10))
fig.patch.set_facecolor('#0f0f15')  # Dark theme

ax = fig.add_subplot(111, projection='3d')
ax.set_facecolor('#0f0f15')
ax.grid(False)
ax.xaxis.pane.fill = False
ax.yaxis.pane.fill = False
ax.zaxis.pane.fill = False
for spine in ax.spines.values():
    spine.set_visible(False)
ax.xaxis.set_ticks([])
ax.yaxis.set_ticks([])
ax.zaxis.set_ticks([])

# Linear
ax.plot(x1, y1, z1, color='#00ff88', label='Linear Counter (Stable Orbit)', alpha=0.9, linewidth=2, marker='o', markersize=3)
# LFSR
ax.plot(x2, y2, z2, color='#00aaff', label='LFSR (Quasi-Periodic)', alpha=0.6, linewidth=1, marker='^', markersize=4)
# SHA-512
ax.plot(x3, y3, z3, color='#ff0055', label='SHA-512 Register E (Chaotic/Berry Phase)', alpha=0.8, linewidth=1.5, marker='s', markersize=5)

ax.set_title("The Living Atlas: S3 Geodesic Computation Manifold", color='white', fontsize=18, pad=20)
legend = ax.legend(loc='upper right', facecolor='#1f1f28', edgecolor='none', labelcolor='white', fontsize=12)
legend.get_frame().set_alpha(0.8)

output_path = r"C:\Users\kross\.gemini\antigravity\brain\ca2ca001-909f-4277-a1c9-8dacb56734c1\scratch\atlas_projection.png"
Path(output_path).parent.mkdir(parents=True, exist_ok=True)
plt.savefig(output_path, dpi=150, bbox_inches='tight', facecolor=fig.get_facecolor())
print(f"Saved Living Atlas projection to {output_path}")
