# Utility Proofs

This folder narrows the repo's strongest claims to utility properties that the
current implementation can actually demonstrate.

The proofs here do not claim universal `O(1)` execution, exascale throughput,
or full mathematical closure of every document in the repo. They do show the
following concrete capabilities:

1. Semantic alias collapse.
Different codon programs can be proven equivalent and collapsed to one canon,
which exact syntax-only memoization cannot do.

2. Natural language to exact execution.
A plain-English phrase can lower to a codon chain, an address, generated code,
and an exact numeric result.

3. Single-source multi-target lowering.
One chain can emit valid WASM, SystemVerilog, VHDL, and OpenQASM artifacts.

4. Fused pipeline deployment.
Multiple stages can be lowered to one smaller executable artifact while
preserving the composed flat-chain semantics.

5. Swarm-shared executable artifacts.
A node can receive a remote compiled artifact and execute it without compiling
the chain locally again.

6. Generative discovery.
Search over codon space can recover an exact addition program from examples
even when the solution is not present in the seed population.

Run the pytest proof harness with:

```powershell
pytest -q tests\test_proofs_of_utility.py
```

Run the printable report with:

```powershell
python proofs\utility\run_utility_proofs.py
```
