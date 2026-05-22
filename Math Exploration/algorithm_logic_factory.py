from __future__ import annotations

"""Ambitious Algorithm and Logic Factory for Math Exploration.

This module turns the Math Exploration folder into an executable discovery
surface.  It proposes theorem-class probes, tests them against the strongest
known local mathematics, records failures honestly, and emits digest-bound
receipts that can be replayed.

The governing pattern is:

    candidate law -> invariant probe -> executable witness -> receipt

The v1 factory is intentionally proof-first and falsification-friendly.  It
does not call a candidate "proven" unless the local algebraic witness replays.
"""

import argparse
import hashlib
import json
import math
import random
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence


SCHEMA = "math_exploration.algorithm_logic_factory.v1"
RECEIPT_SCHEMA = "math_exploration.algorithm_logic_receipt.v1"
REPLAY_SCHEMA = "math_exploration.algorithm_logic_replay.v1"
EQUIVALENCE_SCHEMA = "math_exploration.algorithm_logic_equivalence_graph.v1"
DEFAULT_THEOREM_INDEX = "formal_discovery_theorem_classes.json"


Status = str


def math_exploration_root() -> Path:
    """Return the Math Exploration root containing this executable factory."""
    # Math: for path P=/workspace/Math Exploration/algorithm_logic_factory.py,
    # parent(P) is the canonical document/code coordinate for this factory.
    return Path(__file__).resolve().parent


def workspace_root() -> Path:
    """Return the Intelligent Emulation workspace root."""
    # Math: the workspace root is the parent of the Math Exploration coordinate.
    return math_exploration_root().parent


def utc_now() -> str:
    """Return an ISO UTC timestamp used only as metadata."""
    # Math: wall time orders receipts but receipt identity is H(canonical JSON).
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def jsonable(value: Any) -> Any:
    """Project Python values into deterministic JSON carriers."""
    # Math: J: finite Python carriers -> JSON algebra preserves equality of
    # strings, numbers, lists, tuples, sets, maps, paths, and byte vectors.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, set):
        return [jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, bytes):
        return {"encoding": "hex", "data": value.hex()}
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float):
        if math.isfinite(value):
            return value
        return repr(value)
    return value


def canonical_json(value: Any) -> str:
    """Return the canonical JSON normal form used by all factory digests."""
    # Math: C(x)=canonical_json(J(x)) gives equal finite structures equal bytes.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 24) -> str:
    """Return a compact BLAKE2b digest for one finite proof coordinate."""
    # Math: d(x)=BLAKE2b(C(x)) maps proof objects into content addresses.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def token_set(value: Any) -> set[str]:
    """Extract a lowercase token set from a JSON-like value."""
    # Math: tokenization maps a statement into a finite support set T so theorem
    # routing can score overlap |T_claim cap T_class|.
    text = canonical_json(value).lower()
    out: set[str] = set()
    active: list[str] = []
    for ch in text:
        if ch.isalnum() or ch in {"_", "^"}:
            active.append(ch)
        else:
            if active:
                out.add("".join(active))
                active = []
    if active:
        out.add("".join(active))
    return {item for item in out if item}


@dataclass(frozen=True)
class ProbeSpec:
    """A single executable attempt to prove, refute, or bound a theorem class."""

    probe_id: str
    family: str
    theorem_class: str
    claim: str
    params: Mapping[str, Any] = field(default_factory=dict)
    expected_status: Status = "candidate"


@dataclass(frozen=True)
class ProbeOutcome:
    """The measured result of one probe."""

    status: Status
    proof: Mapping[str, Any]
    witness: Mapping[str, Any] = field(default_factory=dict)
    counterexamples: tuple[Mapping[str, Any], ...] = ()
    failure_vector: Mapping[str, bool] = field(default_factory=dict)
    notes: tuple[str, ...] = ()


def default_failure_vector(**overrides: bool) -> dict[str, bool]:
    """Return the factory's standard failure coordinates."""
    # Math: failure is a Boolean vector F in {0,1}^k; every failed gate sets at
    # least one coordinate instead of becoming silent absence.
    base = {
        "parse_ambiguous": False,
        "invariant_false": False,
        "no_theorem_class": False,
        "equivalence_no_witness": False,
        "formalization_drift": False,
        "counterexample_found": False,
        "proof_checker_rejects": False,
        "receipt_replay_failed": False,
        "external_resource_missing": False,
        "scope_is_bounded_candidate": False,
    }
    base.update({str(key): bool(value) for key, value in overrides.items()})
    return base


def outcome_digest(outcome: ProbeOutcome) -> str:
    """Return the replay digest for an outcome, independent of wall time."""
    # Math: outcome_digest=H(status, proof, witness, counterexamples, failures)
    # is the replay coordinate used to verify receipts.
    return digest_payload(
        {
            "status": outcome.status,
            "proof": outcome.proof,
            "witness": outcome.witness,
            "counterexamples": list(outcome.counterexamples),
            "failure_vector": outcome.failure_vector,
            "notes": list(outcome.notes),
        },
        size=32,
    )


def receipt_without_digest(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Remove self-referential digest fields before hashing a receipt."""
    # Math: H(R without H(R)) avoids a cryptographic fixed-point requirement.
    return {str(key): value for key, value in receipt.items() if str(key) != "receipt_digest"}


def build_receipt(
    spec: ProbeSpec,
    outcome: ProbeOutcome,
    *,
    previous_receipt_digest: str = "",
    theorem_index_digest: str = "",
) -> dict[str, Any]:
    """Build one replayable proof/candidate/failure receipt."""
    # Math: a receipt binds C=(claim, theorem class, params) to W=(witness,
    # proof, counterexamples) and stores d(W) for replay comparison.
    receipt: dict[str, Any] = {
        "schema": RECEIPT_SCHEMA,
        "kind": "algorithm_logic_probe_receipt",
        "created_at": utc_now(),
        "probe": asdict(spec),
        "status": outcome.status,
        "proof_status": outcome.status,
        "outcome_digest": outcome_digest(outcome),
        "theorem_index_digest": theorem_index_digest,
        "proof": jsonable(outcome.proof),
        "witness": jsonable(outcome.witness),
        "counterexamples": [jsonable(item) for item in outcome.counterexamples],
        "failure_vector": dict(outcome.failure_vector),
        "notes": list(outcome.notes),
        "chain": {
            "previous_receipt_digest": previous_receipt_digest,
        },
    }
    receipt["receipt_digest"] = digest_payload(receipt_without_digest(receipt), size=32)
    receipt["chain"]["receipt_digest"] = receipt["receipt_digest"]
    return receipt


class ReceiptStore:
    """Content-addressed receipt memory for factory runs."""

    def __init__(self, state_root: str | Path) -> None:
        # Math: state_root selects one append-only experiment coordinate.
        self.state_root = Path(state_root).resolve()
        self.root = self.state_root / "algorithm_logic_factory"
        self.receipt_root = self.root / "receipts"
        self.counterexample_path = self.root / "counterexamples.jsonl"
        self.index_path = self.root / "receipt_index.json"
        self.summary_path = self.root / "factory_summary.json"

    def receipt_path(self, receipt_digest: str) -> Path:
        """Return the radix-partitioned path for a receipt digest."""
        # Math: digest d maps to d[0:2]/d[2:4]/d.json to keep large stores flat.
        digest = str(receipt_digest)
        return self.receipt_root / digest[:2] / digest[2:4] / f"{digest}.json"

    def write_receipt(self, receipt: Mapping[str, Any]) -> Path:
        """Persist one receipt and append its counterexamples, if any."""
        # Math: persistence is W(d,R) where d=H(R without d); path(d) stores R.
        digest = str(receipt.get("receipt_digest", ""))
        if not digest:
            raise ValueError("receipt missing receipt_digest")
        path = self.receipt_path(digest)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(canonical_json(receipt) + "\n", encoding="utf-8")
        counterexamples = receipt.get("counterexamples", [])
        if isinstance(counterexamples, list) and counterexamples:
            self.counterexample_path.parent.mkdir(parents=True, exist_ok=True)
            with self.counterexample_path.open("a", encoding="utf-8") as handle:
                for item in counterexamples:
                    handle.write(canonical_json({"receipt_digest": digest, "counterexample": item}) + "\n")
        return path

    def load_receipt(self, receipt_digest: str) -> dict[str, Any]:
        """Load one persisted receipt by digest."""
        # Math: loading is the inverse of receipt_path over the persisted store.
        path = self.receipt_path(str(receipt_digest))
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, Mapping):
            raise ValueError("receipt payload must be a JSON object")
        return dict(raw)

    def build_index(self, receipts: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """Build a receipt index for the current run."""
        # Math: the index folds receipts by status, theorem class, and family.
        counts_by_status: dict[str, int] = {}
        counts_by_theorem_class: dict[str, int] = {}
        counts_by_family: dict[str, int] = {}
        rows: list[dict[str, Any]] = []
        for receipt in receipts:
            probe = receipt.get("probe", {}) if isinstance(receipt.get("probe"), Mapping) else {}
            status = str(receipt.get("status", "unknown"))
            theorem_class = str(probe.get("theorem_class", "unknown"))
            family = str(probe.get("family", "unknown"))
            counts_by_status[status] = counts_by_status.get(status, 0) + 1
            counts_by_theorem_class[theorem_class] = counts_by_theorem_class.get(theorem_class, 0) + 1
            counts_by_family[family] = counts_by_family.get(family, 0) + 1
            rows.append(
                {
                    "receipt_digest": receipt.get("receipt_digest", ""),
                    "probe_id": probe.get("probe_id", ""),
                    "family": family,
                    "theorem_class": theorem_class,
                    "status": status,
                    "outcome_digest": receipt.get("outcome_digest", ""),
                }
            )
        index = {
            "schema": f"{SCHEMA}.receipt_index",
            "receipt_count": len(receipts),
            "counts_by_status": counts_by_status,
            "counts_by_theorem_class": counts_by_theorem_class,
            "counts_by_family": counts_by_family,
            "receipts": rows,
        }
        index["index_digest"] = digest_payload(index, size=32)
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self.index_path.write_text(json.dumps(index, indent=2, sort_keys=True), encoding="utf-8")
        return index


def affine_apply(x: int, *, multiplier: int, increment: int, modulus: int) -> int:
    """Apply one affine modular law."""
    # Math: f(x)=a*x+b mod m is an endomorphism of the finite ring Z/mZ.
    return (int(multiplier) * int(x) + int(increment)) % int(modulus)


def affine_compose(
    outer: tuple[int, int],
    inner: tuple[int, int],
    *,
    modulus: int,
) -> tuple[int, int]:
    """Compose two affine laws over Z/mZ."""
    # Math: (a_o,b_o)o(a_i,b_i)=(a_o*a_i, a_o*b_i+b_o) mod m.
    a_o, b_o = outer
    a_i, b_i = inner
    return ((a_o * a_i) % modulus, (a_o * b_i + b_o) % modulus)


def affine_power(multiplier: int, increment: int, *, exponent: int, modulus: int) -> tuple[int, int, dict[str, int]]:
    """Compute f^n by exponentiation by squaring under affine composition."""
    # Math: the monoid generated by f under composition admits binary powering,
    # so n sequential ticks collapse to O(log n) law compositions.
    n = int(exponent)
    if n < 0:
        raise ValueError("affine exponent must be nonnegative")
    result = (1 % modulus, 0)
    base = (int(multiplier) % modulus, int(increment) % modulus)
    compose_steps = 0
    square_steps = 0
    remaining = n
    while remaining:
        if remaining & 1:
            result = affine_compose(base, result, modulus=modulus)
            compose_steps += 1
        remaining >>= 1
        if remaining:
            base = affine_compose(base, base, modulus=modulus)
            square_steps += 1
    return result[0], result[1], {
        "exponent": n,
        "bit_length": n.bit_length(),
        "popcount": n.bit_count(),
        "compose_steps": compose_steps,
        "square_steps": square_steps,
        "navigation_steps": compose_steps + square_steps,
    }


def affine_iterate(x: int, *, multiplier: int, increment: int, modulus: int, steps: int) -> int:
    """Iterate an affine modular law directly."""
    # Math: x_(t+1)=a*x_t+b mod m is the sequential ground recurrence.
    current = int(x) % int(modulus)
    for _ in range(int(steps)):
        current = affine_apply(current, multiplier=multiplier, increment=increment, modulus=modulus)
    return current


def try_a_infra_post_ground(params: Mapping[str, Any], *, state_root: Path) -> dict[str, Any] | None:
    """Run the A_Infra post-ground verifier when it is importable."""
    # Math: the external verifier checks the same identity
    # f^(t-g)(f^g(x0))=f^t(x0) and returns a receipt-backed witness.
    infra = workspace_root() / "A_Infra"
    if not infra.is_dir():
        return None
    inserted = False
    if str(infra) not in sys.path:
        sys.path.insert(0, str(infra))
        inserted = True
    try:
        from post_ground_compute import navigate_post_ground  # type: ignore

        summary = navigate_post_ground(dict(params), state_root=state_root)
    except Exception as exc:
        return {"available": True, "error": f"{type(exc).__name__}: {exc}", "proven": False}
    finally:
        if inserted and str(infra) in sys.path:
            sys.path.remove(str(infra))
    proof = summary.get("proof", {}) if isinstance(summary.get("proof"), Mapping) else {}
    economics = summary.get("economics", {}) if isinstance(summary.get("economics"), Mapping) else {}
    return {
        "available": True,
        "status": summary.get("status", ""),
        "proven": bool(proof.get("proven")),
        "algebraic_identity": bool(proof.get("algebraic_identity")),
        "algebraic_match": bool(proof.get("algebraic_match")),
        "post_ground_collapse_ratio": economics.get("post_ground_collapse_ratio"),
    }


def probe_affine_post_ground(spec: ProbeSpec, *, state_root: Path) -> ProbeOutcome:
    """Probe exact post-ground timestamp navigation over Z/mZ."""
    # Math: prove f^(t-g)(f^g(x0))=f^t(x0) for f(x)=a*x+b mod m.
    p = dict(spec.params)
    bits = int(p.get("bits", 16))
    modulus = int(p.get("modulus", 1 << bits))
    multiplier = int(p.get("multiplier", p.get("a", 1))) % modulus
    increment = int(p.get("increment", p.get("b", 0))) % modulus
    x0 = int(p.get("initial", p.get("initial_state", 0))) % modulus
    ground_timestamp = int(p.get("ground_timestamp", 0))
    target_timestamp = int(p.get("target_timestamp", p.get("timestamp", ground_timestamp)))
    if target_timestamp < ground_timestamp:
        counterexample = {
            "reason": "target_timestamp < ground_timestamp",
            "ground_timestamp": ground_timestamp,
            "target_timestamp": target_timestamp,
        }
        return ProbeOutcome(
            status="failed",
            proof={"proven": False, "predicate": "target timestamp must be >= ground timestamp"},
            counterexamples=(counterexample,),
            failure_vector=default_failure_vector(counterexample_found=True, proof_checker_rejects=True),
        )
    ground_state = affine_iterate(
        x0,
        multiplier=multiplier,
        increment=increment,
        modulus=modulus,
        steps=ground_timestamp,
    )
    ground_power = affine_power(multiplier, increment, exponent=ground_timestamp, modulus=modulus)
    delta_power = affine_power(multiplier, increment, exponent=target_timestamp - ground_timestamp, modulus=modulus)
    target_power = affine_power(multiplier, increment, exponent=target_timestamp, modulus=modulus)
    composed = affine_compose((delta_power[0], delta_power[1]), (ground_power[0], ground_power[1]), modulus=modulus)
    result_state = affine_apply(ground_state, multiplier=delta_power[0], increment=delta_power[1], modulus=modulus)
    algebraic_state = affine_apply(x0, multiplier=target_power[0], increment=target_power[1], modulus=modulus)
    exact_target_match: bool | None = None
    max_exact = int(p.get("max_exact_verification_steps", 100_000))
    if target_timestamp <= max_exact:
        exact_target = affine_iterate(
            x0,
            multiplier=multiplier,
            increment=increment,
            modulus=modulus,
            steps=target_timestamp,
        )
        exact_target_match = exact_target == result_state
    algebraic_identity = composed == (target_power[0], target_power[1])
    algebraic_match = algebraic_state == result_state
    range_closed = 0 <= result_state < modulus
    proven = bool(algebraic_identity and algebraic_match and range_closed and exact_target_match is not False)
    external = try_a_infra_post_ground(
        {
            "operation": p.get("operation", "affine_mod"),
            "modulus": modulus,
            "multiplier": multiplier,
            "increment": increment,
            "initial": x0,
            "ground_timestamp": ground_timestamp,
            "target_timestamp": target_timestamp,
            "max_exact_verification_steps": max_exact,
        },
        state_root=state_root / "external_post_ground" / spec.probe_id,
    )
    counterexamples: tuple[Mapping[str, Any], ...] = ()
    if not proven:
        counterexamples = (
            {
                "x0": x0,
                "ground_state": ground_state,
                "result_state": result_state,
                "algebraic_state": algebraic_state,
                "composed_law": composed,
                "target_law": (target_power[0], target_power[1]),
            },
        )
    proof = {
        "theorem": "f^(t-g)(f^g(x0)) = f^t(x0) over Z/mZ for affine f",
        "proven": proven,
        "algebraic_identity": algebraic_identity,
        "algebraic_match": algebraic_match,
        "range_closed": range_closed,
        "exact_target_checked": exact_target_match is not None,
        "exact_target_match": exact_target_match,
        "ground_power": {"multiplier": ground_power[0], "increment": ground_power[1], "cost": ground_power[2]},
        "delta_power": {"multiplier": delta_power[0], "increment": delta_power[1], "cost": delta_power[2]},
        "target_power": {"multiplier": target_power[0], "increment": target_power[1], "cost": target_power[2]},
        "external_checker": external,
    }
    witness = {
        "ring": {"modulus": modulus, "bits": bits if modulus == (1 << bits) else None},
        "law": {"multiplier": multiplier, "increment": increment},
        "initial": x0,
        "ground_timestamp": ground_timestamp,
        "target_timestamp": target_timestamp,
        "ground_state": ground_state,
        "result_state": result_state,
        "result_digest": digest_payload({"modulus": modulus, "state": result_state}, size=16),
        "hardware_steps_replaced": target_timestamp - ground_timestamp,
        "navigation_steps": delta_power[2]["navigation_steps"],
    }
    return ProbeOutcome(
        status="proven" if proven else "failed",
        proof=proof,
        witness=witness,
        counterexamples=counterexamples,
        failure_vector=default_failure_vector(
            counterexample_found=not proven,
            proof_checker_rejects=not proven,
            external_resource_missing=external is None,
        ),
    )


def probe_affine_conjugacy(spec: ProbeSpec, *, state_root: Path) -> ProbeOutcome:
    """Probe affine conjugacy by a translation h_c(x)=x+c mod m."""
    # Math: h_c f h_c^-1(x)=a*x+(b+c-a*c) mod m, so h_c(f(x))=f'(h_c(x)).
    _ = state_root
    p = dict(spec.params)
    bits = int(p.get("bits", 16))
    modulus = int(p.get("modulus", 1 << bits))
    multiplier = int(p.get("multiplier", 1)) % modulus
    increment = int(p.get("increment", 0)) % modulus
    shift = int(p.get("shift", 1)) % modulus
    conjugate_increment = (increment + shift - multiplier * shift) % modulus
    sample_count = int(p.get("sample_count", min(256, modulus)))
    samples = [((index * 7919) + 17) % modulus for index in range(sample_count)]
    counterexamples: list[Mapping[str, Any]] = []
    for x in samples:
        left = (affine_apply(x, multiplier=multiplier, increment=increment, modulus=modulus) + shift) % modulus
        hx = (x + shift) % modulus
        right = affine_apply(hx, multiplier=multiplier, increment=conjugate_increment, modulus=modulus)
        if left != right:
            counterexamples.append({"x": x, "h_f_x": left, "fprime_h_x": right})
            break
    proven = not counterexamples
    return ProbeOutcome(
        status="proven" if proven else "failed",
        proof={
            "theorem": "h_c o f o h_c^-1 is affine with increment b+c-a*c mod m",
            "proven": proven,
            "commuting_diagram": proven,
            "sample_count": sample_count,
            "symbolic_conjugate_increment": conjugate_increment,
        },
        witness={
            "map": "h_c(x)=x+c mod m",
            "c": shift,
            "source_law": {"multiplier": multiplier, "increment": increment, "modulus": modulus},
            "target_law": {"multiplier": multiplier, "increment": conjugate_increment, "modulus": modulus},
            "basis": "translation automorphism of additive group Z/mZ",
        },
        counterexamples=tuple(counterexamples),
        failure_vector=default_failure_vector(
            counterexample_found=not proven,
            proof_checker_rejects=not proven,
            equivalence_no_witness=False,
        ),
    )


def parity(value: int) -> int:
    """Return parity of an integer bitset."""
    # Math: parity(x)=sum_i bit_i(x) mod 2 is the GF(2) dot product with 1.
    return int(value).bit_count() & 1


def gf2_identity(width: int) -> tuple[int, ...]:
    """Return the identity matrix over GF(2)^width as row bitsets."""
    # Math: I has row_i=e_i, so I*v=v for all v in GF(2)^n.
    return tuple(1 << i for i in range(int(width)))


def gf2_mat_vec(rows: Sequence[int], vector: int) -> int:
    """Multiply a GF(2) matrix by a packed vector."""
    # Math: (A v)_i = row_i dot v over GF(2), with rows encoded as bitsets.
    out = 0
    for i, row in enumerate(rows):
        if parity(int(row) & int(vector)):
            out |= 1 << i
    return out


def gf2_mat_mul(left: Sequence[int], right: Sequence[int], *, width: int) -> tuple[int, ...]:
    """Multiply two GF(2) matrices encoded by row bitsets."""
    # Math: row_i(A B)=sum_j A_ij row_j(B) over GF(2).
    result: list[int] = []
    for row in left:
        out_row = 0
        active = int(row)
        j = 0
        while active:
            if active & 1:
                out_row ^= int(right[j])
            active >>= 1
            j += 1
        result.append(out_row & ((1 << width) - 1))
    return tuple(result)


def gf2_mat_pow(rows: Sequence[int], *, width: int, exponent: int) -> tuple[int, ...]:
    """Raise a GF(2) matrix to a nonnegative power."""
    # Math: A^n is computed by binary exponentiation in the matrix monoid over
    # GF(2), so A^(a+b)=A^a A^b becomes replayable.
    n = int(exponent)
    if n < 0:
        raise ValueError("matrix exponent must be nonnegative")
    result = gf2_identity(width)
    base = tuple(int(row) & ((1 << width) - 1) for row in rows)
    remaining = n
    while remaining:
        if remaining & 1:
            result = gf2_mat_mul(base, result, width=width)
        remaining >>= 1
        if remaining:
            base = gf2_mat_mul(base, base, width=width)
    return result


def galois_lfsr_step(state: int, *, width: int, poly: int) -> int:
    """Step a right-shift Galois LFSR."""
    # Math: s_(t+1)=(s_t >> 1) XOR (poly if s_t&1 else 0) over GF(2)^width.
    mask = (1 << int(width)) - 1
    state = int(state) & mask
    lsb = state & 1
    state >>= 1
    if lsb:
        state ^= int(poly)
    return state & mask


def lfsr_transition_matrix(*, width: int, poly: int) -> tuple[int, ...]:
    """Build the GF(2) matrix for a Galois LFSR transition."""
    # Math: matrix column j is T(e_j); row encoding is recovered by transposing
    # the images of the basis vectors e_j.
    rows = [0 for _ in range(int(width))]
    for j in range(int(width)):
        image = galois_lfsr_step(1 << j, width=width, poly=poly)
        for i in range(int(width)):
            if (image >> i) & 1:
                rows[i] |= 1 << j
    return tuple(rows)


def gf2_iterate(rows: Sequence[int], state: int, *, steps: int) -> int:
    """Iterate a GF(2) transition matrix directly."""
    # Math: direct recurrence is s_(t+1)=A*s_t over GF(2)^n.
    current = int(state)
    for _ in range(int(steps)):
        current = gf2_mat_vec(rows, current)
    return current


def probe_gf2_lfsr_navigation(spec: ProbeSpec, *, state_root: Path) -> ProbeOutcome:
    """Probe exact GF(2) LFSR matrix navigation."""
    # Math: prove A^(t-g) A^g s0 = A^t s0 over GF(2)^n.
    _ = state_root
    p = dict(spec.params)
    width = int(p.get("width", 8))
    mask = (1 << width) - 1
    poly = int(p.get("poly", 0xB8 if width <= 8 else 0xB400)) & mask
    seed = int(p.get("seed", 0x5A)) & mask
    ground_timestamp = int(p.get("ground_timestamp", 8))
    target_timestamp = int(p.get("target_timestamp", 64))
    rows = lfsr_transition_matrix(width=width, poly=poly)
    ground_power = gf2_mat_pow(rows, width=width, exponent=ground_timestamp)
    delta_power = gf2_mat_pow(rows, width=width, exponent=target_timestamp - ground_timestamp)
    target_power = gf2_mat_pow(rows, width=width, exponent=target_timestamp)
    composed = gf2_mat_mul(delta_power, ground_power, width=width)
    ground_state = gf2_mat_vec(ground_power, seed)
    result_state = gf2_mat_vec(delta_power, ground_state)
    algebraic_state = gf2_mat_vec(target_power, seed)
    exact_state = gf2_iterate(rows, seed, steps=target_timestamp) if target_timestamp <= int(p.get("max_exact_steps", 4096)) else None
    algebraic_identity = composed == target_power
    algebraic_match = result_state == algebraic_state
    exact_match = exact_state is None or exact_state == result_state
    proven = bool(algebraic_identity and algebraic_match and exact_match)
    counterexamples: tuple[Mapping[str, Any], ...] = ()
    if not proven:
        counterexamples = (
            {
                "seed": seed,
                "ground_state": ground_state,
                "result_state": result_state,
                "algebraic_state": algebraic_state,
                "exact_state": exact_state,
            },
        )
    return ProbeOutcome(
        status="proven" if proven else "failed",
        proof={
            "theorem": "A^(t-g) A^g s0 = A^t s0 over GF(2)^n",
            "proven": proven,
            "algebraic_identity": algebraic_identity,
            "algebraic_match": algebraic_match,
            "exact_match": exact_match,
            "matrix_digest": digest_payload({"width": width, "rows": rows}, size=16),
        },
        witness={
            "field": "GF(2)",
            "width": width,
            "poly": poly,
            "seed": seed,
            "ground_timestamp": ground_timestamp,
            "target_timestamp": target_timestamp,
            "rows": list(rows),
            "ground_state": ground_state,
            "result_state": result_state,
        },
        counterexamples=counterexamples,
        failure_vector=default_failure_vector(counterexample_found=not proven, proof_checker_rejects=not proven),
    )


def gf2_affine_apply(rows: Sequence[int], bias: int, state: int) -> int:
    """Apply an affine GF(2) map s -> A*s XOR b."""
    # Math: affine maps over GF(2)^n are pairs (A,b) with T(s)=A s + b.
    return gf2_mat_vec(rows, state) ^ int(bias)


def probe_gf2_antipodal_conjugacy(spec: ProbeSpec, *, state_root: Path) -> ProbeOutcome:
    """Probe antipodal affine conjugacy C(s)=s XOR mask."""
    # Math: C T C^-1(u)=A*u XOR (A*mask XOR mask) because C=C^-1.
    _ = state_root
    p = dict(spec.params)
    width = int(p.get("width", 8))
    mask = (1 << width) - 1
    poly = int(p.get("poly", 0xB8 if width <= 8 else 0xB400)) & mask
    rows = lfsr_transition_matrix(width=width, poly=poly)
    bias = gf2_mat_vec(rows, mask) ^ mask
    basis = [0, *[1 << i for i in range(width)]]
    samples = basis + [int(item) & mask for item in p.get("samples", [0x5A, 0xA5, 0x01, mask])]
    counterexamples: list[Mapping[str, Any]] = []
    for s in samples:
        left = gf2_mat_vec(rows, s) ^ mask
        right = gf2_affine_apply(rows, bias, s ^ mask)
        if left != right:
            counterexamples.append({"state": s, "C_T_s": left, "Tprime_C_s": right})
            break
    proven = not counterexamples
    return ProbeOutcome(
        status="proven" if proven else "failed",
        proof={
            "theorem": "C(T(s)) = (C*T*C^-1)(C(s)) with C(s)=s XOR mask",
            "proven": proven,
            "commuting_diagram": proven,
            "basis_check_count": len(basis),
            "sample_count": len(samples),
            "affine_bias_formula": "b=A*mask XOR mask",
        },
        witness={
            "field": "GF(2)",
            "width": width,
            "poly": poly,
            "mask": mask,
            "linear_rows": list(rows),
            "conjugate_bias": bias,
            "map": "C(s)=s XOR mask",
        },
        counterexamples=tuple(counterexamples),
        failure_vector=default_failure_vector(counterexample_found=not proven, proof_checker_rejects=not proven),
    )


def rotate_right(value: int, amount: int, *, bits: int) -> int:
    """Rotate a word right."""
    # Math: rotr_r(x)=((x>>r) OR (x<<(w-r))) mod 2^w is a permutation of words.
    mask = (1 << int(bits)) - 1
    r = int(amount) % int(bits)
    x = int(value) & mask
    return ((x >> r) | (x << (int(bits) - r))) & mask


def rotate_left(value: int, amount: int, *, bits: int) -> int:
    """Rotate a word left."""
    # Math: rotl_r is the inverse permutation of rotr_r on Z/(2^w)Z bit words.
    mask = (1 << int(bits)) - 1
    r = int(amount) % int(bits)
    x = int(value) & mask
    return ((x << r) | (x >> (int(bits) - r))) & mask


def arx_local_step(x: int, *, k: int, w: int, y: int, rotate: int, bits: int) -> int:
    """Apply a bounded ARX-style local map."""
    # Math: F(x)=rotr((x+k+w) mod 2^bits, r) XOR y.
    mask = (1 << int(bits)) - 1
    return rotate_right((int(x) + int(k) + int(w)) & mask, int(rotate), bits=bits) ^ (int(y) & mask)


def arx_local_inverse(z: int, *, k: int, w: int, y: int, rotate: int, bits: int) -> int:
    """Invert the bounded ARX-style local map for fixed k,w,y,r."""
    # Math: F^-1(z)=rotl(z XOR y,r)-k-w mod 2^bits.
    mask = (1 << int(bits)) - 1
    return (rotate_left(int(z) ^ (int(y) & mask), int(rotate), bits=bits) - int(k) - int(w)) & mask


def probe_arx_bounded_chunk(spec: ProbeSpec, *, state_root: Path) -> ProbeOutcome:
    """Probe bounded ARX local invertibility as candidate evidence."""
    # Math: local ARX maps are bijective for fixed addends and XOR mask, but
    # this does not prove a full SHA/ARX chunk theorem over unbounded schedules.
    _ = state_root
    p = dict(spec.params)
    bits = int(p.get("bits", 32))
    mask = (1 << bits) - 1
    k = int(p.get("k", 0x428A2F98)) & mask
    w = int(p.get("w", 0x00000001)) & mask
    y = int(p.get("y", 0xBB67AE85)) & mask
    rotate = int(p.get("rotate", 7))
    samples = [int(item) & mask for item in p.get("samples", [])]
    if not samples:
        seed = int(p.get("seed", 0x6A09E667)) & mask
        samples = [((seed + i * 0x9E3779B1) & mask) for i in range(int(p.get("sample_count", 16)))]
    counterexamples: list[Mapping[str, Any]] = []
    for x in samples:
        z = arx_local_step(x, k=k, w=w, y=y, rotate=rotate, bits=bits)
        inv = arx_local_inverse(z, k=k, w=w, y=y, rotate=rotate, bits=bits)
        if inv != x:
            counterexamples.append({"x": x, "forward": z, "inverse": inv})
            break
    local_exact = not counterexamples
    return ProbeOutcome(
        status="candidate" if local_exact else "failed",
        proof={
            "theorem": "bounded local ARX inverse F^-1(F(x))=x for fixed k,w,y,r",
            "proven": False,
            "local_inverse_exact": local_exact,
            "general_theorem_scope": False,
            "candidate_reason": "local bijection is exact, but full ARX schedule theorem is not established",
            "sample_count": len(samples),
        },
        witness={
            "bits": bits,
            "k": k,
            "w": w,
            "y": y,
            "rotate": rotate,
            "samples_digest": digest_payload(samples, size=16),
            "first_output": arx_local_step(samples[0], k=k, w=w, y=y, rotate=rotate, bits=bits) if samples else None,
        },
        counterexamples=tuple(counterexamples),
        failure_vector=default_failure_vector(
            counterexample_found=not local_exact,
            proof_checker_rejects=not local_exact,
            scope_is_bounded_candidate=local_exact,
        ),
        notes=("candidate: exact bounded ARX local test, not a promoted global theorem",),
    )


def try_a_infra_byte_trace(params: Mapping[str, Any]) -> dict[str, Any] | None:
    """Run A_Infra byte trace prediction when available."""
    # Math: byte trace prediction checks lane_t by recurrence/cycle law over
    # Z/(2^word_bits)Z and compares the predicted byte vector to expectation.
    infra = workspace_root() / "A_Infra"
    bit_predict = workspace_root() / "General Bit Predict"
    if not infra.is_dir():
        return None
    added: list[str] = []
    for path in (infra, bit_predict):
        if path.is_dir() and str(path) not in sys.path:
            sys.path.insert(0, str(path))
            added.append(str(path))
    try:
        from bit_predict_expansion import predict_byte_trace  # type: ignore

        return predict_byte_trace(dict(params))
    except Exception as exc:
        return {"status": "failed", "error": f"{type(exc).__name__}: {exc}", "proof": {"proven": False}}
    finally:
        for path in added:
            if path in sys.path:
                sys.path.remove(path)


def probe_byte_trace_recurrence(spec: ProbeSpec, *, state_root: Path) -> ProbeOutcome:
    """Probe byte-lane recurrence navigation using A_Infra when present."""
    # Math: for affine byte lanes b_i(t)=alpha_i*t+beta_i mod 256, target bytes
    # can be evaluated directly and verified by recurrence expansion.
    _ = state_root
    p = dict(spec.params)
    length = int(p.get("length", 12))
    target = int(p.get("target_cycle", 10_001))
    trace = [
        bytes([(7 + 3 * t) & 0xFF, (11 + 5 * t) & 0xFF, 42, (19 + 9 * t) & 0xFF]).hex()
        for t in range(length)
    ]
    expected = bytes([(7 + 3 * target) & 0xFF, (11 + 5 * target) & 0xFF, 42, (19 + 9 * target) & 0xFF]).hex()
    payload = {
        "trace_snapshots": trace,
        "target_cycle": target,
        "expected_snapshot": expected,
        "word_bits": 8,
    }
    result = try_a_infra_byte_trace(payload)
    if result is None:
        proof = {
            "theorem": "byte lane affine recurrence b_i(t)=alpha_i*t+beta_i mod 256",
            "proven": False,
            "external_checker": "A_Infra/bit_predict_expansion.py unavailable",
        }
        return ProbeOutcome(
            status="candidate",
            proof=proof,
            witness={"expected_snapshot": expected, "trace_length": length, "target_cycle": target},
            failure_vector=default_failure_vector(external_resource_missing=True, scope_is_bounded_candidate=True),
            notes=("candidate: expected byte lane law generated, external checker unavailable",),
        )
    bit_proof = result.get("proof", {}) if isinstance(result.get("proof"), Mapping) else {}
    proven = bool(bit_proof.get("proven"))
    predicted = result.get("predicted_snapshot", "")
    counterexamples: tuple[Mapping[str, Any], ...] = ()
    if not proven:
        counterexamples = ({"expected_snapshot": expected, "predicted_snapshot": predicted, "checker_result": result},)
    return ProbeOutcome(
        status="proven" if proven else "failed",
        proof={
            "theorem": "lane_t is evaluated by recurrence/cycle law over Z/256Z",
            "proven": proven,
            "external_checker": "A_Infra/bit_predict_expansion.predict_byte_trace",
            "checker_prediction_digest": result.get("prediction_digest", ""),
            "checker_proof": bit_proof,
        },
        witness={
            "trace_length": length,
            "target_cycle": target,
            "expected_snapshot": expected,
            "predicted_snapshot": predicted,
            "trace_digest": digest_payload(trace, size=16),
        },
        counterexamples=counterexamples,
        failure_vector=default_failure_vector(counterexample_found=not proven, proof_checker_rejects=not proven),
    )


ProbeFunction = Callable[[ProbeSpec], ProbeOutcome]


def dispatch_probe(spec: ProbeSpec, *, state_root: Path) -> ProbeOutcome:
    """Dispatch a probe to its theorem-class executor."""
    # Math: dispatch is a finite piecewise function family(spec)->verifier(spec).
    family = str(spec.family)
    if family == "affine_post_ground":
        return probe_affine_post_ground(spec, state_root=state_root)
    if family == "affine_conjugacy":
        return probe_affine_conjugacy(spec, state_root=state_root)
    if family == "gf2_lfsr_navigation":
        return probe_gf2_lfsr_navigation(spec, state_root=state_root)
    if family == "gf2_antipodal_conjugacy":
        return probe_gf2_antipodal_conjugacy(spec, state_root=state_root)
    if family == "arx_bounded_chunk":
        return probe_arx_bounded_chunk(spec, state_root=state_root)
    if family == "byte_trace_recurrence":
        return probe_byte_trace_recurrence(spec, state_root=state_root)
    return ProbeOutcome(
        status="failed",
        proof={"proven": False, "reason": f"unknown probe family: {family}"},
        counterexamples=({"family": family},),
        failure_vector=default_failure_vector(no_theorem_class=True, proof_checker_rejects=True),
    )


def load_theorem_index(path: str | Path | None = None) -> dict[str, Any]:
    """Load the machine-readable theorem-class index."""
    # Math: theorem classes form a finite routing basis K={k_i}; claims are
    # scored against this basis before active testing.
    active_path = Path(path) if path else math_exploration_root() / DEFAULT_THEOREM_INDEX
    raw = json.loads(active_path.read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping):
        raise ValueError("theorem index must be a JSON object")
    index = dict(raw)
    index["index_path"] = str(active_path.resolve())
    index["index_digest"] = digest_payload({key: value for key, value in index.items() if key != "index_digest"}, size=32)
    return index


def route_claim(claim: str, theorem_index: Mapping[str, Any], *, limit: int = 5) -> dict[str, Any]:
    """Route an informal claim to likely theorem classes."""
    # Math: score(claim,k)=|T_claim cap T_k| + status_bias + law_bias, where
    # token supports T are finite sets extracted from canonical text.
    claim_tokens = token_set(claim)
    rows: list[dict[str, Any]] = []
    classes = theorem_index.get("theorem_classes", [])
    if not isinstance(classes, list):
        classes = []
    for item in classes:
        if not isinstance(item, Mapping):
            continue
        class_tokens = token_set(item)
        overlap = sorted(claim_tokens & class_tokens)
        status = str(item.get("status", ""))
        score = float(len(overlap))
        if "executable" in status:
            score += 2.0
        if "candidate" in status:
            score += 0.5
        law = str(item.get("law", "")).lower()
        if "mod" in claim.lower() and "mod" in law:
            score += 1.0
        if "gf" in claim.lower() and "gf" in law:
            score += 1.0
        if "conjug" in claim.lower() and "conjug" in law:
            score += 1.0
        rows.append(
            {
                "theorem_class": item.get("id", ""),
                "status": status,
                "score": score,
                "overlap": overlap[:16],
                "law": item.get("law", ""),
                "verifier": item.get("verifier", ""),
            }
        )
    rows.sort(key=lambda row: (-float(row["score"]), str(row["theorem_class"])))
    routed = {
        "schema": f"{SCHEMA}.claim_route",
        "claim": claim,
        "claim_digest": digest_payload(claim, size=16),
        "claim_tokens": sorted(claim_tokens),
        "routes": rows[: int(limit)],
    }
    routed["route_digest"] = digest_payload(routed, size=24)
    return routed


def build_probe_suite(
    *,
    ambition: str = "high",
    seed: int = 7,
    max_affine: int | None = None,
    max_gf2: int | None = None,
    max_arx: int | None = None,
) -> tuple[ProbeSpec, ...]:
    """Build a deterministic suite of active discovery probes."""
    # Math: suite(seed, ambition) is a finite pseudorandom sample from theorem
    # families, plus canonical confident grounds, so runs are reproducible.
    rng = random.Random(int(seed))
    level = str(ambition).lower()
    if level == "smoke":
        affine_count, gf2_count, arx_count = 3, 2, 2
    elif level == "wide":
        affine_count, gf2_count, arx_count = 16, 12, 12
    else:
        affine_count, gf2_count, arx_count = 8, 6, 6
    if max_affine is not None:
        affine_count = int(max_affine)
    if max_gf2 is not None:
        gf2_count = int(max_gf2)
    if max_arx is not None:
        arx_count = int(max_arx)

    specs: list[ProbeSpec] = []
    canonical_affine = [
        {"operation": "repeated_add_mod", "bits": 64, "multiplier": 1, "increment": 3, "initial": 7, "ground_timestamp": 64, "target_timestamp": 10**12},
        {"operation": "affine_mod", "bits": 48, "multiplier": 5, "increment": 11, "initial": 3, "ground_timestamp": 48, "target_timestamp": 10**10},
        {"operation": "lcg", "bits": 32, "multiplier": 1103515245, "increment": 12345, "initial": 1, "ground_timestamp": 16, "target_timestamp": 10**8},
    ]
    for index in range(max(0, affine_count)):
        if index < len(canonical_affine):
            params = canonical_affine[index]
        else:
            bits = rng.choice([8, 12, 16, 24, 32])
            params = {
                "operation": "affine_mod",
                "bits": bits,
                "multiplier": rng.randrange(1, 1 << min(bits, 16)),
                "increment": rng.randrange(0, 1 << min(bits, 16)),
                "initial": rng.randrange(0, 1 << min(bits, 16)),
                "ground_timestamp": rng.randrange(2, 64),
                "target_timestamp": rng.randrange(512, 50_000),
            }
        specs.append(
            ProbeSpec(
                probe_id=f"affine_post_ground_{index:03d}",
                family="affine_post_ground",
                theorem_class="TC_affine_mod",
                claim="Affine modular laws can navigate from a paid ground to a target timestamp by law composition.",
                params=params,
                expected_status="proven",
            )
        )
        specs.append(
            ProbeSpec(
                probe_id=f"affine_conjugacy_{index:03d}",
                family="affine_conjugacy",
                theorem_class="TC_affine_mod",
                claim="Translation conjugacy transports affine modular laws while preserving the commuting diagram.",
                params={**params, "shift": rng.randrange(1, 1 << min(int(params.get("bits", 16)), 12)), "sample_count": 128},
                expected_status="proven",
            )
        )

    gf2_polys = {8: 0xB8, 12: 0xE08, 16: 0xB400, 24: 0xD80000}
    widths = [8, 12, 16, 24]
    for index in range(max(0, gf2_count)):
        width = widths[index % len(widths)]
        params = {
            "width": width,
            "poly": gf2_polys.get(width, 0xB8) & ((1 << width) - 1),
            "seed": rng.randrange(1, (1 << min(width, 16))),
            "ground_timestamp": rng.randrange(4, 32),
            "target_timestamp": rng.randrange(64, 4096),
        }
        specs.append(
            ProbeSpec(
                probe_id=f"gf2_lfsr_navigation_{index:03d}",
                family="gf2_lfsr_navigation",
                theorem_class="TC_byte_gf2_lfsr",
                claim="GF(2) transition matrices can navigate LFSR state by A^(t-g) A^g s0 = A^t s0.",
                params=params,
                expected_status="proven",
            )
        )
        specs.append(
            ProbeSpec(
                probe_id=f"gf2_antipodal_conjugacy_{index:03d}",
                family="gf2_antipodal_conjugacy",
                theorem_class="TC_gf2_antipodal_conjugate",
                claim="The antipodal map C(s)=s XOR mask transports GF(2) laws by affine conjugacy.",
                params=params,
                expected_status="proven",
            )
        )

    specs.append(
        ProbeSpec(
            probe_id="byte_trace_recurrence_000",
            family="byte_trace_recurrence",
            theorem_class="TC_affine_mod",
            claim="Affine byte lanes can be expanded to target cycles as executable recurrence receipts.",
            params={"length": 16 if level != "smoke" else 12, "target_cycle": 10_001 if level != "smoke" else 257},
            expected_status="proven",
        )
    )

    for index in range(max(0, arx_count)):
        specs.append(
            ProbeSpec(
                probe_id=f"arx_bounded_chunk_{index:03d}",
                family="arx_bounded_chunk",
                theorem_class="TC_arx_bounded_chunk_map",
                claim="Bounded ARX local maps have exact forward/inverse witnesses, but remain candidate evidence globally.",
                params={
                    "bits": 32,
                    "seed": rng.randrange(0, 1 << 32),
                    "k": rng.randrange(0, 1 << 32),
                    "w": rng.randrange(0, 1 << 32),
                    "y": rng.randrange(0, 1 << 32),
                    "rotate": rng.randrange(1, 31),
                    "sample_count": 24 if level != "smoke" else 8,
                },
                expected_status="candidate",
            )
        )
    return tuple(specs)


def build_equivalence_graph(receipts: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Build a structural-equivalence graph from receipt witnesses."""
    # Math: receipts are nodes; an edge exists when two nodes share theorem
    # class and share a replayable law digest, or when an explicit conjugacy
    # receipt names the source/target law digest of the other receipt.
    def law_digest_set(probe: Mapping[str, Any], witness: Mapping[str, Any]) -> list[str]:
        # Math: laws are normalized to finite JSON objects; equality of law
        # digest is the v1 structural-equivalence witness.
        family = str(probe.get("family", ""))
        objects: list[Any] = []
        if isinstance(witness.get("law"), Mapping):
            objects.append({"kind": "law", "value": witness["law"]})
        if isinstance(witness.get("source_law"), Mapping):
            objects.append({"kind": "source_law", "value": witness["source_law"]})
        if isinstance(witness.get("target_law"), Mapping):
            objects.append({"kind": "target_law", "value": witness["target_law"]})
        if isinstance(witness.get("linear_rows"), list):
            objects.append(
                {
                    "kind": "gf2_linear_rows",
                    "width": witness.get("width"),
                    "rows": witness.get("linear_rows"),
                }
            )
        if family == "gf2_lfsr_navigation" and isinstance(witness.get("rows"), list):
            objects.append(
                {
                    "kind": "gf2_linear_rows",
                    "width": witness.get("width"),
                    "rows": witness.get("rows"),
                }
            )
        return sorted({digest_payload(obj, size=16) for obj in objects})

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    for receipt in receipts:
        probe = receipt.get("probe", {}) if isinstance(receipt.get("probe"), Mapping) else {}
        proof = receipt.get("proof", {}) if isinstance(receipt.get("proof"), Mapping) else {}
        witness = receipt.get("witness", {}) if isinstance(receipt.get("witness"), Mapping) else {}
        law_digests = law_digest_set(probe, witness)
        node = {
            "receipt_digest": receipt.get("receipt_digest", ""),
            "probe_id": probe.get("probe_id", ""),
            "family": probe.get("family", ""),
            "theorem_class": probe.get("theorem_class", ""),
            "status": receipt.get("status", ""),
            "law_digests": law_digests,
            "commuting_diagram": bool(proof.get("commuting_diagram")),
        }
        nodes.append(node)
    for i, left in enumerate(nodes):
        for right in nodes[i + 1 :]:
            same_class = left["theorem_class"] == right["theorem_class"]
            shared_law_digests = sorted(set(left["law_digests"]) & set(right["law_digests"]))
            conjugacy_edge = (
                bool(left["commuting_diagram"] or right["commuting_diagram"])
                and same_class
                and bool(shared_law_digests)
            )
            if same_class and (shared_law_digests or conjugacy_edge):
                basis = {
                    "left": left["receipt_digest"],
                    "right": right["receipt_digest"],
                    "same_class": same_class,
                    "shared_law_digests": shared_law_digests,
                    "commuting_diagram_present": conjugacy_edge,
                }
                basis["edge_digest"] = digest_payload(basis, size=16)
                edges.append(basis)
    graph = {
        "schema": EQUIVALENCE_SCHEMA,
        "node_count": len(nodes),
        "edge_count": len(edges),
        "nodes": nodes,
        "edges": edges,
    }
    graph["graph_digest"] = digest_payload(graph, size=32)
    return graph


def replay_receipt(receipt: Mapping[str, Any], *, state_root: str | Path) -> dict[str, Any]:
    """Replay one receipt by rerunning its probe and comparing outcome digests."""
    # Math: replay succeeds when H(outcome_new)=H(outcome_recorded), not when
    # wall-time receipt metadata matches.
    probe = receipt.get("probe", {})
    if not isinstance(probe, Mapping):
        raise ValueError("receipt missing probe object")
    spec = ProbeSpec(
        probe_id=str(probe.get("probe_id", "")),
        family=str(probe.get("family", "")),
        theorem_class=str(probe.get("theorem_class", "")),
        claim=str(probe.get("claim", "")),
        params=dict(probe.get("params", {})) if isinstance(probe.get("params", {}), Mapping) else {},
        expected_status=str(probe.get("expected_status", "candidate")),
    )
    outcome = dispatch_probe(spec, state_root=Path(state_root).resolve())
    new_digest = outcome_digest(outcome)
    old_digest = str(receipt.get("outcome_digest", ""))
    replay = {
        "schema": REPLAY_SCHEMA,
        "receipt_digest": receipt.get("receipt_digest", ""),
        "probe_id": spec.probe_id,
        "recorded_outcome_digest": old_digest,
        "replayed_outcome_digest": new_digest,
        "same_outcome_digest": old_digest == new_digest,
        "recorded_status": receipt.get("status", ""),
        "replayed_status": outcome.status,
    }
    replay["replay_digest"] = digest_payload(replay, size=24)
    return replay


def run_factory(
    *,
    state_root: str | Path | None = None,
    theorem_index_path: str | Path | None = None,
    ambition: str = "high",
    seed: int = 7,
    max_affine: int | None = None,
    max_gf2: int | None = None,
    max_arx: int | None = None,
    claim: str | None = None,
) -> dict[str, Any]:
    """Run the active algorithm and logic factory."""
    # Math: a run is a finite fold over probes P_i. Each P_i emits receipt R_i,
    # and summary_digest=H({R_i}, equivalence graph, routing evidence).
    root = Path(state_root).resolve() if state_root else math_exploration_root() / "algorithm_logic_factory_state"
    store = ReceiptStore(root)
    theorem_index = load_theorem_index(theorem_index_path)
    theorem_index_digest = str(theorem_index.get("index_digest", ""))
    route = route_claim(claim, theorem_index) if claim else None
    specs = build_probe_suite(
        ambition=ambition,
        seed=seed,
        max_affine=max_affine,
        max_gf2=max_gf2,
        max_arx=max_arx,
    )
    receipts: list[dict[str, Any]] = []
    previous = ""
    for spec in specs:
        outcome = dispatch_probe(spec, state_root=root)
        receipt = build_receipt(
            spec,
            outcome,
            previous_receipt_digest=previous,
            theorem_index_digest=theorem_index_digest,
        )
        store.write_receipt(receipt)
        receipts.append(receipt)
        previous = str(receipt["receipt_digest"])

    index = store.build_index(receipts)
    equivalence_graph = build_equivalence_graph(receipts)
    graph_path = store.root / "equivalence_graph.json"
    graph_path.parent.mkdir(parents=True, exist_ok=True)
    graph_path.write_text(json.dumps(equivalence_graph, indent=2, sort_keys=True), encoding="utf-8")
    replay_rows = [replay_receipt(receipt, state_root=root) for receipt in receipts]
    replay_verified = all(bool(row.get("same_outcome_digest")) for row in replay_rows)
    summary = {
        "schema": SCHEMA,
        "kind": "algorithm_logic_factory_run",
        "created_at": utc_now(),
        "state_root": str(root),
        "ambition": ambition,
        "seed": seed,
        "theorem_index_digest": theorem_index_digest,
        "claim_route": route,
        "receipt_count": len(receipts),
        "counts_by_status": index["counts_by_status"],
        "counts_by_theorem_class": index["counts_by_theorem_class"],
        "equivalence_graph_digest": equivalence_graph["graph_digest"],
        "equivalence_edge_count": equivalence_graph["edge_count"],
        "replay_verified": replay_verified,
        "replay_failures": [row for row in replay_rows if not row.get("same_outcome_digest")],
        "receipt_index_path": str(store.index_path),
        "equivalence_graph_path": str(graph_path),
        "counterexample_path": str(store.counterexample_path),
    }
    summary["summary_digest"] = digest_payload(
        {key: value for key, value in summary.items() if key != "created_at"},
        size=32,
    )
    store.summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    return summary


def print_json(value: Any) -> None:
    """Print a JSON value for CLI use."""
    # Math: CLI output is the same finite JSON carrier used by receipts.
    print(json.dumps(jsonable(value), indent=2, sort_keys=True))


def _cmd_run(args: argparse.Namespace) -> int:
    """CLI command: run the factory."""
    # Math: command-line parameters select one finite run coordinate.
    summary = run_factory(
        state_root=args.state_root,
        theorem_index_path=args.theorem_index,
        ambition=args.ambition,
        seed=args.seed,
        max_affine=args.max_affine,
        max_gf2=args.max_gf2,
        max_arx=args.max_arx,
        claim=args.claim,
    )
    print_json(summary)
    return 0 if summary.get("replay_verified") else 1


def _cmd_route(args: argparse.Namespace) -> int:
    """CLI command: route an informal claim."""
    # Math: routing projects one claim into the theorem-class support basis.
    theorem_index = load_theorem_index(args.theorem_index)
    print_json(route_claim(args.claim, theorem_index, limit=args.limit))
    return 0


def _cmd_replay(args: argparse.Namespace) -> int:
    """CLI command: replay one stored receipt."""
    # Math: replay compares stored and recomputed outcome digests.
    store = ReceiptStore(args.state_root)
    receipt = store.load_receipt(args.receipt_digest)
    replay = replay_receipt(receipt, state_root=args.state_root)
    print_json(replay)
    return 0 if replay.get("same_outcome_digest") else 1


def _cmd_self_test(args: argparse.Namespace) -> int:
    """CLI command: run focused internal invariants without storing a full suite."""
    # Math: self-test checks the generators for the identities they claim:
    # affine composition, GF(2) matrix powers, conjugacy, and ARX inversion.
    root = Path(args.state_root).resolve() if args.state_root else math_exploration_root() / "_algorithm_logic_factory_self_test"
    specs = (
        ProbeSpec(
            probe_id="self_affine",
            family="affine_post_ground",
            theorem_class="TC_affine_mod",
            claim="self-test affine",
            params={"bits": 12, "multiplier": 5, "increment": 7, "initial": 11, "ground_timestamp": 9, "target_timestamp": 1234},
            expected_status="proven",
        ),
        ProbeSpec(
            probe_id="self_gf2",
            family="gf2_lfsr_navigation",
            theorem_class="TC_byte_gf2_lfsr",
            claim="self-test gf2",
            params={"width": 8, "poly": 0xB8, "seed": 0x5A, "ground_timestamp": 7, "target_timestamp": 333},
            expected_status="proven",
        ),
        ProbeSpec(
            probe_id="self_antipodal",
            family="gf2_antipodal_conjugacy",
            theorem_class="TC_gf2_antipodal_conjugate",
            claim="self-test antipodal",
            params={"width": 8, "poly": 0xB8},
            expected_status="proven",
        ),
        ProbeSpec(
            probe_id="self_arx",
            family="arx_bounded_chunk",
            theorem_class="TC_arx_bounded_chunk_map",
            claim="self-test arx",
            params={"bits": 32, "sample_count": 8},
            expected_status="candidate",
        ),
    )
    rows = []
    for spec in specs:
        outcome = dispatch_probe(spec, state_root=root)
        rows.append({"probe_id": spec.probe_id, "status": outcome.status, "outcome_digest": outcome_digest(outcome)})
    passed = all(row["status"] in {"proven", "candidate"} for row in rows)
    print_json({"schema": f"{SCHEMA}.self_test", "passed": passed, "rows": rows})
    return 0 if passed else 1


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""
    # Math: CLI grammar is a finite command algebra over run, route, replay, and
    # self-test operations.
    parser = argparse.ArgumentParser(description="Math Exploration Algorithm and Logic Factory")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run active theorem-class discovery probes")
    run.add_argument("--state-root", default=str(math_exploration_root() / "algorithm_logic_factory_state"))
    run.add_argument("--theorem-index", default=str(math_exploration_root() / DEFAULT_THEOREM_INDEX))
    run.add_argument("--ambition", choices=("smoke", "high", "wide"), default="high")
    run.add_argument("--seed", type=int, default=7)
    run.add_argument("--max-affine", type=int, default=None)
    run.add_argument("--max-gf2", type=int, default=None)
    run.add_argument("--max-arx", type=int, default=None)
    run.add_argument("--claim", default="")
    run.set_defaults(func=_cmd_run)

    route = sub.add_parser("route", help="route an informal claim to theorem classes")
    route.add_argument("claim")
    route.add_argument("--theorem-index", default=str(math_exploration_root() / DEFAULT_THEOREM_INDEX))
    route.add_argument("--limit", type=int, default=5)
    route.set_defaults(func=_cmd_route)

    replay = sub.add_parser("replay", help="replay a stored receipt")
    replay.add_argument("receipt_digest")
    replay.add_argument("--state-root", default=str(math_exploration_root() / "algorithm_logic_factory_state"))
    replay.set_defaults(func=_cmd_replay)

    self_test = sub.add_parser("self-test", help="run focused factory invariants")
    self_test.add_argument("--state-root", default="")
    self_test.set_defaults(func=_cmd_self_test)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the Algorithm and Logic Factory CLI."""
    # Math: main parses one finite command packet and evaluates its function.
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
