"""Structured channel commands: merge / fetch / proof → guidance (byte geometry)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rai.agent_geometry import channel_inbox_path
from rai.recursive_policy import merge_dicts

_GUIDANCE_SCHEMA = "rai.guidance.v1"

_ARCHIVE = "inbox.archive.jsonl"


def _default_guidance() -> dict[str, Any]:
    return {
        "schema": _GUIDANCE_SCHEMA,
        "merge_into_plan": {},
        "channel_notes": [],
        "external": {"fetch": []},
    }


def _load_guidance(state_root: Path) -> dict[str, Any]:
    path = Path(state_root).resolve() / "guidance" / "instructions.json"
    if not path.is_file():
        return _default_guidance()
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return _default_guidance()
    if doc.get("schema") != _GUIDANCE_SCHEMA:
        return _default_guidance()
    doc.setdefault("merge_into_plan", {})
    doc.setdefault("channel_notes", [])
    doc.setdefault("external", {"fetch": []})
    if not isinstance(doc["external"], dict):
        doc["external"] = {"fetch": []}
    doc["external"].setdefault("fetch", [])
    if not isinstance(doc["external"]["fetch"], list):
        doc["external"]["fetch"] = []
    return doc


def _save_guidance(state_root: Path, doc: dict[str, Any]) -> None:
    gdir = Path(state_root).resolve() / "guidance"
    gdir.mkdir(parents=True, exist_ok=True)
    (gdir / "instructions.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")


def _archive_lines(state_root: Path, lines: list[str]) -> None:
    root = Path(state_root).resolve() / "channel_plane"
    root.mkdir(parents=True, exist_ok=True)
    arc = root / _ARCHIVE
    with arc.open("a", encoding="utf-8") as fh:
        for ln in lines:
            fh.write(ln + "\n")


def _dedupe_fetch(fetch_list: list[Any]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for it in fetch_list:
        if not isinstance(it, dict):
            continue
        u = str(it.get("url", "")).strip()
        if not u or u in seen:
            continue
        seen.add(u)
        out.append({"url": u, "max_bytes": int(it.get("max_bytes", 65536))})
    return out


def process_channel_inbox(state_root: Path) -> dict[str, Any]:
    """
    Consume ``channel_plane/inbox.jsonl``: structured commands merge into
    ``guidance/instructions.json``; free-text ``human_guidance`` appends to
    ``channel_notes``. Inbox is archived then cleared on success.
    """
    state_root = Path(state_root).resolve()
    inbox = channel_inbox_path(state_root)
    counts: dict[str, int] = {"human_guidance": 0, "merge_plan": 0, "fetch_request": 0, "proof_obligation": 0, "lines": 0}
    if not inbox.is_file():
        return counts
    raw_lines = [ln for ln in inbox.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not raw_lines:
        return counts
    counts["lines"] = len(raw_lines)

    doc = _load_guidance(state_root)
    mip = doc["merge_into_plan"]
    if not isinstance(mip, dict):
        mip = {}
        doc["merge_into_plan"] = mip
    notes = doc["channel_notes"]
    if not isinstance(notes, list):
        notes = []
        doc["channel_notes"] = notes
    fetch_list: list[Any] = list(doc["external"]["fetch"])

    for line in raw_lines:
        try:
            p = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = str(p.get("kind", ""))
        if kind == "human_guidance" and isinstance(p.get("payload_text"), str):
            notes.append(p["payload_text"])
            counts["human_guidance"] += 1
            continue
        if kind == "merge_plan":
            body = p.get("payload_json")
            if isinstance(body, dict):
                doc["merge_into_plan"] = merge_dicts(mip, body)
                mip = doc["merge_into_plan"]
                counts["merge_plan"] += 1
            continue
        if kind == "fetch_request":
            body = p.get("payload_json")
            if isinstance(body, dict) and body.get("url"):
                fetch_list.append({"url": str(body["url"]), "max_bytes": int(body.get("max_bytes", 65536))})
                counts["fetch_request"] += 1
            continue
        if kind == "proof_obligation":
            body = p.get("payload_json")
            if isinstance(body, dict):
                po = mip.setdefault("proof_obligations", {})
                if not isinstance(po, dict):
                    po = {}
                    mip["proof_obligations"] = po
                mip["proof_obligations"] = merge_dicts(po, body)
                counts["proof_obligation"] += 1
            continue

    doc["external"]["fetch"] = _dedupe_fetch(fetch_list)
    try:
        _save_guidance(state_root, doc)
        _archive_lines(state_root, raw_lines)
        inbox.write_text("", encoding="utf-8")
    except OSError:
        return counts
    return counts
