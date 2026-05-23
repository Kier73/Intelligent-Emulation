from __future__ import annotations

"""256-bit Virtual Layer CPU with codonic navigation and combo execution."""

from dataclasses import dataclass, field
from typing import Any, Callable

from .codonic import CodonRegistry, CodonicAddress, compile_codon_address, hash64
from .memory import ByteMemory


DEFAULT_WORD_BITS = 256
DEFAULT_REGISTER_COUNT = 64
INSTRUCTION_SIZE = 32
IMMEDIATE_BITS = 176
NO_REGISTER = 0xFF
STACK_POINTER_REGISTER = 61
FRAME_POINTER_REGISTER = 62
LINK_REGISTER = 63

FLAG_CARRY = 1 << 0
FLAG_ZERO = 1 << 1
FLAG_SIGN = 1 << 2
FLAG_OVERFLOW = 1 << 3

MASK64 = (1 << 64) - 1
MASK176 = (1 << IMMEDIATE_BITS) - 1


def mask_for_bits(bits: int) -> int:
    # Math: a b-bit word lives in Z/(2^b Z), so 2^b-1 is the projection mask
    # that reduces arbitrary integers into the architectural residue class.
    return (1 << int(bits)) - 1


def word(value: int, *, bits: int = DEFAULT_WORD_BITS) -> int:
    # Math: word(x) = x mod 2^bits projects integers into the machine ring used
    # by registers and arithmetic instructions.
    return int(value) & mask_for_bits(int(bits))


def signed_view(value: int, *, bits: int = DEFAULT_WORD_BITS) -> int:
    # Math: signed view maps a residue r in Z/(2^b Z) to the balanced interval
    # [-2^(b-1), 2^(b-1)-1] by subtracting 2^b when the sign bit is set.
    residue = int(value) & mask_for_bits(int(bits))
    sign_bit = 1 << (int(bits) - 1)
    return residue - (1 << int(bits)) if residue & sign_bit else residue


def immediate_signed(value: int) -> int:
    # Math: instruction immediates are stored as 176-bit residues, so signed
    # interpretation uses the same balanced representative map as registers.
    return signed_view(int(value), bits=IMMEDIATE_BITS)


def rotate_left(value: int, count: int, *, bits: int = DEFAULT_WORD_BITS) -> int:
    # Math: rol(x, k) = ((x << k) or (x >> (b-k))) mod 2^b is cyclic bit-shift
    # on the b-dimensional Boolean torus.
    width = int(bits)
    shift = int(count) % width
    residue = int(value) & mask_for_bits(width)
    return ((residue << shift) | (residue >> (width - shift))) & mask_for_bits(width)


def rotate_right(value: int, count: int, *, bits: int = DEFAULT_WORD_BITS) -> int:
    # Math: ror(x, k) is the inverse cyclic permutation of rol, shifting right
    # by k modulo the architectural bit width.
    width = int(bits)
    shift = int(count) % width
    residue = int(value) & mask_for_bits(width)
    return ((residue >> shift) | (residue << (width - shift))) & mask_for_bits(width)


def popcount(value: int, *, bits: int = DEFAULT_WORD_BITS) -> int:
    # Math: popcount(x) = sum_i bit_i(x) counts the Hamming weight of one word.
    return bin(int(value) & mask_for_bits(int(bits))).count("1")


def leading_zeros(value: int, *, bits: int = DEFAULT_WORD_BITS) -> int:
    # Math: clz(x) is the largest n such that x < 2^(b-n), with clz(0) = b.
    residue = int(value) & mask_for_bits(int(bits))
    if residue == 0:
        return int(bits)
    return int(bits) - residue.bit_length()


def trailing_zeros(value: int, *, bits: int = DEFAULT_WORD_BITS) -> int:
    # Math: ctz(x) is the valuation v2(x) on the machine ring, with ctz(0) = b.
    residue = int(value) & mask_for_bits(int(bits))
    if residue == 0:
        return int(bits)
    return ((residue & -residue).bit_length() - 1)


def split_lanes(value: int, *, lane_bits: int = 64, total_bits: int = DEFAULT_WORD_BITS) -> tuple[int, ...]:
    # Math: lane split decomposes one word into total_bits/lane_bits residues in
    # the product ring (Z/2^lane_bits Z)^k.
    lanes = int(total_bits) // int(lane_bits)
    return tuple((int(value) >> (int(index) * int(lane_bits))) & mask_for_bits(int(lane_bits)) for index in range(lanes))


def join_lanes(values: tuple[int, ...], *, lane_bits: int = 64, total_bits: int = DEFAULT_WORD_BITS) -> int:
    # Math: lane join is the inverse embedding from the product ring back into
    # one packed word by left-independent base-2^lane_bits coordinates.
    packed = 0
    for index, value in enumerate(values):
        packed |= (int(value) & mask_for_bits(int(lane_bits))) << (int(index) * int(lane_bits))
    return packed & mask_for_bits(int(total_bits))


@dataclass(frozen=True)
class InstructionSpec:
    """Static metadata for one CPU instruction mnemonic."""

    mnemonic: str
    opcode: int
    category: str
    codon_chain: tuple[str, ...]
    recallable: bool
    description: str = ""

    def summary(self) -> dict[str, Any]:
        # Math: an instruction spec is the finite metadata tuple that maps one
        # opcode coordinate to its semantic codon route.
        return {
            "mnemonic": self.mnemonic,
            "opcode": int(self.opcode),
            "category": self.category,
            "codon_chain": list(self.codon_chain),
            "recallable": bool(self.recallable),
            "description": self.description,
        }


@dataclass(frozen=True)
class InstructionWord:
    """One packed 256-bit instruction word."""

    opcode: int
    dst: int = NO_REGISTER
    src0: int = NO_REGISTER
    src1: int = NO_REGISTER
    src2: int = NO_REGISTER
    predicate: int = NO_REGISTER
    flags: int = 0
    meta: int = 0
    imm: int = 0

    def pack(self) -> int:
        # Math: instruction packing concatenates fixed-width operand fields and
        # one 176-bit immediate into a single 256-bit code coordinate.
        value = 0
        value |= (int(self.opcode) & 0xFFFF) << 240
        value |= (int(self.dst) & 0xFF) << 232
        value |= (int(self.src0) & 0xFF) << 224
        value |= (int(self.src1) & 0xFF) << 216
        value |= (int(self.src2) & 0xFF) << 208
        value |= (int(self.predicate) & 0xFF) << 200
        value |= (int(self.flags) & 0xFFFF) << 184
        value |= (int(self.meta) & 0xFF) << 176
        value |= int(self.imm) & MASK176
        return value

    def to_bytes(self) -> bytes:
        # Math: a packed 256-bit instruction serializes to exactly 32 bytes in
        # big-endian order, preserving field positions.
        return self.pack().to_bytes(INSTRUCTION_SIZE, "big")

    @classmethod
    def unpack(cls, value: int) -> "InstructionWord":
        # Math: unpacking is the inverse projection of each fixed field interval
        # out of one 256-bit instruction integer.
        word_value = int(value) & mask_for_bits(256)
        return cls(
            opcode=(word_value >> 240) & 0xFFFF,
            dst=(word_value >> 232) & 0xFF,
            src0=(word_value >> 224) & 0xFF,
            src1=(word_value >> 216) & 0xFF,
            src2=(word_value >> 208) & 0xFF,
            predicate=(word_value >> 200) & 0xFF,
            flags=(word_value >> 184) & 0xFFFF,
            meta=(word_value >> 176) & 0xFF,
            imm=word_value & MASK176,
        )

    @classmethod
    def from_bytes(cls, data: bytes | bytearray) -> "InstructionWord":
        # Math: byte parsing converts the 32-byte code vector back to the packed
        # 256-bit integer and then slices its fields.
        raw = bytes(data)
        if len(raw) != INSTRUCTION_SIZE:
            raise ValueError("instruction bytes must be exactly 32 bytes")
        return cls.unpack(int.from_bytes(raw, "big"))

    def summary(self, spec: InstructionSpec | None = None) -> dict[str, Any]:
        # Math: the summary records the finite operand tuple and its immediate
        # residue, which fully determines execution under a fixed ISA.
        return {
            "mnemonic": spec.mnemonic if spec is not None else None,
            "opcode": int(self.opcode),
            "dst": int(self.dst),
            "src0": int(self.src0),
            "src1": int(self.src1),
            "src2": int(self.src2),
            "predicate": int(self.predicate),
            "flags": int(self.flags),
            "meta": int(self.meta),
            "imm_hex": f"{int(self.imm):x}",
        }


@dataclass(frozen=True)
class RecallEffect:
    """Stable register-only effect eligible for exact instruction recall."""

    pc_after: int
    flags_after: int
    halted_after: bool
    halt_code_after: int
    register_writes: tuple[tuple[int, int], ...]

    def digest(self) -> str:
        # Math: hashing the finite effect tuple gives one exact recall identity
        # for candidate manifold promotion.
        return f"{hash64(self.summary()):016x}"

    def summary(self) -> dict[str, Any]:
        # Math: the effect summary is the finite delta image that recall
        # reapplies in place of re-executing the instruction body.
        return {
            "pc_after": int(self.pc_after),
            "flags_after": int(self.flags_after),
            "halted_after": bool(self.halted_after),
            "halt_code_after": int(self.halt_code_after),
            "register_writes": [[int(index), int(value)] for index, value in self.register_writes],
        }


@dataclass
class InstructionRecallCache:
    """Observation-gated exact recall cache for register-only instruction effects."""

    min_observations: int = 2
    stable: dict[tuple[int, int], RecallEffect] = field(default_factory=dict)
    candidates: dict[tuple[int, int], dict[str, tuple[RecallEffect, int]]] = field(default_factory=dict)
    hits: int = 0
    misses: int = 0
    rejections: int = 0

    def recall(self, key: tuple[int, int]) -> RecallEffect | None:
        # Math: recall projects a navigation key to a stable effect iff the key
        # has reached the manifold's observation threshold.
        if key in self.stable:
            self.hits += 1
            return self.stable[key]
        self.misses += 1
        return None

    def observe(self, key: tuple[int, int], effect: RecallEffect) -> None:
        # Math: candidate promotion counts repeated identical effects for one
        # key and stabilizes when multiplicity reaches min_observations.
        digest = effect.digest()
        bucket = self.candidates.setdefault(tuple(key), {})
        prior_effect, prior_count = bucket.get(digest, (effect, 0))
        bucket[digest] = (prior_effect, prior_count + 1)
        if prior_count + 1 >= int(self.min_observations):
            self.stable[tuple(key)] = prior_effect

    def reject(self) -> None:
        # Math: rejection counts attempted recalls whose cached effect could not
        # be used, which estimates mismatch pressure on the recall manifold.
        self.rejections += 1

    def summary(self) -> dict[str, Any]:
        # Math: the recall summary reports stable-key cardinality plus hit/miss
        # multiplicities over the observed navigation domain.
        return {
            "stable_keys": len(self.stable),
            "hits": int(self.hits),
            "misses": int(self.misses),
            "rejections": int(self.rejections),
        }


@dataclass(frozen=True)
class ExecutionReceipt:
    """One observed architectural transition or navigated shortcut."""

    cycle: int
    pc_before: int
    pc_after: int
    mnemonic: str
    path: str
    navigation_address: str
    seed_hex: str
    effect_digest: str
    register_digest: str

    def summary(self) -> dict[str, Any]:
        # Math: a receipt binds time, control flow, semantic opcode identity,
        # and the codonic route that reopened the transition.
        return {
            "cycle": int(self.cycle),
            "pc_before": int(self.pc_before),
            "pc_after": int(self.pc_after),
            "mnemonic": self.mnemonic,
            "path": self.path,
            "navigation_address": self.navigation_address,
            "seed_hex": self.seed_hex,
            "effect_digest": self.effect_digest,
            "register_digest": self.register_digest,
        }


@dataclass(frozen=True)
class ComboReceipt:
    """Receipt for one combo instruction or one navigated loop collapse."""

    kind: str
    pc_before: int
    pc_after: int
    iterations: int
    architectural_steps: int
    executed_steps: int
    before_digest: str
    after_digest: str
    navigation: CodonicAddress

    def summary(self) -> dict[str, Any]:
        # Math: reduction_ratio = 1 - executed/architectural measures the share
        # of unfolded micro-steps replaced by one combo or navigation jump.
        architectural = max(1, int(self.architectural_steps))
        executed = max(0, int(self.executed_steps))
        return {
            "kind": self.kind,
            "pc_before": int(self.pc_before),
            "pc_after": int(self.pc_after),
            "iterations": int(self.iterations),
            "architectural_steps": architectural,
            "executed_steps": executed,
            "reduction_ratio": float(1.0 - (executed / architectural)),
            "before_digest": self.before_digest,
            "after_digest": self.after_digest,
            "navigation": self.navigation.summary(),
        }


@dataclass(frozen=True)
class RunReport:
    """Bounded run summary for the 256-bit VL CPU."""

    halted: bool
    halt_code: int
    cycles: int
    executed_steps: int
    recalled_steps: int
    accelerated_steps: int
    pc: int
    register_digest: str
    memory_digest: str
    console_text: str
    recall_cache: dict[str, Any]
    combos: list[dict[str, Any]]
    receipt_count: int

    def summary(self) -> dict[str, Any]:
        # Math: the run summary is the bounded endpoint tuple of the transition
        # sequence together with its acceleration and recall metrics.
        return {
            "halted": bool(self.halted),
            "halt_code": int(self.halt_code),
            "cycles": int(self.cycles),
            "executed_steps": int(self.executed_steps),
            "recalled_steps": int(self.recalled_steps),
            "accelerated_steps": int(self.accelerated_steps),
            "pc": int(self.pc),
            "register_digest": self.register_digest,
            "memory_digest": self.memory_digest,
            "console_text": self.console_text,
            "recall_cache": dict(self.recall_cache),
            "combos": list(self.combos),
            "receipt_count": int(self.receipt_count),
        }


def _spec(
    mnemonic: str,
    opcode: int,
    category: str,
    codon_chain: tuple[str, ...],
    *,
    recallable: bool,
    description: str,
) -> InstructionSpec:
    # Math: the helper is a finite constructor from raw opcode metadata to one
    # instruction-spec point in the ISA registry.
    return InstructionSpec(
        mnemonic=str(mnemonic).upper(),
        opcode=int(opcode),
        category=str(category),
        codon_chain=tuple(str(symbol) for symbol in codon_chain),
        recallable=bool(recallable),
        description=str(description),
    )


INSTRUCTION_SPECS: tuple[InstructionSpec, ...] = (
    _spec("NOP", 0x0000, "control", ("nop",), recallable=True, description="no operation"),
    _spec("HALT", 0x0001, "control", ("hl",), recallable=False, description="halt execution"),
    _spec("SYSCALL", 0x0002, "system", ("ca", "hl"), recallable=False, description="software trap"),
    _spec("CPUID", 0x0003, "system", ("ld", "st"), recallable=True, description="query machine constants"),
    _spec("NAV", 0x0004, "system", ("h2", "xa", "rs", "f4", "cr", "qs2"), recallable=False, description="materialize codonic seed"),
    _spec("MOVI", 0x0010, "data", ("ld", "st"), recallable=True, description="move immediate"),
    _spec("MOV", 0x0011, "data", ("mv",), recallable=True, description="move register"),
    _spec("SWAP", 0x0012, "data", ("sw2",), recallable=True, description="swap registers"),
    _spec("LEA", 0x0013, "data", ("ld", "ad", "mu", "st"), recallable=True, description="address generation"),
    _spec("LOAD8", 0x0020, "memory", ("ld", "st"), recallable=False, description="load 8 bits"),
    _spec("LOAD16", 0x0021, "memory", ("ld", "st"), recallable=False, description="load 16 bits"),
    _spec("LOAD32", 0x0022, "memory", ("ld", "st"), recallable=False, description="load 32 bits"),
    _spec("LOAD64", 0x0023, "memory", ("ld", "st"), recallable=False, description="load 64 bits"),
    _spec("LOAD128", 0x0024, "memory", ("ld", "st"), recallable=False, description="load 128 bits"),
    _spec("LOAD256", 0x0025, "memory", ("ld", "st"), recallable=False, description="load 256 bits"),
    _spec("STORE8", 0x0026, "memory", ("ld", "st"), recallable=False, description="store 8 bits"),
    _spec("STORE16", 0x0027, "memory", ("ld", "st"), recallable=False, description="store 16 bits"),
    _spec("STORE32", 0x0028, "memory", ("ld", "st"), recallable=False, description="store 32 bits"),
    _spec("STORE64", 0x0029, "memory", ("ld", "st"), recallable=False, description="store 64 bits"),
    _spec("STORE128", 0x002A, "memory", ("ld", "st"), recallable=False, description="store 128 bits"),
    _spec("STORE256", 0x002B, "memory", ("ld", "st"), recallable=False, description="store 256 bits"),
    _spec("PUSH", 0x002C, "memory", ("pu",), recallable=False, description="push full word"),
    _spec("POP", 0x002D, "memory", ("po",), recallable=False, description="pop full word"),
    _spec("ADD", 0x0030, "arithmetic", ("ad",), recallable=True, description="register addition"),
    _spec("ADDI", 0x0031, "arithmetic", ("ad",), recallable=True, description="add immediate"),
    _spec("SUB", 0x0032, "arithmetic", ("su",), recallable=True, description="register subtraction"),
    _spec("SUBI", 0x0033, "arithmetic", ("su",), recallable=True, description="subtract immediate"),
    _spec("MUL", 0x0034, "arithmetic", ("mu",), recallable=True, description="register multiply"),
    _spec("DIV", 0x0035, "arithmetic", ("dv",), recallable=True, description="register divide"),
    _spec("MOD", 0x0036, "arithmetic", ("mo",), recallable=True, description="register modulo"),
    _spec("NEG", 0x0037, "arithmetic", ("ng",), recallable=True, description="negate"),
    _spec("INC", 0x0038, "arithmetic", ("ad",), recallable=True, description="increment"),
    _spec("DEC", 0x0039, "arithmetic", ("su",), recallable=True, description="decrement"),
    _spec("MIN", 0x003A, "arithmetic", ("mn",), recallable=True, description="minimum"),
    _spec("MAX", 0x003B, "arithmetic", ("mx",), recallable=True, description="maximum"),
    _spec("ABS", 0x003C, "arithmetic", ("ab",), recallable=True, description="absolute value"),
    _spec("AND", 0x0040, "bitwise", ("an",), recallable=True, description="bitwise and"),
    _spec("OR", 0x0041, "bitwise", ("or",), recallable=True, description="bitwise or"),
    _spec("XOR", 0x0042, "bitwise", ("xa",), recallable=True, description="bitwise xor"),
    _spec("NOT", 0x0043, "bitwise", ("nt",), recallable=True, description="bitwise not"),
    _spec("SHL", 0x0044, "bitwise", ("sl",), recallable=True, description="logical shift left"),
    _spec("SHR", 0x0045, "bitwise", ("sh",), recallable=True, description="logical shift right"),
    _spec("SAR", 0x0046, "bitwise", ("sa",), recallable=True, description="arithmetic shift right"),
    _spec("ROL", 0x0047, "bitwise", ("rl",), recallable=True, description="rotate left"),
    _spec("ROR", 0x0048, "bitwise", ("rr",), recallable=True, description="rotate right"),
    _spec("POPCNT", 0x0049, "bitwise", ("pc",), recallable=True, description="population count"),
    _spec("CLZ", 0x004A, "bitwise", ("lz",), recallable=True, description="leading zeros"),
    _spec("CTZ", 0x004B, "bitwise", ("tz",), recallable=True, description="trailing zeros"),
    _spec("BITSET", 0x004C, "bitwise", ("bs",), recallable=True, description="set one bit"),
    _spec("BITCLR", 0x004D, "bitwise", ("bc",), recallable=True, description="clear one bit"),
    _spec("BITTEST", 0x004E, "bitwise", ("bt",), recallable=True, description="test one bit"),
    _spec("CMP", 0x0050, "boolean", ("lt", "eq", "gt"), recallable=True, description="compare for flags"),
    _spec("TEST", 0x0051, "boolean", ("an", "eq"), recallable=True, description="and for flags"),
    _spec("SELECT", 0x0052, "boolean", ("if2",), recallable=True, description="branchless select"),
    _spec("JMP", 0x0060, "control", ("jp",), recallable=True, description="jump immediate"),
    _spec("JZ", 0x0061, "control", ("jz",), recallable=True, description="jump if zero"),
    _spec("JNZ", 0x0062, "control", ("jn",), recallable=True, description="jump if nonzero"),
    _spec("JLT", 0x0063, "control", ("jl",), recallable=True, description="jump if negative"),
    _spec("JLE", 0x0064, "control", ("jl", "eq"), recallable=True, description="jump if negative or zero"),
    _spec("JGT", 0x0065, "control", ("jg",), recallable=True, description="jump if positive"),
    _spec("JGE", 0x0066, "control", ("jg", "eq"), recallable=True, description="jump if positive or zero"),
    _spec("CALL", 0x0067, "control", ("ca",), recallable=True, description="call immediate"),
    _spec("RET", 0x0068, "control", ("rt",), recallable=True, description="return"),
    _spec("VADD64", 0x0070, "vector", ("ad", "mm3"), recallable=True, description="lane-wise add"),
    _spec("VSUB64", 0x0071, "vector", ("su", "mm3"), recallable=True, description="lane-wise subtract"),
    _spec("VXOR64", 0x0072, "vector", ("xa", "mm3"), recallable=True, description="lane-wise xor"),
    _spec("VDOT64", 0x0073, "vector", ("dp2",), recallable=True, description="dot product of register lanes"),
    _spec("MEMCPY", 0x0074, "combo", ("ld", "st", "mc", "qs2"), recallable=False, description="explicit byte copy combo"),
    _spec("MEMSET", 0x0075, "combo", ("st", "mc", "qs2"), recallable=False, description="explicit fill combo"),
    _spec("DOTP64", 0x0076, "combo", ("ld", "dp2", "mm3", "qs2"), recallable=False, description="memory dot-product combo"),
)

INSTRUCTION_BY_NAME = {spec.mnemonic: spec for spec in INSTRUCTION_SPECS}
INSTRUCTION_BY_OPCODE = {spec.opcode: spec for spec in INSTRUCTION_SPECS}


def I(
    mnemonic: str,
    *,
    dst: int = NO_REGISTER,
    src0: int = NO_REGISTER,
    src1: int = NO_REGISTER,
    src2: int = NO_REGISTER,
    predicate: int = NO_REGISTER,
    flags: int = 0,
    meta: int = 0,
    imm: int = 0,
) -> InstructionWord:
    # Math: I is a compact constructor from mnemonic plus operand coordinates to
    # one packed instruction tuple in the CPU's code alphabet.
    spec = INSTRUCTION_BY_NAME[str(mnemonic).upper()]
    return InstructionWord(
        opcode=int(spec.opcode),
        dst=int(dst),
        src0=int(src0),
        src1=int(src1),
        src2=int(src2),
        predicate=int(predicate),
        flags=int(flags),
        meta=int(meta),
        imm=int(imm) & MASK176,
    )


@dataclass
class CPUConfig:
    """Architectural parameters for one VL CPU instance."""

    word_bits: int = DEFAULT_WORD_BITS
    register_count: int = DEFAULT_REGISTER_COUNT
    memory_size: int = 0x20000
    entrypoint: int = 0
    console_addr: int = 0x1FF00
    stack_pointer: int = 0x1FE00
    enable_navigation: bool = True
    enable_instruction_recall: bool = True

    def __post_init__(self) -> None:
        # Math: the machine word width must be a positive multiple of 64 so the
        # register ring and the 64-bit vector lanes share a consistent basis.
        if int(self.word_bits) <= 0 or int(self.word_bits) % 64:
            raise ValueError("word_bits must be a positive multiple of 64")
        if int(self.register_count) <= 0 or int(self.register_count) > NO_REGISTER:
            raise ValueError("register_count must fit in one byte")
        if int(self.memory_size) <= 0:
            raise ValueError("memory_size must be positive")

    @property
    def word_bytes(self) -> int:
        # Math: a b-bit architectural word occupies b/8 bytes in byte memory.
        return int(self.word_bits) // 8

    def summary(self) -> dict[str, Any]:
        # Math: the config summary is the finite parameter tuple that determines
        # the machine's coordinate widths and runtime policy toggles.
        return {
            "word_bits": int(self.word_bits),
            "register_count": int(self.register_count),
            "memory_size": int(self.memory_size),
            "entrypoint": int(self.entrypoint),
            "console_addr": int(self.console_addr),
            "stack_pointer": int(self.stack_pointer),
            "enable_navigation": bool(self.enable_navigation),
            "enable_instruction_recall": bool(self.enable_instruction_recall),
        }


@dataclass
class VLCPU:
    """Exact 256-bit CPU with codonic addresses, combos, and navigated shortcuts."""

    config: CPUConfig = field(default_factory=CPUConfig)
    registry: CodonRegistry = field(default_factory=CodonRegistry.with_defaults)
    memory: ByteMemory | None = None
    registers: list[int] = field(default_factory=list)
    pc: int = 0
    flags: int = 0
    halted: bool = False
    halt_code: int = 0
    cycles: int = 0
    executed_steps: int = 0
    recalled_steps: int = 0
    accelerated_steps: int = 0
    receipts: list[ExecutionReceipt] = field(default_factory=list)
    combo_receipts: list[ComboReceipt] = field(default_factory=list)
    recall_cache: InstructionRecallCache = field(default_factory=lambda: InstructionRecallCache(min_observations=2))

    def __post_init__(self) -> None:
        # Math: boot allocates one register vector and one byte substrate, then
        # initializes pc and stack coordinates from the machine configuration.
        if self.memory is None:
            self.memory = ByteMemory(int(self.config.memory_size), console_addr=int(self.config.console_addr))
        if not self.registers:
            self.registers = [0] * int(self.config.register_count)
        if len(self.registers) != int(self.config.register_count):
            raise ValueError("register vector length must equal register_count")
        self.registers = [word(value, bits=self.config.word_bits) for value in self.registers]
        self.pc = int(self.config.entrypoint) if int(self.pc) == 0 else int(self.pc)
        self.registers[STACK_POINTER_REGISTER] = word(int(self.config.stack_pointer), bits=self.config.word_bits)
        self.registers[FRAME_POINTER_REGISTER] = word(int(self.config.stack_pointer), bits=self.config.word_bits)

    def register_digest(self) -> str:
        # Math: hashing the register vector plus control-state bits yields one
        # stable replay coordinate for the architectural core state.
        return f"{hash64({'pc': self.pc, 'flags': self.flags, 'halted': self.halted, 'halt_code': self.halt_code, 'registers': self.registers}):016x}"

    def _state_id(self) -> int:
        # Math: state_id is the 64-bit hash projection of the current core state
        # and acts as the substrate lane in codonic address compilation.
        return hash64({"pc": self.pc, "flags": self.flags, "register_digest": self.register_digest()})

    def _read_register(self, index: int) -> int:
        # Math: register lookup projects the register vector onto coordinate i,
        # with NO_REGISTER acting as the zero element for absent operands.
        if int(index) == NO_REGISTER:
            return 0
        return int(self.registers[int(index)])

    def _write_register(self, index: int, value: int) -> None:
        # Math: register write replaces coordinate i with value mod 2^word_bits
        # whenever i names a real architectural register.
        if int(index) == NO_REGISTER:
            return
        self.registers[int(index)] = word(int(value), bits=self.config.word_bits)

    def _effective_address(self, base_reg: int, offset: int) -> int:
        # Math: effective address = (base + offset) mod memory_size, which folds
        # the 256-bit word ring onto the finite byte substrate.
        base = int(self._read_register(base_reg))
        return (base + int(offset)) % int(self.memory.size_bytes)

    def _instruction_input_payload(self, instruction: InstructionWord, spec: InstructionSpec) -> dict[str, Any]:
        # Math: the navigation payload captures exactly the dynamic operands,
        # flags, and immediate residue that determine one instruction transition.
        return {
            "mnemonic": spec.mnemonic,
            "dst": self._read_register(instruction.dst),
            "src0": self._read_register(instruction.src0),
            "src1": self._read_register(instruction.src1),
            "src2": self._read_register(instruction.src2),
            "predicate": self._read_register(instruction.predicate),
            "flags": int(self.flags),
            "meta": int(instruction.meta),
            "imm": int(instruction.imm),
        }

    def instruction_address(self, instruction: InstructionWord, spec: InstructionSpec) -> CodonicAddress:
        # Math: the address binds the semantic codon chain to the current
        # operand packet and machine state, producing a stable navigation route.
        return compile_codon_address(
            spec.codon_chain,
            input_x=hash64(self._instruction_input_payload(instruction, spec)),
            state_id=self._state_id(),
            time_t=self.cycles,
            depth=len(self.receipts),
            flags=self.flags,
            registry=self.registry,
        )

    def _recall_key(self, instruction: InstructionWord, spec: InstructionSpec) -> tuple[int, int]:
        # Math: the recall key strips away time/depth so repeated equal
        # semantics at the same pc reopen one stable exact-effect coordinate.
        payload = self._instruction_input_payload(instruction, spec)
        address = compile_codon_address(
            spec.codon_chain,
            input_x=hash64(payload),
            state_id=0,
            time_t=0,
            depth=0,
            flags=self.flags,
            registry=self.registry,
        )
        return (int(self.pc), int(address.address))

    def load_program(self, program: list[InstructionWord] | tuple[InstructionWord, ...], *, base: int | None = None) -> None:
        # Math: program loading writes each 256-bit instruction word into one
        # disjoint 32-byte interval of byte memory.
        start = int(self.config.entrypoint if base is None else base)
        for index, instruction in enumerate(program):
            address = start + (int(index) * INSTRUCTION_SIZE)
            self.memory.load_bytes(address, instruction.to_bytes())
        self.pc = start

    def load_data(self, address: int, payload: bytes | bytearray) -> None:
        # Math: data loading is finite byte-vector placement into the substrate
        # at the chosen starting coordinate.
        self.memory.load_bytes(int(address), payload)

    def fetch_at(self, address: int) -> InstructionWord:
        # Math: instruction fetch reads the 32-byte code interval at address and
        # decodes it into one operand tuple without mutating machine state.
        return InstructionWord.from_bytes(self.memory.read_bytes(int(address), INSTRUCTION_SIZE))

    def fetch(self) -> InstructionWord:
        # Math: ordinary fetch is fetch_at(pc), projecting the current program
        # counter coordinate onto the code substrate.
        return self.fetch_at(int(self.pc))

    def _advance_pc(self) -> None:
        # Math: sequential control flow advances the instruction coordinate by
        # one fixed code-word width.
        self.pc = int(self.pc) + INSTRUCTION_SIZE

    def _set_zero_sign_flags(self, value: int) -> None:
        # Math: ZF = [x = 0] and SF = signbit(x) are the two unary flag
        # projections most scalar and branch instructions depend on.
        residue = word(int(value), bits=self.config.word_bits)
        self.flags &= ~(FLAG_ZERO | FLAG_SIGN)
        if residue == 0:
            self.flags |= FLAG_ZERO
        if residue & (1 << (int(self.config.word_bits) - 1)):
            self.flags |= FLAG_SIGN

    def _set_logic_flags(self, value: int) -> None:
        # Math: logical ops clear carry/overflow and then update only the zero
        # and sign projections of the result residue.
        self.flags &= ~(FLAG_CARRY | FLAG_OVERFLOW)
        self._set_zero_sign_flags(int(value))

    def _set_add_flags(self, left: int, right: int, result: int) -> None:
        # Math: carry = [left+right >= 2^b] and overflow tests same-sign inputs
        # whose result flips sign in two's-complement arithmetic.
        width = int(self.config.word_bits)
        modulus = 1 << width
        left_residue = int(left) & (modulus - 1)
        right_residue = int(right) & (modulus - 1)
        result_residue = int(result) & (modulus - 1)
        self.flags &= ~(FLAG_CARRY | FLAG_OVERFLOW)
        if left_residue + right_residue >= modulus:
            self.flags |= FLAG_CARRY
        left_sign = signed_view(left_residue, bits=width) < 0
        right_sign = signed_view(right_residue, bits=width) < 0
        result_sign = signed_view(result_residue, bits=width) < 0
        if left_sign == right_sign and left_sign != result_sign:
            self.flags |= FLAG_OVERFLOW
        self._set_zero_sign_flags(result_residue)

    def _set_sub_flags(self, left: int, right: int, result: int) -> None:
        # Math: borrow = [left < right] in the unsigned ring, and signed
        # overflow occurs when opposite-sign subtraction flips past the range.
        width = int(self.config.word_bits)
        residue_mask = (1 << width) - 1
        left_residue = int(left) & residue_mask
        right_residue = int(right) & residue_mask
        result_residue = int(result) & residue_mask
        self.flags &= ~(FLAG_CARRY | FLAG_OVERFLOW)
        if left_residue < right_residue:
            self.flags |= FLAG_CARRY
        left_sign = signed_view(left_residue, bits=width) < 0
        right_sign = signed_view(right_residue, bits=width) < 0
        result_sign = signed_view(result_residue, bits=width) < 0
        if left_sign != right_sign and left_sign != result_sign:
            self.flags |= FLAG_OVERFLOW
        self._set_zero_sign_flags(result_residue)

    def _shift_count(self, instruction: InstructionWord) -> int:
        # Math: shift count chooses the explicit immediate when nonzero and
        # otherwise falls back to the source register count, both modulo width.
        if int(instruction.imm) != 0:
            return abs(immediate_signed(int(instruction.imm))) % int(self.config.word_bits)
        return int(self._read_register(instruction.src1)) % int(self.config.word_bits)

    def _branch_target(self, instruction: InstructionWord) -> int:
        # Math: branch targets are absolute byte coordinates given directly by
        # the instruction's immediate field.
        return int(instruction.imm)

    def _compare_against_zero(self, instruction: InstructionWord) -> int:
        # Math: zero-branches interpret the chosen register residue in the
        # balanced signed interval for negative/positive tests.
        return signed_view(self._read_register(instruction.dst), bits=self.config.word_bits)

    def _effect_packet(
        self,
        pre_registers: list[int],
        pre_flags: int,
        pre_pc: int,
        pre_halted: bool,
        pre_halt_code: int,
        pre_memory_receipts: int,
    ) -> dict[str, Any]:
        # Math: the effect packet is the sparse difference between pre-state and
        # post-state, restricted to coordinates that actually changed.
        register_changes = [
            {"register": int(index), "value": int(value)}
            for index, value in enumerate(self.registers)
            if int(value) != int(pre_registers[index])
        ]
        memory_writes = [
            receipt.summary()
            for receipt in self.memory.receipts[int(pre_memory_receipts) :]
            if receipt.kind == "write"
        ]
        return {
            "pc_before": int(pre_pc),
            "pc_after": int(self.pc),
            "flags_before": int(pre_flags),
            "flags_after": int(self.flags),
            "halted_before": bool(pre_halted),
            "halted_after": bool(self.halted),
            "halt_code_before": int(pre_halt_code),
            "halt_code_after": int(self.halt_code),
            "register_changes": register_changes,
            "memory_writes": memory_writes,
        }

    def _recall_effect_from_packet(self, packet: dict[str, Any]) -> RecallEffect | None:
        # Math: a packet promotes to exact recall only when its support is
        # register-only, because memory dependence would need extra coordinates.
        if packet["memory_writes"]:
            return None
        return RecallEffect(
            pc_after=int(packet["pc_after"]),
            flags_after=int(packet["flags_after"]),
            halted_after=bool(packet["halted_after"]),
            halt_code_after=int(packet["halt_code_after"]),
            register_writes=tuple((int(change["register"]), int(change["value"])) for change in packet["register_changes"]),
        )

    def _apply_recall_effect(self, effect: RecallEffect) -> None:
        # Math: recall writes the post-state coordinates captured by one stable
        # effect, reproducing the exact endpoint without re-running the body.
        for index, value in effect.register_writes:
            self._write_register(int(index), int(value))
        self.pc = int(effect.pc_after)
        self.flags = int(effect.flags_after)
        self.halted = bool(effect.halted_after)
        self.halt_code = int(effect.halt_code_after)

    def _combo_navigation(self, kind: str, payload: dict[str, Any], *, state_id: int | None = None, time_t: int | None = None) -> CodonicAddress:
        # Math: combo navigation treats the combo kind and its finite payload as
        # one higher-order codon chain invocation in the same address space.
        return compile_codon_address(
            ("ld", "st", "mc", "qs2", str(kind).lower()),
            input_x=hash64(payload),
            state_id=self._state_id() if state_id is None else int(state_id),
            time_t=self.cycles if time_t is None else int(time_t),
            depth=len(self.combo_receipts),
            flags=self.flags,
            registry=self.registry,
        )

    def _record_combo(
        self,
        *,
        kind: str,
        pc_before: int,
        iterations: int,
        architectural_steps: int,
        navigation: CodonicAddress,
        before_digest: str,
    ) -> ComboReceipt:
        # Math: one combo receipt proves that a finite micro-step interval was
        # collapsed into one higher-order transition with the same endpoint.
        receipt = ComboReceipt(
            kind=str(kind),
            pc_before=int(pc_before),
            pc_after=int(self.pc),
            iterations=int(iterations),
            architectural_steps=int(architectural_steps),
            executed_steps=1,
            before_digest=str(before_digest),
            after_digest=self.register_digest(),
            navigation=navigation,
        )
        self.combo_receipts.append(receipt)
        return receipt

    def _exec_memcpy_combo(self, instruction: InstructionWord) -> tuple[int, ComboReceipt]:
        # Math: memcpy replaces the byte-copy micro-sequence with direct interval
        # transfer over [src, src+n) -> [dst, dst+n), then advances pointers.
        pc_before = int(self.pc)
        before_digest = self.register_digest()
        state_id = self._state_id()
        time_t = int(self.cycles)
        count = int(self._read_register(instruction.src2))
        source = int(self._read_register(instruction.src0)) % int(self.memory.size_bytes)
        dest = int(self._read_register(instruction.src1)) % int(self.memory.size_bytes)
        payload = self.memory.read_bytes(source, count) if count > 0 else b""
        if payload:
            self.memory.write_bytes(dest, payload)
        self._write_register(instruction.src0, source + count)
        self._write_register(instruction.src1, dest + count)
        self._write_register(instruction.src2, 0)
        self._write_register(instruction.dst, count)
        self._set_logic_flags(count)
        self._advance_pc()
        navigation = self._combo_navigation("memcpy", {"count": count, "source": source, "dest": dest}, state_id=state_id, time_t=time_t)
        receipt = self._record_combo(
            kind="memcpy_instruction",
            pc_before=pc_before,
            iterations=int(count),
            architectural_steps=max(1, int(count) * 4),
            navigation=navigation,
            before_digest=before_digest,
        )
        return max(1, int(count) * 4), receipt

    def _exec_memset_combo(self, instruction: InstructionWord) -> tuple[int, ComboReceipt]:
        # Math: memset writes the low byte of one register to n consecutive
        # memory coordinates and advances the destination pointer by n.
        pc_before = int(self.pc)
        before_digest = self.register_digest()
        state_id = self._state_id()
        time_t = int(self.cycles)
        count = int(self._read_register(instruction.src1))
        dest = int(self._read_register(instruction.src0)) % int(self.memory.size_bytes)
        value = int(self._read_register(instruction.dst)) & 0xFF
        if count > 0:
            self.memory.write_bytes(dest, bytes([value]) * count)
        self._write_register(instruction.src0, dest + count)
        self._write_register(instruction.src1, 0)
        self._set_logic_flags(count)
        self._advance_pc()
        navigation = self._combo_navigation("memset", {"count": count, "dest": dest, "value": value}, state_id=state_id, time_t=time_t)
        receipt = self._record_combo(
            kind="memset_instruction",
            pc_before=pc_before,
            iterations=int(count),
            architectural_steps=max(1, int(count) * 3),
            navigation=navigation,
            before_digest=before_digest,
        )
        return max(1, int(count) * 3), receipt

    def _exec_dotp64_combo(self, instruction: InstructionWord) -> tuple[int, ComboReceipt]:
        # Math: dotp64 computes sum_i a_i*b_i over count 64-bit memory lanes,
        # which is the closed-form reduction of one multiply-accumulate stream.
        pc_before = int(self.pc)
        before_digest = self.register_digest()
        state_id = self._state_id()
        time_t = int(self.cycles)
        count = int(self._read_register(instruction.src2))
        left_addr = int(self._read_register(instruction.src0)) % int(self.memory.size_bytes)
        right_addr = int(self._read_register(instruction.src1)) % int(self.memory.size_bytes)
        total = 0
        for index in range(int(count)):
            left = self.memory.read_u(left_addr + (index * 8), 8)
            right = self.memory.read_u(right_addr + (index * 8), 8)
            total = word(total + (int(left) * int(right)), bits=self.config.word_bits)
        self._write_register(instruction.dst, total)
        self._write_register(instruction.src0, left_addr + (count * 8))
        self._write_register(instruction.src1, right_addr + (count * 8))
        self._write_register(instruction.src2, 0)
        self._set_logic_flags(total)
        self._advance_pc()
        navigation = self._combo_navigation("dotp64", {"count": count, "left_addr": left_addr, "right_addr": right_addr}, state_id=state_id, time_t=time_t)
        receipt = self._record_combo(
            kind="dotp64_instruction",
            pc_before=pc_before,
            iterations=int(count),
            architectural_steps=max(1, int(count) * 4),
            navigation=navigation,
            before_digest=before_digest,
        )
        return max(1, int(count) * 4), receipt

    def _execute_instruction(self, instruction: InstructionWord, spec: InstructionSpec, navigation: CodonicAddress) -> tuple[str, int]:
        # Math: instruction execution applies one deterministic ISA transition
        # over registers, flags, memory, and control coordinates.
        op = spec.mnemonic
        if op == "NOP":
            self._advance_pc()
            return "exact", 1
        if op == "HALT":
            self.halted = True
            self.halt_code = immediate_signed(instruction.imm)
            self._advance_pc()
            return "exact", 1
        if op == "SYSCALL":
            self.halted = True
            self.halt_code = immediate_signed(instruction.imm) if int(instruction.imm) else 0
            self._advance_pc()
            return "exact", 1
        if op == "CPUID":
            query = immediate_signed(instruction.imm)
            if query == 0:
                value = int(self.config.word_bits)
            elif query == 1:
                value = int(self.config.register_count)
            elif query == 2:
                value = int(self.config.memory_size)
            else:
                value = 0
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op == "NAV":
            self._write_register(instruction.dst, navigation.seed.to_int())
            if int(instruction.src0) != NO_REGISTER:
                self._write_register(instruction.src0, navigation.address)
            if int(instruction.src1) != NO_REGISTER:
                self._write_register(instruction.src1, navigation.sigma)
            self._set_logic_flags(navigation.address)
            self._advance_pc()
            return "exact", 1
        if op == "MOVI":
            value = immediate_signed(instruction.imm)
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op == "MOV":
            value = self._read_register(instruction.src0)
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op == "SWAP":
            left = self._read_register(instruction.dst)
            right = self._read_register(instruction.src0)
            self._write_register(instruction.dst, right)
            self._write_register(instruction.src0, left)
            self._set_logic_flags(right)
            self._advance_pc()
            return "exact", 1
        if op == "LEA":
            scale = 1 << (int(instruction.meta) & 0x03)
            value = self._read_register(instruction.src0) + (self._read_register(instruction.src1) * scale) + immediate_signed(instruction.imm)
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op.startswith("LOAD"):
            size = int(op[4:])
            address = self._effective_address(instruction.src0, immediate_signed(instruction.imm))
            value = self.memory.read_u(address, size // 8)
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op.startswith("STORE"):
            size = int(op[5:])
            address = self._effective_address(instruction.src0, immediate_signed(instruction.imm))
            value = self._read_register(instruction.dst)
            self.memory.write_u(address, value, size // 8)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op == "PUSH":
            new_sp = (self._read_register(STACK_POINTER_REGISTER) - int(self.config.word_bytes)) % int(self.memory.size_bytes)
            self._write_register(STACK_POINTER_REGISTER, new_sp)
            self.memory.write_u(new_sp, self._read_register(instruction.dst), int(self.config.word_bytes))
            self._set_logic_flags(new_sp)
            self._advance_pc()
            return "exact", 1
        if op == "POP":
            sp = int(self._read_register(STACK_POINTER_REGISTER)) % int(self.memory.size_bytes)
            value = self.memory.read_u(sp, int(self.config.word_bytes))
            self._write_register(instruction.dst, value)
            self._write_register(STACK_POINTER_REGISTER, sp + int(self.config.word_bytes))
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op in {"ADD", "SUB", "MUL", "DIV", "MOD", "MIN", "MAX"}:
            left = self._read_register(instruction.src0)
            right = self._read_register(instruction.src1)
            if op == "ADD":
                value = word(left + right, bits=self.config.word_bits)
                self._set_add_flags(left, right, value)
            elif op == "SUB":
                value = word(left - right, bits=self.config.word_bits)
                self._set_sub_flags(left, right, value)
            elif op == "MUL":
                value = word(left * right, bits=self.config.word_bits)
                self._set_logic_flags(value)
            elif op == "DIV":
                if right == 0:
                    raise ZeroDivisionError("division by zero")
                value = word(left // right, bits=self.config.word_bits)
                self._set_logic_flags(value)
            elif op == "MOD":
                if right == 0:
                    raise ZeroDivisionError("modulo by zero")
                value = word(left % right, bits=self.config.word_bits)
                self._set_logic_flags(value)
            elif op == "MIN":
                value = left if signed_view(left, bits=self.config.word_bits) <= signed_view(right, bits=self.config.word_bits) else right
                self._set_logic_flags(value)
            else:
                value = left if signed_view(left, bits=self.config.word_bits) >= signed_view(right, bits=self.config.word_bits) else right
                self._set_logic_flags(value)
            self._write_register(instruction.dst, value)
            self._advance_pc()
            return "exact", 1
        if op in {"ADDI", "SUBI"}:
            left = self._read_register(instruction.src0)
            right = immediate_signed(instruction.imm)
            if op == "ADDI":
                value = word(left + right, bits=self.config.word_bits)
                self._set_add_flags(left, right, value)
            else:
                value = word(left - right, bits=self.config.word_bits)
                self._set_sub_flags(left, right, value)
            self._write_register(instruction.dst, value)
            self._advance_pc()
            return "exact", 1
        if op in {"NEG", "INC", "DEC", "ABS"}:
            source = self._read_register(instruction.src0 if int(instruction.src0) != NO_REGISTER else instruction.dst)
            if op == "NEG":
                value = word(-signed_view(source, bits=self.config.word_bits), bits=self.config.word_bits)
            elif op == "INC":
                value = word(source + 1, bits=self.config.word_bits)
            elif op == "DEC":
                value = word(source - 1, bits=self.config.word_bits)
            else:
                value = abs(signed_view(source, bits=self.config.word_bits))
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op in {"AND", "OR", "XOR"}:
            left = self._read_register(instruction.src0)
            right = self._read_register(instruction.src1)
            if op == "AND":
                value = left & right
            elif op == "OR":
                value = left | right
            else:
                value = left ^ right
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op == "NOT":
            value = word(~self._read_register(instruction.src0), bits=self.config.word_bits)
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op in {"SHL", "SHR", "SAR", "ROL", "ROR"}:
            source = self._read_register(instruction.src0)
            count = self._shift_count(instruction)
            if op == "SHL":
                value = word(source << count, bits=self.config.word_bits)
            elif op == "SHR":
                value = word(source >> count, bits=self.config.word_bits)
            elif op == "SAR":
                value = word(signed_view(source, bits=self.config.word_bits) >> count, bits=self.config.word_bits)
            elif op == "ROL":
                value = rotate_left(source, count, bits=self.config.word_bits)
            else:
                value = rotate_right(source, count, bits=self.config.word_bits)
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op == "POPCNT":
            value = popcount(self._read_register(instruction.src0), bits=self.config.word_bits)
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op == "CLZ":
            value = leading_zeros(self._read_register(instruction.src0), bits=self.config.word_bits)
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op == "CTZ":
            value = trailing_zeros(self._read_register(instruction.src0), bits=self.config.word_bits)
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op in {"BITSET", "BITCLR", "BITTEST"}:
            source = self._read_register(instruction.src0)
            index = abs(immediate_signed(instruction.imm)) % int(self.config.word_bits) if int(instruction.imm) != 0 else int(self._read_register(instruction.src1)) % int(self.config.word_bits)
            mask = 1 << index
            if op == "BITSET":
                value = source | mask
                self._write_register(instruction.dst, value)
            elif op == "BITCLR":
                value = source & ~mask
                self._write_register(instruction.dst, value)
            else:
                value = 1 if source & mask else 0
                self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op == "CMP":
            left = self._read_register(instruction.dst)
            right = self._read_register(instruction.src0)
            value = word(left - right, bits=self.config.word_bits)
            self._set_sub_flags(left, right, value)
            self._advance_pc()
            return "exact", 1
        if op == "TEST":
            value = self._read_register(instruction.dst) & self._read_register(instruction.src0)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op == "SELECT":
            predicate = self._read_register(instruction.predicate)
            value = self._read_register(instruction.src0) if predicate != 0 else self._read_register(instruction.src1)
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op == "JMP":
            self.pc = self._branch_target(instruction)
            return "exact", 1
        if op in {"JZ", "JNZ", "JLT", "JLE", "JGT", "JGE"}:
            value = self._compare_against_zero(instruction)
            target = self._branch_target(instruction)
            taken = False
            if op == "JZ":
                taken = value == 0
            elif op == "JNZ":
                taken = value != 0
            elif op == "JLT":
                taken = value < 0
            elif op == "JLE":
                taken = value <= 0
            elif op == "JGT":
                taken = value > 0
            elif op == "JGE":
                taken = value >= 0
            self.pc = target if taken else int(self.pc) + INSTRUCTION_SIZE
            return "exact", 1
        if op == "CALL":
            self._write_register(LINK_REGISTER, int(self.pc) + INSTRUCTION_SIZE)
            self.pc = self._branch_target(instruction)
            return "exact", 1
        if op == "RET":
            self.pc = int(self._read_register(LINK_REGISTER))
            return "exact", 1
        if op in {"VADD64", "VSUB64", "VXOR64"}:
            left = split_lanes(self._read_register(instruction.src0), total_bits=self.config.word_bits)
            right = split_lanes(self._read_register(instruction.src1), total_bits=self.config.word_bits)
            if op == "VADD64":
                lanes = tuple((a + b) & MASK64 for a, b in zip(left, right))
            elif op == "VSUB64":
                lanes = tuple((a - b) & MASK64 for a, b in zip(left, right))
            else:
                lanes = tuple((a ^ b) & MASK64 for a, b in zip(left, right))
            value = join_lanes(lanes, total_bits=self.config.word_bits)
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op == "VDOT64":
            left = split_lanes(self._read_register(instruction.src0), total_bits=self.config.word_bits)
            right = split_lanes(self._read_register(instruction.src1), total_bits=self.config.word_bits)
            value = word(sum(int(a) * int(b) for a, b in zip(left, right)), bits=self.config.word_bits)
            self._write_register(instruction.dst, value)
            self._set_logic_flags(value)
            self._advance_pc()
            return "exact", 1
        if op == "MEMCPY":
            cost, _receipt = self._exec_memcpy_combo(instruction)
            return "combo", int(cost)
        if op == "MEMSET":
            cost, _receipt = self._exec_memset_combo(instruction)
            return "combo", int(cost)
        if op == "DOTP64":
            cost, _receipt = self._exec_dotp64_combo(instruction)
            return "combo", int(cost)
        raise ValueError(f"unsupported opcode {spec.opcode:#x}")

    def step(self) -> ExecutionReceipt:
        # Math: one step applies either exact recall or exact execution for the
        # instruction at pc, then records the resulting codonic receipt.
        if self.halted:
            receipt = ExecutionReceipt(
                cycle=int(self.cycles),
                pc_before=int(self.pc),
                pc_after=int(self.pc),
                mnemonic="HALTED",
                path="halted",
                navigation_address="0" * 16,
                seed_hex="0" * 64,
                effect_digest=f"{hash64({'halted': True, 'pc': self.pc}):016x}",
                register_digest=self.register_digest(),
            )
            self.receipts.append(receipt)
            return receipt
        instruction = self.fetch()
        spec = INSTRUCTION_BY_OPCODE.get(int(instruction.opcode))
        if spec is None:
            raise ValueError(f"unknown opcode {instruction.opcode:#x}")
        navigation = self.instruction_address(instruction, spec)
        key = self._recall_key(instruction, spec)
        pre_pc = int(self.pc)
        pre_flags = int(self.flags)
        pre_halted = bool(self.halted)
        pre_halt_code = int(self.halt_code)
        pre_registers = list(self.registers)
        pre_memory_receipts = len(self.memory.receipts)
        path = "exact"
        architectural_cost = 1
        if bool(self.config.enable_instruction_recall) and bool(spec.recallable):
            recalled = self.recall_cache.recall(key)
            if recalled is not None:
                self._apply_recall_effect(recalled)
                self.cycles += 1
                self.recalled_steps += 1
                path = "recalled"
            else:
                path, architectural_cost = self._execute_instruction(instruction, spec, navigation)
        else:
            path, architectural_cost = self._execute_instruction(instruction, spec, navigation)
        if path != "recalled":
            self.cycles += int(architectural_cost)
            self.executed_steps += 1
            if int(architectural_cost) > 1:
                self.accelerated_steps += int(architectural_cost) - 1
        packet = self._effect_packet(pre_registers, pre_flags, pre_pc, pre_halted, pre_halt_code, pre_memory_receipts)
        effect_digest = f"{hash64(packet):016x}"
        if path != "recalled" and bool(spec.recallable) and bool(self.config.enable_instruction_recall):
            effect = self._recall_effect_from_packet(packet)
            if effect is not None:
                self.recall_cache.observe(key, effect)
        receipt = ExecutionReceipt(
            cycle=int(self.cycles),
            pc_before=int(pre_pc),
            pc_after=int(self.pc),
            mnemonic=spec.mnemonic,
            path=path,
            navigation_address=f"{int(navigation.address) & MASK64:016x}",
            seed_hex=navigation.seed.summary()["hex"],
            effect_digest=effect_digest,
            register_digest=self.register_digest(),
        )
        self.receipts.append(receipt)
        return receipt

    def _try_fast_forward_countdown(self, remaining_cycles: int) -> bool:
        # Math: this recognizes the affine loop ADDI acc,+c; ADDI ctr,-1; JNZ ctr
        # and applies the closed form acc <- acc + ctr*c, ctr <- 0 in one jump.
        if self.halted or int(remaining_cycles) <= 0:
            return False
        try:
            first = self.fetch_at(int(self.pc))
            second = self.fetch_at(int(self.pc) + INSTRUCTION_SIZE)
            third = self.fetch_at(int(self.pc) + (2 * INSTRUCTION_SIZE))
        except Exception:
            return False
        first_spec = INSTRUCTION_BY_OPCODE.get(int(first.opcode))
        second_spec = INSTRUCTION_BY_OPCODE.get(int(second.opcode))
        third_spec = INSTRUCTION_BY_OPCODE.get(int(third.opcode))
        if first_spec is None or second_spec is None or third_spec is None:
            return False
        if first_spec.mnemonic != "ADDI" or second_spec.mnemonic != "ADDI" or third_spec.mnemonic != "JNZ":
            return False
        if int(first.dst) != int(first.src0) or int(second.dst) != int(second.src0):
            return False
        if int(third.dst) != int(second.dst) or int(third.imm) != int(self.pc):
            return False
        if immediate_signed(int(second.imm)) != -1:
            return False
        counter = int(self._read_register(second.dst))
        if counter <= 1 or int(first.dst) == int(second.dst):
            return False
        architectural_steps = int(counter) * 3
        if architectural_steps > int(remaining_cycles):
            return False
        before_digest = self.register_digest()
        payload = {
            "kind": "countdown_affine_loop",
            "pc": int(self.pc),
            "counter_register": int(second.dst),
            "accumulator_register": int(first.dst),
            "iterations": int(counter),
            "delta": int(immediate_signed(first.imm)),
        }
        navigation = self._combo_navigation("countdown_affine_loop", payload)
        self._write_register(first.dst, self._read_register(first.dst) + (counter * immediate_signed(first.imm)))
        self._write_register(second.dst, 0)
        self.pc = int(self.pc) + (3 * INSTRUCTION_SIZE)
        self._set_logic_flags(self._read_register(first.dst))
        self.cycles += architectural_steps
        self.executed_steps += 1
        self.accelerated_steps += max(0, architectural_steps - 1)
        combo = ComboReceipt(
            kind="countdown_affine_loop",
            pc_before=int(payload["pc"]),
            pc_after=int(self.pc),
            iterations=int(counter),
            architectural_steps=int(architectural_steps),
            executed_steps=1,
            before_digest=before_digest,
            after_digest=self.register_digest(),
            navigation=navigation,
        )
        self.combo_receipts.append(combo)
        effect_digest = f"{hash64({'combo': combo.summary()}):016x}"
        receipt = ExecutionReceipt(
            cycle=int(self.cycles),
            pc_before=int(payload["pc"]),
            pc_after=int(self.pc),
            mnemonic="NAV_COUNTDOWN",
            path="navigated_loop",
            navigation_address=f"{int(navigation.address) & MASK64:016x}",
            seed_hex=navigation.seed.summary()["hex"],
            effect_digest=effect_digest,
            register_digest=self.register_digest(),
        )
        self.receipts.append(receipt)
        return True

    def _try_fast_forward_memcpy(self, remaining_cycles: int) -> bool:
        # Math: this recognizes the six-step byte-copy loop and replaces N loop
        # bodies with one interval copy plus pointer/counter endpoint updates.
        if self.halted or int(remaining_cycles) <= 0:
            return False
        try:
            first = self.fetch_at(int(self.pc))
            second = self.fetch_at(int(self.pc) + INSTRUCTION_SIZE)
            third = self.fetch_at(int(self.pc) + (2 * INSTRUCTION_SIZE))
            fourth = self.fetch_at(int(self.pc) + (3 * INSTRUCTION_SIZE))
            fifth = self.fetch_at(int(self.pc) + (4 * INSTRUCTION_SIZE))
            sixth = self.fetch_at(int(self.pc) + (5 * INSTRUCTION_SIZE))
        except Exception:
            return False
        specs = [INSTRUCTION_BY_OPCODE.get(int(item.opcode)) for item in (first, second, third, fourth, fifth, sixth)]
        if any(spec is None for spec in specs):
            return False
        names = [spec.mnemonic for spec in specs if spec is not None]
        if names != ["LOAD8", "STORE8", "ADDI", "ADDI", "ADDI", "JNZ"]:
            return False
        if int(first.imm) != 0 or int(second.imm) != 0:
            return False
        if int(second.dst) != int(first.dst):
            return False
        if immediate_signed(int(third.imm)) != 1 or immediate_signed(int(fourth.imm)) != 1 or immediate_signed(int(fifth.imm)) != -1:
            return False
        if int(third.dst) != int(third.src0) or int(fourth.dst) != int(fourth.src0) or int(fifth.dst) != int(fifth.src0):
            return False
        if int(third.dst) != int(first.src0) or int(fourth.dst) != int(second.src0):
            return False
        if int(sixth.dst) != int(fifth.dst) or int(sixth.imm) != int(self.pc):
            return False
        count = int(self._read_register(fifth.dst))
        if count <= 1:
            return False
        architectural_steps = int(count) * 6
        if architectural_steps > int(remaining_cycles):
            return False
        source = int(self._read_register(first.src0)) % int(self.memory.size_bytes)
        dest = int(self._read_register(second.src0)) % int(self.memory.size_bytes)
        payload = {"kind": "byte_copy_loop", "pc": int(self.pc), "count": int(count), "source": source, "dest": dest}
        navigation = self._combo_navigation("byte_copy_loop", payload)
        before_digest = self.register_digest()
        bytes_payload = self.memory.read_bytes(source, count) if count > 0 else b""
        if bytes_payload:
            self.memory.write_bytes(dest, bytes_payload)
        self._write_register(first.src0, source + count)
        self._write_register(second.src0, dest + count)
        self._write_register(fifth.dst, 0)
        self.pc = int(self.pc) + (6 * INSTRUCTION_SIZE)
        self._set_logic_flags(count)
        self.cycles += architectural_steps
        self.executed_steps += 1
        self.accelerated_steps += max(0, architectural_steps - 1)
        combo = ComboReceipt(
            kind="byte_copy_loop",
            pc_before=int(payload["pc"]),
            pc_after=int(self.pc),
            iterations=int(count),
            architectural_steps=int(architectural_steps),
            executed_steps=1,
            before_digest=before_digest,
            after_digest=self.register_digest(),
            navigation=navigation,
        )
        self.combo_receipts.append(combo)
        effect_digest = f"{hash64({'combo': combo.summary()}):016x}"
        receipt = ExecutionReceipt(
            cycle=int(self.cycles),
            pc_before=int(payload["pc"]),
            pc_after=int(self.pc),
            mnemonic="NAV_MEMCPY",
            path="navigated_memcpy",
            navigation_address=f"{int(navigation.address) & MASK64:016x}",
            seed_hex=navigation.seed.summary()["hex"],
            effect_digest=effect_digest,
            register_digest=self.register_digest(),
        )
        self.receipts.append(receipt)
        return True

    def run(self, *, max_cycles: int = 10000) -> RunReport:
        # Math: run iterates the transition relation while cycles < N, with
        # optional loop navigation preceding exact single-step fallback.
        while not self.halted and int(self.cycles) < int(max_cycles):
            remaining = int(max_cycles) - int(self.cycles)
            if bool(self.config.enable_navigation) and self._try_fast_forward_countdown(remaining):
                continue
            if bool(self.config.enable_navigation) and self._try_fast_forward_memcpy(remaining):
                continue
            self.step()
        return RunReport(
            halted=bool(self.halted),
            halt_code=int(self.halt_code),
            cycles=int(self.cycles),
            executed_steps=int(self.executed_steps),
            recalled_steps=int(self.recalled_steps),
            accelerated_steps=int(self.accelerated_steps),
            pc=int(self.pc),
            register_digest=self.register_digest(),
            memory_digest=self.memory.digest(),
            console_text=self.memory.console_text(),
            recall_cache=self.recall_cache.summary(),
            combos=[receipt.summary() for receipt in self.combo_receipts],
            receipt_count=len(self.receipts),
        )
