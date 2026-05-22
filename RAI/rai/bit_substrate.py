"""Discover sibling multi-width predictor trees under Intelligent Emulation."""

from __future__ import annotations

from rai.workspace import intelligent_emulation_root

PREDICT_DIRS = ("8bit Predict", "16bit Predict", "32bit Predict", "64bit Predict", "General Bit Predict")


def predict_substrate_status() -> dict[str, bool]:
    root = intelligent_emulation_root()
    return {name: (root / name).is_dir() for name in PREDICT_DIRS}
