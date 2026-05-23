"""Replay and verify a VL_Continuity Living Map ground."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

try:
    from .vl_geometry import Feistel4
    from .vl_map import LivingMap, verify_ground_record
except ImportError:
    from vl_geometry import Feistel4
    from vl_map import LivingMap, verify_ground_record


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay a VL_Continuity ground receipt")
    parser.add_argument("--ground-id", required=True, help="ground id to replay")
    parser.add_argument("--map", default=str(Path(__file__).resolve().parent / "data" / "living_map.jsonl"))
    parser.add_argument("--seed", default="vl-continuity", help="Feistel seed used for byte replay")
    args = parser.parse_args()

    living_map = LivingMap(args.map)
    record = living_map.by_ground_id(args.ground_id)
    if record is None:
        raise SystemExit(f"Ground not found: {args.ground_id}")
    feistel = Feistel4.from_seed(args.seed.encode("utf-8"))
    report = verify_ground_record(record, feistel=feistel)
    # Math: replay_ok means geodesic distance between stored and recomputed
    # S3 coordinates is below the numerical tolerance in verify_ground_record.
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
