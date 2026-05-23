"""Tests for the continuous operation daemon."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from c_agi.daemon import (
    AutonomousDaemon,
    CycleHealth,
    DaemonConfig,
    HealthMonitor,
    compute_adaptive_interval,
    run_daemon,
)


# ---------------------------------------------------------------------------
# HealthMonitor tests
# ---------------------------------------------------------------------------

def test_health_monitor_tracks_bounded_rate() -> None:
    monitor = HealthMonitor(window_size=5)
    monitor.record(CycleHealth(1, 1.0, "ok", bounded_count=3, heuristic_count=1))
    monitor.record(CycleHealth(2, 1.0, "ok", bounded_count=1, heuristic_count=3))
    # Math: rate = (3+1) / (3+1+1+3) = 4/8 = 0.5
    assert abs(monitor.bounded_rate - 0.5) < 0.01


def test_health_monitor_consecutive_errors() -> None:
    monitor = HealthMonitor(window_size=5)
    monitor.record(CycleHealth(1, 1.0, "ok"))
    monitor.record(CycleHealth(2, 1.0, "error", error="fail"))
    monitor.record(CycleHealth(3, 1.0, "error", error="fail"))
    assert monitor.consecutive_errors == 2


def test_health_monitor_consecutive_errors_resets_on_ok() -> None:
    monitor = HealthMonitor(window_size=5)
    monitor.record(CycleHealth(1, 1.0, "error", error="fail"))
    monitor.record(CycleHealth(2, 1.0, "ok"))
    assert monitor.consecutive_errors == 0


def test_health_monitor_empty_is_safe() -> None:
    monitor = HealthMonitor(window_size=5)
    assert monitor.bounded_rate == 0.0
    assert monitor.productivity == 0.0
    assert monitor.consecutive_errors == 0


# ---------------------------------------------------------------------------
# Adaptive interval tests
# ---------------------------------------------------------------------------

def test_adaptive_interval_increases_on_errors() -> None:
    config = DaemonConfig(interval_seconds=30.0)
    monitor = HealthMonitor(window_size=5)
    monitor.record(CycleHealth(1, 1.0, "error", error="fail"))
    monitor.record(CycleHealth(2, 1.0, "error", error="fail"))
    interval = compute_adaptive_interval(config, monitor)
    # Math: error_penalty = 2^2 - 1 = 3, so interval >> base
    assert interval > config.interval_seconds


def test_adaptive_interval_decreases_on_high_bounded_rate() -> None:
    config = DaemonConfig(interval_seconds=60.0)
    monitor = HealthMonitor(window_size=5)
    for i in range(5):
        monitor.record(CycleHealth(i, 1.0, "ok", bounded_count=4, heuristic_count=0))
    interval = compute_adaptive_interval(config, monitor)
    # Math: bounded_rate=1.0, scale=0.3, interval = 60*0.3 = 18
    assert interval < config.interval_seconds


def test_adaptive_interval_clamped_to_bounds() -> None:
    config = DaemonConfig(interval_seconds=5.0, min_interval=10.0, max_interval=300.0)
    monitor = HealthMonitor(window_size=5)
    for i in range(5):
        monitor.record(CycleHealth(i, 1.0, "ok", bounded_count=10, heuristic_count=0))
    interval = compute_adaptive_interval(config, monitor)
    assert interval >= config.min_interval
    assert interval <= config.max_interval


# ---------------------------------------------------------------------------
# Daemon end-to-end tests
# ---------------------------------------------------------------------------

def test_daemon_runs_bounded_cycles(tmp_path: Path) -> None:
    """Math: the daemon should execute exactly max_cycles cycles and stop."""
    config = DaemonConfig(
        workspace=str(tmp_path / "workspace"),
        state_root=str(tmp_path / "state"),
        interval_seconds=0.1,
        min_interval=0.05,
        max_cycles=3,
        max_actions_per_cycle=2,
        goal="Test daemon bounded cycle count",
    )
    (tmp_path / "workspace").mkdir()

    daemon = AutonomousDaemon(config)
    summary = daemon.run()

    assert summary["total_cycles"] == 3
    assert summary["daemon_status"] == "stopped"


def test_daemon_stops_on_runtime_limit(tmp_path: Path) -> None:
    """Math: the daemon should stop when max_runtime_seconds is exceeded."""
    config = DaemonConfig(
        workspace=str(tmp_path / "workspace"),
        state_root=str(tmp_path / "state"),
        interval_seconds=0.1,
        min_interval=0.05,
        max_runtime_seconds=1.0,
        max_actions_per_cycle=2,
        goal="Test daemon runtime limit",
    )
    (tmp_path / "workspace").mkdir()

    daemon = AutonomousDaemon(config)
    start = time.time()
    summary = daemon.run()
    elapsed = time.time() - start

    assert summary["daemon_status"] == "stopped"
    assert elapsed < 5.0  # Should stop well within 5 seconds


def test_daemon_writes_state_file(tmp_path: Path) -> None:
    """Math: the daemon should persist its state to daemon_state.json."""
    config = DaemonConfig(
        workspace=str(tmp_path / "workspace"),
        state_root=str(tmp_path / "state"),
        interval_seconds=0.1,
        min_interval=0.05,
        max_cycles=1,
        max_actions_per_cycle=2,
        goal="Test daemon state persistence",
    )
    (tmp_path / "workspace").mkdir()

    daemon = AutonomousDaemon(config)
    daemon.run()

    state_file = tmp_path / "state" / "daemon_state.json"
    assert state_file.exists()


def test_daemon_graceful_shutdown(tmp_path: Path) -> None:
    """Math: calling request_shutdown() should stop the daemon cleanly."""
    config = DaemonConfig(
        workspace=str(tmp_path / "workspace"),
        state_root=str(tmp_path / "state"),
        interval_seconds=1.0,
        min_interval=0.1,
        max_cycles=100,  # would take forever without shutdown
        max_actions_per_cycle=1,
        goal="Test graceful shutdown",
    )
    (tmp_path / "workspace").mkdir()

    daemon = AutonomousDaemon(config)
    result: dict = {}

    def run_in_thread() -> None:
        result["summary"] = daemon.run()

    thread = threading.Thread(target=run_in_thread)
    thread.start()

    # Let it run for a moment, then request shutdown
    time.sleep(0.5)
    daemon.request_shutdown()
    thread.join(timeout=5.0)

    assert not thread.is_alive(), "Daemon did not shut down within 5 seconds"
    assert result.get("summary", {}).get("daemon_status") == "stopped"


def test_daemon_codegen_boost_mode(tmp_path: Path) -> None:
    """Math: codegen_boost should result in shorter intervals when productive."""
    config = DaemonConfig(
        interval_seconds=60.0,
        min_interval=2.0,
        codegen_boost=True,
        codegen_boost_interval=5.0,
    )
    monitor = HealthMonitor(window_size=5)
    # Simulate high productivity
    for i in range(5):
        monitor.record(CycleHealth(
            i, 1.0, "ok",
            bounded_count=4,
            heuristic_count=0,
            new_task_count=3,
        ))
    interval = compute_adaptive_interval(config, monitor)
    assert interval <= config.codegen_boost_interval
