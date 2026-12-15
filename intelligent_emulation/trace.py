"""Receipt-bound JSONL traces with full or page-delta observations."""
from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import asdict, dataclass, field
from types import MappingProxyType
from typing import Any, Mapping

from .kernel import EmulationFault, digest
from .microvm import VMRun


TRACE_SCHEMA = "intelligent_emulation.trace.v1"
DEFAULT_PAGE_SIZE = 256
FULL_ENCODING = "base64"
PAGE_DELTA_ENCODING = "page-delta-v1"


def _freeze_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_json(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_json(item) for item in value)
    if isinstance(value, tuple):
        return tuple(_freeze_json(item) for item in value)
    return value


@dataclass(frozen=True)
class TraceBundle:
    header: Mapping[str, Any]
    frames: tuple[Mapping[str, Any], ...]
    _snapshots: tuple[bytes, ...] = field(default=(), repr=False, compare=False)

    def __post_init__(self) -> None:
        frozen_header = _freeze_json(self.header)
        frozen_frames = tuple(_freeze_json(frame) for frame in self.frames)
        snapshots = tuple(bytes(snapshot) for snapshot in self._snapshots)
        if len(snapshots) != len(frozen_frames):
            raise EmulationFault("trace bundle frames and verified snapshots are misaligned")
        object.__setattr__(self, "header", frozen_header)
        object.__setattr__(self, "frames", frozen_frames)
        object.__setattr__(self, "_snapshots", snapshots)

    @property
    def snapshots(self) -> tuple[bytes, ...]:
        if len(self._snapshots) != len(self.frames):
            raise EmulationFault("trace bundle has no verified reconstructed snapshots")
        return self._snapshots


def _page_deltas(previous: bytes, current: bytes, page_size: int) -> tuple[list[dict[str, Any]], int]:
    deltas: list[dict[str, Any]] = []
    changed_bytes = 0
    for page_index, start in enumerate(range(0, len(current), page_size)):
        end = min(start + page_size, len(current))
        if previous[start:end] != current[start:end]:
            chunk = current[start:end]
            changed_bytes += len(chunk)
            deltas.append({
                "page_index": page_index,
                "data_b64": base64.b64encode(chunk).decode("ascii"),
            })
    return deltas, changed_bytes


def trace_to_jsonl(run: VMRun, *, page_size: int = DEFAULT_PAGE_SIZE) -> str:
    """Serialize a VMRun, selecting page deltas when they materially reduce size."""
    if not run.system_id or not run.contract_digest:
        raise EmulationFault("run is missing system identity metadata")
    if not run.receipts or len(run.receipts) != len(run.observations):
        raise EmulationFault("trace export requires one observation for every receipt")
    widths = {len(observation) for observation in run.observations}
    if len(widths) != 1:
        raise EmulationFault("trace observations must have a fixed width")
    width = next(iter(widths))
    if isinstance(page_size, bool) or not isinstance(page_size, int) or page_size <= 0:
        raise EmulationFault("page_size must be a positive integer")

    delta_frames: list[list[dict[str, Any]]] = []
    delta_bytes = 0
    for previous, current in zip(run.observations, run.observations[1:]):
        deltas, changed_bytes = _page_deltas(previous, current, page_size)
        delta_frames.append(deltas)
        delta_bytes += changed_bytes

    use_deltas = (
        width > 4096
        and len(run.observations) > 1
        and delta_bytes < width * (len(run.observations) - 1) * 0.5
    )
    encoding = PAGE_DELTA_ENCODING if use_deltas else FULL_ENCODING
    frames: list[dict[str, Any]] = []
    for index, (receipt, observation) in enumerate(zip(run.receipts, run.observations)):
        frame: dict[str, Any] = {
            "type": "frame",
            "receipt": asdict(receipt),
            "observation_digest": hashlib.sha256(observation).hexdigest(),
        }
        if not use_deltas or index == 0:
            frame["observation_b64"] = base64.b64encode(observation).decode("ascii")
        else:
            frame["page_deltas"] = delta_frames[index - 1]
        frames.append(frame)

    trace_digest = digest([
        {
            "receipt_digest": frame["receipt"]["receipt_digest"],
            "observation_digest": frame["observation_digest"],
        }
        for frame in frames
    ])
    header = {
        "schema": TRACE_SCHEMA,
        "system_id": run.system_id,
        "system_version": run.system_version,
        "contract_digest": run.contract_digest,
        "stop_reason": run.stop_reason,
        "frame_count": len(run.receipts),
        "observation_width": width,
        "observation_encoding": encoding,
        "trace_digest": trace_digest,
    }
    if use_deltas:
        header["page_size"] = page_size

    lines = [json.dumps(header, sort_keys=True, separators=(",", ":"), allow_nan=False)]
    lines.extend(json.dumps(frame, sort_keys=True, separators=(",", ":"), allow_nan=False) for frame in frames)
    return "\n".join(lines) + "\n"


def load_trace_jsonl(serialized: str) -> TraceBundle:
    """Parse and verify receipt chains, observation deltas and the trace root."""
    if not isinstance(serialized, str):
        raise EmulationFault("serialized trace must be text")
    lines = [line for line in serialized.splitlines() if line.strip()]
    if len(lines) < 2:
        raise EmulationFault("trace must contain a header and at least one frame")
    try:
        header = json.loads(lines[0])
        frames = [json.loads(line) for line in lines[1:]]
    except json.JSONDecodeError as exc:
        raise EmulationFault(f"invalid trace JSON: {exc}") from exc

    encoding = header.get("observation_encoding")
    if header.get("schema") != TRACE_SCHEMA or encoding not in {FULL_ENCODING, PAGE_DELTA_ENCODING}:
        raise EmulationFault("unsupported trace schema or observation encoding")
    frame_count = header.get("frame_count")
    width = header.get("observation_width")
    if isinstance(frame_count, bool) or not isinstance(frame_count, int) or frame_count != len(frames):
        raise EmulationFault("trace frame count does not match its header")
    if isinstance(width, bool) or not isinstance(width, int) or width <= 0:
        raise EmulationFault("trace observation width must be a positive integer")
    page_size = 0
    if encoding == PAGE_DELTA_ENCODING:
        page_size = header.get("page_size")
        if isinstance(page_size, bool) or not isinstance(page_size, int) or page_size <= 0:
            raise EmulationFault("page-delta trace is missing a valid page size")

    previous_receipt = ""
    previous_snapshot: bytes | None = None
    verified_frames: list[Mapping[str, Any]] = []
    snapshots: list[bytes] = []
    trace_entries: list[dict[str, str]] = []

    for index, frame in enumerate(frames):
        if frame.get("type") != "frame":
            raise EmulationFault("trace contains a non-frame record")
        receipt = frame.get("receipt")
        if not isinstance(receipt, Mapping):
            raise EmulationFault("trace frame is missing its receipt")
        if receipt.get("system_id") != header.get("system_id"):
            raise EmulationFault("receipt system id does not match trace header")
        if receipt.get("contract_digest") != header.get("contract_digest"):
            raise EmulationFault("receipt contract digest does not match trace header")
        if receipt.get("previous_receipt_digest") != previous_receipt:
            raise EmulationFault("receipt chain is discontinuous")
        payload = {key: value for key, value in receipt.items() if key != "receipt_digest"}
        if digest(payload) != receipt.get("receipt_digest"):
            raise EmulationFault("receipt digest verification failed")
        committed = receipt.get("committed")
        revision_before = receipt.get("revision_before")
        revision_after = receipt.get("revision_after")
        if not isinstance(committed, bool):
            raise EmulationFault("receipt committed flag must be boolean")
        if (
            isinstance(revision_before, bool) or not isinstance(revision_before, int)
            or isinstance(revision_after, bool) or not isinstance(revision_after, int)
        ):
            raise EmulationFault("receipt revisions must be integers")
        if revision_after != revision_before + (1 if committed else 0):
            raise EmulationFault("receipt revision transition is invalid")
        if not receipt.get("candidate_digest") or not receipt.get("after_digest"):
            raise EmulationFault("receipt is missing state commitments")
        if not committed and receipt.get("after_digest") != receipt.get("before_digest"):
            raise EmulationFault("rejected receipt must preserve the previous state")

        if encoding == FULL_ENCODING:
            try:
                observation = base64.b64decode(frame.get("observation_b64", ""), validate=True)
            except Exception as exc:
                raise EmulationFault("invalid base64 observation") from exc
        elif index == 0:
            if "page_deltas" in frame:
                raise EmulationFault("first page-delta frame must be a full snapshot")
            try:
                observation = base64.b64decode(frame.get("observation_b64", ""), validate=True)
            except Exception as exc:
                raise EmulationFault("invalid base64 initial observation") from exc
        else:
            if previous_snapshot is None or "observation_b64" in frame:
                raise EmulationFault("page-delta frame is missing its predecessor or has an unexpected full snapshot")
            deltas = frame.get("page_deltas")
            if not isinstance(deltas, list):
                raise EmulationFault("page-delta frame must contain a page_deltas list")
            reconstructed = bytearray(previous_snapshot)
            seen_pages: set[int] = set()
            for delta in deltas:
                if not isinstance(delta, Mapping):
                    raise EmulationFault("page delta must be an object")
                page_index = delta.get("page_index")
                if isinstance(page_index, bool) or not isinstance(page_index, int) or page_index < 0:
                    raise EmulationFault("page delta index must be a non-negative integer")
                if page_index in seen_pages:
                    raise EmulationFault("page delta index is duplicated")
                seen_pages.add(page_index)
                start = page_index * page_size
                if start >= width:
                    raise EmulationFault("page delta index is outside the observation")
                end = min(start + page_size, width)
                try:
                    chunk = base64.b64decode(delta.get("data_b64", ""), validate=True)
                except Exception as exc:
                    raise EmulationFault("invalid base64 page delta") from exc
                if len(chunk) != end - start:
                    raise EmulationFault("page delta has an invalid byte length")
                reconstructed[start:end] = chunk
            observation = bytes(reconstructed)

        if len(observation) != width:
            raise EmulationFault("observation width does not match trace header")
        observation_digest = hashlib.sha256(observation).hexdigest()
        if observation_digest != frame.get("observation_digest"):
            raise EmulationFault("observation digest verification failed")
        previous_receipt = str(receipt.get("receipt_digest", ""))
        previous_snapshot = observation
        snapshots.append(observation)
        trace_entries.append({
            "receipt_digest": previous_receipt,
            "observation_digest": observation_digest,
        })
        verified_frames.append(frame)

    if digest(trace_entries) != header.get("trace_digest"):
        raise EmulationFault("trace root digest verification failed")
    return TraceBundle(header=header, frames=tuple(verified_frames), _snapshots=tuple(snapshots))


@dataclass(frozen=True)
class TraceComparison:
    compatible: bool
    equivalent: bool
    first_divergence: int | None
    divergent_receipt_fields: tuple[str, ...] = ()
    differing_observation_offsets: tuple[int, ...] = ()
    reason: str = ""


def compare_trace_bundles(
    left: TraceBundle,
    right: TraceBundle,
    *,
    max_offsets: int = 16,
) -> TraceComparison:
    """Compare two already-verified traces and locate their first divergence."""
    if max_offsets < 0:
        raise EmulationFault("max_offsets cannot be negative")
    identity_fields = (
        "system_id", "system_version", "contract_digest",
        "observation_width",
    )
    identity_differences = tuple(
        field for field in identity_fields
        if left.header.get(field) != right.header.get(field)
    )
    if identity_differences:
        return TraceComparison(
            compatible=False,
            equivalent=False,
            first_divergence=0,
            divergent_receipt_fields=identity_differences,
            reason="trace system or observation contracts differ",
        )

    left_snapshots = left.snapshots
    right_snapshots = right.snapshots
    receipt_fields = (
        "operation_id", "inputs_digest", "before_digest", "candidate_digest",
        "after_digest", "committed", "invariant_results", "previous_receipt_digest",
        "receipt_digest",
    )
    for index, (left_frame, right_frame, left_observation, right_observation) in enumerate(
        zip(left.frames, right.frames, left_snapshots, right_snapshots)
    ):
        left_receipt = left_frame["receipt"]
        right_receipt = right_frame["receipt"]
        differences = tuple(
            field for field in receipt_fields
            if left_receipt.get(field) != right_receipt.get(field)
        )
        if left_frame.get("observation_digest") != right_frame.get("observation_digest"):
            differences += ("observation_digest",)
        offsets = tuple(
            offset for offset, (a, b) in enumerate(zip(left_observation, right_observation))
            if a != b
        )[:max_offsets]
        if differences or offsets:
            return TraceComparison(
                compatible=True,
                equivalent=False,
                first_divergence=index,
                divergent_receipt_fields=differences,
                differing_observation_offsets=offsets,
                reason="first divergent execution frame",
            )

    if len(left.frames) != len(right.frames):
        return TraceComparison(
            compatible=True,
            equivalent=False,
            first_divergence=min(len(left.frames), len(right.frames)),
            divergent_receipt_fields=("frame_count",),
            reason="trace lengths differ",
        )
    if left.header.get("stop_reason") != right.header.get("stop_reason"):
        return TraceComparison(
            compatible=True,
            equivalent=False,
            first_divergence=len(left.frames),
            divergent_receipt_fields=("stop_reason",),
            reason="execution stop reasons differ",
        )
    return TraceComparison(
        compatible=True,
        equivalent=True,
        first_divergence=None,
        reason="all receipts and observations match",
    )
