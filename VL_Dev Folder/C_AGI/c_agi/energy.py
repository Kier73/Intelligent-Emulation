"""Energy and cost estimates for autonomous scheduling."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True)
class EnergyEstimate:
    """One normalized estimate of action cost."""

    cpu_units: float
    io_units: float
    network_units: float
    memory_units: float

    @property
    def total(self) -> float:
        # Math: total cost is an additive proxy E = cpu + io + network + mem.
        return float(self.cpu_units + self.io_units + self.network_units + self.memory_units)

    def summary(self) -> dict[str, float]:
        # Math: expose every term so later schedulers can change the weighted
        # sum without losing the original coordinates.
        return {
            "cpu_units": float(self.cpu_units),
            "io_units": float(self.io_units),
            "network_units": float(self.network_units),
            "memory_units": float(self.memory_units),
            "total": self.total,
        }


def estimate_payload_bytes(payload: Mapping[str, Any]) -> int:
    # Math: recursively approximate memory load by summing string lengths over
    # the finite JSON-like payload tree.
    total = 0
    stack: list[Any] = [payload]
    while stack:
        value = stack.pop()
        if isinstance(value, Mapping):
            stack.extend(value.keys())
            stack.extend(value.values())
        elif isinstance(value, (list, tuple, set)):
            stack.extend(value)
        else:
            total += len(str(value).encode("utf-8", errors="replace"))
    return int(total)


def estimate_task_energy(task_family: str, payload: Mapping[str, Any], objective: str) -> EnergyEstimate:
    # Math: expected energy uses simple scale laws: cpu ~ text length, io ~
    # payload bytes, network is nonzero only for internet tasks, memory ~ sqrt(io).
    payload_bytes = estimate_payload_bytes(payload)
    objective_bytes = len(objective.encode("utf-8", errors="replace"))
    cpu = 1.0 + objective_bytes / 512.0
    io = payload_bytes / 2048.0
    network = 4.0 if task_family in {"internet_research", "web_navigation"} else 0.0
    memory = (payload_bytes ** 0.5) / 64.0 if payload_bytes > 0 else 0.0
    if task_family in {"workspace_map", "vl_foundation_eval"}:
        cpu += 1.5
        io += 1.0
    return EnergyEstimate(cpu_units=cpu, io_units=io, network_units=network, memory_units=memory)


def efficiency_score(value: float, energy: EnergyEstimate) -> float:
    # Math: efficiency = value / (1 + E), keeping zero-energy actions finite
    # while penalizing expensive routes monotonically.
    return float(value / (1.0 + energy.total))
