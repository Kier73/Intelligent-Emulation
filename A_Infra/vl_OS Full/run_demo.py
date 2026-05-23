#!/usr/bin/env python3
from __future__ import annotations

"""Run the standalone VL OS demo suite."""

import argparse
import json
import sys
import os
from typing import Sequence

# Ensure vl_cpu_full is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "vl_CPU Full"))

from vl_os_full import demo_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the VL_OS Full system emulation proof suite")
    parser.add_argument("--pretty", action="store_true", help="pretty-print JSON output")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = demo_report()
    if args.pretty:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
