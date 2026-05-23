"""Continuous autonomous operation daemon for C_AGI.

This module provides unattended, long-running operation of the C_AGI operator.
It runs cycles on a configurable interval, monitors health, adapts its cadence
based on evidence production rates, and logs everything to the state directory.

Math: the daemon is a discrete-time controller
    D(t) = cycle(t) ∘ observe(t) ∘ adapt(t)
where adapt adjusts the inter-cycle interval based on the ratio of bounded
to heuristic evidence produced in the previous window.

Usage:
    python -m c_agi.cli daemon --workspace . --state-root ./state
    python -m c_agi.cli daemon --workspace . --interval 30 --codegen-boost
"""

from __future__ import annotations

import json
import logging
import os
import signal
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

from .operator import AutonomousOperator
from .self_healing import SelfHealer
from .types import CycleRecord, TaskNode, canonical_json, utc_now

logger = logging.getLogger("c_agi.daemon")


# ---------------------------------------------------------------------------
# Daemon configuration
# ---------------------------------------------------------------------------

@dataclass
class DaemonConfig:
    """Configuration for the continuous operation daemon.

    Math: the configuration is a finite parameter vector C that bounds
    daemon behaviour: cycle interval, max actions per cycle, codegen
    priority boost, and health thresholds.
    """

    # Core timing
    interval_seconds: float = 45.0         # Base inter-cycle pause
    min_interval: float = 10.0             # Fastest allowed cadence
    max_interval: float = 300.0            # Slowest allowed cadence (5 min)

    # Cycle bounds
    max_actions_per_cycle: int = 6         # Actions per cycle
    max_cycles: int | None = None          # None = infinite
    max_runtime_seconds: float | None = None  # None = infinite

    # Codegen acceleration
    codegen_boost: bool = False            # Prioritize code_synthesis + patch_job
    codegen_boost_interval: float = 15.0   # Fast cadence when boosting

    # Health monitoring
    max_consecutive_errors: int = 5        # Halt after N consecutive failures
    health_window: int = 10                # Window size for health averaging

    # State
    workspace: str | Path = "."
    state_root: str | Path | None = None
    goal: str = "Continuous autonomous self-improvement and evidence promotion"

    def summary(self) -> dict[str, Any]:
        return {
            "interval_seconds": self.interval_seconds,
            "min_interval": self.min_interval,
            "max_interval": self.max_interval,
            "max_actions_per_cycle": self.max_actions_per_cycle,
            "max_cycles": self.max_cycles,
            "max_runtime_seconds": self.max_runtime_seconds,
            "codegen_boost": self.codegen_boost,
            "codegen_boost_interval": self.codegen_boost_interval,
            "max_consecutive_errors": self.max_consecutive_errors,
            "health_window": self.health_window,
            "workspace": str(self.workspace),
            "state_root": str(self.state_root or ""),
            "goal": self.goal,
        }


# ---------------------------------------------------------------------------
# Health monitor
# ---------------------------------------------------------------------------

@dataclass
class CycleHealth:
    """Health metrics for one daemon cycle."""

    cycle_index: int
    duration_seconds: float
    status: str             # "ok", "empty", "error"
    bounded_count: int = 0
    heuristic_count: int = 0
    new_task_count: int = 0
    error: str = ""
    created_at: str = field(default_factory=utc_now)

    def summary(self) -> dict[str, Any]:
        return {
            "cycle_index": self.cycle_index,
            "duration_seconds": round(self.duration_seconds, 3),
            "status": self.status,
            "bounded_count": self.bounded_count,
            "heuristic_count": self.heuristic_count,
            "new_task_count": self.new_task_count,
            "error": self.error,
            "created_at": self.created_at,
        }


class HealthMonitor:
    """Track daemon health over a sliding window.

    Math: health H = bounded_rate / (bounded_rate + heuristic_rate + ε)
    over the last W cycles. The daemon adapts its interval based on H:
    high H → faster cycles (producing useful work), low H → slower cycles
    (conserving resources while waiting for frontier to evolve).
    """

    def __init__(self, window_size: int = 10) -> None:
        self.window_size = max(1, window_size)
        self.history: list[CycleHealth] = []

    def record(self, health: CycleHealth) -> None:
        self.history.append(health)
        if len(self.history) > self.window_size * 3:
            self.history = self.history[-self.window_size * 2:]

    @property
    def window(self) -> list[CycleHealth]:
        return self.history[-self.window_size:]

    @property
    def consecutive_errors(self) -> int:
        count = 0
        for health in reversed(self.history):
            if health.status == "error":
                count += 1
            else:
                break
        return count

    @property
    def bounded_rate(self) -> float:
        """Fraction of recent actions that produced bounded evidence."""
        w = self.window
        if not w:
            return 0.0
        total_bounded = sum(h.bounded_count for h in w)
        total_actions = sum(h.bounded_count + h.heuristic_count for h in w)
        if total_actions == 0:
            return 0.0
        return float(total_bounded) / float(total_actions)

    @property
    def productivity(self) -> float:
        """Overall productivity score: combines evidence quality and task generation."""
        w = self.window
        if not w:
            return 0.0
        bounded = sum(h.bounded_count for h in w)
        tasks = sum(h.new_task_count for h in w)
        ok_cycles = sum(1 for h in w if h.status == "ok")
        # Math: P = (bounded + 0.3*tasks) / (len(w) + 1) * (ok_rate)
        ok_rate = ok_cycles / len(w) if w else 0.0
        return float(bounded + 0.3 * tasks) / float(len(w) + 1) * ok_rate

    def summary(self) -> dict[str, Any]:
        return {
            "total_cycles": len(self.history),
            "window_size": self.window_size,
            "consecutive_errors": self.consecutive_errors,
            "bounded_rate": round(self.bounded_rate, 4),
            "productivity": round(self.productivity, 4),
            "recent_statuses": [h.status for h in self.window],
        }


# ---------------------------------------------------------------------------
# Adaptive interval controller
# ---------------------------------------------------------------------------

def compute_adaptive_interval(
    config: DaemonConfig,
    health: HealthMonitor,
) -> float:
    """Compute the next cycle interval based on health metrics.

    Math: interval I(t+1) = base * (1 - bounded_rate) * (1 + error_penalty)
    clamped to [min_interval, max_interval]. When codegen_boost is active
    and productivity is high, use the accelerated interval instead.

    This ensures the daemon runs fast when it's being productive and slows
    down when it's churning through heuristic loops.
    """
    base = config.interval_seconds
    rate = health.bounded_rate
    errors = health.consecutive_errors

    # Error backoff: exponential slowdown on consecutive errors
    error_penalty = min(2.0 ** errors - 1.0, 10.0) if errors > 0 else 0.0

    # Productivity scaling: faster when producing bounded evidence
    # Math: scale ∈ [0.3, 1.5] → high bounded_rate = fast, low = slow
    scale = 1.5 - 1.2 * rate

    interval = base * scale * (1.0 + error_penalty)

    # Codegen boost override
    if config.codegen_boost and health.productivity > 0.5:
        interval = min(interval, config.codegen_boost_interval)

    return max(config.min_interval, min(config.max_interval, interval))


# ---------------------------------------------------------------------------
# Main daemon
# ---------------------------------------------------------------------------

class AutonomousDaemon:
    """Continuous operation daemon for C_AGI.

    Runs operator cycles on an adaptive interval, monitors health, and
    persists daemon-level telemetry alongside the operator's own state.

    Math: the daemon lifecycle is
        boot → (cycle → observe → adapt → sleep)* → shutdown
    where each cycle is a bounded operator transition that produces
    evidence and follow-up tasks.
    """

    def __init__(self, config: DaemonConfig) -> None:
        self.config = config
        self.health = HealthMonitor(window_size=config.health_window)
        self._shutdown = threading.Event()
        self._cycle_count = 0
        self._start_time: float | None = None
        self._operator: AutonomousOperator | None = None
        self._daemon_log_path: Path | None = None
        self.healer = SelfHealer()

    def _setup_operator(self) -> AutonomousOperator:
        """Initialize the operator and bootstrap if needed."""
        operator = AutonomousOperator(
            self.config.workspace,
            state_root=self.config.state_root,
        )
        # Ensure the ledger has tasks (bootstrap if empty)
        tasks = operator.ledger.load_tasks()
        if not tasks:
            logger.info("No existing tasks — bootstrapping with goal: %s", self.config.goal)
            operator.bootstrap(self.config.goal)
        return operator

    def _setup_logging(self, state_root: Path) -> None:
        """Configure daemon logging to both console and state directory."""
        self._daemon_log_path = state_root / "daemon.log"
        handler = logging.FileHandler(str(self._daemon_log_path), encoding="utf-8")
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        ))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        # Also log to stderr
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(logging.Formatter("%(asctime)s %(levelname)s: %(message)s"))
        logger.addHandler(console)

    def _write_daemon_state(self, status: str, extra: Mapping[str, Any] | None = None) -> None:
        """Write daemon telemetry to state directory."""
        if self._operator is None:
            return
        state = {
            "daemon_status": status,
            "cycle_count": self._cycle_count,
            "uptime_seconds": round(time.time() - (self._start_time or time.time()), 2),
            "health": self.health.summary(),
            "config": self.config.summary(),
            "next_interval": round(compute_adaptive_interval(self.config, self.health), 2),
            "updated_at": utc_now(),
        }
        if extra:
            state.update(extra)
        path = self._operator.state_root / "daemon_state.json"
        path.write_text(canonical_json(state) + "\n", encoding="utf-8")

    def _run_one_cycle(self) -> CycleHealth:
        """Execute one operator cycle and return health metrics.

        Math: each cycle is a bounded transition that maps the operator's
        pending frontier through execute_task into evidence + follow-ups.
        Health is derived from the cycle's evidence profile.
        """
        assert self._operator is not None
        self._cycle_count += 1
        start = time.time()

        try:
            cycle = self._operator.run_cycle(
                max_actions=self.config.max_actions_per_cycle,
            )
            duration = time.time() - start

            # Extract evidence profile from cycle metrics
            action_ids = list(cycle.action_ids)
            actions = self._operator.ledger.load_actions()
            # Get the actions from this cycle
            cycle_action_ids = set(action_ids)
            cycle_actions = [
                a for a in actions
                if str(a.get("action_id", "")) in cycle_action_ids
            ]
            bounded = sum(1 for a in cycle_actions if a.get("status") == "bounded")
            heuristic = sum(1 for a in cycle_actions if a.get("status") in ("heuristic", "failed"))

            if not action_ids:
                status = "empty"
            else:
                status = "ok"

            return CycleHealth(
                cycle_index=self._cycle_count,
                duration_seconds=duration,
                status=status,
                bounded_count=bounded,
                heuristic_count=heuristic,
                new_task_count=len(cycle.new_task_ids),
            )

        except Exception as exc:
            duration = time.time() - start
            logger.error("Cycle %d failed: %s", self._cycle_count, exc)
            return CycleHealth(
                cycle_index=self._cycle_count,
                duration_seconds=duration,
                status="error",
                error=str(exc)[:500],
            )

    def _should_continue(self) -> bool:
        """Check whether the daemon should continue running."""
        if self._shutdown.is_set():
            return False
        if self.config.max_cycles is not None and self._cycle_count >= self.config.max_cycles:
            logger.info("Reached max_cycles=%d, shutting down", self.config.max_cycles)
            return False
        if self.config.max_runtime_seconds is not None:
            elapsed = time.time() - (self._start_time or time.time())
            if elapsed >= self.config.max_runtime_seconds:
                logger.info("Reached max_runtime=%.0fs, shutting down", self.config.max_runtime_seconds)
                return False
        if self.health.consecutive_errors >= self.config.max_consecutive_errors:
            logger.error(
                "Reached %d consecutive errors, halting for safety",
                self.health.consecutive_errors,
            )
            return False
        return True

    def _install_signal_handlers(self) -> None:
        """Install graceful shutdown handlers."""
        def handler(signum: int, frame: Any) -> None:
            logger.info("Received signal %d, initiating graceful shutdown...", signum)
            self._shutdown.set()

        try:
            signal.signal(signal.SIGINT, handler)
            signal.signal(signal.SIGTERM, handler)
        except (OSError, ValueError):
            # Signals may not be available in all contexts
            pass

    def run(self) -> dict[str, Any]:
        """Run the continuous daemon loop.

        Math: the daemon loop is
            while should_continue():
                health = run_one_cycle()
                interval = adapt(health)
                sleep(interval)

        Returns a summary of the daemon's run when it exits.
        """
        self._start_time = time.time()
        self._install_signal_handlers()

        # Initialize operator
        logger.info("Starting C_AGI autonomous daemon")
        logger.info("Config: %s", json.dumps(self.config.summary(), indent=2))
        self._operator = self._setup_operator()
        self._setup_logging(self._operator.state_root)

        logger.info(
            "Daemon initialized — workspace=%s state_root=%s",
            self._operator.workspace,
            self._operator.state_root,
        )
        self._write_daemon_state("running")

        # Main loop
        while self._should_continue():
            # Run cycle
            cycle_health = self._run_one_cycle()
            self.health.record(cycle_health)

            # Self-healing: analyze health and inject remedies
            remedies = self.healer.analyze_and_remedy(self.health.summary())
            if remedies and self._operator:
                for task in remedies:
                    logger.info("Self-healing: injecting remedy task %s", task.task_family)
                    self._operator.ledger.append_task(task)

            # Log cycle result
            if cycle_health.status == "ok":
                logger.info(
                    "Cycle %d: bounded=%d heuristic=%d new_tasks=%d (%.1fs)",
                    cycle_health.cycle_index,
                    cycle_health.bounded_count,
                    cycle_health.heuristic_count,
                    cycle_health.new_task_count,
                    cycle_health.duration_seconds,
                )
            elif cycle_health.status == "empty":
                logger.info("Cycle %d: empty frontier (%.1fs)", cycle_health.cycle_index, cycle_health.duration_seconds)
            else:
                logger.warning(
                    "Cycle %d: ERROR — %s (%.1fs)",
                    cycle_health.cycle_index,
                    cycle_health.error[:100],
                    cycle_health.duration_seconds,
                )

            # Compute adaptive interval and persist state
            interval = compute_adaptive_interval(self.config, self.health)
            self._write_daemon_state("running", {
                "last_cycle": cycle_health.summary(),
                "next_interval": round(interval, 2),
            })

            # Log health summary periodically
            if self._cycle_count % 5 == 0:
                logger.info(
                    "Health: bounded_rate=%.2f productivity=%.2f errors=%d interval=%.1fs",
                    self.health.bounded_rate,
                    self.health.productivity,
                    self.health.consecutive_errors,
                    interval,
                )

            # Sleep (interruptible)
            if self._should_continue():
                self._shutdown.wait(timeout=interval)

        # Shutdown
        elapsed = time.time() - self._start_time
        logger.info(
            "Daemon shutdown after %d cycles in %.1f seconds",
            self._cycle_count,
            elapsed,
        )

        summary = {
            "daemon_status": "stopped",
            "total_cycles": self._cycle_count,
            "uptime_seconds": round(elapsed, 2),
            "health": self.health.summary(),
            "final_operator_status": self._operator.status() if self._operator else {},
            "stopped_at": utc_now(),
        }
        self._write_daemon_state("stopped", summary)
        return summary

    def request_shutdown(self) -> None:
        """Thread-safe shutdown request."""
        self._shutdown.set()


# ---------------------------------------------------------------------------
# Convenience entry points
# ---------------------------------------------------------------------------

def run_daemon(
    workspace: str | Path = ".",
    state_root: str | Path | None = None,
    *,
    interval: float = 45.0,
    max_cycles: int | None = None,
    max_runtime: float | None = None,
    max_actions: int = 6,
    codegen_boost: bool = False,
    goal: str = "Continuous autonomous self-improvement and evidence promotion",
) -> dict[str, Any]:
    """Run the daemon with the given configuration. Blocks until shutdown."""
    config = DaemonConfig(
        workspace=workspace,
        state_root=state_root,
        interval_seconds=interval,
        max_cycles=max_cycles,
        max_runtime_seconds=max_runtime,
        max_actions_per_cycle=max_actions,
        codegen_boost=codegen_boost,
        goal=goal,
    )
    daemon = AutonomousDaemon(config)
    return daemon.run()


__all__ = [
    "AutonomousDaemon",
    "CycleHealth",
    "DaemonConfig",
    "HealthMonitor",
    "compute_adaptive_interval",
    "run_daemon",
]
