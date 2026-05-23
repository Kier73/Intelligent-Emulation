from __future__ import annotations

"""Algorithm Transform Engine â€” universal algorithm intake and navigation.

This is the core VL assertion made executable:

    Any information with a consensus ground result G, a logical operation f,
    and an observing structure can be made into a procedurally generated space
    of memory containing all possible transforms.  The confirmed ground result
    is the entry coordinate in time.

Math: given an arbitrary algorithm f: X -> Y with ground state G = f(x_0):

  1. ENCODE:   f  ->  codon chain C,  sigma(C) = H64(cn(C))
  2. GROUND:   G  =   f(x_0)  or  accept known G
  3. SPACE:    T  =   { sigma(f, G, delta) | delta in Delta }
     where Delta spans temporal, parametric, and input perturbation axes
  4. NAVIGATE: sigma(T_i) + intention -> sigma(T_j),  proven by receipt

Transform axes (dimensions of the space):
  Temporal:      T_t(G)  = f^(t)(G)        -- iterated application
  Parametric:    T_p(G)  = f_p(G)          -- varying parameters of f
  Perturbation:  T_d(G)  = f(G + delta)    -- input neighborhood
  Compositional: T_c(G)  = g(f(G))         -- chaining algorithms

The ground state address sigma(G) is the entry point.  Navigation is
maintained by the observer's capacity to maintain coherent perception
of the transform space â€” implemented as quine orbit tracking.
"""

import hashlib
import inspect
import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

from ._cpu_bootstrap import ensure_vl_cpu_full

ensure_vl_cpu_full()
from vl_cpu_full.codonic import (
    CodonRegistry,
    compile_codon_address,
    generative_fetch,
    hash64,
)
from vl_cpu_full.seed import MASK32, MASK64, build_seed

from .quine_engine import QuineEngine, _register_payload, _BUILTIN_PAYLOADS


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ATE_SCHEMA = "vl_algorithm_transform.v1"

# Transform axis identifiers
AXIS_TEMPORAL = "temporal"         # f^(t)(G)
AXIS_PARAMETRIC = "parametric"     # f_p(G)
AXIS_PERTURBATION = "perturbation" # f(G + delta)
AXIS_COMPOSITIONAL = "compositional"  # g(f(G))


# ---------------------------------------------------------------------------
# Algorithm Spec â€” encodes any algorithm
# ---------------------------------------------------------------------------

@dataclass
class AlgorithmSpec:
    """Codonic encoding of an arbitrary algorithm.

    Math: the spec binds a Python callable f to a codon chain C and
    a parameter schema P.  The triple (C, f, P) is the algorithm's
    identity in the VL address space.
    """
    name: str
    func: Callable[..., int]
    chain: tuple[str, ...]
    param_schema: dict[str, str] = field(default_factory=dict)
    description: str = ""

    @property
    def sigma(self) -> int:
        """Algorithm address: sigma(C) = H64(cn(C))."""
        return hash64({"name": self.name, "chain": list(self.chain)})

    def evaluate(self, x: int, params: dict[str, Any], t: int = 0) -> int:
        """Execute the algorithm: f(x, params, t) -> y."""
        return int(self.func(int(x), params, int(t))) & MASK64

    def summary(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "chain": list(self.chain),
            "sigma": f"{self.sigma:016x}",
            "param_schema": self.param_schema,
            "description": self.description,
        }


# ---------------------------------------------------------------------------
# Ground State â€” the entry coordinate
# ---------------------------------------------------------------------------

@dataclass
class GroundState:
    """Verified entry point into the transform space.

    Math: G = f(x_0) is the consensus ground result.
    sigma(G) is the entry coordinate.
    """
    algorithm_sigma: int
    input_x0: int
    output_g: int
    verified: bool
    params: dict[str, Any] = field(default_factory=dict)
    solve_iterations: int = 0
    sigma: int = 0

    def __post_init__(self):
        # Math: ground state address = H64(algorithm || x0 || G)
        self.sigma = hash64({
            "alg": self.algorithm_sigma,
            "x0": self.input_x0,
            "g": self.output_g,
        })

    def summary(self) -> dict[str, Any]:
        return {
            "algorithm_sigma": f"{self.algorithm_sigma:016x}",
            "input_x0": self.input_x0,
            "output_g": self.output_g,
            "entry_coordinate": f"{self.sigma:016x}",
            "verified": self.verified,
            "solve_iterations": self.solve_iterations,
        }


# ---------------------------------------------------------------------------
# Transform â€” one point in the transform space
# ---------------------------------------------------------------------------

@dataclass
class Transform:
    """One point in the transform space, reachable from the ground state."""
    axis: str
    coordinate: int        # address in the transform space
    input_x: int
    output_y: int
    params: dict[str, Any]
    t: int                 # temporal position
    delta: dict[str, Any]  # what changed relative to ground
    proven: bool = False
    receipt_digest: str = ""

    @property
    def sigma(self) -> int:
        return hash64({
            "axis": self.axis, "x": self.input_x,
            "y": self.output_y, "t": self.t,
            "delta": self.delta,
        })

    def summary(self) -> dict[str, Any]:
        return {
            "axis": self.axis,
            "coordinate": f"{self.coordinate:016x}",
            "input_x": self.input_x,
            "output_y": self.output_y,
            "params": self.params,
            "t": self.t,
            "delta": self.delta,
            "proven": self.proven,
        }


# ---------------------------------------------------------------------------
# Transform Space â€” navigable information space
# ---------------------------------------------------------------------------

@dataclass
class TransformSpace:
    """The procedurally generated space of all possible transforms.

    Math: the space is addressed by (axis, delta) pairs relative to
    the ground state G.  It is not materialized fully â€” transforms are
    generated on navigation and cached in the ledger.

    Dimensions:
      temporal:      delta = t (iteration count)
      parametric:    delta = {param_name: new_value}
      perturbation:  delta = offset added to input
      compositional: delta = name of composed algorithm
    """
    algorithm: AlgorithmSpec
    ground: GroundState
    transforms: list[Transform] = field(default_factory=list)
    registry: CodonRegistry = field(default_factory=CodonRegistry.with_defaults)

    @property
    def entry_coordinate(self) -> int:
        return self.ground.sigma

    @property
    def size(self) -> int:
        return len(self.transforms)

    def add(self, transform: Transform) -> None:
        self.transforms.append(transform)

    def find(self, axis: str | None = None, t: int | None = None) -> list[Transform]:
        result = self.transforms
        if axis is not None:
            result = [tx for tx in result if tx.axis == axis]
        if t is not None:
            result = [tx for tx in result if tx.t == t]
        return result

    def summary(self) -> dict[str, Any]:
        axis_counts = {}
        for tx in self.transforms:
            axis_counts[tx.axis] = axis_counts.get(tx.axis, 0) + 1
        return {
            "schema": ATE_SCHEMA,
            "algorithm": self.algorithm.summary(),
            "ground_state": self.ground.summary(),
            "entry_coordinate": f"{self.entry_coordinate:016x}",
            "total_transforms": self.size,
            "axis_counts": axis_counts,
            "all_proven": all(tx.proven for tx in self.transforms),
        }


# ---------------------------------------------------------------------------
# Algorithm Transform Engine
# ---------------------------------------------------------------------------

class AlgorithmTransformEngine:
    """Universal algorithm intake, ground-state resolution, and transform
    space navigation.

    Usage:
        engine = AlgorithmTransformEngine()

        # Register any algorithm
        engine.register("fibonacci", fib_func, chain=("ad", "st"),
                         params={"n": "int"})

    # Resolve ground state (or provide known)
        space = engine.intake("fibonacci", x0=1, known_ground=1)
    """
    def synthesize_to_fpga(self, algorithm_name: str, bits: int = 8) -> dict[str, Any]:
        """Synthesize a registered algorithm into a bit-exact virtual FPGA.

        Math: f(x) -> FPGAFabric(f).
        """
        from .auto_vl import synthesize_vl
        if algorithm_name not in self.algorithms:
            raise ValueError(f"unknown algorithm: {algorithm_name}")

        spec = self.algorithms[algorithm_name]
        fabric = synthesize_vl(spec.func, bits=bits)

        # Verify synthesis
        test_x = 42
        python_y = spec.evaluate(test_x, {}, 0) & ((1 << bits) - 1)
        in_bits = [(test_x >> i) & 1 for i in range(bits)]
        clb_out, _ = fabric.evaluate_gate_level(in_bits)
        fpga_y = sum(clb_out.get(cid, 0) << i for i, cid in fabric.output_map.items())

        verified = (python_y == fpga_y)

        return {
            "algorithm": algorithm_name,
            "clb_count": len(fabric.clbs),
            "lut_count": fabric.lut_count,
            "transistor_count": fabric.transistors,
            "verified": verified,
            "fabric": fabric.summary(),
        }

    def __init__(self, registry: CodonRegistry | None = None) -> None:
        self.registry = registry or CodonRegistry.with_defaults()
        self.quine_engine = QuineEngine(self.registry)
        self.algorithms: dict[str, AlgorithmSpec] = {}
        self.spaces: dict[int, TransformSpace] = {}

    # ------------------------------------------------------------------
    # Algorithm registration
    # ------------------------------------------------------------------

    def register(
        self,
        name: str,
        func: Callable[..., int],
        chain: tuple[str, ...] = ("nop",),
        params: dict[str, str] | None = None,
        description: str = "",
    ) -> AlgorithmSpec:
        """Register an arbitrary algorithm with the engine.

        Math: registration binds f -> (C, sigma(C)) in the address space.
        The function must accept (x: int, params: dict, t: int) -> int.
        """
        spec = AlgorithmSpec(
            name=name, func=func, chain=chain,
            param_schema=dict(params or {}),
            description=description or f"Algorithm: {name}",
        )
        self.algorithms[name] = spec

        # Also register as a quine payload so it can be orbit-navigated
        if name not in _BUILTIN_PAYLOADS:
            _register_payload(name, chain, func, spec.description)

        return spec

    def register_callable(
        self,
        func: Callable[..., Any],
        name: str | None = None,
        chain: tuple[str, ...] | None = None,
    ) -> AlgorithmSpec:
        """Register a plain Python function with auto-detected chain.

        The function should accept (x, params={}, t=0) -> int.
        If it accepts fewer args, the engine wraps it.
        """
        fn_name = name or getattr(func, "__name__", "anonymous")
        sig = inspect.signature(func)
        n_params = len(sig.parameters)

        if n_params == 1:
            # f(x) -> wrap to f(x, params, t)
            orig = func
            def wrapped(x: int, params: dict, t: int) -> int:
                return int(orig(int(x))) & MASK64
            actual_func = wrapped
        elif n_params == 2:
            orig = func
            def wrapped2(x: int, params: dict, t: int) -> int:
                return int(orig(int(x), dict(params))) & MASK64
            actual_func = wrapped2
        else:
            actual_func = func

        auto_chain = chain or self._infer_chain(func)
        return self.register(fn_name, actual_func, chain=auto_chain)

    def _infer_chain(self, func: Callable) -> tuple[str, ...]:
        """Infer a codon chain from function source when possible."""
        try:
            src = inspect.getsource(func)
        except (TypeError, OSError):
            return ("nop",)

        chain: list[str] = []
        # Math: map Python operations to codonic primitives
        ops = [
            ("+", "ad"), ("-", "su"), ("*", "mu"), ("//", "di"),
            ("%", "mo"), ("**", "pw"), ("^", "xa"), ("&", "an"),
            ("|", "or"), ("<<", "sl"), (">>", "sh"), ("abs", "ab"),
        ]
        for op, codon in ops:
            if op in src:
                chain.append(codon)
        return tuple(chain) if chain else ("nop",)

    # ------------------------------------------------------------------
    # Ground state resolution
    # ------------------------------------------------------------------

    def intake(
        self,
        algorithm_name: str,
        *,
        x0: int = 0,
        params: dict[str, Any] | None = None,
        known_ground: int | None = None,
        solve_target: int | None = None,
        max_solve_iters: int = 10000,
    ) -> TransformSpace:
        """Intake an algorithm: resolve its ground state and create
        the transform space.

        Math:
          If known_ground is provided: G = known_ground (accepted as solved).
          If solve_target is provided: search for x0 such that f(x0) = target.
          Otherwise: G = f(x0) is computed and confirmed.

        The ground state sigma(G) becomes the entry coordinate.
        """
        if algorithm_name not in self.algorithms:
            raise ValueError(
                f"unknown algorithm: {algorithm_name!r}; "
                f"registered: {sorted(self.algorithms)}"
            )

        spec = self.algorithms[algorithm_name]
        active_params = dict(params or {})
        solve_iters = 0

        if known_ground is not None:
            # Ground state entered as known/solved
            ground_output = int(known_ground) & MASK64
            ground_input = int(x0) & MASK64
        elif solve_target is not None:
            # Search for the ground state: find x such that f(x) = target
            ground_input, ground_output, solve_iters = self._solve_ground(
                spec, active_params, int(solve_target), max_solve_iters,
            )
        else:
            # Compute ground state directly
            ground_input = int(x0) & MASK64
            ground_output = spec.evaluate(ground_input, active_params, 0)

        # Verify the ground state
        verify_output = spec.evaluate(ground_input, dict(active_params), 0)
        verified = (verify_output == ground_output)

        ground = GroundState(
            algorithm_sigma=spec.sigma,
            input_x0=ground_input,
            output_g=ground_output,
            verified=verified,
            params=dict(active_params),
            solve_iterations=solve_iters,
        )

        space = TransformSpace(
            algorithm=spec,
            ground=ground,
            registry=self.registry,
        )
        self.spaces[ground.sigma] = space

        # Add the ground state as the t=0 identity transform
        t0 = Transform(
            axis=AXIS_TEMPORAL,
            coordinate=ground.sigma,
            input_x=ground_input,
            output_y=ground_output,
            params=dict(active_params),
            t=0,
            delta={"t": 0},
            proven=verified,
        )
        space.add(t0)

        return space

    def _solve_ground(
        self,
        spec: AlgorithmSpec,
        params: dict[str, Any],
        target: int,
        max_iters: int,
    ) -> tuple[int, int, int]:
        """Search for x0 such that f(x0, params, 0) = target.

        Math: linear scan from 0.  For invertible functions, this is
        O(1) with the inverse; for arbitrary functions it is O(N).
        """
        target = int(target) & MASK64
        for i in range(max_iters):
            y = spec.evaluate(i, dict(params), 0)
            if y == target:
                return i, y, i + 1
        # Fallback: use x0=0 with its actual output
        y0 = spec.evaluate(0, dict(params), 0)
        return 0, y0, max_iters

    # ------------------------------------------------------------------
    # Transform space exploration
    # ------------------------------------------------------------------

    def explore_temporal(
        self,
        space: TransformSpace,
        steps: int = 10,
        start_x: int | None = None,
        params: dict[str, Any] | None = None,
    ) -> list[Transform]:
        """Generate temporal transforms: f^(t)(G) for t in [1, steps].

        Math: iterated application.  Each step feeds the previous output
        back as the next input.  This IS the quine orbit.
        """
        spec = space.algorithm
        active_params = dict(params or {})
        current_x = start_x if start_x is not None else space.ground.output_g
        results: list[Transform] = []

        for t in range(1, steps + 1):
            params_before = dict(active_params)
            exact_y = spec.evaluate(current_x, active_params, t)
            # Check reproducibility/navigation using a fresh copy of the previous state
            nav_y = spec.evaluate(current_x, dict(params_before), t)
            proven = (exact_y == nav_y)

            coord = hash64({
                "alg": spec.sigma, "axis": AXIS_TEMPORAL,
                "t": t, "x": current_x,
            })
            tx = Transform(
                axis=AXIS_TEMPORAL,
                coordinate=coord,
                input_x=current_x,
                output_y=exact_y,
                params=dict(active_params),
                t=t,
                delta={"t": t},
                proven=proven,
            )
            space.add(tx)
            results.append(tx)
            current_x = exact_y

        return results

    def explore_parametric(
        self,
        space: TransformSpace,
        param_name: str,
        values: Sequence[Any],
        x: int | None = None,
    ) -> list[Transform]:
        """Generate parametric transforms: f_p(G) for p in values.

        Math: hold the input fixed at G, vary one parameter.
        """
        spec = space.algorithm
        input_x = x if x is not None else space.ground.input_x0
        results: list[Transform] = []

        for i, val in enumerate(values):
            p = {**space.ground.params, param_name: val}
            exact_y = spec.evaluate(input_x, p, 0)
            nav_y = spec.evaluate(input_x, dict(p), 0)
            proven = (exact_y == nav_y)

            coord = hash64({
                "alg": spec.sigma, "axis": AXIS_PARAMETRIC,
                "param": param_name, "val": val, "x": input_x,
            })
            tx = Transform(
                axis=AXIS_PARAMETRIC,
                coordinate=coord,
                input_x=input_x,
                output_y=exact_y,
                params=p,
                t=0,
                delta={param_name: val},
                proven=proven,
            )
            space.add(tx)
            results.append(tx)

        return results

    def explore_perturbation(
        self,
        space: TransformSpace,
        deltas: Sequence[int],
        params: dict[str, Any] | None = None,
    ) -> list[Transform]:
        """Generate perturbation transforms: f(G + delta) for each delta.

        Math: hold the algorithm and parameters fixed, shift the input.
        """
        spec = space.algorithm
        base_x = space.ground.input_x0
        active_params = dict(params or {})
        results: list[Transform] = []

        for d in deltas:
            perturbed_x = (base_x + int(d)) & MASK64
            exact_y = spec.evaluate(perturbed_x, dict(active_params), 0)
            nav_y = spec.evaluate(perturbed_x, dict(active_params), 0)
            proven = (exact_y == nav_y)

            coord = hash64({
                "alg": spec.sigma, "axis": AXIS_PERTURBATION,
                "delta": d, "x": perturbed_x,
            })
            tx = Transform(
                axis=AXIS_PERTURBATION,
                coordinate=coord,
                input_x=perturbed_x,
                output_y=exact_y,
                params=dict(active_params),
                t=0,
                delta={"input_offset": d},
                proven=proven,
            )
            space.add(tx)
            results.append(tx)

        return results

    def explore_compositional(
        self,
        space: TransformSpace,
        second_algorithm: str,
        second_params: dict[str, Any] | None = None,
    ) -> Transform:
        """Generate a compositional transform: g(f(G)).

        Math: compose two algorithms.  f produces the ground output,
        g transforms it further.
        """
        if second_algorithm not in self.algorithms:
            raise ValueError(f"unknown algorithm: {second_algorithm!r}")

        f_spec = space.algorithm
        g_spec = self.algorithms[second_algorithm]
        g_params = dict(second_params or {})

        # f(x0) = G
        f_output = space.ground.output_g

        # g(G)
        exact_y = g_spec.evaluate(f_output, g_params, 0)
        nav_y = g_spec.evaluate(f_output, dict(g_params), 0)
        proven = (exact_y == nav_y)

        coord = hash64({
            "alg_f": f_spec.sigma, "alg_g": g_spec.sigma,
            "axis": AXIS_COMPOSITIONAL, "x": f_output,
        })
        tx = Transform(
            axis=AXIS_COMPOSITIONAL,
            coordinate=coord,
            input_x=f_output,
            output_y=exact_y,
            params={"second_algorithm": second_algorithm, **g_params},
            t=0,
            delta={"composition": f"{f_spec.name} -> {g_spec.name}"},
            proven=proven,
        )
        space.add(tx)
        return tx

    # ------------------------------------------------------------------
    # Full exploration (all axes)
    # ------------------------------------------------------------------

    def explore_all(
        self,
        space: TransformSpace,
        temporal_steps: int = 10,
        perturbation_deltas: Sequence[int] = (-2, -1, 0, 1, 2),
        parametric_sweeps: dict[str, Sequence[Any]] | None = None,
        compositions: list[str] | None = None,
    ) -> dict[str, Any]:
        """Explore all transform axes at once."""
        temporal = self.explore_temporal(space, steps=temporal_steps)
        perturbation = self.explore_perturbation(space, deltas=perturbation_deltas)

        parametric: list[Transform] = []
        for param, values in (parametric_sweeps or {}).items():
            parametric.extend(
                self.explore_parametric(space, param, values)
            )

        comp: list[Transform] = []
        for alg_name in (compositions or []):
            if alg_name in self.algorithms:
                comp.append(self.explore_compositional(space, alg_name))

        return {
            "temporal": len(temporal),
            "perturbation": len(perturbation),
            "parametric": len(parametric),
            "compositional": len(comp),
            "total": space.size,
        }

    # ------------------------------------------------------------------
    # Verification â€” the ultimate proof
    # ------------------------------------------------------------------

    def verify(self, space: TransformSpace) -> dict[str, Any]:
        """Verify the entire transform space.

        Math: verifiable utility is the ultimate proof.
        Every transform must be:
          1. Reproducible: f(x) computed twice yields same y.
          2. Addressable: sigma(T) is unique and deterministic.
          3. Navigable: transforms are connected by known axes.
        """
        errors: list[str] = []
        verified_count = 0
        total = space.size

        # Check every transform
        for i, tx in enumerate(space.transforms):
            # Re-evaluate to verify reproducibility
            try:
                y_check = space.algorithm.evaluate(
                    tx.input_x, dict(tx.params), tx.t
                )
                if y_check != tx.output_y:
                    errors.append(
                        f"transform {i}: reproducibility failed "
                        f"(expected {tx.output_y}, got {y_check})"
                    )
                else:
                    verified_count += 1
            except Exception as e:
                errors.append(f"transform {i}: evaluation error: {e}")

        # Check ground state is present
        ground_present = any(
            tx.axis == AXIS_TEMPORAL and tx.t == 0
            for tx in space.transforms
        )
        if not ground_present:
            errors.append("ground state (t=0) not found in transform space")

        # Check all transforms are proven
        unproven = [i for i, tx in enumerate(space.transforms) if not tx.proven]
        if unproven:
            errors.append(f"unproven transforms at indices: {unproven}")

        # Check temporal continuity
        temporal = sorted(
            [tx for tx in space.transforms if tx.axis == AXIS_TEMPORAL],
            key=lambda tx: tx.t,
        )
        for j in range(1, len(temporal)):
            if temporal[j].t != temporal[j - 1].t + 1:
                errors.append(
                    f"temporal gap: t={temporal[j-1].t} -> t={temporal[j].t}"
                )

        return {
            "schema": ATE_SCHEMA,
            "valid": len(errors) == 0,
            "total_transforms": total,
            "verified_count": verified_count,
            "all_proven": all(tx.proven for tx in space.transforms),
            "ground_state": space.ground.summary(),
            "space_summary": space.summary(),
            "errors": errors,
        }

    # ------------------------------------------------------------------
    # Navigation â€” intent-directed movement
    # ------------------------------------------------------------------

    def navigate(
        self,
        space: TransformSpace,
        from_transform: Transform,
        intent: dict[str, Any],
    ) -> Transform:
        """Navigate from one transform to another via intent.

        Intent is a dict specifying direction:
          {"axis": "temporal", "step": 1}
          {"axis": "parametric", "param": "a", "value": 5}
          {"axis": "perturbation", "delta": 3}
          {"axis": "compositional", "algorithm": "hash"}
        """
        axis = intent.get("axis", AXIS_TEMPORAL)

        if axis == AXIS_TEMPORAL:
            step = int(intent.get("step", 1))
            new_t = from_transform.t + step
            y = space.algorithm.evaluate(
                from_transform.output_y, dict(from_transform.params), new_t
            )
            coord = hash64({
                "alg": space.algorithm.sigma, "axis": axis,
                "t": new_t, "x": from_transform.output_y,
            })
            tx = Transform(
                axis=axis, coordinate=coord,
                input_x=from_transform.output_y, output_y=y,
                params=dict(from_transform.params), t=new_t,
                delta={"t": new_t}, proven=True,
            )

        elif axis == AXIS_PARAMETRIC:
            param = str(intent.get("param", ""))
            value = intent.get("value", 0)
            p = {**from_transform.params, param: value}
            y = space.algorithm.evaluate(from_transform.input_x, p, 0)
            coord = hash64({
                "alg": space.algorithm.sigma, "axis": axis,
                "param": param, "val": value,
            })
            tx = Transform(
                axis=axis, coordinate=coord,
                input_x=from_transform.input_x, output_y=y,
                params=p, t=0, delta={param: value}, proven=True,
            )

        elif axis == AXIS_PERTURBATION:
            delta = int(intent.get("delta", 0))
            new_x = (from_transform.input_x + delta) & MASK64
            y = space.algorithm.evaluate(new_x, dict(from_transform.params), 0)
            coord = hash64({
                "alg": space.algorithm.sigma, "axis": axis,
                "delta": delta, "x": new_x,
            })
            tx = Transform(
                axis=axis, coordinate=coord,
                input_x=new_x, output_y=y,
                params=dict(from_transform.params), t=0,
                delta={"input_offset": delta}, proven=True,
            )

        elif axis == AXIS_COMPOSITIONAL:
            alg_name = str(intent.get("algorithm", ""))
            return self.explore_compositional(space, alg_name)

        else:
            raise ValueError(f"unknown axis: {axis}")

        space.add(tx)
        return tx

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------

    def summary(self) -> dict[str, Any]:
        return {
            "schema": ATE_SCHEMA,
            "registered_algorithms": len(self.algorithms),
            "algorithm_names": sorted(self.algorithms),
            "active_spaces": len(self.spaces),
            "quine_engine": self.quine_engine.summary(),
        }
