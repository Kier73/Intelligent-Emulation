from __future__ import annotations

from pathlib import Path

import x402_bazaar_launch as launch


def test_parse_cloudflared_url_extracts_trycloudflare_origin() -> None:
    # Math: the parser maps noisy tunnel logs to the first public origin point.
    text = "info try https://alpha-beta-gamma.trycloudflare.com for your tunnel"

    assert launch.parse_cloudflared_url(text) == "https://alpha-beta-gamma.trycloudflare.com"


def test_service_environment_is_production_x402_safe() -> None:
    # Math: production Bazaar env forces facilitator mode and removes the local
    # dev payment edge from the advertised service graph.
    env = launch.service_environment(public_base_url="https://vl.example/")

    assert env["VL_PUBLIC_BASE_URL"] == "https://vl.example"
    assert env["VL_X402_MODE"] == "facilitator"
    assert env["VL_X402_ENABLE_DEV_PAY"] == "0"
    assert env["VL_X402_NETWORK"] == "eip155:8453"


def test_dry_run_packet_contains_bazaar_launch_commands(tmp_path: Path) -> None:
    # Math: the dry-run packet is the launch graph without side effects.
    packet = launch.build_dry_run_packet(workspace=tmp_path, port=9090, public_base_url="https://vl.example")

    assert packet["schema"] == launch.SCHEMA
    assert packet["mode"] == "dry_run"
    assert packet["service_command"][-1] == "9090"
    assert packet["cloudflared_command"][-1] == "http://127.0.0.1:9090"
    assert packet["environment"]["VL_PUBLIC_BASE_URL"] == "https://vl.example"
    assert "agent_market_live_check.py" in " ".join(packet["readiness_command"])
    assert "agent_market_settlement_capture.py" in " ".join(packet["settlement_capture_command"])
    assert "agent_market_settlement_capture.py" in " ".join(packet["payment_requirement_capture_command"])


def test_requirement_capture_runs_unpaid_settlement_helper(tmp_path: Path, monkeypatch) -> None:
    # Math: first-transaction preparation is the unpaid x402 leg: public
    # resource plus payload maps to a PAYMENT-REQUIRED requirement vector.
    calls = []

    class Completed:
        returncode = 0
        stderr = ""
        stdout = '{"status":402,"requirement_digest":"req-digest"}'

    def fake_run(command, cwd, text, capture_output):
        calls.append(command)
        return Completed()

    monkeypatch.setattr(launch.subprocess, "run", fake_run)
    result = launch.run_requirement_capture(
        workspace=tmp_path,
        public_base_url="https://vl.example",
        output_root=tmp_path / "settlement",
        capability_id="compute.post_ground_navigate",
    )

    command_text = " ".join(calls[0])
    assert "--base-url https://vl.example" in command_text
    assert "--capability-id compute.post_ground_navigate" in command_text
    assert "--payment-signature-file" not in command_text
    assert result["returncode"] == 0
    assert result["result"]["requirement_digest"] == "req-digest"


def test_launch_requirement_capture_marks_invoice_inactive_when_not_kept_running(tmp_path: Path, monkeypatch) -> None:
    # Math: x402 invoice validity depends on the issuing service process state;
    # a terminated quick-tunnel launch proves the path but not a live invoice.
    monkeypatch.setattr(launch, "find_cloudflared", lambda workspace: "cloudflared")

    class FakeProcess:
        stdout = None
        stderr = None
        pid = 123

        def poll(self):
            return None

        def terminate(self):
            return None

    monkeypatch.setattr(launch.subprocess, "Popen", lambda *args, **kwargs: FakeProcess())
    monkeypatch.setattr(launch, "wait_for_tunnel_url", lambda process: "https://vl.example")
    monkeypatch.setattr(launch, "wait_for_readiness", lambda public_url: {"health_ok": True, "manifest_reachable": True})
    monkeypatch.setattr(
        launch,
        "run_requirement_capture",
        lambda **kwargs: {"returncode": 0, "result": {"status": 402, "requirement_digest": "req"}},
    )

    packet = launch.launch_with_cloudflared(
        workspace=tmp_path,
        port=8081,
        output_root=tmp_path / "launch",
        capture_requirement=True,
        keep_running=False,
    )

    capture = packet["payment_requirement_capture"]
    assert capture["result"]["requirement_digest"] == "req"
    assert capture["active_after_command_returns"] is False
    assert "only while the service process" in capture["activity_note"]
