"""
vl_observer.py

Interactive observer API for VL_Continuity.

The observer is represented as bytes, passed through Feistel/S3 geometry,
and made queryable at arbitrary timestamps. Interactions branch by replacing
the ground truth q0 with a new coordinate and preserving a reversible stack.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    from .vl_blm import CoordinateResolutionEngine, ResolutionResult
    from .vl_geometry import (
        CHIRAL_LEFT,
        Feistel4,
        Quaternion,
        TemporalDaemon,
        branch_id_from_parts,
        continuity_coordinate,
    )
    from .vl_map import LivingMap
except ImportError:
    from vl_blm import CoordinateResolutionEngine, ResolutionResult
    from vl_geometry import (
        CHIRAL_LEFT,
        Feistel4,
        Quaternion,
        TemporalDaemon,
        branch_id_from_parts,
        continuity_coordinate,
    )
    from vl_map import LivingMap


@dataclass
class ObserverState:
    """Recursive observer state encoded as standard bytes."""

    intention: str
    history: List[str] = field(default_factory=list)
    config: Dict[str, object] = field(default_factory=dict)

    def to_bytes(self) -> bytes:
        """
        Encode observer state deterministically.

        Math: sorted JSON is a canonical byte coordinate for the observer.
        """
        payload = {
            "intention": self.intention,
            "history": list(self.history),
            "config": dict(self.config),
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")

    @classmethod
    def from_bytes(cls, data: bytes) -> "ObserverState":
        """Decode canonical observer bytes back into structured state."""
        row = json.loads(data.decode("utf-8"))
        return cls(
            intention=str(row.get("intention", "")),
            history=[str(v) for v in row.get("history", [])],
            config=dict(row.get("config", {})),
        )


@dataclass
class BranchFrame:
    """Undo frame for reversible observer navigation."""

    branch_id: str
    timestamp: float
    payload: bytes
    coordinate: Tuple[float, float, float, float]


class ObserverClient:
    """
    API wrapper for timestamp scrubbing, branching, and undo.

    The class keeps only a stack of branch frames in memory. The durable part
    is the LivingMap JSONL coordinate record.
    """

    def __init__(
        self,
        engine: CoordinateResolutionEngine,
        state: ObserverState,
        chirality: str = CHIRAL_LEFT,
    ) -> None:
        self.engine = engine
        self.state = state
        self.chirality = chirality
        self.undo_stack: List[BranchFrame] = []
        self.current_branch_id = branch_id_from_parts(state.to_bytes(), chirality)

    @classmethod
    def create_default(
        cls,
        root: str | Path,
        intention: str,
        seed: bytes = b"vl-continuity",
    ) -> "ObserverClient":
        """Create a ready-to-use observer rooted in a VL_Continuity directory."""
        engine = CoordinateResolutionEngine.create_default(root, seed=seed)
        state = ObserverState(intention=intention)
        return cls(engine=engine, state=state)

    def register_current(self, timestamp: float = 0.0) -> str:
        """Persist the current observer bytes as a ground coordinate."""
        record = self.engine.ingest(
            self.state.to_bytes(),
            timestamp=timestamp,
            chirality=self.chirality,
            metadata={"kind": "observer_state"},
        )
        self.current_branch_id = record.branch_id
        return record.ground_id

    def state_at(self, timestamp: float) -> Dict[str, object]:
        """
        Scrub to an arbitrary timestamp.

        Math: the daemon computes q_t by cos(t*theta)+u*sin(t*theta), so
        scrubbing does not replay prior timestamps.
        """
        payload = self.state.to_bytes()
        result = self.engine.resolve(payload, timestamp=timestamp, chirality=self.chirality)
        return {
            "timestamp": timestamp,
            "branch_id": result.branch_id,
            "coordinate": result.coordinate,
            "nearest_ground": result.nearest_ground,
            "nearest_distance": result.nearest_distance,
            "decoded_ground_bytes": None
            if result.decoded_ground_bytes is None
            else result.decoded_ground_bytes.decode("utf-8", errors="replace"),
            "orbit_key": result.orbit_key,
        }

    def branch(self, timestamp: float, edited_bytes: bytes) -> Dict[str, object]:
        """
        Branch the geodesic after user interaction.

        Math:
            q_delta = q_edited * inverse(q_current)
            q_delta = cos(theta) + u*sin(theta)
        The recovered (u, theta) becomes the new daemon rotor.
        """
        old_payload = self.state.to_bytes()
        old_daemon = TemporalDaemon.from_seed(old_payload, chirality=self.chirality)
        current_q = continuity_coordinate(old_payload, timestamp, self.engine.feistel, old_daemon, self.chirality)
        edited_q = self.engine.feistel.orientation_for_bytes(edited_bytes)
        q_delta = (edited_q * current_q.inverse()).normalized()
        axis, theta = q_delta.axis_angle()
        new_daemon = TemporalDaemon(q0=edited_q, axis=axis, theta=max(theta, 1.0e-6), chirality=self.chirality)
        new_branch = branch_id_from_parts(edited_bytes, timestamp, edited_q.as_tuple())
        record = self.engine.living_map.register_ground(
            payload=edited_bytes,
            feistel=self.engine.feistel,
            daemon=new_daemon,
            timestamp=0.0,
            branch_id=new_branch,
            chirality=self.chirality,
            metadata={"kind": "observer_branch", "parent_branch": self.current_branch_id},
        )
        self.undo_stack.append(
            BranchFrame(
                branch_id=self.current_branch_id,
                timestamp=timestamp,
                payload=old_payload,
                coordinate=current_q.as_tuple(),
            )
        )
        self.current_branch_id = new_branch
        try:
            self.state = ObserverState.from_bytes(edited_bytes)
        except Exception:
            self.state.history.append(edited_bytes.decode("utf-8", errors="replace"))
        return {
            "branch_id": new_branch,
            "ground_id": record.ground_id,
            "tangent_axis": axis,
            "tangent_theta": theta,
        }

    def undo(self) -> Optional[Dict[str, object]]:
        """
        Walk backward to the previous branch frame.

        Math: undo uses the stored inverse direction by returning the previous
        q frame; enantiomorphic retrieval remains available through the engine.
        """
        if not self.undo_stack:
            return None
        frame = self.undo_stack.pop()
        self.current_branch_id = frame.branch_id
        self.state = ObserverState.from_bytes(frame.payload)
        return {
            "branch_id": frame.branch_id,
            "timestamp": frame.timestamp,
            "coordinate": frame.coordinate,
        }


def _demo(root: Path, text: str, timestamp: float) -> Dict[str, object]:
    engine = CoordinateResolutionEngine.create_default(root)
    observer = ObserverClient(engine, ObserverState(intention=text))
    ground_id = observer.register_current(timestamp=0.0)
    at_t = observer.state_at(timestamp)
    return {"ground_id": ground_id, "state_at": at_t}


def main() -> None:
    parser = argparse.ArgumentParser(description="VL_Continuity observer client")
    parser.add_argument("command", choices=["demo", "resolve"], help="observer command")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent), help="VL_Continuity root")
    parser.add_argument("--text", default="persist observer continuity", help="observer text")
    parser.add_argument("--timestamp", type=float, default=1.0, help="timestamp to scrub")
    args = parser.parse_args()

    root = Path(args.root)
    if args.command == "demo":
        print(json.dumps(_demo(root, args.text, args.timestamp), indent=2, sort_keys=True))
    elif args.command == "resolve":
        engine = CoordinateResolutionEngine.create_default(root)
        result: ResolutionResult = engine.resolve(args.text, timestamp=args.timestamp)
        print(json.dumps(result.summary(), indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
