import hashlib
import json

from intelligent_emulation import experiment_b


class _Report:
    converged = True


class _Outcome:
    report = _Report()

    def to_dict(self):
        return {"holdout_accuracy_ppm": 1_000_000, "interpreter_digest": "a" * 64}


def _context():
    context = {
        "trace_digest": "a" * 64,
        "source_uri": "https://example.invalid/protocol.bin",
        "modality": "binary",
        "target_name": "unknown-isa",
        "packet_count": 1,
        "packet_relations": [{"packet_id": 1, "etag_sha256": "c" * 64}],
        "metadata": {"relation": "header-to-response"},
        "raw_payload_forwarded": False,
    }
    payload = {
        "metadata": context["metadata"],
        "packet_relations": context["packet_relations"],
    }
    context["context_sha256"] = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return context


def test_synthesis_preserves_verified_observation_context(monkeypatch):
    monkeypatch.setattr(
        experiment_b,
        "run_experiment_b",
        lambda selected_systems=None: {"unknown_isa": _Outcome()},
    )
    context = _context()
    result = experiment_b.capability_run_adaptive_synthesis(
        {
            "system": "unknown_isa",
            "probe_context": context,
            "max_probe_bytes": 64,
        }
    )
    assert result["all_converged"] is True
    assert result["observation_context"] == context
    assert result["probe_budget_bytes"] == 64
    assert result["observation_context_sha256"] == context["context_sha256"]


def test_synthesis_rejects_unbounded_or_unproven_context(monkeypatch):
    monkeypatch.setattr(
        experiment_b,
        "run_experiment_b",
        lambda selected_systems=None: {"unknown_isa": _Outcome()},
    )
    context = _context()
    context["raw_payload_forwarded"] = True
    try:
        experiment_b.capability_run_adaptive_synthesis(
            {"system": "unknown_isa", "probe_context": context, "max_probe_bytes": 64}
        )
    except ValueError as exc:
        assert "raw observation payloads" in str(exc)
    else:
        raise AssertionError("raw payload forwarding must fail closed")

    try:
        experiment_b.capability_run_adaptive_synthesis(
            {"system": "unknown_isa", "probe_context": _context(), "max_probe_bytes": 1_048_577}
        )
    except ValueError as exc:
        assert "one-megabyte" in str(exc)
    else:
        raise AssertionError("probe byte budget must fail closed")
