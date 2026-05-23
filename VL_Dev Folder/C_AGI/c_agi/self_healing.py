"""Self-healing logic for the C_AGI autonomous daemon.

This module monitors operator health metrics and injects recovery tasks
when the system detects stagnation, low productivity, or a high error rate.
"""

from __future__ import annotations
from typing import Any, Mapping
from .types import TaskNode

class SelfHealer:
    def __init__(self, productivity_threshold: float = 0.3, error_threshold: int = 5):
        self.productivity_threshold = productivity_threshold
        self.error_threshold = error_threshold

    def analyze_and_remedy(self, health: Mapping[str, Any]) -> list[TaskNode]:
        """Analyze health metrics and return recovery tasks if needed.

        Math: healing is a map H(health) -> Task[] where Task[] is non-empty
        iff productivity < threshold or error_count > threshold.
        """
        remedies = []
        productivity = health.get("productivity", 1.0)
        errors = health.get("errors", 0)

        if productivity < self.productivity_threshold:
            remedies.append(
                TaskNode(
                    objective="System productivity below threshold. Perform deep self-model gap analysis.",
                    task_family="self_model",
                    priority=2.0,  # Critical priority
                    evidence_target="bounded",
                    payload={"source": "self_healing", "reason": f"low_productivity_{productivity:.2f}"}
                )
            )

        if errors > self.error_threshold:
            remedies.append(
                TaskNode(
                    objective="High error rate detected. Scout workspace for recent regressions and patch.",
                    task_family="workspace_map",
                    priority=1.9,
                    evidence_target="bounded",
                    payload={"source": "self_healing", "reason": f"high_error_count_{errors}"}
                )
            )

        return remedies
