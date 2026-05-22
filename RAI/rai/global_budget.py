"""Global scarcity-style budgets for evolution cycles (bytes, URLs, extensions)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class EvolutionBudget:
    max_external_bytes_per_cycle: int = 2_000_000
    max_external_urls_per_cycle: int = 8
    max_registry_extensions_per_cycle: int = 2


def load_evolution_budget() -> EvolutionBudget:
    def _i(name: str, default: int) -> int:
        raw = os.environ.get(name, "")
        try:
            v = int(str(raw).strip())
            return v if v >= 0 else default
        except ValueError:
            return default

    return EvolutionBudget(
        max_external_bytes_per_cycle=_i("RAI_BUDGET_EXTERNAL_BYTES", 2_000_000),
        max_external_urls_per_cycle=_i("RAI_BUDGET_EXTERNAL_URLS", 8),
        max_registry_extensions_per_cycle=_i("RAI_BUDGET_REGISTRY_EXT", 2),
    )
