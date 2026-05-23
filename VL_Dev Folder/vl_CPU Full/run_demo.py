#!/usr/bin/env python3
from __future__ import annotations

"""Run the standalone VL CPU demo suite."""

import argparse
import json
from typing import Sequence

from vl_cpu_full import demo_report


def build_parser() -> argparse.ArgumentParser:
    # Math: the parser maps one CLI option tuple into one finite demo
    # configuration for the report generator.
    parser = argparse.ArgumentParser(description="Run the VL_CPU Full 256-bit demo suite")
    parser.add_argument("--pretty", action="store_true", help="pretty-print JSON output")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    # Math: main evaluates one deterministic demo report and serializes it as
    # canonical or indented JSON without mutating the report contents.
    args = build_parser().parse_args(argv)
    report = demo_report()
    if args.pretty:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
