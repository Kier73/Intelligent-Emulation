"""Range-first adaptive sensing planner for remote, tile-addressable streams.

The planner produces exact byte ranges only. It never fetches or retains source
bytes; a transport such as FileVisor remains responsible for HTTPS policy,
revision pinning, response validation and observation receipts.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Mapping, Sequence

from .kernel import canonical_bytes


class RangePlanningError(ValueError):
    """Invalid frame layout, intention region, or range plan."""


@dataclass(frozen=True, slots=True)
class RangeStreamLayout:
    frame_count: int
    tile_rows: int
    tile_columns: int
    tile_bytes: int
    frame_stride: int | None = None
    base_offset: int = 0
    stream_bytes: int | None = None

    def __post_init__(self) -> None:
        for value, label in (
            (self.frame_count, "frame_count"),
            (self.tile_rows, "tile_rows"),
            (self.tile_columns, "tile_columns"),
            (self.tile_bytes, "tile_bytes"),
        ):
            if type(value) is not int or value <= 0:
                raise RangePlanningError(f"{label} must be a positive integer")
        if type(self.base_offset) is not int or self.base_offset < 0:
            raise RangePlanningError("base_offset must be a non-negative integer")
        frame_bytes = self.frame_bytes
        stride = frame_bytes if self.frame_stride is None else self.frame_stride
        if type(stride) is not int or stride < frame_bytes:
            raise RangePlanningError("frame_stride must be an integer at least frame_bytes")
        object.__setattr__(self, "frame_stride", stride)
        minimum_stream_bytes = self.base_offset + self.frame_count * stride
        if self.stream_bytes is not None:
            if type(self.stream_bytes) is not int or self.stream_bytes < minimum_stream_bytes:
                raise RangePlanningError("stream_bytes is shorter than the declared frame layout")

    @property
    def tiles_per_frame(self) -> int:
        return self.tile_rows * self.tile_columns

    @property
    def frame_bytes(self) -> int:
        return self.tiles_per_frame * self.tile_bytes

    @property
    def total_stream_bytes(self) -> int:
        return self.stream_bytes if self.stream_bytes is not None else self.base_offset + self.frame_count * int(self.frame_stride)

    def tile_index(self, row: int, column: int) -> int:
        if type(row) is not int or type(column) is not int:
            raise RangePlanningError("tile coordinates must be integers")
        if not 0 <= row < self.tile_rows or not 0 <= column < self.tile_columns:
            raise RangePlanningError("tile coordinate is outside the frame grid")
        return row * self.tile_columns + column

    def tile_offset(self, frame: int, tile_index: int) -> int:
        if type(frame) is not int or not 0 <= frame < self.frame_count:
            raise RangePlanningError("frame index is outside the stream")
        if type(tile_index) is not int or not 0 <= tile_index < self.tiles_per_frame:
            raise RangePlanningError("tile index is outside the frame")
        return self.base_offset + frame * int(self.frame_stride) + tile_index * self.tile_bytes


@dataclass(frozen=True, slots=True)
class TileRect:
    """Half-open rectangle in tile coordinates."""
    row_start: int
    row_stop: int
    column_start: int
    column_stop: int


@dataclass(frozen=True, slots=True)
class TilePoint:
    row: int
    column: int


@dataclass(frozen=True, slots=True)
class RangeRequest:
    frame: int
    start: int
    length: int
    first_tile_index: int
    tile_count: int

    @property
    def end_exclusive(self) -> int:
        return self.start + self.length

    def to_dict(self) -> dict[str, int]:
        return {
            "frame": self.frame,
            "start": self.start,
            "length": self.length,
            "end_exclusive": self.end_exclusive,
            "first_tile_index": self.first_tile_index,
            "tile_count": self.tile_count,
        }


@dataclass(frozen=True, slots=True)
class RangeFirstPlan:
    intention_id: str
    frame_indices: tuple[int, ...]
    selected_tiles: tuple[tuple[int, int], ...]
    ranges: tuple[RangeRequest, ...]
    coalesce_adjacent: bool
    total_tile_count: int
    requested_tile_count: int
    total_bytes: int
    requested_bytes: int
    byte_reduction_ppm: int
    tile_reduction_ppm: int
    request_coalescing_ppm: int
    coverage_digest: str

    @property
    def request_count(self) -> int:
        return len(self.ranges)

    def to_dict(self) -> dict:
        return {
            "schema": "intelligent_emulation.range_first_plan.v1",
            "intention_id": self.intention_id,
            "frame_indices": list(self.frame_indices),
            "selected_tiles": [list(item) for item in self.selected_tiles],
            "ranges": [item.to_dict() for item in self.ranges],
            "coalesce_adjacent": self.coalesce_adjacent,
            "total_tile_count": self.total_tile_count,
            "requested_tile_count": self.requested_tile_count,
            "request_count": self.request_count,
            "total_bytes": self.total_bytes,
            "requested_bytes": self.requested_bytes,
            "byte_reduction_ppm": self.byte_reduction_ppm,
            "tile_reduction_ppm": self.tile_reduction_ppm,
            "request_coalescing_ppm": self.request_coalescing_ppm,
            "coverage_digest": self.coverage_digest,
            "source_bytes_materialized": 0,
        }

    def verify(self, layout: RangeStreamLayout) -> bool:
        """Check exact coverage, range offsets, coalescing, and all reduction metrics."""
        try:
            expected = _build_plan(
                layout,
                self.intention_id,
                self.frame_indices,
                set(self.selected_tiles),
                coalesce_adjacent=self.coalesce_adjacent,
            )
        except (RangePlanningError, TypeError, ValueError):
            return False
        return expected == self


def _validate_frames(layout: RangeStreamLayout, frames: Sequence[int]) -> tuple[int, ...]:
    if not isinstance(frames, Sequence) or isinstance(frames, (str, bytes)) or not frames:
        raise RangePlanningError("frame_indices must be a non-empty sequence")
    result = tuple(sorted(frames))
    if any(type(frame) is not int or not 0 <= frame < layout.frame_count for frame in result):
        raise RangePlanningError("frame index is outside the declared stream")
    if len(set(result)) != len(result):
        raise RangePlanningError("frame_indices must be unique")
    return result


def _expand_rect(layout: RangeStreamLayout, rect: TileRect, halo: int = 0) -> set[int]:
    if not isinstance(rect, TileRect):
        raise RangePlanningError("regions must contain TileRect values")
    values = (rect.row_start, rect.row_stop, rect.column_start, rect.column_stop)
    if any(type(value) is not int for value in values):
        raise RangePlanningError("rectangle coordinates must be integers")
    if not (0 <= rect.row_start < rect.row_stop <= layout.tile_rows):
        raise RangePlanningError("rectangle row bounds are invalid")
    if not (0 <= rect.column_start < rect.column_stop <= layout.tile_columns):
        raise RangePlanningError("rectangle column bounds are invalid")
    row_start = max(0, rect.row_start - halo)
    row_stop = min(layout.tile_rows, rect.row_stop + halo)
    col_start = max(0, rect.column_start - halo)
    col_stop = min(layout.tile_columns, rect.column_stop + halo)
    return {
        layout.tile_index(row, column)
        for row in range(row_start, row_stop)
        for column in range(col_start, col_stop)
    }


def _merge_ranges(
    layout: RangeStreamLayout,
    frame_indices: tuple[int, ...],
    selected_tiles: set[tuple[int, int]],
    *,
    coalesce_adjacent: bool,
) -> tuple[RangeRequest, ...]:
    ranges: list[RangeRequest] = []
    for frame in frame_indices:
        indexes = sorted(tile for selected_frame, tile in selected_tiles if selected_frame == frame)
        if not indexes:
            continue
        runs: list[tuple[int, int]] = []
        run_start = previous = indexes[0]
        for tile in indexes[1:]:
            if coalesce_adjacent and tile == previous + 1:
                previous = tile
                continue
            runs.append((run_start, previous - run_start + 1))
            run_start = previous = tile
        runs.append((run_start, previous - run_start + 1))
        for first, count in runs:
            ranges.append(RangeRequest(
                frame=frame,
                start=layout.tile_offset(frame, first),
                length=count * layout.tile_bytes,
                first_tile_index=first,
                tile_count=count,
            ))
    return tuple(ranges)


def _build_plan(
    layout: RangeStreamLayout,
    intention_id: str,
    frame_indices: Sequence[int],
    selected_tiles: set[tuple[int, int]],
    *,
    coalesce_adjacent: bool,
) -> RangeFirstPlan:
    if type(intention_id) is not str or not intention_id.strip():
        raise RangePlanningError("intention_id must be non-empty text")
    if type(coalesce_adjacent) is not bool:
        raise RangePlanningError("coalesce_adjacent must be a strict boolean")
    frames = _validate_frames(layout, frame_indices)
    allowed_frames = set(frames)
    if any(
        type(frame) is not int or frame not in allowed_frames
        or type(tile) is not int or not 0 <= tile < layout.tiles_per_frame
        for frame, tile in selected_tiles
    ):
        raise RangePlanningError("selected tile is outside the declared frame set")
    if not selected_tiles:
        raise RangePlanningError("a range plan must select at least one tile")

    selected = tuple(sorted(selected_tiles))
    ranges = _merge_ranges(
        layout, frames, selected_tiles, coalesce_adjacent=coalesce_adjacent
    )
    total_tiles = len(frames) * layout.tiles_per_frame
    requested_tiles = len(selected)
    total_bytes = len(frames) * layout.frame_bytes
    requested_bytes = requested_tiles * layout.tile_bytes
    byte_reduction = ((total_bytes - requested_bytes) * 1_000_000) // total_bytes
    tile_reduction = ((total_tiles - requested_tiles) * 1_000_000) // total_tiles
    request_coalescing = (
        ((requested_tiles - len(ranges)) * 1_000_000) // requested_tiles
    )
    coverage_digest = hashlib.sha256(canonical_bytes({
        "intention_id": intention_id,
        "frame_indices": list(frames),
        "selected_tiles": [list(item) for item in selected],
    })).hexdigest()
    return RangeFirstPlan(
        intention_id=intention_id,
        frame_indices=frames,
        selected_tiles=selected,
        ranges=ranges,
        coalesce_adjacent=coalesce_adjacent,
        total_tile_count=total_tiles,
        requested_tile_count=requested_tiles,
        total_bytes=total_bytes,
        requested_bytes=requested_bytes,
        byte_reduction_ppm=byte_reduction,
        tile_reduction_ppm=tile_reduction,
        request_coalescing_ppm=request_coalescing,
        coverage_digest=coverage_digest,
    )


class RangeFirstSensingPlanner:
    """Translate visual intentions into exact remote byte-range requests."""

    def __init__(self, layout: RangeStreamLayout, *, coalesce_adjacent: bool = True) -> None:
        if not isinstance(layout, RangeStreamLayout):
            raise TypeError("layout must be a RangeStreamLayout")
        if type(coalesce_adjacent) is not bool:
            raise RangePlanningError("coalesce_adjacent must be a strict boolean")
        self.layout = layout
        self.coalesce_adjacent = coalesce_adjacent

    def plan_full(self, frame_indices: Sequence[int] | None = None) -> RangeFirstPlan:
        frames = tuple(range(self.layout.frame_count)) if frame_indices is None else _validate_frames(self.layout, frame_indices)
        selected = {
            (frame, tile)
            for frame in frames
            for tile in range(self.layout.tiles_per_frame)
        }
        return _build_plan(
            self.layout, "FULL_RASTER", frames, selected,
            coalesce_adjacent=self.coalesce_adjacent,
        )

    def plan_regions(
        self,
        regions_by_frame: Mapping[int, Sequence[TileRect]],
        *,
        intention_id: str,
        halo_tiles: int = 0,
    ) -> RangeFirstPlan:
        if not isinstance(regions_by_frame, Mapping) or not regions_by_frame:
            raise RangePlanningError("regions_by_frame must be a non-empty mapping")
        if type(halo_tiles) is not int or halo_tiles < 0:
            raise RangePlanningError("halo_tiles must be a non-negative integer")
        frames = _validate_frames(self.layout, tuple(regions_by_frame.keys()))
        selected: set[tuple[int, int]] = set()
        for frame in frames:
            regions = regions_by_frame[frame]
            if not isinstance(regions, Sequence) or isinstance(regions, (str, bytes)) or not regions:
                raise RangePlanningError(f"frame {frame} must contain at least one region")
            for region in regions:
                selected.update((frame, tile) for tile in _expand_rect(self.layout, region, halo_tiles))
        return _build_plan(
            self.layout, intention_id, frames, selected,
            coalesce_adjacent=self.coalesce_adjacent,
        )

    def plan_trajectory(
        self,
        points_by_frame: Mapping[int, Sequence[TilePoint]],
        *,
        halo_tiles: int = 0,
    ) -> RangeFirstPlan:
        if not isinstance(points_by_frame, Mapping) or not points_by_frame:
            raise RangePlanningError("points_by_frame must be a non-empty mapping")
        if type(halo_tiles) is not int or halo_tiles < 0:
            raise RangePlanningError("halo_tiles must be a non-negative integer")
        frames = _validate_frames(self.layout, tuple(points_by_frame.keys()))
        regions: dict[int, tuple[TileRect, ...]] = {}
        for frame in frames:
            points = points_by_frame[frame]
            if not isinstance(points, Sequence) or isinstance(points, (str, bytes)) or not points:
                raise RangePlanningError(f"frame {frame} must contain at least one trajectory point")
            coordinates = []
            for point in points:
                if not isinstance(point, TilePoint):
                    raise RangePlanningError("trajectory must contain TilePoint values")
                self.layout.tile_index(point.row, point.column)
                coordinates.append((point.row, point.column))
            rows = [item[0] for item in coordinates]
            columns = [item[1] for item in coordinates]
            regions[frame] = (TileRect(
                min(rows), max(rows) + 1, min(columns), max(columns) + 1,
            ),)
        return self.plan_regions(
            regions,
            intention_id="TRAJECTORY_DRIFT_ROI",
            halo_tiles=halo_tiles,
        )

    def plan_residual(
        self,
        residual_tiles_by_frame: Mapping[int, Sequence[TilePoint]],
        *,
        halo_tiles: int = 0,
    ) -> RangeFirstPlan:
        if not isinstance(residual_tiles_by_frame, Mapping) or not residual_tiles_by_frame:
            raise RangePlanningError("residual_tiles_by_frame must be a non-empty mapping")
        if type(halo_tiles) is not int or halo_tiles < 0:
            raise RangePlanningError("halo_tiles must be a non-negative integer")
        frames = _validate_frames(self.layout, tuple(residual_tiles_by_frame.keys()))
        selected: set[tuple[int, int]] = set()
        for frame in frames:
            points = residual_tiles_by_frame[frame]
            if not isinstance(points, Sequence) or isinstance(points, (str, bytes)) or not points:
                raise RangePlanningError(f"frame {frame} must contain at least one residual tile")
            for point in points:
                if not isinstance(point, TilePoint):
                    raise RangePlanningError("residual tiles must contain TilePoint values")
                self.layout.tile_index(point.row, point.column)
                rect = TileRect(point.row, point.row + 1, point.column, point.column + 1)
                selected.update((frame, tile) for tile in _expand_rect(self.layout, rect, halo_tiles))
        return _build_plan(
            self.layout, "TRAJECTORY_DRIFT_ROI_RESIDUAL", frames, selected,
            coalesce_adjacent=self.coalesce_adjacent,
        )


__all__ = [
    "RangePlanningError",
    "RangeStreamLayout",
    "TileRect",
    "TilePoint",
    "RangeRequest",
    "RangeFirstPlan",
    "RangeFirstSensingPlanner",
]
