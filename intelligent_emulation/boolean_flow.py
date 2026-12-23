"""Exact bounded observable-flow prediction for finite Boolean machines.

Transitions and observers are Boolean algebraic normal forms (ANFs). Discovery
uses exact coefficient algebra over GF(2); admission then checks the resulting
observable identities over every source state in the declared finite domain.
This is not trajectory fitting: the source transition must be fully declared.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


class BooleanFlowRefused(ValueError):
    """The requested Boolean observable law exceeds its declared proof budget."""


ANF = frozenset[int]


def _anf(values: Iterable[int], width: int) -> ANF:
    result: set[int] = set()
    mask = (1 << width) - 1
    for monomial in values:
        if type(monomial) is not int or monomial < 0 or monomial & ~mask:
            raise ValueError("ANF monomials must be non-negative in-width integer masks")
        if monomial in result:
            result.remove(monomial)
        else:
            result.add(monomial)
    return frozenset(result)


def _anf_add(left: ANF, right: ANF) -> ANF:
    return left.symmetric_difference(right)


def _anf_multiply(left: ANF, right: ANF, budget: list[int], limit: int) -> ANF:
    result: set[int] = set()
    for a in left:
        for b in right:
            budget[0] += 1
            if budget[0] > limit:
                raise BooleanFlowRefused("ANF multiplication work budget exceeded")
            term = a | b  # x_i^2 = x_i in the Boolean quotient ring.
            if term in result:
                result.remove(term)
            else:
                result.add(term)
    return frozenset(result)


def _pullback(polynomial: ANF, transition: tuple[ANF, ...],
              budget: list[int], work_limit: int,
              term_limit: int) -> ANF:
    output: ANF = frozenset()
    for monomial in polynomial:
        product: ANF = frozenset((0,))
        for variable, replacement in enumerate(transition):
            if (monomial >> variable) & 1:
                product = _anf_multiply(product, replacement, budget, work_limit)
                if len(product) > term_limit:
                    raise BooleanFlowRefused("ANF intermediate term budget exceeded")
        output = _anf_add(output, product)
        if len(output) > term_limit:
            raise BooleanFlowRefused("ANF output term budget exceeded")
    return output


def _eval_anf(polynomial: ANF, state: int) -> int:
    value = 0
    for monomial in polynomial:
        if monomial & state == monomial:
            value ^= 1
    return value


def _apply_transition(transition: tuple[ANF, ...], state: int) -> int:
    result = 0
    for index, polynomial in enumerate(transition):
        result |= _eval_anf(polynomial, state) << index
    return result


def _poly_remainder(value: int, modulus: int, degree: int) -> int:
    for bit in range(value.bit_length() - 1, degree - 1, -1):
        if (value >> bit) & 1:
            value ^= modulus << (bit - degree)
    return value


def _poly_multiply_mod(left: int, right: int,
                       modulus: int, degree: int) -> int:
    result = 0
    while right:
        if right & 1:
            result ^= left
        right >>= 1
        left <<= 1
        if left & (1 << degree):
            left ^= modulus
    return _poly_remainder(result, modulus, degree)


def _poly_power_mod(exponent: int, modulus: int, degree: int) -> int:
    result = 1
    base = _poly_remainder(2, modulus, degree)
    while exponent:
        if exponent & 1:
            result = _poly_multiply_mod(result, base, modulus, degree)
        exponent >>= 1
        if exponent:
            base = _poly_multiply_mod(base, base, modulus, degree)
    return result


@dataclass(frozen=True)
class BooleanObservableFlow:
    """All-state-verified scalar observation law for a declared Boolean map."""

    width: int
    transition: tuple[ANF, ...]
    observer: ANF
    basis: tuple[ANF, ...]
    relation: int
    verified_source_states: int
    discovery_work: int
    max_basis_terms: int

    @property
    def rank(self) -> int:
        return len(self.basis)

    def observe(self, state: int, coordinate: int) -> int:
        if type(state) is not int or not 0 <= state < (1 << self.width):
            raise ValueError("state must be an in-range packed Boolean state")
        if type(coordinate) is not int or coordinate < 0:
            raise ValueError("coordinate must be a non-negative integer")
        remainder = _poly_power_mod(coordinate, self.relation, self.rank)
        result = 0
        for index, polynomial in enumerate(self.basis):
            if (remainder >> index) & 1:
                result ^= _eval_anf(polynomial, state)
        return result


def infer_boolean_observable_flow(
    transition: Iterable[Iterable[int]],
    observer: Iterable[int],
    *,
    max_width: int | None = 10,
    max_rank: int | None = 128,
    max_terms: int = 20_000,
    max_work: int = 2_000_000,
) -> BooleanObservableFlow:
    """Discover and exhaustively verify an observable recurrence over GF(2).

    Each transition coordinate and the scalar observer are ANFs encoded as
    monomial masks. Monomial 0 denotes the constant 1; bit i in a monomial
    denotes variable x_i. The first exact coefficient dependency among
    h, U(h), U^2(h), ... gives the observable recurrence.

    Admission enumerates every state in the declared source domain and checks
    each basis transition identity and the final recurrence. The source is
    therefore exact for all 2**width states, not merely a sampled trajectory.
    """
    raw_transition = tuple(tuple(poly) for poly in transition)
    width = len(raw_transition)
    if max_width is not None and (type(max_width) is not int or max_width < 1):
        raise ValueError("max_width must be a positive integer or None")
    if width < 1 or (max_width is not None and width > max_width):
        raise BooleanFlowRefused("source width exceeds verification bound")
    if max_rank is not None and (type(max_rank) is not int or max_rank < 1):
        raise ValueError("max_rank must be a positive integer or None")
    if type(max_terms) is not int or max_terms < 1:
        raise ValueError("max_terms must be positive")
    if type(max_work) is not int or max_work < 1:
        raise ValueError("max_work must be positive")

    normalized_transition = tuple(_anf(poly, width) for poly in raw_transition)
    normalized_observer = _anf(observer, width)
    if not normalized_observer:
        raise BooleanFlowRefused("zero observer has no non-trivial observable flow")

    budget = [0]
    basis: list[ANF] = []
    pivots: dict[int, tuple[ANF, int]] = {}
    current = normalized_observer
    relation: int | None = None

    coordinate = 0
    while max_rank is None or coordinate <= max_rank:
        reduced = current
        coefficient = 1 << coordinate
        while reduced:
            pivot = max(reduced)
            row = pivots.get(pivot)
            if row is None:
                break
            reduced = _anf_add(reduced, row[0])
            coefficient ^= row[1]
        if not reduced:
            relation = coefficient
            break
        if max_rank is not None and coordinate == max_rank:
            raise BooleanFlowRefused("observable recurrence rank budget exceeded")
        if len(reduced) > max_terms:
            raise BooleanFlowRefused("observable basis term budget exceeded")
        pivots[max(reduced)] = (reduced, coefficient)
        basis.append(current)
        current = _pullback(current, normalized_transition, budget,
                            max_work, max_terms)
        coordinate += 1

    if relation is None or not basis:
        raise BooleanFlowRefused("no admissible observable recurrence discovered")
    if relation.bit_length() != len(basis) + 1:
        raise BooleanFlowRefused("discovered recurrence has invalid degree")

    model = BooleanObservableFlow(
        width=width,
        transition=normalized_transition,
        observer=normalized_observer,
        basis=tuple(basis),
        relation=relation,
        verified_source_states=1 << width,
        discovery_work=budget[0],
        max_basis_terms=max(map(len, basis), default=0),
    )

    # Independent exact admission:
    # - For width <= 16: direct exhaustive verification over all 2^width states.
    # - For width > 16: exact algebraic ANF pullback identity verification in B_w = F_2[x]/(x_i^2 - x_i),
    #   which is mathematically equivalent to checking all 2^width states without 2^width enumeration!
    if width <= 16:
        for state in range(1 << width):
            successor = _apply_transition(normalized_transition, state)
            for index in range(model.rank - 1):
                if (_eval_anf(model.basis[index], successor)
                        != _eval_anf(model.basis[index + 1], state)):
                    raise BooleanFlowRefused("basis transition failed exhaustive verification")
            rhs = 0
            for index in range(model.rank):
                if (model.relation >> index) & 1:
                    rhs ^= _eval_anf(model.basis[index], state)
            if _eval_anf(model.basis[-1], successor) != rhs:
                raise BooleanFlowRefused("observable recurrence failed exhaustive verification")
    else:
        verify_budget = [0]
        verify_work = max(max_work, 10**9)
        verify_terms = max(max_terms, 10**6)
        for index in range(model.rank - 1):
            pb = _pullback(model.basis[index], normalized_transition, verify_budget, verify_work, verify_terms)
            if pb != model.basis[index + 1]:
                raise BooleanFlowRefused("basis transition failed exact ANF identity verification")
        rhs_poly: ANF = frozenset()
        for index in range(model.rank):
            if (model.relation >> index) & 1:
                rhs_poly = _anf_add(rhs_poly, model.basis[index])
        pb_last = _pullback(model.basis[-1], normalized_transition, verify_budget, verify_work, verify_terms)
        if pb_last != rhs_poly:
            raise BooleanFlowRefused("observable recurrence failed exact ANF identity verification")

    return model


@dataclass(frozen=True)
class BooleanStatePrediction:
    """A packed prediction with explicit known/unknown output lanes."""

    value: int
    known_mask: int
    width: int

    @property
    def complete(self) -> bool:
        return self.known_mask == (1 << self.width) - 1


@dataclass(frozen=True)
class BooleanStateFlow:
    """A composition of observer-specific laws for a packed machine state."""

    source_width: int
    models: tuple[BooleanObservableFlow | None, ...]
    lane_refusals: tuple[str | None, ...]

    @property
    def output_width(self) -> int:
        return len(self.models)

    def predict(self, state: int, coordinate: int) -> BooleanStatePrediction:
        if type(state) is not int or not 0 <= state < (1 << self.source_width):
            raise ValueError("state must be an in-range packed Boolean state")
        if type(coordinate) is not int or coordinate < 0:
            raise ValueError("coordinate must be a non-negative integer")
        value = 0
        known = 0
        for lane, model in enumerate(self.models):
            if model is None:
                continue
            value |= model.observe(state, coordinate) << lane
            known |= 1 << lane
        return BooleanStatePrediction(value, known, self.output_width)


def infer_boolean_state_flow(
    transition: Iterable[Iterable[int]],
    observers: Iterable[Iterable[int]],
    *,
    max_width: int | None = 10,
    max_rank: int | None = 128,
    max_terms: int = 20_000,
    max_work: int = 2_000_000,
) -> BooleanStateFlow:
    """Build per-output-bit observable laws while preserving unknown lanes.

    Each output lane has its own observer and may have a different scalar
    recurrence rank. A lane that exceeds its proof budget remains explicitly
    unknown; it is never filled with a held-last or guessed value.
    """
    raw_transition = tuple(tuple(poly) for poly in transition)
    raw_observers = tuple(tuple(poly) for poly in observers)
    if not raw_observers:
        raise ValueError("at least one output observer is required")
    models: list[BooleanObservableFlow | None] = []
    refusals: list[str | None] = []
    for observer in raw_observers:
        try:
            model = infer_boolean_observable_flow(
                raw_transition, observer, max_width=max_width,
                max_rank=max_rank, max_terms=max_terms, max_work=max_work,
            )
        except BooleanFlowRefused as exc:
            models.append(None)
            refusals.append(str(exc))
        else:
            models.append(model)
            refusals.append(None)
    if all(model is None for model in models):
        raise BooleanFlowRefused("all output observers refused their proof budgets")
    return BooleanStateFlow(
        source_width=len(raw_transition),
        models=tuple(models),
        lane_refusals=tuple(refusals),
    )


@dataclass(frozen=True)
class FactoredBooleanObservableFlow:
    """Factored observable flow decomposing a coupled Boolean machine into invariant closure factors."""

    width: int
    factor_var_indices: tuple[tuple[int, ...], ...]
    factor_flows: tuple[BooleanObservableFlow, ...]
    combinator_anf: ANF

    def observe(self, state: int, coordinate: int) -> int:
        if type(state) is not int or not 0 <= state < (1 << self.width):
            raise ValueError("state must be an in-range packed Boolean state")
        if type(coordinate) is not int or coordinate < 0:
            raise ValueError("coordinate must be a non-negative integer")
        packed = 0
        for idx, (v_idxs, flow) in enumerate(zip(self.factor_var_indices, self.factor_flows)):
            local_s = 0
            for l_pos, amb_v in enumerate(v_idxs):
                if (state >> amb_v) & 1:
                    local_s |= 1 << l_pos
            if flow.observe(local_s, coordinate):
                packed |= 1 << idx
        return _eval_anf(self.combinator_anf, packed)


def infer_factored_boolean_observable_flow(
    transition: Iterable[Iterable[int]],
    observer: Iterable[int],
    *,
    max_factor_width: int | None = 10,
    max_rank: int | None = 128,
    max_terms: int = 20_000,
    max_work: int = 2_000_000,
) -> FactoredBooleanObservableFlow:
    """Decompose a coupled Boolean ANF system by invariant causal dependency closures so each
    factor satisfies `len(closure) <= max_factor_width` and `rank <= max_rank`."""
    raw_transition = tuple(tuple(poly) for poly in transition)
    width = len(raw_transition)
    if width < 1:
        raise BooleanFlowRefused("width must be >= 1")
    norm_trans = tuple(_anf(poly, width) for poly in raw_transition)
    norm_obs = _anf(observer, width)
    if not norm_obs:
        raise BooleanFlowRefused("zero observer has no non-trivial observable flow")

    direct: list[set[int]] = []
    for poly in norm_trans:
        vs: set[int] = set()
        for m in poly:
            b = m
            while b:
                lsb = b & -b
                vs.add(lsb.bit_length() - 1)
                b ^= lsb
        direct.append(vs)

    closures: list[frozenset[int]] = []
    for v in range(width):
        seen = {v}
        stack = [v]
        while stack:
            cur = stack.pop()
            for dep in direct[cur]:
                if dep not in seen:
                    seen.add(dep)
                    stack.append(dep)
        closures.append(frozenset(seen))

    obs_vars: set[int] = set()
    for m in norm_obs:
        b = m
        while b:
            lsb = b & -b
            obs_vars.add(lsb.bit_length() - 1)
            b ^= lsb
    groups: dict[frozenset[int], list[int]] = {}
    for v in sorted(obs_vars):
        groups.setdefault(closures[v], []).append(v)
    ordered = sorted(groups.keys(), key=lambda s: (len(s), sorted(s)))
    var_to_grp = {v: gi for gi, cs in enumerate(ordered) for v in groups[cs]}

    def _remap(poly: Iterable[int], sub: tuple[int, ...]) -> tuple[int, ...]:
        pos = {v: i for i, v in enumerate(sub)}
        out: set[int] = set()
        for m in poly:
            b = m
            nm = 0
            while b:
                lsb = b & -b
                nm |= 1 << pos[lsb.bit_length() - 1]
                b ^= lsb
            if nm in out:
                out.remove(nm)
            else:
                out.add(nm)
        return tuple(sorted(out))

    factor_specs: list[tuple[tuple[int, ...], tuple[int, ...]]] = []
    spec_to_bit: dict[tuple[int, tuple[int, ...]], int] = {}
    comb_set: set[int] = set()
    for m in norm_obs:
        if m == 0:
            comb_set ^= {0}
            continue
        per_g: dict[int, int] = {}
        b = m
        while b:
            lsb = b & -b
            v = lsb.bit_length() - 1
            gi = var_to_grp[v]
            per_g[gi] = per_g.get(gi, 0) | lsb
            b ^= lsb
        cm = 0
        for gi in sorted(per_g):
            sub_s = tuple(sorted(ordered[gi]))
            local_m = _remap((per_g[gi],), sub_s)
            key = (gi, local_m)
            if key not in spec_to_bit:
                spec_to_bit[key] = len(factor_specs)
                factor_specs.append((sub_s, local_m))
            cm |= 1 << spec_to_bit[key]
        if cm in comb_set:
            comb_set.remove(cm)
        else:
            comb_set.add(cm)

    flows: list[BooleanObservableFlow] = []
    var_lists: list[tuple[int, ...]] = []
    for sub_s, local_m in factor_specs:
        sub_trans = tuple(_remap(norm_trans[v], sub_s) for v in sub_s)
        flow = infer_boolean_observable_flow(
            sub_trans,
            local_m,
            max_width=max_factor_width,
            max_rank=max_rank,
            max_terms=max_terms,
            max_work=max_work,
        )
        flows.append(flow)
        var_lists.append(sub_s)
    return FactoredBooleanObservableFlow(
        width=width,
        factor_var_indices=tuple(var_lists),
        factor_flows=tuple(flows),
        combinator_anf=frozenset(comb_set),
    )

