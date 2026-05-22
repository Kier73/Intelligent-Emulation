"""Locate Intelligent Emulation workspace root from the RAI install path."""

from __future__ import annotations

from pathlib import Path


def intelligent_emulation_root() -> Path:
    # RAI/rai/<module>.py -> parents[2] == repo root containing A_Infra/
    return Path(__file__).resolve().parents[2]


def a_infra_path() -> Path:
    return intelligent_emulation_root() / "A_Infra"


def eight_bit_predict_path() -> Path:
    return intelligent_emulation_root() / "8bit Predict"
