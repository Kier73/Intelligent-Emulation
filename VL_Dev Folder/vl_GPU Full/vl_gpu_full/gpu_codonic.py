from __future__ import annotations

"""Spatial codonic extrapolation engine for the VL GPU.

Math: the CPU collapses temporal loops (depth D) into O(1) navigation.
The GPU extends this to spatial domains: a warp of W threads executing
the same instruction is an index-parametrised family K(x_i) that can be
resolved from k ∈ {2,3} observations plus an offset law Δ(x).

  cost_exact   = O(W · I)
  cost_navigated = O(k · I + W)  where k ≪ W

Offset laws:
  AffineLaw:      result(x) = base + x · stride
  PolynomialLaw:  result(x) = Σ c_i x^i
  LookupLaw:      result(x) = table[x]  (fallback)
  ComposedLaw:    chain of laws for multi-step kernels
"""

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Sequence

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "vl_CPU Full"))
from vl_cpu_full.codonic import (
    CodonicAddress,
    CodonRegistry,
    compile_codon_address,
    hash64,
)
from vl_cpu_full.seed import MASK32, MASK64


# ---------------------------------------------------------------------------
# Offset Laws — how a result varies across thread indices
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AffineLaw:
    """Result at thread k = base + k * stride.

    Math: an affine law is the simplest extrapolation — a linear function
    over the thread index space.  Covers array element access, pixel
    coordinate computation, and any index-linear kernel.
    """

    base: int
    stride: int

    def evaluate(self, index: int) -> int:
        return int(self.base) + int(index) * int(self.stride)

    def kind(self) -> str:
        return "affine"

    def summary(self) -> dict[str, Any]:
        return {"kind": "affine", "base": int(self.base), "stride": int(self.stride)}


@dataclass(frozen=True)
class PolynomialLaw:
    """Result at thread k = Σ coefficients[i] * k^i.

    Math: polynomial laws cover quadratic interpolation, Gaussian kernels,
    distance fields, and other nonlinear-but-smooth index mappings.
    Degree is len(coefficients) - 1.
    """

    coefficients: tuple[int, ...]

    def evaluate(self, index: int) -> int:
        # Math: Horner's method for stable evaluation.
        result = 0
        for coeff in reversed(self.coefficients):
            result = result * int(index) + int(coeff)
        return result

    @property
    def degree(self) -> int:
        return len(self.coefficients) - 1

    def kind(self) -> str:
        return "polynomial"

    def summary(self) -> dict[str, Any]:
        return {
            "kind": "polynomial",
            "degree": self.degree,
            "coefficients": list(self.coefficients),
        }


@dataclass(frozen=True)
class LookupLaw:
    """Result at thread k = table[k].

    Math: lookup is the fallback for irregular/data-dependent patterns.
    It stores the exact result for every thread index — no compression,
    but still avoids re-executing the instruction body.
    """

    table: tuple[int, ...]

    def evaluate(self, index: int) -> int:
        if 0 <= int(index) < len(self.table):
            return int(self.table[int(index)])
        return 0

    def kind(self) -> str:
        return "lookup"

    def summary(self) -> dict[str, Any]:
        return {"kind": "lookup", "table_size": len(self.table)}


@dataclass(frozen=True)
class ComposedLaw:
    """Chain of laws applied sequentially for multi-step kernels.

    Math: composed(x) = law_n(law_{n-1}(...law_1(x)...)) composes
    individual per-instruction laws into a full kernel-level law.
    """

    laws: tuple[AffineLaw | PolynomialLaw | LookupLaw, ...]

    def evaluate(self, index: int) -> int:
        value = int(index)
        for law in self.laws:
            value = law.evaluate(value)
        return value

    def kind(self) -> str:
        return "composed"

    def summary(self) -> dict[str, Any]:
        return {
            "kind": "composed",
            "stages": len(self.laws),
            "law_kinds": [l.kind() for l in self.laws],
        }


# ---------------------------------------------------------------------------
# Law inference — derive a law from 2-3 thread observations
# ---------------------------------------------------------------------------

def infer_law(
    observations: dict[int, int],
    warp_size: int,
) -> AffineLaw | PolynomialLaw | LookupLaw:
    """Infer an offset law from observed (thread_index → result) pairs.

    Math: given k observations {(x_i, y_i)}, we attempt to fit:
      1. Affine:     y = a + b·x  (if k ≥ 2 and residuals = 0)
      2. Polynomial: y = Σ c_i x^i (if k ≥ 3 and degree ≤ 3)
      3. Lookup:     fallback (store all observations)

    The minimum number of observations to confirm a law is 2 for affine
    and 3 for quadratic.
    """
    indices = sorted(observations.keys())

    if len(indices) < 2:
        # Math: with < 2 points, no law can be inferred — fallback.
        return LookupLaw(table=tuple(
            observations.get(i, 0) for i in range(int(warp_size))
        ))

    # Try affine: y = base + stride * x
    x0, x1 = indices[0], indices[1]
    y0, y1 = observations[x0], observations[x1]

    if x1 != x0:
        stride = (y1 - y0) // (x1 - x0)
        base = y0 - stride * x0

        # Verify affine against all observations
        affine_ok = True
        for xi, yi in observations.items():
            if base + stride * xi != yi:
                affine_ok = False
                break

        if affine_ok:
            return AffineLaw(base=base, stride=stride)

    # Try quadratic: y = c0 + c1*x + c2*x^2
    if len(indices) >= 3:
        x0, x1, x2 = indices[0], indices[1], indices[2]
        y0, y1, y2 = observations[x0], observations[x1], observations[x2]

        # Math: solve the degree-2 Vandermonde interpolation by Lagrange
        # basis polynomials:
        #   f(x)=sum_j y_j * prod_{m!=j}(x-x_m)/(x_j-x_m).
        # Fraction keeps the solve exact; only integer coefficients are lowered
        # into PolynomialLaw because its codonic address stores integer fields.
        try:
            points = ((x0, y0), (x1, y1), (x2, y2))
            c0_f = Fraction(0)
            c1_f = Fraction(0)
            c2_f = Fraction(0)
            for xj, yj in points:
                others = [xm for xm, _ym in points if xm != xj]
                if len(others) != 2:
                    raise ZeroDivisionError("duplicate interpolation point")
                xa, xb = others
                denom = (xj - xa) * (xj - xb)
                if denom == 0:
                    raise ZeroDivisionError("singular interpolation denominator")
                # (x-xa)(x-xb)=x^2-(xa+xb)x+xa*xb.
                scale = Fraction(yj, denom)
                c2_f += scale
                c1_f -= scale * (xa + xb)
                c0_f += scale * xa * xb

            if c0_f.denominator == c1_f.denominator == c2_f.denominator == 1:
                c0, c1, c2 = int(c0_f), int(c1_f), int(c2_f)

                # Verify against all observations
                poly_ok = True
                for xi, yi in observations.items():
                    if c0 + c1 * xi + c2 * xi**2 != yi:
                        poly_ok = False
                        break

                if poly_ok:
                    return PolynomialLaw(coefficients=(c0, c1, c2))
        except (ZeroDivisionError, ValueError):
            pass

    # Fallback: lookup table
    return LookupLaw(table=tuple(
        observations.get(i, 0) for i in range(int(warp_size))
    ))


# ---------------------------------------------------------------------------
# Spatial Codonic Address — extends CodonicAddress with thread coordinates
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SpatialCodonicAddress:
    """Full navigation receipt for one spatially-indexed kernel invocation.

    Math: extends the temporal CodonicAddress with the spatial thread/block
    indices, producing a codonic address in the joint (space × time) domain.
    """

    base_address: CodonicAddress
    thread_index: tuple[int, int, int]
    block_index: tuple[int, int, int]
    spatial_hash: int

    def summary(self) -> dict[str, Any]:
        return {
            "base": self.base_address.summary(),
            "thread_index": list(self.thread_index),
            "block_index": list(self.block_index),
            "spatial_hash": f"{int(self.spatial_hash) & MASK64:016x}",
        }


def compile_spatial_codon_address(
    chain,
    *,
    input_x: int = 0,
    thread_index: tuple[int, int, int] = (0, 0, 0),
    block_index: tuple[int, int, int] = (0, 0, 0),
    state_id: int = 0,
    time_t: int = 0,
    depth: int = 0,
    flags: int = 0,
    nonce: int = 0,
    registry: CodonRegistry | None = None,
) -> SpatialCodonicAddress:
    """Compile a codonic address incorporating spatial thread coordinates.

    Math: the spatial address folds thread/block indices into the input hash
    so that each thread in a warp gets a distinct but related address in the
    same codonic manifold.

      spatial_hash = H64(thread_index ⊕ block_index)
      extended_input = input_x ⊕ spatial_hash
    """
    spatial_hash = hash64({
        "thread": list(thread_index),
        "block": list(block_index),
    })

    extended_input = int(input_x) ^ int(spatial_hash)

    base = compile_codon_address(
        chain,
        input_x=extended_input,
        state_id=state_id,
        time_t=time_t,
        depth=depth,
        flags=flags,
        nonce=nonce,
        registry=registry,
    )

    return SpatialCodonicAddress(
        base_address=base,
        thread_index=tuple(int(c) for c in thread_index),
        block_index=tuple(int(c) for c in block_index),
        spatial_hash=int(spatial_hash) & MASK64,
    )


# ---------------------------------------------------------------------------
# Spatial Extrapolation Cache
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RegisterWriteLaw:
    """One register's extrapolation law across a warp.

    Math: for register index i, the law maps thread index k to the value
    that register i should hold after executing the instruction.
    """

    register_index: int
    law: AffineLaw | PolynomialLaw | LookupLaw

    def evaluate(self, thread_index: int) -> int:
        return self.law.evaluate(int(thread_index))

    def summary(self) -> dict[str, Any]:
        return {
            "register_index": int(self.register_index),
            "law": self.law.summary(),
        }


@dataclass(frozen=True)
class WarpExtrapolationEffect:
    """The full extrapolated effect of one instruction across all warp lanes.

    Math: an effect is a collection of per-register laws that, together,
    specify the complete post-state of every thread in the warp after
    executing one instruction.
    """

    pc_after: int
    flags_after: int
    halted_after: bool
    register_laws: tuple[RegisterWriteLaw, ...]
    observation_count: int
    law_kind: str

    def evaluate_for_thread(self, thread_index: int) -> dict[int, int]:
        # Math: evaluation projects the law bundle onto one thread's register
        # writes by evaluating each register law at the given index.
        return {
            law.register_index: law.evaluate(int(thread_index))
            for law in self.register_laws
        }

    def summary(self) -> dict[str, Any]:
        return {
            "pc_after": int(self.pc_after),
            "flags_after": int(self.flags_after),
            "halted_after": bool(self.halted_after),
            "observation_count": int(self.observation_count),
            "law_kind": self.law_kind,
            "register_law_count": len(self.register_laws),
        }


@dataclass(frozen=True)
class WarpExtrapolationReceipt:
    """Proof that one warp's threads were resolved by extrapolation.

    Math: the receipt records the observation count k, the architectural
    steps saved (W - k), and the codonic address of the extrapolation.
    """

    warp_id: int
    warp_size: int
    observation_count: int
    architectural_steps: int
    executed_steps: int
    law_kind: str
    before_digest: str
    after_digest: str
    navigation: SpatialCodonicAddress | None

    @property
    def reduction_ratio(self) -> float:
        # Math: ρ = 1 - executed/architectural measures the share of
        # thread-steps replaced by extrapolation.
        if int(self.architectural_steps) == 0:
            return 0.0
        return 1.0 - (float(self.executed_steps) / float(self.architectural_steps))

    def summary(self) -> dict[str, Any]:
        return {
            "warp_id": int(self.warp_id),
            "warp_size": int(self.warp_size),
            "observation_count": int(self.observation_count),
            "architectural_steps": int(self.architectural_steps),
            "executed_steps": int(self.executed_steps),
            "reduction_ratio": self.reduction_ratio,
            "law_kind": self.law_kind,
            "before_digest": self.before_digest,
            "after_digest": self.after_digest,
        }


@dataclass
class SpatialExtrapolationCache:
    """Observation-gated spatial extrapolation cache for warp-level effects.

    Math: the cache maps (pc, kernel_id, instruction_hash) to a stable
    WarpExtrapolationEffect once the same law has been observed across
    multiple launches.  The min_observations threshold controls promotion
    from candidate to stable, analogous to the CPU's InstructionRecallCache.
    """

    min_observations: int = 2
    stable: dict[tuple[int, int], WarpExtrapolationEffect] = field(default_factory=dict)
    candidates: dict[tuple[int, int], dict[str, tuple[WarpExtrapolationEffect, int]]] = field(default_factory=dict)
    hits: int = 0
    misses: int = 0

    def recall(self, key: tuple[int, int]) -> WarpExtrapolationEffect | None:
        # Math: recall projects a navigation key to a stable effect iff the
        # key has reached the observation threshold.
        if key in self.stable:
            self.hits += 1
            return self.stable[key]
        self.misses += 1
        return None

    def observe(self, key: tuple[int, int], effect: WarpExtrapolationEffect) -> None:
        # Math: candidate promotion counts repeated identical law kinds for
        # one key and stabilises when count ≥ min_observations.
        digest = f"{hash64(effect.summary()):016x}"
        bucket = self.candidates.setdefault(tuple(key), {})
        prior_effect, prior_count = bucket.get(digest, (effect, 0))
        bucket[digest] = (prior_effect, prior_count + 1)
        if prior_count + 1 >= int(self.min_observations):
            self.stable[tuple(key)] = prior_effect

    def summary(self) -> dict[str, Any]:
        return {
            "stable_keys": len(self.stable),
            "hits": int(self.hits),
            "misses": int(self.misses),
        }
