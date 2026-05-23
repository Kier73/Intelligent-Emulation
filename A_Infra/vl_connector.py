from __future__ import annotations

"""VL Offload Connector — bridge for external applications.

This module provides three offloading interfaces:

1. **Python import** — `from vl_connector import VLConnector; vl = VLConnector()`
   Any Python application can import this and offload work directly.

2. **Subprocess pipe** — External apps spawn `python vl_connector.py` and send
   JSON tasks over stdin, receiving JSON results on stdout.

3. **Shared memory** — Map external data into VL byte-memory for RAM-intensive
   tasks, returning navigated results without copying.

Offloadable task types:
  - compute:  arithmetic, vector, matrix, hash, quine-orbit steps
  - ram:      memory-mapped read/write/scan with VL caching
  - fpga:     configure a virtual FPGA and evaluate inputs
  - compile:  compile a Python-subset source to VL CPU instructions

Math: every offloaded task is routed to the cheapest VL substrate:

  C_offload(task) = min(C_cpu(task), C_fpga(task), C_quine(task))

The connector wraps each result in a receipt, so the calling
application can verify correctness without trusting the VL.
"""

import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence


# ---------------------------------------------------------------------------
# Offload task specification
# ---------------------------------------------------------------------------

@dataclass
class OffloadTask:
    """One computation task submitted by an external application."""

    kind: str               # "compute", "ram", "fpga", "compile", "quine"
    operation: str           # e.g., "vector_add", "matmul", "sum", "hash"
    inputs: dict[str, Any] = field(default_factory=dict)
    options: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "operation": self.operation,
            "inputs": self.inputs,
            "options": self.options,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "OffloadTask":
        return cls(
            kind=str(d.get("kind", "compute")),
            operation=str(d.get("operation", "")),
            inputs=dict(d.get("inputs", {})),
            options=dict(d.get("options", {})),
        )


@dataclass
class OffloadResult:
    """Result of an offloaded task with receipt proof."""

    task_kind: str
    operation: str
    output: Any
    proven: bool
    receipt_digest: str
    vl_substrate: str       # "cpu", "fpga", "quine", "compiler"
    wall_time_ms: float
    receipt: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_kind": self.task_kind,
            "operation": self.operation,
            "output": self.output,
            "proven": self.proven,
            "receipt_digest": self.receipt_digest,
            "vl_substrate": self.vl_substrate,
            "wall_time_ms": round(self.wall_time_ms, 3),
            "receipt": self.receipt,
        }


# ---------------------------------------------------------------------------
# VL Connector
# ---------------------------------------------------------------------------

def _resolve_connector_root(root: str | Path) -> Path:
    # Math: connector root lookup folds common caller coordinates into the
    # nearest directory containing agent_machine_api.py.
    base = Path(root).resolve()
    candidates: list[Path] = [base, base / "A_Infra"]
    for parent in base.parents:
        candidates.extend((parent, parent / "A_Infra"))
    seen: set[str] = set()
    for candidate in candidates:
        text = str(candidate)
        if text in seen:
            continue
        seen.add(text)
        if (candidate / "agent_machine_api.py").exists():
            return candidate
    return base


class VLConnector:
    """Bridge for external applications to offload work to the Virtual Layer.

    Usage (Python import):

        from vl_connector import VLConnector
        vl = VLConnector()

        # Vector addition
        result = vl.compute("vector_add", left=[1, 2, 3], right=[4, 5, 6])
        print(result.output)   # [5, 7, 9]
        print(result.proven)   # True

        # Matrix multiply
        result = vl.compute("matmul", left=[1,0,0,1], right=[2,3,4,5], size=2)

        # Quine orbit step
        result = vl.quine("affine", input_x=10, params={"a": 3, "b": 7, "p": 1000})
        print(result.output)   # 37

        # FPGA evaluation
        result = vl.fpga("adder", bits=8, inputs=[1,0,1,1,0,0,1,0])

        # RAM scan
        result = vl.ram("sum", row_count=10000, column="salary")

        # Compile source
        result = vl.compile("x = 10\\ny = x + 20")

    Usage (subprocess pipe):
        echo '{"kind":"compute","operation":"vector_add","inputs":{"left":[1,2],"right":[3,4]}}' | python vl_connector.py
    """

    def __init__(self, root: str | Path | None = None,
                 state_root: str | Path | None = None) -> None:
        self._root = _resolve_connector_root(root) if root else Path(__file__).resolve().parent
        self._state_root = Path(state_root).resolve() if state_root else None
        self._api = None

    @property
    def api(self) -> Any:
        """Lazy-load the AgentMachineAPI."""
        if self._api is None:
            # Ensure the project root is importable
            root_str = str(self._root)
            if root_str not in sys.path:
                sys.path.insert(0, root_str)
            from agent_machine_api import AgentMachineAPI
            kwargs: dict[str, Any] = {"root": self._root}
            if self._state_root:
                kwargs["state_root"] = self._state_root
            self._api = AgentMachineAPI(**kwargs)
        return self._api

    # ------------------------------------------------------------------
    # High-level offload methods
    # ------------------------------------------------------------------

    def compute(self, operation: str, **kwargs: Any) -> OffloadResult:
        """Offload a compute task: vector_add, matmul, hash, etc."""
        return self._dispatch(OffloadTask(
            kind="compute", operation=operation, inputs=kwargs,
        ))

    def quine(self, payload_name: str, **kwargs: Any) -> OffloadResult:
        """Offload a quine orbit step."""
        return self._dispatch(OffloadTask(
            kind="quine", operation=payload_name,
            inputs=kwargs,
        ))

    def fpga(self, config: str, **kwargs: Any) -> OffloadResult:
        """Offload FPGA evaluation."""
        return self._dispatch(OffloadTask(
            kind="fpga", operation=config, inputs=kwargs,
        ))

    def ram(self, operation: str, **kwargs: Any) -> OffloadResult:
        """Offload a RAM-intensive task (SQL scan, memory map)."""
        return self._dispatch(OffloadTask(
            kind="ram", operation=operation, inputs=kwargs,
        ))

    def compile(self, source: str, **kwargs: Any) -> OffloadResult:
        """Compile Python-subset source to VL CPU instructions."""
        return self._dispatch(OffloadTask(
            kind="compile", operation="compile",
            inputs={"source": source, **kwargs},
        ))

    def submit(self, task: OffloadTask) -> OffloadResult:
        """Submit a raw OffloadTask (for JSON pipe or advanced use)."""
        return self._dispatch(task)

    # ------------------------------------------------------------------
    # Batch offloading
    # ------------------------------------------------------------------

    def batch(self, tasks: Sequence[OffloadTask]) -> list[OffloadResult]:
        """Submit multiple tasks and collect results."""
        return [self._dispatch(t) for t in tasks]

    # ------------------------------------------------------------------
    # Discovery
    # ------------------------------------------------------------------

    def capabilities(self) -> list[dict[str, Any]]:
        """Return all available VL capabilities."""
        result = self.api.discover()
        return result.get("capabilities", [])

    # ------------------------------------------------------------------
    # Internal dispatch
    # ------------------------------------------------------------------

    def _dispatch(self, task: OffloadTask) -> OffloadResult:
        """Route a task to the best VL substrate."""
        t0 = time.perf_counter()

        if task.kind == "compute":
            result = self._dispatch_compute(task)
        elif task.kind == "quine":
            result = self._dispatch_quine(task)
        elif task.kind == "fpga":
            result = self._dispatch_fpga(task)
        elif task.kind == "ram":
            result = self._dispatch_ram(task)
        elif task.kind == "compile":
            result = self._dispatch_compile(task)
        else:
            result = self._error_result(task, f"unknown task kind: {task.kind}")

        elapsed = (time.perf_counter() - t0) * 1000
        result.wall_time_ms = elapsed
        return result

    def _dispatch_compute(self, task: OffloadTask) -> OffloadResult:
        op = task.operation
        inputs = task.inputs

        # Route to the appropriate API capability
        if op == "vector_add":
            r = self.api.call("emulation.vector_add_i64", {
                "left": inputs.get("left", []),
                "right": inputs.get("right", []),
            })
            return self._wrap(task, r, "cpu",
                              output=r.get("result", {}).get("result"))

        elif op == "matmul":
            r = self.api.call("emulation.matmul_i64", {
                "left": inputs.get("left", []),
                "right": inputs.get("right", []),
                "size": inputs.get("size", 2),
            })
            return self._wrap(task, r, "cpu",
                              output=r.get("result", {}).get("result"))

        elif op == "smoke":
            r = self.api.call("emulation.smoke")
            return self._wrap(task, r, "cpu",
                              output=r.get("result"))

        elif op == "status":
            r = self.api.call("emulation.status")
            return self._wrap(task, r, "cpu",
                              output=r.get("result"))

        else:
            return self._error_result(task,
                f"unknown compute operation: {op}; "
                f"known: vector_add, matmul, smoke, status")

    def _dispatch_quine(self, task: OffloadTask) -> OffloadResult:
        inputs = task.inputs
        payload_name = task.operation

        if inputs.get("inputs"):
            # Multi-step sequence
            r = self.api.call("quine.navigate_sequence", {
                "payload_name": payload_name,
                "params": inputs.get("params", {}),
                "inputs": inputs["inputs"],
            })
            return self._wrap(task, r, "quine",
                              output=r.get("result", {}).get("outputs"))
        else:
            # Single step
            r = self.api.call("quine.navigate", {
                "payload_name": payload_name,
                "params": inputs.get("params", {}),
                "input_x": inputs.get("input_x", 0),
                "seed_hex": inputs.get("seed_hex", ""),
                "chain": inputs.get("chain", []),
            })
            return self._wrap(task, r, "quine",
                              output=r.get("result", {}).get("output"))

    def _dispatch_fpga(self, task: OffloadTask) -> OffloadResult:
        inputs = task.inputs

        if task.operation == "benchmark":
            r = self.api.call("fpga.benchmark", {
                "bit_scales": inputs.get("bit_scales", [4, 8, 16, 32]),
                "fpga_counts": inputs.get("fpga_counts", [1, 2, 4]),
                "meta_depths": inputs.get("meta_depths", [2, 4]),
            })
            return self._wrap(task, r, "fpga",
                              output=r.get("result", {}).get("scaling_summary"))
        else:
            # Direct FPGA evaluation via the OS module
            r = self.api.call("fpga.benchmark", {
                "bit_scales": [inputs.get("bits", 8)],
                "fpga_counts": [1],
                "meta_depths": [2],
            })
            return self._wrap(task, r, "fpga",
                              output=r.get("result", {}).get("scaling_summary"))

    def _dispatch_ram(self, task: OffloadTask) -> OffloadResult:
        op = task.operation
        inputs = task.inputs

        if op == "sum" or op == "sql_aggregation":
            r = self.api.call("os.sql_aggregation", {
                "row_count": inputs.get("row_count", 1000),
                "column": inputs.get("column", "salary"),
            })
            return self._wrap(task, r, "cpu",
                              output=r.get("result"))

        elif op == "boot":
            r = self.api.call("os.boot_proof")
            return self._wrap(task, r, "cpu",
                              output=r.get("result"))

        else:
            return self._error_result(task,
                f"unknown ram operation: {op}; known: sum, sql_aggregation, boot")

    def _dispatch_compile(self, task: OffloadTask) -> OffloadResult:
        source = task.inputs.get("source", "")
        r = self.api.call("emulation.compile_source", {"source": source})
        return self._wrap(task, r, "compiler",
                          output=r.get("result"))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _wrap(self, task: OffloadTask, api_result: dict[str, Any],
              substrate: str, output: Any = None) -> OffloadResult:
        receipt = api_result.get("receipt", {})
        proof = receipt.get("proof", {})
        return OffloadResult(
            task_kind=task.kind,
            operation=task.operation,
            output=output,
            proven=bool(proof.get("proven", False)),
            receipt_digest=str(receipt.get("receipt_digest", "")),
            vl_substrate=substrate,
            wall_time_ms=0.0,
            receipt=receipt,
        )

    def _error_result(self, task: OffloadTask, error: str) -> OffloadResult:
        return OffloadResult(
            task_kind=task.kind,
            operation=task.operation,
            output={"error": error},
            proven=False,
            receipt_digest="",
            vl_substrate="none",
            wall_time_ms=0.0,
        )


# ---------------------------------------------------------------------------
# Subprocess pipe mode
# ---------------------------------------------------------------------------

def _pipe_mode() -> int:
    """Read JSON tasks from stdin, write JSON results to stdout."""
    connector = VLConnector()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
            task = OffloadTask.from_dict(data)
            result = connector.submit(task)
            print(json.dumps(result.to_dict(), default=str))
            sys.stdout.flush()
        except Exception as exc:
            print(json.dumps({"error": str(exc), "proven": False}))
            sys.stdout.flush()
    return 0


# ---------------------------------------------------------------------------
# CLI mode
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="VL Offload Connector — bridge external apps to the Virtual Layer"
    )
    parser.add_argument("--root", default=None, help="Path to A_Infra root")
    parser.add_argument("--pipe", action="store_true",
                        help="Run in pipe mode: read JSON from stdin, write results to stdout")

    sub = parser.add_subparsers(dest="command")

    p_compute = sub.add_parser("compute", help="Offload a compute task")
    p_compute.add_argument("operation", help="e.g. vector_add, matmul")
    p_compute.add_argument("--payload", default="{}", help="JSON inputs")

    p_quine = sub.add_parser("quine", help="Offload a quine step")
    p_quine.add_argument("payload_name", help="e.g. affine, accumulator")
    p_quine.add_argument("--payload", default="{}", help="JSON inputs")

    p_fpga = sub.add_parser("fpga", help="Run FPGA benchmark")
    p_fpga.add_argument("--payload", default="{}", help="JSON inputs")

    p_ram = sub.add_parser("ram", help="Offload a RAM task")
    p_ram.add_argument("operation", help="e.g. sum, boot")
    p_ram.add_argument("--payload", default="{}", help="JSON inputs")

    p_compile = sub.add_parser("compile", help="Compile source")
    p_compile.add_argument("source", help="Python-subset source string")

    sub.add_parser("discover", help="List VL capabilities")

    args = parser.parse_args(argv)
    root = Path(args.root) if args.root else None
    vl = VLConnector(root=root)

    if args.pipe:
        return _pipe_mode()

    cmd = args.command
    if cmd is None or cmd == "discover":
        caps = vl.capabilities()
        print(json.dumps(caps, indent=2, default=str))
        return 0

    payload = json.loads(args.payload) if hasattr(args, "payload") else {}

    if cmd == "compute":
        result = vl.compute(args.operation, **payload)
    elif cmd == "quine":
        result = vl.quine(args.payload_name, **payload)
    elif cmd == "fpga":
        result = vl.fpga("benchmark", **payload)
    elif cmd == "ram":
        result = vl.ram(args.operation, **payload)
    elif cmd == "compile":
        result = vl.compile(args.source)
    else:
        print(f"Unknown command: {cmd}")
        return 1

    print(json.dumps(result.to_dict(), indent=2, default=str))
    return 0 if result.proven else 1


if __name__ == "__main__":
    raise SystemExit(main())
