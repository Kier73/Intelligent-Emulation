"""Mutation Engine — adaptive strategy adjustment.

Math: mutation is a gradient-free optimization over strategy parameters:

    strategy_(t+1) = mutate(strategy_t, state_t)

When no external value signal arrives within an interval, the mutation
engine adjusts:
    - price (lower toward minimum viable)
    - target class (shift to adjacent surface types)
    - preview depth (reveal more to reduce buyer friction)
    - channel priority (try different publication surfaces)

This is not desire or intelligence. It is adaptive persistence.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any


@dataclass
class StrategyState:
    """Current strategy parameters for the organism."""
    current_price: str = "1.00"
    target_class: str = "csv"
    preview_depth: int = 3  # Number of sample rows to show
    channel_priority: list[str] = field(default_factory=lambda: [
        "github_pages", "feed_json", "agent_card",
    ])
    mutation_count: int = 0
    price_floor: str = "0.10"
    price_ceiling: str = "10.00"


PRICE_DECAY = 0.8  # Multiply price by this on each mutation
PRICE_FLOOR = 0.10
TARGET_CLASSES = ["csv", "json", "api_docs", "repo_script", "html_table", "open_data_portal"]
CHANNELS = ["github_pages", "feed_json", "agent_card", "hf_space", "nostr", "activity_pub"]


class MutationEngine:
    """Strategy mutation engine.

    Math: the mutation function M: (Strategy × State) → Strategy
    applies one or more of the following transformations:

    1. Price decay: p' = max(p × decay, floor)
    2. Target rotation: class' = next(class, TARGET_CLASSES)
    3. Preview expansion: depth' = min(depth + 1, max_depth)
    4. Channel rotation: priority' = rotate(priority)
    """

    def __init__(self, *, seed: int | None = None) -> None:
        self.rng = random.Random(seed)

    def mutate(self, strategy: StrategyState, state: Any = None) -> StrategyState:
        """Apply one mutation cycle.

        Math: mutation selects one or more adjustments based on
        the current strategy state and cycle count.
        """
        new = StrategyState(
            current_price=strategy.current_price,
            target_class=strategy.target_class,
            preview_depth=strategy.preview_depth,
            channel_priority=list(strategy.channel_priority),
            mutation_count=strategy.mutation_count + 1,
            price_floor=strategy.price_floor,
            price_ceiling=strategy.price_ceiling,
        )

        # Always decay price toward floor
        current = float(new.current_price)
        floor = float(new.price_floor)
        new_price = max(current * PRICE_DECAY, floor)
        new.current_price = f"{new_price:.2f}"

        # Rotate target class every 3 mutations
        if new.mutation_count % 3 == 0:
            current_idx = TARGET_CLASSES.index(new.target_class) if new.target_class in TARGET_CLASSES else 0
            new.target_class = TARGET_CLASSES[(current_idx + 1) % len(TARGET_CLASSES)]

        # Expand preview depth every 2 mutations
        if new.mutation_count % 2 == 0:
            new.preview_depth = min(new.preview_depth + 1, 10)

        # Rotate channel priority every 4 mutations
        if new.mutation_count % 4 == 0 and new.channel_priority:
            new.channel_priority = new.channel_priority[1:] + [new.channel_priority[0]]

        return new

    def reset_on_success(self, strategy: StrategyState) -> StrategyState:
        """Reset strategy after successful metabolic closure.

        Math: on success, reinforce the current parameters and
        increase price slightly (the successful pattern is validated).
        """
        current = float(strategy.current_price)
        boosted = min(current * 1.5, float(strategy.price_ceiling))

        return StrategyState(
            current_price=f"{boosted:.2f}",
            target_class=strategy.target_class,
            preview_depth=strategy.preview_depth,
            channel_priority=list(strategy.channel_priority),
            mutation_count=0,
            price_floor=strategy.price_floor,
            price_ceiling=strategy.price_ceiling,
        )
