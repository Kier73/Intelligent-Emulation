"""Receipt-bound, JSONL export for fixed-width emulation observations."""
from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any, Mapping

from .kernel import EmulationFault, digest
from .microvm import VMRun


TRACE_SCHEMA = "intelligent_emulation.trace.v1"


@dataclass(frozen=True)
class TraceBundle:
    header: Mapping[str, Any]
    frames: tuple[Mapping[str, Any], ...]

    @property
    def snapshots(self) -> tuple[bytes, ...]:
        return tuple(
            base64.b64decode(frame["observation_b64"], validate=True)
            for frame in self.frames
        )


def trace_to_jsonl(run: VMRun) -> str:
    """Serialize a VMRun with one fixed-width observation per receipt."""
    if not run.system_id or not run.contract_digest:
        raise EmulationFault("run is missing system identity metadata")
    if not run.receipts or len(run.receipts) != len(run.observations):
        raise EmulationFault("trace export requires one observation for every receipt")
    widths = {len(observation) for observation in run.observations}
    if len(widths) != 1:
        raise EmulationFault("trace observations must have a fixed width")

    frames = []
    for receipt, observation in zip(run.receipts, run.observations):
        frames.append({
            "type": "frame",
            "receipt": asdict(receipt),
            "observation_b64": base64.b64encode(observation).decode("ascii"),
            "observation_digest": hashlib.sha256(observation).hexdigest(),
        })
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
        "observation_width": next(iter(widths)),
        "observation_encoding": "base64",
        "trace_digest": trace_digest,
    }
    lines = [json.dumps(header, sort_keys=True, separators=(",", ":"), allow_nan=False)]
    lines.extend(json.dumps(frame, sort_keys=True, separators=(",", ":"), allow_nan=False) for frame in frames)
    return "\n".join(lines) + "\n"


def load_trace_jsonl(serialized: str) -> TraceBundle:
    """Parse and verify a trace's receipt digests, chain and observation widths."""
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

    if header.get("schema") != TRACE_SCHEMA or header.get("observation_encoding") != "base64":
        raise EmulationFault("unsupported trace schema or observation encoding")
    if int(header.get("frame_count", -1)) != len(frames):
        raise EmulationFault("trace frame count does not match its header")
    width = int(header.get("observation_width", -1))
    previous = ""
    verified_frames: list[Mapping[str, Any]] = []
    trace_entries: list[dict[str, str]] = []

    for frame in frames:
        if frame.get("type") != "frame":
            raise EmulationFault("trace contains a non-frame record")
        receipt = frame.get("receipt")
        if not isinstance(receipt, Mapping):
            raise EmulationFault("trace frame is missing its receipt")
        if receipt.get("system_id") != header.get("system_id"):
            raise EmulationFault("receipt system id does not match trace header")
        if receipt.get("contract_digest") != header.get("contract_digest"):
            raise EmulationFault("receipt contract digest does not match trace header")
        if receipt.get("previous_receipt_digest") != previous:
            raise EmulationFault("receipt chain is discontinuous")
        payload = {key: value for key, value in receipt.items() if key != "receipt_digest"}
        if digest(payload) != receipt.get("receipt_digest"):
            raise EmulationFault("receipt digest verification failed")
        committed = bool(receipt.get("committed"))
        revision_before = int(receipt.get("revision_before", -1))
        revision_after = int(receipt.get("revision_after", -1))
        if revision_after != revision_before + (1 if committed else 0):
            raise EmulationFault("receipt revision transition is invalid")
        if committed and receipt.get("after_digest") != receipt.get("candidate_digest"):
            raise EmulationFault("committed receipt does not point to its candidate state")
        if not committed and receipt.get("after_digest") != receipt.get("before_digest"):
            raise EmulationFault("rejected receipt must preserve the previous state")
        try:
            observation = base64.b64decode(frame.get("observation_b64", ""), validate=True)
        except Exception as exc:
            raise EmulationFault("invalid base64 observation") from exc
        if len(observation) != width:
            raise EmulationFault("observation width does not match trace header")
        observation_digest = hashlib.sha256(observation).hexdigest()
        if observation_digest != frame.get("observation_digest"):
            raise EmulationFault("observation digest verification failed")
        previous = str(receipt.get("receipt_digest", ""))
        trace_entries.append({
            "receipt_digest": previous,
            "observation_digest": observation_digest,
        })
        verified_frames.append(frame)

    if digest(trace_entries) != header.get("trace_digest"):
        raise EmulationFault("trace root digest verification failed")
    return TraceBundle(header=header, frames=tuple(verified_frames))
