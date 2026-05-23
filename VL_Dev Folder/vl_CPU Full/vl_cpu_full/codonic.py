from __future__ import annotations

"""Codonic registry, packing, and navigation coordinates for VL_CPU Full."""

from dataclasses import dataclass, field
import hashlib
import hmac
import json
from typing import Any, Iterable, Sequence

from .seed import MASK32, MASK64, Seed256, build_seed


RNS_MODULI = (65521, 65519, 65513, 65497)


def stable_json(value: Any) -> str:
    # Math: canonical JSON J(x) gives equal finite packets the same byte string,
    # so every downstream digest is a stable coordinate chart.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def hash64(value: Any) -> int:
    # Math: H64(J(x)) embeds one finite observation into a fixed 64-bit address
    # space where equality is tested by address equality.
    payload = stable_json(value).encode("utf-8")
    return int.from_bytes(hashlib.blake2b(payload, digest_size=8).digest(), "big")


def _round_keys(key: int, rounds: int = 4) -> tuple[bytes, ...]:
    # Math: round key i is HMAC(master, i), which deterministically lifts one
    # 64-bit key into a sequence of pairwise-separated round domains.
    master = int(key).to_bytes(8, "big", signed=False)
    return tuple(hmac.new(master, int(index).to_bytes(4, "big"), hashlib.sha256).digest() for index in range(int(rounds)))


def _round_function(half: int, subkey: bytes) -> int:
    # Math: the round function maps a 64-bit half-word to a 64-bit digest lane,
    # preserving Feistel invertibility because only xor uses the output.
    payload = int(half).to_bytes(8, "big", signed=False) + bytes(subkey)
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big") & MASK64


def feistel4_encrypt(value: int, *, key: int = 0) -> int:
    # Math: a balanced Feistel network is a bijection on 128-bit blocks, so
    # encryption permutes the block space without collisions.
    block = int(value) & ((1 << 128) - 1)
    left = (block >> 64) & MASK64
    right = block & MASK64
    for subkey in _round_keys(int(key), rounds=4):
        left, right = right, (left ^ _round_function(right, subkey)) & MASK64
    return ((left & MASK64) << 64) | (right & MASK64)


def generative_fetch(seed: int, address: int, *, key: int = 0) -> int:
    # Math: G(s, a) = Feistel4((s << 64) xor a) is a deterministic scatter map
    # from nearby coordinates into decorrelated 128-bit navigation residues.
    block = ((int(seed) & MASK64) << 64) | (int(address) & MASK64)
    return feistel4_encrypt(block, key=(int(key) ^ int(seed) ^ int(address)))


def rns_encode(value: int, *, moduli: Sequence[int] = RNS_MODULI) -> tuple[int, ...]:
    # Math: residue encoding projects x onto the direct product ring
    # Z/m1 x ... x Z/mk by coordinate-wise reduction modulo each modulus.
    return tuple(int(value) % int(modulus) for modulus in moduli)


def crt_decode(residues: Sequence[int], *, moduli: Sequence[int] = RNS_MODULI) -> int:
    # Math: Chinese remainder reconstruction returns the unique x modulo the
    # product M whose residues equal the supplied coordinate tuple.
    if len(tuple(residues)) != len(tuple(moduli)):
        raise ValueError("residue count must equal modulus count")
    total_modulus = 1
    for modulus in moduli:
        total_modulus *= int(modulus)
    value = 0
    for residue, modulus in zip(residues, moduli):
        partial = total_modulus // int(modulus)
        inverse = pow(partial, -1, int(modulus))
        value += int(residue) * partial * inverse
    return int(value) % int(total_modulus)


def ntt_coordinate(values: Sequence[int], *, root: int = 3, modulus: int = 65537) -> int:
    # Math: the polynomial coordinate P(root) = sum_i values[i] * root^i mod p
    # gives one finite-field projection of an ordered tuple.
    total = 0
    for index, value in enumerate(values):
        total = (total + (int(value) % int(modulus)) * pow(int(root), int(index), int(modulus))) % int(modulus)
    return total


@dataclass(frozen=True)
class Codon:
    """One registered codon symbol with fixed-width packing metadata."""

    symbol: str
    group: str
    code: int
    bits: int
    inverse: str | None = None
    self_inverse: bool = False
    note: str = ""

    def summary(self) -> dict[str, Any]:
        # Math: a codon summary is its finite algebraic identity tuple, enough
        # to reopen the same packing and reduction behavior.
        return {
            "symbol": self.symbol,
            "group": self.group,
            "code": int(self.code),
            "bits": int(self.bits),
            "inverse": self.inverse,
            "self_inverse": bool(self.self_inverse),
            "note": self.note,
        }


DEFAULT_CODONS: tuple[Codon, ...] = (
    Codon("ad", "arithmetic", 0x001, 9, note="addition"),
    Codon("su", "arithmetic", 0x002, 9, note="subtraction"),
    Codon("mu", "arithmetic", 0x003, 9, note="multiplication"),
    Codon("dv", "arithmetic", 0x004, 9, note="division"),
    Codon("mo", "arithmetic", 0x005, 9, note="modulo"),
    Codon("mn", "arithmetic", 0x012, 9, note="minimum"),
    Codon("mx", "arithmetic", 0x013, 9, note="maximum"),
    Codon("ng", "arithmetic", 0x00A, 9, inverse="ng", self_inverse=True, note="negation"),
    Codon("ab", "arithmetic", 0x009, 9, note="absolute value"),
    Codon("xa", "bitwise", 0x020, 9, inverse="xa", self_inverse=True, note="xor"),
    Codon("an", "bitwise", 0x021, 9, note="and"),
    Codon("or", "bitwise", 0x022, 9, note="or"),
    Codon("nt", "bitwise", 0x023, 9, inverse="nt", self_inverse=True, note="not"),
    Codon("sl", "bitwise", 0x027, 9, inverse="sh", note="shift left"),
    Codon("sh", "bitwise", 0x028, 9, inverse="sl", note="shift right"),
    Codon("sa", "bitwise", 0x029, 9, note="arithmetic shift right"),
    Codon("rl", "bitwise", 0x02A, 9, inverse="rr", note="rotate left"),
    Codon("rr", "bitwise", 0x02B, 9, inverse="rl", note="rotate right"),
    Codon("pc", "bitwise", 0x02C, 9, note="popcount"),
    Codon("lz", "bitwise", 0x02D, 9, note="leading zeros"),
    Codon("tz", "bitwise", 0x02E, 9, note="trailing zeros"),
    Codon("bt", "bitwise", 0x030, 9, note="bit test"),
    Codon("bs", "bitwise", 0x031, 9, inverse="bc", note="bit set"),
    Codon("bc", "bitwise", 0x032, 9, inverse="bs", note="bit clear"),
    Codon("eq", "boolean", 0x040, 8, note="equal"),
    Codon("ne", "boolean", 0x041, 8, note="not equal"),
    Codon("lt", "boolean", 0x042, 8, inverse="gt", note="less than"),
    Codon("le", "boolean", 0x043, 8, inverse="ge", note="less equal"),
    Codon("gt", "boolean", 0x044, 8, inverse="lt", note="greater than"),
    Codon("ge", "boolean", 0x045, 8, inverse="le", note="greater equal"),
    Codon("if2", "boolean", 0x04A, 8, note="select"),
    Codon("jp", "control", 0x060, 9, note="jump"),
    Codon("jz", "control", 0x061, 9, note="jump zero"),
    Codon("jn", "control", 0x062, 9, note="jump nonzero"),
    Codon("jl", "control", 0x063, 9, note="jump less"),
    Codon("jg", "control", 0x064, 9, note="jump greater"),
    Codon("ca", "control", 0x068, 9, inverse="rt", note="call"),
    Codon("rt", "control", 0x069, 9, inverse="ca", note="return"),
    Codon("hl", "control", 0x06D, 9, note="halt"),
    Codon("nop", "control", 0x06E, 9, note="no-op"),
    Codon("ld", "memory", 0x080, 8, inverse="st", note="load"),
    Codon("st", "memory", 0x081, 8, inverse="ld", note="store"),
    Codon("mv", "memory", 0x082, 8, note="move"),
    Codon("sw2", "memory", 0x083, 8, inverse="sw2", self_inverse=True, note="swap"),
    Codon("pu", "memory", 0x084, 8, inverse="po", note="push"),
    Codon("po", "memory", 0x085, 8, inverse="pu", note="pop"),
    Codon("mc", "memory", 0x089, 8, note="memory copy"),
    Codon("mm3", "linalg", 0x0C0, 8, note="matrix multiply"),
    Codon("dp2", "linalg", 0x0C5, 8, note="dot product"),
    Codon("mt3", "linalg", 0x0C1, 8, inverse="mt3", self_inverse=True, note="transpose"),
    Codon("qs2", "quaternion", 0x0D5, 8, note="slerp"),
    Codon("qnm", "quaternion", 0x0D8, 8, note="quaternion norm monitor"),
    Codon("h2", "crypto", 0x0E0, 8, note="sha256 hash"),
    Codon("f4", "crypto", 0x0E4, 8, note="feistel4"),
    Codon("rs", "crypto", 0x0E5, 8, note="rns"),
    Codon("cr", "crypto", 0x0E6, 8, note="crt"),
    Codon("id", "meta", 0x0B2, 8, note="identity"),
)


@dataclass
class CodonRegistry:
    """Dynamic registry for codons used by the VL CPU and its combo paths."""

    codons: dict[str, Codon] = field(default_factory=dict)

    @classmethod
    def with_defaults(cls) -> "CodonRegistry":
        # Math: the default registry is the finite basis set used by the CPU's
        # instruction semantics and navigation combinators.
        registry = cls()
        for codon in DEFAULT_CODONS:
            registry.codons[codon.symbol] = codon
        return registry

    def register(self, codon: Codon) -> Codon:
        # Math: registration inserts one symbol -> codon relation into the
        # finite registry map, replacing no prior symbol.
        if codon.symbol in self.codons:
            raise ValueError(f"codon already registered: {codon.symbol}")
        self.codons[codon.symbol] = codon
        return codon

    def ensure(self, symbol: str) -> Codon:
        # Math: ensure extends the registry by one fallback meta codon when a
        # symbol has no prior entry, keeping packing total on finite chains.
        name = str(symbol)
        if name not in self.codons:
            code = hash64({"meta_symbol": name}) & 0xFF
            if code == 0:
                code = 1
            self.codons[name] = Codon(name, "meta", code, 8, note="auto-registered meta codon")
        return self.codons[name]

    def get(self, symbol: str) -> Codon:
        # Math: lookup is the projection from the registry map onto one codon
        # metadata tuple identified by its symbol coordinate.
        if symbol not in self.codons:
            raise KeyError(f"unknown codon: {symbol}")
        return self.codons[symbol]

    def normalize(self, chain: Iterable[str]) -> tuple[str, ...]:
        # Math: normalization repeatedly cancels adjacent inverse pairs and
        # repeated self-inverse codons, producing one reduced word.
        stack: list[str] = []
        for symbol in chain:
            current = self.ensure(str(symbol))
            if stack:
                previous = self.ensure(stack[-1])
                inverse_pair = previous.inverse == current.symbol or current.inverse == previous.symbol
                if (previous.self_inverse and previous.symbol == current.symbol) or inverse_pair:
                    stack.pop()
                    continue
            stack.append(current.symbol)
        return tuple(stack)

    def pack_chain(self, chain: Iterable[str]) -> tuple[int, int]:
        # Math: packing interprets the codon list as a mixed-radix bit string by
        # left-concatenating each codon's declared code width.
        packed = 0
        bit_length = 0
        for symbol in chain:
            codon = self.ensure(str(symbol))
            packed = (packed << int(codon.bits)) | int(codon.code)
            bit_length += int(codon.bits)
        return packed, bit_length

    def summary(self) -> dict[str, Any]:
        # Math: the registry summary exposes the codomain cardinality and the
        # stable sorted codon list as a compact executable basis report.
        return {
            "codon_count": len(self.codons),
            "symbols": sorted(self.codons),
        }


@dataclass(frozen=True)
class CodonicAddress:
    """Full navigable receipt for one normalized codon chain invocation."""

    chain: tuple[str, ...]
    packed_chain: int
    chain_bits: int
    sigma: int
    input_x: int
    state_id: int
    time_t: int
    depth: int
    g_fetch: int
    nav_seed: int
    residues: tuple[int, ...]
    crt_value: int
    ntt_value: int
    address: int
    seed: Seed256

    def summary(self) -> dict[str, Any]:
        # Math: the summary collects multiple coordinate projections of the same
        # invocation so any one lane can audit the others.
        return {
            "chain": list(self.chain),
            "packed_chain": f"{int(self.packed_chain):x}",
            "chain_bits": int(self.chain_bits),
            "sigma": f"{int(self.sigma) & MASK64:016x}",
            "input_x": f"{int(self.input_x) & MASK64:016x}",
            "state_id": f"{int(self.state_id) & MASK64:016x}",
            "time_t": int(self.time_t),
            "depth": int(self.depth),
            "g_fetch": f"{int(self.g_fetch) & ((1 << 128) - 1):032x}",
            "nav_seed": f"{int(self.nav_seed) & MASK64:016x}",
            "residues": list(self.residues),
            "crt_value": int(self.crt_value),
            "ntt_value": int(self.ntt_value),
            "address": f"{int(self.address) & MASK64:016x}",
            "seed": self.seed.summary(),
        }


def compile_codon_address(
    chain: Iterable[str],
    *,
    input_x: int = 0,
    state_id: int = 0,
    time_t: int = 0,
    depth: int = 0,
    flags: int = 0,
    nonce: int = 0,
    registry: CodonRegistry | None = None,
) -> CodonicAddress:
    # Math: the navigation address folds reduced chain identity, Feistel fetch,
    # nav-seed xor, RNS/CRT, and finite-field projection into one 64-bit route.
    active_registry = CodonRegistry.with_defaults() if registry is None else registry
    normalized = active_registry.normalize(chain)
    packed_chain, chain_bits = active_registry.pack_chain(normalized)
    chain_field = int(packed_chain) & MASK64
    sigma = hash64({"chain": list(normalized), "packed_chain": hex(int(packed_chain)), "chain_bits": int(chain_bits)})
    g_fetch = generative_fetch(sigma, int(input_x) ^ int(state_id), key=int(time_t) ^ int(depth))
    nav_seed = (int(sigma) ^ (int(g_fetch) & MASK64) ^ (int(input_x) & MASK64) ^ (int(time_t) & MASK64)) & MASK64
    residue_payload = nav_seed ^ (int(state_id) & MASK64) ^ chain_field
    residues = rns_encode(residue_payload)
    crt_value = crt_decode(residues)
    ntt_value = ntt_coordinate((chain_field, sigma, int(g_fetch) & MASK64, nav_seed, int(state_id) & MASK64, int(depth)))
    address = (nav_seed ^ chain_field ^ (crt_value & MASK64) ^ (int(ntt_value) & MASK64) ^ (int(state_id) & MASK64)) & MASK64
    run_counter = int(depth) if int(depth) > 0 else int(time_t)
    seed = build_seed(
        chain_field=chain_field,
        state_register=nav_seed ^ (int(state_id) & MASK64),
        run_counter=run_counter,
        nonce=int(nonce),
        quaternion_k=int(time_t) & MASK32,
        flags=int(flags),
    )
    return CodonicAddress(
        chain=normalized,
        packed_chain=int(packed_chain),
        chain_bits=int(chain_bits),
        sigma=int(sigma) & MASK64,
        input_x=int(input_x) & MASK64,
        state_id=int(state_id) & MASK64,
        time_t=int(time_t),
        depth=int(depth),
        g_fetch=int(g_fetch),
        nav_seed=int(nav_seed) & MASK64,
        residues=tuple(int(item) for item in residues),
        crt_value=int(crt_value),
        ntt_value=int(ntt_value),
        address=int(address) & MASK64,
        seed=seed,
    )
