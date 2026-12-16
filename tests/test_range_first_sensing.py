from __future__ import annotations

from dataclasses import replace

import pytest

from intelligent_emulation.range_first_sensing import (
    RangeFirstSensingPlanner,
    RangePlanningError,
    RangeStreamLayout,
    TilePoint,
    TileRect,
)


def stage38_layout() -> RangeStreamLayout:
    return RangeStreamLayout(
        frame_count=8,
        tile_rows=8,
        tile_columns=8,
        tile_bytes=4096,
        frame_stride=262144,
        base_offset=4096,
        stream_bytes=2101248,
    )


def test_stage38_full_raster_baseline_matches_stream_layout() -> None:
    planner = RangeFirstSensingPlanner(stage38_layout())
    plan = planner.plan_full((0, 1, 2, 3))
    assert plan.total_tile_count == 256
    assert plan.requested_tile_count == 256
    assert plan.total_bytes == 1_048_576
    assert plan.requested_bytes == 1_048_576
    assert plan.byte_reduction_ppm == 0
    assert plan.request_count == 4
    assert plan.verify(stage38_layout())


def test_stage38_current_view_reduces_bytes_by_87_5_percent() -> None:
    planner = RangeFirstSensingPlanner(stage38_layout())
    regions = {
        frame: (TileRect(2, 4, 2, 6),)
        for frame in range(4)
    }
    plan = planner.plan_regions(regions, intention_id="CURRENT_VIEW")
    assert plan.requested_tile_count == 32
    assert plan.requested_bytes == 131_072
    assert plan.byte_reduction_ppm == 875_000
    assert plan.tile_reduction_ppm == 875_000
    assert plan.request_count == 8
    assert plan.request_coalescing_ppm == 750_000
    assert plan.ranges[0].start == 4096 + 18 * 4096
    assert plan.ranges[0].length == 4 * 4096
    assert plan.verify(stage38_layout())


def test_stage38_presence_reveal_reduces_bytes_by_43_75_percent() -> None:
    planner = RangeFirstSensingPlanner(stage38_layout())
    regions = {
        frame: (TileRect(1, 7, 1, 7),)
        for frame in range(4)
    }
    plan = planner.plan_regions(regions, intention_id="PRESENCE_REVEAL")
    assert plan.requested_tile_count == 144
    assert plan.requested_bytes == 589_824
    assert plan.byte_reduction_ppm == 437_500
    assert plan.verify(stage38_layout())


def test_stage38_trajectory_and_residual_rois_match_expected_tile_budgets() -> None:
    planner = RangeFirstSensingPlanner(stage38_layout())
    trajectory = {
        frame: (TilePoint(2, 2), TilePoint(5, 5))
        for frame in range(4)
    }
    trajectory_plan = planner.plan_trajectory(trajectory)
    assert trajectory_plan.requested_tile_count == 64
    assert trajectory_plan.requested_bytes == 262_144
    assert trajectory_plan.byte_reduction_ppm == 750_000

    residual = {
        frame: tuple(TilePoint(row, column) for row in (2, 3) for column in (2, 3, 4, 5))
        for frame in range(4)
    }
    residual_plan = planner.plan_residual(residual)
    assert residual_plan.requested_tile_count == 32
    assert residual_plan.requested_bytes == 131_072
    assert residual_plan.byte_reduction_ppm == 875_000
    assert residual_plan.verify(stage38_layout())


def test_range_coalescing_is_optional_and_never_crosses_frame_boundaries() -> None:
    layout = stage38_layout()
    regions = {frame: (TileRect(2, 4, 2, 6),) for frame in range(4)}
    coalesced = RangeFirstSensingPlanner(layout, coalesce_adjacent=True).plan_regions(
        regions, intention_id="CURRENT_VIEW"
    )
    uncoalesced = RangeFirstSensingPlanner(layout, coalesce_adjacent=False).plan_regions(
        regions, intention_id="CURRENT_VIEW"
    )
    assert coalesced.request_count == 8
    assert uncoalesced.request_count == 32
    assert all(item.frame == frame for frame in range(4) for item in coalesced.ranges if item.frame == frame)
    assert all(
        left.frame == right.frame
        for left, right in zip(coalesced.ranges, coalesced.ranges[1:])
        if left.end_exclusive == right.start
    )


def test_region_union_and_halo_are_exact() -> None:
    planner = RangeFirstSensingPlanner(stage38_layout())
    plan = planner.plan_regions(
        {0: (TileRect(2, 3, 2, 3), TileRect(4, 5, 4, 5))},
        intention_id="PRESENCE_REVEAL",
        halo_tiles=1,
    )
    # Two 3x3 halos overlap at no tile; exact union is 18.
    assert plan.requested_tile_count == 18
    assert plan.total_tile_count == 64
    assert plan.verify(stage38_layout())


def test_plan_verifier_detects_range_or_coverage_tampering() -> None:
    layout = stage38_layout()
    plan = RangeFirstSensingPlanner(layout).plan_regions(
        {0: (TileRect(0, 2, 0, 2),)},
        intention_id="CURRENT_VIEW",
    )
    assert plan.verify(layout)
    tampered = replace(plan, requested_bytes=plan.requested_bytes + 4096)
    assert not tampered.verify(layout)
    tampered = replace(plan, coverage_digest="0" * 64)
    assert not tampered.verify(layout)


def test_layout_and_intention_inputs_fail_closed() -> None:
    with pytest.raises(RangePlanningError, match="frame_stride"):
        RangeStreamLayout(2, 8, 8, 4096, frame_stride=100)
    with pytest.raises(RangePlanningError, match="stream_bytes"):
        RangeStreamLayout(2, 8, 8, 4096, stream_bytes=100)
    planner = RangeFirstSensingPlanner(stage38_layout())
    with pytest.raises(RangePlanningError, match="unique"):
        planner.plan_full((0, 0))
    with pytest.raises(RangePlanningError, match="outside"):
        planner.plan_regions({8: (TileRect(0, 1, 0, 1),)}, intention_id="CURRENT_VIEW")
    with pytest.raises(RangePlanningError, match="rectangle"):
        planner.plan_regions({0: (TileRect(-1, 1, 0, 1),)}, intention_id="CURRENT_VIEW")
    with pytest.raises(RangePlanningError, match="at least one region"):
        planner.plan_regions({0: ()}, intention_id="CURRENT_VIEW")
    with pytest.raises(RangePlanningError, match="non-negative"):
        planner.plan_regions({0: (TileRect(0, 1, 0, 1),)}, intention_id="CURRENT_VIEW", halo_tiles=-1)
