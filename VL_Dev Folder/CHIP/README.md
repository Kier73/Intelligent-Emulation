# CHIP

Purpose: Exact finite-kernel compilation targets for silicon, WebAssembly Text,
and assembly bridges.

The current compiler path is:

```text
truth table -> Mobius transform over GF(2) -> ANF terms
ANF terms -> Python/netlist/Verilog/WAT/asm target projections
```

The bridge modules export the production implementation used by C_AGI:

- `vl_metaprogrammer.py`: truth-table to ANF synthesis
- `vl_silicon_bridge.py`: synthesizable Verilog and replay testbench
- `vl_wasm_bridge.py`: WAT target with `export "evaluate"`
- `vl_asm_bridge.py`: x86-64 style assembly text

The same functionality is exposed to agents through `/v1/chip/compile`.
