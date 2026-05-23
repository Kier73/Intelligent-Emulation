"""Command-line entry point for the C_AGI operator."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping
from typing import Sequence

from .operator import AutonomousOperator
from .types import TaskNode, canonical_json


def _json_mapping(text: str) -> Mapping[str, Any]:
    # Math: CLI JSON payloads are partial maps from bytes to task payloads;
    # malformed or non-object inputs are rejected by argparse.
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc
    if not isinstance(raw, Mapping):
        raise argparse.ArgumentTypeError("payload JSON must be an object")
    return raw


def build_parser() -> argparse.ArgumentParser:
    # Math: CLI arguments parameterize one finite operator transition or a
    # bounded sequence of transitions.
    parser = argparse.ArgumentParser(description="C_AGI Virtual Layer autonomous operator")
    parser.add_argument("--workspace", default=str(Path.cwd()))
    parser.add_argument("--state-root", default=None)
    sub = parser.add_subparsers(dest="command", required=True)

    bootstrap = sub.add_parser("bootstrap")
    bootstrap.add_argument("--goal", required=True)

    cycle = sub.add_parser("cycle")
    cycle.add_argument("--max-actions", type=int, default=4)

    run = sub.add_parser("run")
    run.add_argument("--goal", required=True)
    run.add_argument("--cycles", type=int, default=1)
    run.add_argument("--max-actions", type=int, default=4)

    subagent = sub.add_parser("subagent")
    subagent.add_argument("--mode", choices=("analyze", "propose", "patch"), default="analyze")
    subagent.add_argument("--objective", required=True)
    subagent.add_argument("--task-family", default=None)
    subagent.add_argument("--module", default="")
    subagent.add_argument("--files", nargs="*", default=())
    subagent.add_argument("--payload-json", type=_json_mapping, default={})
    subagent.add_argument("--allow-mutation", action="store_true")
    subagent.add_argument("--max-actions", type=int, default=1)
    subagent.add_argument("--json", action="store_true")

    sub.add_parser("status")

    daemon = sub.add_parser("daemon")
    daemon.add_argument("--interval", type=float, default=45.0,
                        help="Base inter-cycle interval in seconds (default: 45)")
    daemon.add_argument("--max-cycles", type=int, default=None,
                        help="Stop after N cycles (default: infinite)")
    daemon.add_argument("--max-runtime", type=float, default=None,
                        help="Stop after N seconds (default: infinite)")
    daemon.add_argument("--max-actions", type=int, default=6,
                        help="Max actions per cycle (default: 6)")
    daemon.add_argument("--codegen-boost", action="store_true",
                        help="Accelerate cycle cadence when codegen is productive")
    daemon.add_argument("--goal", default="Continuous autonomous self-improvement and evidence promotion",
                        help="Goal for bootstrapping if no tasks exist")

    return parser


def _subagent_task(args: argparse.Namespace) -> TaskNode:
    # Math: subagent mode restricts a free-form objective to a small task-family
    # basis. Patch mutation requires an explicit flag before patch_job is legal.
    payload = dict(args.payload_json or {})
    if args.files:
        payload["files"] = list(args.files)
    if args.module:
        payload["module"] = str(args.module)
    payload["subagent_mode"] = str(args.mode)
    payload["max_actions"] = int(args.max_actions)
    if args.mode == "analyze":
        family = str(args.task_family or "agent_surface")
        evidence = "bounded"
    elif args.mode == "propose":
        family = str(args.task_family or "code_synthesis")
        evidence = "bounded"
    else:
        if not bool(args.allow_mutation):
            family = "note"
            payload["mutation_refused"] = True
            payload["reason"] = "patch mode requires --allow-mutation"
            evidence = "heuristic"
        else:
            family = str(args.task_family or "patch_job")
            payload["allow_mutation"] = True
            evidence = "bounded"
    return TaskNode(
        objective=str(args.objective),
        task_family=family,
        priority=1.35,
        evidence_target=evidence,
        payload=payload,
    )


def main(argv: Sequence[str] | None = None) -> int:
    # Math: main maps parsed arguments into bootstrap/cycle/status operations
    # and prints one canonical projection for the requested transition.
    parser = build_parser()
    args = parser.parse_args(argv)
    operator = AutonomousOperator(args.workspace, state_root=args.state_root)

    if args.command == "bootstrap":
        tasks = operator.bootstrap(args.goal)
        print(operator.export_status_json())
        return 0
    if args.command == "cycle":
        operator.run_cycle(max_actions=args.max_actions)
        print(operator.export_status_json())
        return 0
    if args.command == "run":
        operator.bootstrap(args.goal)
        for _ in range(max(0, int(args.cycles))):
            operator.run_cycle(max_actions=args.max_actions)
        print(operator.export_status_json())
        return 0
    if args.command == "subagent":
        task = _subagent_task(args)
        action, followups, cycle = operator.run_scoped_task(task)
        mutation_performed = bool(action.kind == "patch_job" and action.metrics.get("file_success_count", 0))
        response = {
            "request_id": str(task.task_id),
            "status": action.status,
            "mode": args.mode,
            "task_family": task.task_family,
            "action": action.summary(),
            "followups": [item.summary() for item in followups],
            "cycle": cycle.summary(),
            "artifacts": action.output,
            "recommended_next": [item.objective for item in followups[:3]],
            "mutation_performed": mutation_performed,
        }
        print(canonical_json(response) if args.json else json.dumps(response, indent=2, ensure_ascii=False))
        return 0
    if args.command == "status":
        print(operator.export_status_json())
        return 0
    if args.command == "daemon":
        from .daemon import run_daemon
        summary = run_daemon(
            workspace=args.workspace,
            state_root=args.state_root,
            interval=args.interval,
            max_cycles=args.max_cycles,
            max_runtime=args.max_runtime,
            max_actions=args.max_actions,
            codegen_boost=args.codegen_boost,
            goal=args.goal,
        )
        print(canonical_json(summary))
        return 0
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
