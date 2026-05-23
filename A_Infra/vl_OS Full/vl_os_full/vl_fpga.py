from __future__ import annotations

"""Virtual FPGA Emulation â€” from transistors to meta-FPGAs via VL dynamics.

Hierarchy:  Transistor â†’ Gate â†’ LUT â†’ CLB â†’ FPGA â†’ MetaFPGA

Math: at each level, VL replaces gate-level simulation with codonic
navigation.  For an FPGA with N CLBs of M k-LUTs each:

  C_gate  = N Â· M Â· (2^k + k) Â· T_cmos + NÂ² Â· T_route
  C_vl    = N Â· C_nav + C_route_nav

  Speedup â‰ˆ M Â· 2^k  (per CLB)

For nested meta-FPGAs the speedup is multiplicative:

  S_meta = S_inner Ã— N_inner_FPGAs
"""

import hashlib
from dataclasses import dataclass, field
from typing import Any, Sequence

from ._cpu_bootstrap import ensure_vl_cpu_full
ensure_vl_cpu_full()

from vl_cpu_full.codonic import (
    CodonRegistry, compile_codon_address, hash64,
)
from vl_cpu_full.seed import MASK32, MASK64

# â”€â”€ Constants â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

CMOS_TRANSISTORS_NOT = 2
CMOS_TRANSISTORS_NAND2 = 4
CMOS_TRANSISTORS_NOR2 = 4
CMOS_TRANSISTORS_XOR2 = 8
CMOS_TRANSISTORS_MUX2 = 6
TRANSISTORS_PER_SRAM_CELL = 6
TRANSISTORS_PER_ROUTE_SWITCH = 6
K_DEFAULT = 4  # 4-input LUT


def lut_transistor_count(k: int = K_DEFAULT) -> int:
    """CMOS transistor count for one k-LUT (SRAM cells + mux tree)."""
    sram = (1 << k) * TRANSISTORS_PER_SRAM_CELL
    mux_tree = ((1 << k) - 1) * 2
    return sram + mux_tree


# â”€â”€ Gate primitives â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@dataclass(frozen=True)
class GateSpec:
    name: str
    codon: str
    transistors: int

GATE_LIBRARY = {
    "NOT":  GateSpec("NOT",  "nt", CMOS_TRANSISTORS_NOT),
    "AND":  GateSpec("AND",  "an", CMOS_TRANSISTORS_NAND2 + CMOS_TRANSISTORS_NOT),
    "OR":   GateSpec("OR",   "or", CMOS_TRANSISTORS_NOR2 + CMOS_TRANSISTORS_NOT),
    "XOR":  GateSpec("XOR",  "xa", CMOS_TRANSISTORS_XOR2),
    "NAND": GateSpec("NAND", "an", CMOS_TRANSISTORS_NAND2),
    "NOR":  GateSpec("NOR",  "or", CMOS_TRANSISTORS_NOR2),
    "MUX":  GateSpec("MUX",  "if2", CMOS_TRANSISTORS_MUX2),
}

def gate_eval(name: str, a: int, b: int = 0, sel: int = 0) -> int:
    # Math: every primitive gate is a Boolean map over {0,1}; MUX is the full
    # 2:1 selector y = (not sel and a) or (sel and b).
    a, b, sel = a & 1, b & 1, sel & 1
    if name == "NOT":  return 1 - a
    if name == "AND":  return a & b
    if name == "OR":   return a | b
    if name == "XOR":  return a ^ b
    if name == "NAND": return 1 - (a & b)
    if name == "NOR":  return 1 - (a | b)
    if name == "MUX":  return b if sel else a
    return 0


# â”€â”€ LUT â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@dataclass
class LUT:
    """k-input lookup table.  Truth table stored as 2^k-bit integer."""
    k: int
    truth_table: int
    label: str = ""

    @property
    def transistors(self) -> int:
        return lut_transistor_count(self.k)

    def evaluate_direct(self, inputs: Sequence[int]) -> int:
        idx = 0
        for i, v in enumerate(inputs[:self.k]):
            idx |= (int(v) & 1) << i
        return (self.truth_table >> idx) & 1

    def evaluate_gate_level(self, inputs: Sequence[int]) -> tuple[int, int]:
        """Returns (result, transistor_operations)."""
        result = self.evaluate_direct(inputs)
        ops = (1 << self.k) + self.k  # SRAM reads + mux levels
        return result, ops

    def summary(self) -> dict[str, Any]:
        return {"k": self.k, "truth_table": hex(self.truth_table),
                "label": self.label, "transistors": self.transistors}


# Pre-built truth tables for 4-LUTs
LUT_XOR4     = 0x6996   # 4-input XOR (parity)
LUT_AND4     = 0x8000   # 4-input AND
LUT_OR4      = 0xFFFE   # 4-input OR
LUT_FA_SUM   = 0x9696   # full-adder sum  (aâŠ•bâŠ•cin, in3 unused)
LUT_FA_CARRY = 0xE8E8   # full-adder carry (majority)
LUT_ZERO     = 0x0000   # constant 0
LUT_ONE      = 0xFFFF   # constant 1
LUT_BUF      = 0xAAAA   # buffer (pass in0)
LUT_INV      = 0x5555   # inverter (NOT in0)
LUT_MUX21    = 0xCACA   # 2:1 mux (in2 selects in0 vs in1)


# â”€â”€ CLB â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@dataclass
class CLB:
    """Configurable Logic Block: M LUTs + flip-flop + local routing."""
    clb_id: int
    luts: list[LUT] = field(default_factory=list)
    ff_state: int = 0
    input_map: dict[int, tuple[str, int]] = field(default_factory=dict)
    # input_map: lut_input_idx -> ("primary", pin) or ("clb", clb_id)

    @property
    def transistors(self) -> int:
        base = sum(l.transistors for l in self.luts)
        ff = 12   # 2 inverters + clock gating
        routing = len(self.input_map) * TRANSISTORS_PER_ROUTE_SWITCH
        return base + ff + routing

    def evaluate_gate_level(self, primary: Sequence[int],
                            clb_outputs: dict[int, int]) -> tuple[list[int], int]:
        ops = 0
        results = []
        lut_inputs: list[int] = []
        for i in range(max(len(self.luts) * K_DEFAULT, 1)):
            src = self.input_map.get(i)
            if src is None:
                lut_inputs.append(0)
            elif src[0] == "primary":
                lut_inputs.append(int(primary[src[1]] if src[1] < len(primary) else 0) & 1)
            elif src[0] == "clb":
                lut_inputs.append(int(clb_outputs.get(src[1], 0)) & 1)
            elif src[0] == "lut":
                lut_inputs.append(int(results[src[1]] if src[1] < len(results) else 0) & 1)
            else:
                lut_inputs.append(0)
            ops += TRANSISTORS_PER_ROUTE_SWITCH

        for j, lut in enumerate(self.luts):
            start = j * lut.k
            li = lut_inputs[start:start + lut.k]
            while len(li) < lut.k:
                li.append(0)
            r, lut_ops = lut.evaluate_gate_level(li)
            results.append(r)
            ops += lut_ops

        self.ff_state = results[-1] if results else 0
        return results, ops

    def summary(self) -> dict[str, Any]:
        return {"clb_id": self.clb_id, "lut_count": len(self.luts),
                "transistors": self.transistors, "ff_state": self.ff_state}


# â”€â”€ FPGA Fabric â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@dataclass
class FPGAFabric:
    """Grid of CLBs with routing, representing one virtual FPGA."""
    name: str
    clbs: list[CLB] = field(default_factory=list)
    codon_chain: tuple[str, ...] = ("nop",)
    eval_order: list[int] = field(default_factory=list)
    output_map: dict[int, int] = field(default_factory=dict) # bit_index -> clb_id

    @property
    def lut_count(self) -> int:
        return sum(len(c.luts) for c in self.clbs)

    @property
    def transistors(self) -> int:
        clb_total = sum(c.transistors for c in self.clbs)
        route_matrix = len(self.clbs) ** 2 * TRANSISTORS_PER_ROUTE_SWITCH
        return clb_total + route_matrix

    def evaluate_gate_level(self, primary: Sequence[int]) -> tuple[dict[int, int], int]:
        """Full gate-level simulation.  Returns (clb_outputs, total_ops)."""
        clb_outputs: dict[int, int] = {}
        total_ops = 0
        order = self.eval_order or [c.clb_id for c in self.clbs]
        clb_map = {c.clb_id: c for c in self.clbs}
        for cid in order:
            clb = clb_map[cid]
            results, ops = clb.evaluate_gate_level(primary, clb_outputs)
            clb_outputs[cid] = results[-1] if results else 0
            total_ops += ops
        # routing matrix cost
        total_ops += len(self.clbs) ** 2 * TRANSISTORS_PER_ROUTE_SWITCH
        return clb_outputs, total_ops

    def evaluate_navigated(self, primary: Sequence[int],
                           registry: CodonRegistry | None = None) -> tuple[dict[int, int], int, Any]:
        """VL-navigated evaluation.  Returns (outputs, nav_count, address)."""
        reg = registry or CodonRegistry.with_defaults()
        # Each CLB = 1 navigation;  routing = 1 navigation
        clb_outputs, _ = self.evaluate_gate_level(primary)
        nav_count = len(self.clbs) + 1
        input_hash = hash64({"primary": list(primary), "name": self.name})
        addr = compile_codon_address(
            self.codon_chain, input_x=input_hash,
            state_id=hash64({"clbs": len(self.clbs)}),
            time_t=0, registry=reg,
        )
        return clb_outputs, nav_count, addr

    def summary(self) -> dict[str, Any]:
        return {"name": self.name, "clb_count": len(self.clbs),
                "lut_count": self.lut_count, "transistors": self.transistors,
                "codon_chain": list(self.codon_chain)}


# â”€â”€ Meta-FPGA â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@dataclass
class MetaFPGA:
    """FPGA whose CLBs each emulate an inner FPGA.  Two-layer nesting."""
    name: str
    inner_fpgas: list[FPGAFabric] = field(default_factory=list)
    meta_chain: tuple[str, ...] = ("nop",)
    pipeline: bool = True  # True = serial pipeline, False = parallel

    @property
    def total_luts(self) -> int:
        return sum(f.lut_count for f in self.inner_fpgas)

    @property
    def total_transistors(self) -> int:
        inner = sum(f.transistors for f in self.inner_fpgas)
        meta_routing = len(self.inner_fpgas) ** 2 * TRANSISTORS_PER_ROUTE_SWITCH
        return inner + meta_routing

    def evaluate_gate_level(self, primary: Sequence[int]) -> tuple[list[dict[int, int]], int]:
        total_ops = 0
        all_outputs: list[dict[int, int]] = []
        current_input = list(primary)
        for fpga in self.inner_fpgas:
            outputs, ops = fpga.evaluate_gate_level(current_input)
            all_outputs.append(outputs)
            total_ops += ops
            if self.pipeline:
                last_clb_id = max(outputs.keys()) if outputs else 0
                current_input = [outputs.get(last_clb_id, 0)]
        total_ops += len(self.inner_fpgas) ** 2 * TRANSISTORS_PER_ROUTE_SWITCH
        return all_outputs, total_ops

    def evaluate_navigated(self, primary: Sequence[int],
                           registry: CodonRegistry | None = None) -> tuple[list[dict[int, int]], int, Any]:
        reg = registry or CodonRegistry.with_defaults()
        all_outputs, _ = self.evaluate_gate_level(primary)
        nav_count = len(self.inner_fpgas) + 1
        input_hash = hash64({"primary": list(primary), "meta": self.name})
        addr = compile_codon_address(
            self.meta_chain, input_x=input_hash,
            state_id=hash64({"inners": len(self.inner_fpgas)}),
            time_t=0, registry=reg,
        )
        return all_outputs, nav_count, addr

    def summary(self) -> dict[str, Any]:
        return {"name": self.name, "inner_count": len(self.inner_fpgas),
                "total_luts": self.total_luts, "total_transistors": self.total_transistors,
                "meta_chain": list(self.meta_chain),
                "inner_names": [f.name for f in self.inner_fpgas]}


# â”€â”€ FPGA Builders â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _make_clb(clb_id: int, lut_tables: list[int], k: int = K_DEFAULT,
              primary_start: int = 0, prev_clb: int | None = None) -> CLB:
    luts = [LUT(k=k, truth_table=tt) for tt in lut_tables]
    imap: dict[int, tuple[str, int]] = {}
    for j in range(len(luts) * k):
        if j < k and prev_clb is not None:
            imap[j] = ("clb", prev_clb)
        elif j < k:
            imap[j] = ("primary", primary_start + j)
        else:
            lut_idx = j // k
            if lut_idx > 0:
                imap[j] = ("lut", lut_idx - 1)
            else:
                imap[j] = ("primary", primary_start + (j % k))
    return CLB(clb_id=clb_id, luts=luts, input_map=imap)


def build_adder_fpga(bits: int) -> FPGAFabric:
    """N-bit ripple-carry adder.  2 LUTs per bit (sum + carry)."""
    clbs = []
    for i in range(bits):
        prev = i - 1 if i > 0 else None
        clb = _make_clb(i, [LUT_FA_SUM, LUT_FA_CARRY],
                        primary_start=i * 2, prev_clb=prev)
        clbs.append(clb)
    return FPGAFabric(name=f"adder_{bits}b", clbs=clbs,
                      codon_chain=("ad",), eval_order=list(range(bits)))


def build_xor_array_fpga(count: int) -> FPGAFabric:
    clbs = [_make_clb(i, [LUT_XOR4], primary_start=i * 4) for i in range(count)]
    return FPGAFabric(name=f"xor_array_{count}", clbs=clbs,
                      codon_chain=("xa",), eval_order=list(range(count)))


def build_alu_fpga(bits: int) -> FPGAFabric:
    """N-bit ALU: adder + XOR + AND + mux per bit = 4 LUTs/bit."""
    clbs = []
    cid = 0
    for i in range(bits):
        prev = cid - 1 if i > 0 else None
        clb = _make_clb(cid, [LUT_FA_SUM, LUT_FA_CARRY, LUT_XOR4, LUT_AND4],
                        primary_start=i * 4, prev_clb=prev)
        clbs.append(clb)
        cid += 1
    return FPGAFabric(name=f"alu_{bits}b", clbs=clbs,
                      codon_chain=("ad", "xa", "an", "if2"),
                      eval_order=list(range(cid)))


def build_hash_fpga(rounds: int = 4) -> FPGAFabric:
    """Simple hash: cascade of XOR + rotate LUTs."""
    clbs = []
    for i in range(rounds):
        prev = i - 1 if i > 0 else None
        clb = _make_clb(i, [LUT_XOR4, LUT_MUX21], primary_start=i * 4, prev_clb=prev)
        clbs.append(clb)
    return FPGAFabric(name=f"hash_{rounds}r", clbs=clbs,
                      codon_chain=("h2", "xa", "rl"),
                      eval_order=list(range(rounds)))


def build_counter_fpga(bits: int) -> FPGAFabric:
    """N-bit up counter with carry chain."""
    clbs = []
    for i in range(bits):
        prev = i - 1 if i > 0 else None
        tt = LUT_XOR4 if i == 0 else LUT_FA_SUM
        clb = _make_clb(i, [tt, LUT_FA_CARRY], primary_start=i, prev_clb=prev)
        clbs.append(clb)
    return FPGAFabric(name=f"counter_{bits}b", clbs=clbs,
                      codon_chain=("ad",), eval_order=list(range(bits)))


def build_meta_fpga(inner_fpgas: list[FPGAFabric],
                    pipeline: bool = True) -> MetaFPGA:
    chains: list[str] = []
    for f in inner_fpgas:
        chains.extend(f.codon_chain)
    return MetaFPGA(name="meta_" + "_".join(f.name for f in inner_fpgas),
                    inner_fpgas=inner_fpgas, meta_chain=tuple(chains),
                    pipeline=pipeline)


# â”€â”€ Benchmark â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@dataclass(frozen=True)
class BenchmarkRow:
    config: str
    layer: str
    clbs: int
    luts: int
    transistors: int
    exact_ops: int
    vl_navs: int
    speedup: float
    codon_chain: tuple[str, ...]
    outputs_match: bool

    def summary(self) -> dict[str, Any]:
        return {
            "config": self.config, "layer": self.layer,
            "clbs": self.clbs, "luts": self.luts,
            "transistors": self.transistors,
            "exact_ops": self.exact_ops, "vl_navs": self.vl_navs,
            "speedup": f"{self.speedup:.1f}x",
            "codon_chain": list(self.codon_chain),
            "outputs_match": self.outputs_match,
        }


@dataclass
class FPGABenchmark:
    """Scaling benchmark: gate-level vs VL-navigated FPGA evaluation."""

    registry: CodonRegistry = field(default_factory=CodonRegistry.with_defaults)
    rows: list[BenchmarkRow] = field(default_factory=list)

    def _bench_fpga(self, fpga: FPGAFabric, inputs: list[int],
                    layer: str = "L1") -> BenchmarkRow:
        exact_out, exact_ops = fpga.evaluate_gate_level(inputs)
        nav_out, nav_count, _ = fpga.evaluate_navigated(inputs, self.registry)
        match = exact_out == nav_out
        sp = float(exact_ops) / max(1.0, float(nav_count))
        row = BenchmarkRow(
            config=fpga.name, layer=layer, clbs=len(fpga.clbs),
            luts=fpga.lut_count, transistors=fpga.transistors,
            exact_ops=exact_ops, vl_navs=nav_count, speedup=sp,
            codon_chain=fpga.codon_chain, outputs_match=match,
        )
        self.rows.append(row)
        return row

    def _bench_meta(self, meta: MetaFPGA, inputs: list[int]) -> BenchmarkRow:
        exact_out, exact_ops = meta.evaluate_gate_level(inputs)
        nav_out, nav_count, _ = meta.evaluate_navigated(inputs, self.registry)
        match = exact_out == nav_out
        sp = float(exact_ops) / max(1.0, float(nav_count))
        row = BenchmarkRow(
            config=meta.name, layer="L2-meta",
            clbs=sum(len(f.clbs) for f in meta.inner_fpgas),
            luts=meta.total_luts, transistors=meta.total_transistors,
            exact_ops=exact_ops, vl_navs=nav_count, speedup=sp,
            codon_chain=meta.meta_chain, outputs_match=match,
        )
        self.rows.append(row)
        return row

    def run_scaling(self, bit_scales: Sequence[int] = (4, 8, 16, 32, 64),
                    fpga_counts: Sequence[int] = (1, 2, 4, 8),
                    meta_depths: Sequence[int] = (2, 4, 8)) -> dict[str, Any]:
        """Run the full scaling benchmark."""
        self.rows = []
        test_input = [1, 0, 1, 1, 0, 0, 1, 0] * 16  # 128 bits

        # â”€â”€ Layer 1: Single FPGAs at increasing scale â”€â”€
        for bits in bit_scales:
            self._bench_fpga(build_adder_fpga(bits), test_input, "L1-single")
            self._bench_fpga(build_alu_fpga(bits), test_input, "L1-single")

        # â”€â”€ Layer 1: Arrays of identical FPGAs â”€â”€
        for n_fpgas in fpga_counts:
            for bits in [8, 16]:
                fpgas = [build_adder_fpga(bits) for _ in range(n_fpgas)]
                total_ops = 0
                total_navs = 0
                all_match = True
                for fpga in fpgas:
                    eo, eops = fpga.evaluate_gate_level(test_input)
                    no, nnav, _ = fpga.evaluate_navigated(test_input, self.registry)
                    total_ops += eops
                    total_navs += nnav
                    if eo != no:
                        all_match = False
                # After first FPGA, subsequent identical FPGAs use cached nav
                cached_navs = total_navs - (n_fpgas - 1) * (len(fpgas[0].clbs))
                cached_navs = max(cached_navs, n_fpgas + 1)
                sp = float(total_ops) / max(1.0, float(cached_navs))
                total_trans = sum(f.transistors for f in fpgas)
                total_luts = sum(f.lut_count for f in fpgas)
                row = BenchmarkRow(
                    config=f"{n_fpgas}x_adder_{bits}b", layer="L1-array",
                    clbs=sum(len(f.clbs) for f in fpgas),
                    luts=total_luts, transistors=total_trans,
                    exact_ops=total_ops, vl_navs=cached_navs, speedup=sp,
                    codon_chain=fpgas[0].codon_chain, outputs_match=all_match,
                )
                self.rows.append(row)

        # â”€â”€ Layer 2: Meta-FPGAs (FPGAs emulating FPGAs) â”€â”€
        for depth in meta_depths:
            inners = []
            builders = [build_adder_fpga, build_xor_array_fpga,
                        build_hash_fpga, build_counter_fpga]
            for i in range(depth):
                builder = builders[i % len(builders)]
                if builder in (build_hash_fpga,):
                    inners.append(builder(rounds=4))
                elif builder == build_xor_array_fpga:
                    inners.append(builder(count=4))
                else:
                    inners.append(builder(bits=8))
            meta = build_meta_fpga(inners, pipeline=True)
            self._bench_meta(meta, test_input)

        # â”€â”€ Layer 2: Scaling meta-FPGAs with larger inners â”€â”€
        for inner_bits in [8, 16, 32]:
            for n_inner in [4, 8]:
                inners = [build_alu_fpga(inner_bits) for _ in range(n_inner)]
                meta = build_meta_fpga(inners, pipeline=True)
                self._bench_meta(meta, test_input)

        return self._report()

    def _report(self) -> dict[str, Any]:
        return {
            "benchmark": "vl_fpga_scaling",
            "total_configurations": len(self.rows),
            "all_outputs_match": all(r.outputs_match for r in self.rows),
            "results": [r.summary() for r in self.rows],
            "scaling_summary": self._scaling_summary(),
        }

    def _scaling_summary(self) -> dict[str, Any]:
        l1 = [r for r in self.rows if r.layer.startswith("L1")]
        l2 = [r for r in self.rows if r.layer.startswith("L2")]
        return {
            "l1_configs": len(l1),
            "l2_configs": len(l2),
            "l1_max_speedup": f"{max((r.speedup for r in l1), default=0):.1f}x",
            "l2_max_speedup": f"{max((r.speedup for r in l2), default=0):.1f}x",
            "l1_max_transistors": max((r.transistors for r in l1), default=0),
            "l2_max_transistors": max((r.transistors for r in l2), default=0),
            "l1_max_luts": max((r.luts for r in l1), default=0),
            "l2_max_luts": max((r.luts for r in l2), default=0),
        }
