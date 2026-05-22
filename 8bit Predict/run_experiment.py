"""
run_experiment.py — CLI entry point for the 8-bit emulation ground experiment.

Usage:
    python run_experiment.py
    python run_experiment.py --program fibonacci --train 100
    python run_experiment.py --program linear --train 50 --predict 1,5,10,25,50,100
    python run_experiment.py --all
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from experiment import ExperimentConfig, run_experiment, print_report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="8-Bit Emulation Ground: VL Manifold Prediction Experiment"
    )
    parser.add_argument(
        "--program", default="linear",
        choices=["linear", "fibonacci", "scatter"],
        help="Test program to run (default: linear)",
    )
    parser.add_argument(
        "--train", type=int, default=100,
        help="Number of instruction snapshots for training (default: 100)",
    )
    parser.add_argument(
        "--predict", type=str, default="1,5,10,25,50",
        help="Comma-separated prediction offsets beyond training (default: 1,5,10,25,50)",
    )
    parser.add_argument(
        "--step", type=int, default=3,
        help="Step value for linear counter (default: 3)",
    )
    parser.add_argument(
        "--iterations", type=int, default=200,
        help="Total program iterations (must exceed train+max_predict, default: 200)",
    )
    parser.add_argument(
        "--all", action="store_true",
        help="Run all three programs",
    )
    parser.add_argument(
        "--data-dir", type=str, default="",
        help="Data directory for output (default: ./data/<program>)",
    )
    args = parser.parse_args()

    predict_offsets = [int(x.strip()) for x in args.predict.split(",")]

    if args.all:
        programs = ["linear", "fibonacci", "scatter"]
    else:
        programs = [args.program]

    for prog in programs:
        data_dir = args.data_dir or str(Path(__file__).parent / "data" / prog)
        config = ExperimentConfig(
            program_name=prog,
            train_instructions=args.train,
            predict_offsets=predict_offsets,
            step_val=args.step,
            iterations=args.iterations,
            data_dir=data_dir,
        )

        print(f"\n>>> Running experiment: {prog}")
        report = run_experiment(config)
        print_report(report)


if __name__ == "__main__":
    main()
