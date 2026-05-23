"""Small smoke demo for VL_Continuity."""

from pathlib import Path

from vl_blm import CoordinateResolutionEngine
from vl_observer import ObserverClient, ObserverState


def main() -> None:
    root = Path(__file__).resolve().parent
    engine = CoordinateResolutionEngine.create_default(root)
    observer = ObserverClient(engine, ObserverState("persist byte-language continuity"))
    ground_id = observer.register_current(timestamp=0.0)
    state = observer.state_at(12.5)
    resolution = engine.resolve("persist byte-language continuity", timestamp=12.5)
    print("VL_Continuity demo")
    print(f"ground_id: {ground_id}")
    print(f"branch_id: {state['branch_id']}")
    print(f"orbit_key: {state['orbit_key']}")
    print(f"nearest_ground: {resolution.nearest_ground}")
    print(f"dense_memory_digest: {engine.dense_memory.digest()}")


if __name__ == "__main__":
    main()
