# Stage-38 range-first adaptive sensing

**Research source:** S.A.V.C.E. Stage 38, `range_first_adaptive_sensing_inquiry`  
**Transport integration target:** FileVisor `RemoteHTTPSource.read_range(start, length)`  
**Module:** `intelligent_emulation/range_first_sensing.py`

This planner translates an observation intention into exact byte-range requests over a tile-addressable stream. It does not fetch, decode or retain source bytes. FileVisor remains responsible for pinned HTTPS access, revision coherence, response validation and observation receipts.

## Supported intentions

- `FULL_RASTER`: request every tile in the selected frames.
- `CURRENT_VIEW`: request one or more viewport rectangles.
- `PRESENCE_REVEAL`: request the union of object/presence regions.
- `TRAJECTORY_DRIFT_ROI`: derive a bounding ROI from per-frame trajectory points, optionally expanded by a tile halo.
- `TRAJECTORY_DRIFT_ROI_RESIDUAL`: request only residual tiles, optionally expanded by a halo.

Rectangles use half-open tile coordinates. Overlapping regions are deduplicated before byte ranges are formed.

## Range layout

A `RangeStreamLayout` defines frame count, tile grid, tile byte size, frame stride, stream base offset and optional total stream length. The planner maps each selected tile to:

```text
offset = base_offset + frame * frame_stride + tile_index * tile_bytes
```

Adjacent tile ranges can be coalesced within a frame. Coalescing is configurable; ranges never cross frame boundaries.

Each plan includes exact selected-tile coverage, byte offsets, request count, byte/tile reduction in integer ppm, coalescing ratio and a coverage digest. The plan can independently verify its own ranges and metrics against the declared layout.

## Reproduction of Stage-38 budgets

The regression suite uses the Stage-38 layout: 8 frames, 8×8 tiles per frame, 4,096 bytes per tile, 262,144 bytes per frame and a 4,096-byte stream header.

For a four-frame observation window:

| Intention | Tiles requested | Bytes requested | Byte reduction |
|---|---:|---:|---:|
| Full raster | 256 | 1,048,576 | 0% |
| Current view | 32 | 131,072 | 87.5% |
| Presence reveal | 144 | 589,824 | 43.75% |
| Trajectory drift ROI | 64 | 262,144 | 75% |
| Trajectory residual ROI | 32 | 131,072 | 87.5% |

The default planner additionally coalesces adjacent tiles into fewer HTTP range requests. Setting `coalesce_adjacent=False` reproduces one request per selected tile, as in the original Stage-38 measurement.

## Safety and persistence boundary

A plan contains offsets and lengths only. It never contains pixel values, source bytes, credentials, or inferred source URLs. The source remains authoritative for its own length, ETag/revision and range-response validation. A plan is a request schedule, not proof that the remote server returned the requested bytes.
