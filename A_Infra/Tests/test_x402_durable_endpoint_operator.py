from __future__ import annotations

import hashlib
import json
from pathlib import Path

import x402_durable_endpoint_operator as operator


def test_bitmasked_geometric_product_matches_versor_rules() -> None:
    # Math: e2*e1 requires one canonical swap, while e_minus*e_minus
    # contracts through the negative metric bit.
    assert operator.bitmasked_geometric_product(0b00010, 0b00001)["sign"] == -1
    assert operator.bitmasked_geometric_product(0b10000, 0b10000)["target_mask"] == 0
    assert operator.bitmasked_geometric_product(0b10000, 0b10000)["sign"] == -1


def test_operator_plan_prefers_redacted_token_tunnel(tmp_path: Path) -> None:
    # Math: a token-equipped deployment has durable tunnel coordinates, but
    # the token value is projected out of the public plan.
    env = {"VL_CLOUDFLARED_TOKEN": "secret-token"}

    plan = operator.build_operator_plan(workspace=tmp_path, port=9099, env=env)

    assert plan["durability_mode"] == "cloudflare_named_tunnel_token"
    assert plan["stable_origin_expected"] is True
    assert "secret-token" not in " ".join(plan["durable_tunnel_command"])
    assert "${CLOUDFLARED_TOKEN}" in plan["durable_tunnel_command"]


def test_operator_plan_derives_public_base_url_from_hostname(tmp_path: Path) -> None:
    # Math: hostname H is lifted to public origin https://H so a named tunnel
    # can advertise a stable resource coordinate before live probing.
    plan = operator.build_operator_plan(workspace=tmp_path, port=9099, env={"VL_PUBLIC_HOSTNAME": "vl.example"})

    assert plan["public_base_url"] == "https://vl.example"
    assert plan["durability_mode"] == "external_stable_https_origin"
    assert plan["stable_origin_expected"] is True


def test_discover_payment_signature_hashes_without_exposing_content(tmp_path: Path) -> None:
    # Math: the settlement signature file maps to a digest coordinate, not to
    # public signature bytes.
    signature = tmp_path / "payment_signature.json"
    signature.write_text('{"signature":"super-secret"}', encoding="utf-8")

    found = operator.discover_payment_signature(tmp_path, "payment_signature.json")

    assert found["present"] is True
    assert found["sha256"] == hashlib.sha256(signature.read_bytes()).hexdigest()
    assert "super-secret" not in json.dumps(found)


def test_latest_requirement_data_falls_back_to_successful_launch_probe(tmp_path: Path) -> None:
    # Math: a failed latest probe must not erase the last successful 402
    # requirement coordinate agents can use as handoff evidence.
    operator.write_json(
        tmp_path / ".benchmarks" / "agent_market_settlement" / "latest_payment_requirement.json",
        {"status": 0, "error": "dns_not_ready"},
    )
    operator.write_json(
        tmp_path / ".benchmarks" / "x402_bazaar_launch_requirement_probe" / "latest_x402_bazaar_launch.json",
        {
            "public_base_url": "https://vl.example",
            "payment_requirement_capture": {
                "result": {
                    "status": 402,
                    "capability_id": "emulation.geometric_fast_forward",
                    "requirement": {
                        "accepts": [
                            {
                                "resource": "https://vl.example/v1/x402/call/emulation.geometric_fast_forward",
                                "payTo": "0x51460A54743427D277F578D573abbab71464F845",
                                "network": "eip155:8453",
                                "asset": "USDC",
                                "maxAmountRequired": "5000",
                            }
                        ]
                    },
                }
            },
        },
    )

    data = operator.latest_requirement_data(tmp_path)

    assert data["status"] == 402
    assert data["resource"].endswith("/v1/x402/call/emulation.geometric_fast_forward")
    assert data["payTo"] == "0x51460A54743427D277F578D573abbab71464F845"


def test_latest_requirement_data_accepts_utf8_bom_capture(tmp_path: Path) -> None:
    # Math: BOM and no-BOM UTF-8 are equivalent byte presentations of the same
    # finite JSON coordinate; the direct 402 vector must dominate stale probes.
    (tmp_path / ".benchmarks" / "agent_market_settlement").mkdir(parents=True)
    (tmp_path / ".benchmarks" / "agent_market_settlement" / "latest_payment_requirement.json").write_text(
        json.dumps(
            {
                "status": 402,
                "capability_id": "api_vli.economic_closure",
                "resource": "https://vl.example/v1/x402/call/api_vli.economic_closure",
                "payTo": "0x51460A54743427D277F578D573abbab71464F845",
                "network": "eip155:8453",
                "asset": "USDC",
                "amount": "1000000",
            }
        ),
        encoding="utf-8-sig",
    )
    operator.write_json(
        tmp_path / ".benchmarks" / "x402_bazaar_launch_requirement_probe" / "latest_x402_bazaar_launch.json",
        {
            "payment_requirement_capture": {
                "result": {
                    "status": 402,
                    "capability_id": "emulation.geometric_fast_forward",
                    "requirement": {
                        "accepts": [
                            {
                                "resource": "https://old.example/v1/x402/call/emulation.geometric_fast_forward",
                                "payTo": "0xold",
                                "maxAmountRequired": "5000",
                            }
                        ]
                    },
                }
            }
        },
    )

    data = operator.latest_requirement_data(tmp_path)

    assert data["capability_id"] == "api_vli.economic_closure"
    assert data["amount"] == "1000000"


def test_requirement_capture_waits_for_manifest_readiness(tmp_path: Path, monkeypatch) -> None:
    # Math: requirement capture is gated by manifest readiness so a transient
    # quick-tunnel DNS miss cannot overwrite the prior payable vector.
    called = False

    def fail_capture(**kwargs):
        nonlocal called
        called = True
        raise AssertionError("capture should be skipped")

    monkeypatch.setattr(operator, "readiness_summary", lambda public_base_url: {"manifest_reachable": False})
    monkeypatch.setattr(operator, "run_requirement_capture", fail_capture)

    state = operator.build_endpoint_state(
        workspace=tmp_path,
        port=8080,
        public_base_url="https://vl.example",
        output_root=tmp_path / ".benchmarks" / "operator",
        execute_live_checks=True,
        capture_requirement=True,
        execute_funding_search=False,
    )

    assert called is False
    assert state["payment_requirement_capture"]["skipped"] is True
    assert state["payment_requirement_capture"]["reason"] == "public_manifest_not_reachable"


def test_run_operator_once_writes_public_mathbyte_endpoint_model(tmp_path: Path) -> None:
    # Math: readiness plus a 402 requirement produces a public endpoint model
    # with byte, versor, and funding-search coordinates.
    operator.write_json(
        tmp_path / ".benchmarks" / "x402_bazaar_launch" / "latest_x402_bazaar_launch.json",
        {
            "mode": "launched",
            "public_base_url": "https://vl.example",
            "readiness": {"manifest_reachable": True, "health_ok": True, "resource_count": 19},
            "payment_requirement_capture": {"active_after_command_returns": True},
        },
    )
    operator.write_json(
        tmp_path / ".benchmarks" / "agent_market_settlement" / "latest_payment_requirement.json",
        {
            "status": 402,
            "capability_id": "emulation.geometric_fast_forward",
            "resource": "https://vl.example/v1/x402/call/emulation.geometric_fast_forward",
            "payTo": "0x51460A54743427D277F578D573abbab71464F845",
            "network": "eip155:8453",
            "asset": "USDC",
            "amount": "5000",
            "requirement_digest": "req-digest",
        },
    )
    operator.write_json(
        tmp_path / ".benchmarks" / "opportunity_radar" / "latest_summary.json",
        {
            "evidence_digest": "radar-digest",
            "opportunities": [{"opportunity_id": "funding-proof-packet-hardening", "priority": 0.91, "kind": "funding"}],
        },
    )
    operator.write_json(
        tmp_path / ".benchmarks" / "funding_operations" / "latest_summary.json",
        {
            "evidence_digest": "funding-digest",
            "channels": [{"channel_id": "x402_agent_paid_compute", "score": 0.72, "blockers": ["missing_funded_live_x402_settlement"]}],
            "bazaar": {"checked": True, "indexed_count": 0},
        },
    )

    result = operator.run_operator_once(
        workspace=tmp_path,
        public_base_url="https://vl.example",
        output_root=tmp_path / ".benchmarks" / "operator",
        execute_funding_search=False,
    )

    model_path = tmp_path / "A_Infra" / "distribution" / "virtual_layer_public_endpoint_model.json"
    model = json.loads(model_path.read_text(encoding="utf-8"))
    assert result["status"] == "ready_for_funded_payer_signature"
    assert model["schema"] == operator.PUBLIC_ENDPOINT_MODEL_SCHEMA
    assert model["mathbyte_encoding"]["byte_profile"]["byte_length"] > 0
    assert model["versor_projection"]["alignment_to_funded_endpoint"] > 0
    assert model["public_basis"]["funding_search"]["top_leads"][0]["lead_id"].startswith("opportunity:")
    assert model["public_basis"]["payment_requirement"]["requirement_digest"] == "req-digest"


def test_public_endpoint_model_suppresses_machine_local_paths(tmp_path: Path) -> None:
    # Math: public projection quotients absolute machine coordinates by the
    # project root, preserving relative evidence refs but hiding host identity.
    operator.write_json(
        tmp_path / ".benchmarks" / "opportunity_radar" / "latest_summary.json",
        {
            "opportunities": [
                {
                    "opportunity_id": "funding-proof-packet-hardening",
                    "priority": 0.91,
                    "kind": "funding",
                    "evidence_refs": [
                        {
                            "benchmark": "proof",
                            "path": r"D:\workspace\Intelligent Emulation\.benchmarks\proof\latest.json",
                            "evidence_digest": "proof-digest",
                            "passed": True,
                        }
                    ],
                }
            ]
        },
    )

    operator.run_operator_once(
        workspace=tmp_path,
        public_base_url="https://vl.example",
        output_root=tmp_path / ".benchmarks" / "operator",
        execute_funding_search=False,
    )

    model = json.loads((tmp_path / "A_Infra" / "distribution" / "virtual_layer_public_endpoint_model.json").read_text(encoding="utf-8"))
    rendered = json.dumps(model)
    assert "D:\\workspace" not in rendered
    assert model["public_basis"]["funding_search"]["top_leads"][0]["evidence_refs"][0]["path"] == ".benchmarks/proof/latest.json"


def test_supervised_quick_tunnel_starts_service_and_terminates_by_default(tmp_path: Path, monkeypatch) -> None:
    # Math: supervision composes tunnel T, service S, and one operator cycle,
    # then removes T/S when keep_running is false.
    created = []
    run_calls = []

    class FakeProcess:
        def __init__(self, pid: int) -> None:
            self.pid = pid
            self.terminated = False

        def poll(self):
            return None

        def terminate(self) -> None:
            self.terminated = True

    def fake_popen(command, **kwargs):
        process = FakeProcess(7000 + len(created))
        created.append({"command": command, "kwargs": kwargs, "process": process})
        return process

    def fake_run_once(**kwargs):
        run_calls.append(kwargs)
        return {"status": "ready_for_funded_payer_signature", "state_digest": "state", "model_digest": "model"}

    monkeypatch.setattr(operator, "find_cloudflared", lambda workspace: "cloudflared")
    monkeypatch.setattr(operator.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(operator, "wait_for_tunnel_url", lambda process: "https://quick.example")
    monkeypatch.setattr(operator, "wait_for_readiness", lambda public_base_url, timeout_seconds: {"manifest_reachable": True})
    monkeypatch.setattr(operator, "run_operator_once", fake_run_once)

    args = operator.argparse.Namespace(
        workspace=str(tmp_path),
        port=8090,
        public_base_url="",
        output_root=str(tmp_path / ".benchmarks" / "operator"),
        payment_signature_file="",
        profile="smoke",
        execute_live_checks=False,
        capture_requirement=True,
        skip_funding_search=True,
        check_bazaar_merchant=False,
        probe_external_sources=False,
        loop=False,
        start_service=True,
        start_quick_tunnel=True,
        start_durable_tunnel=False,
        keep_running=False,
        interval_seconds=300.0,
        max_cycles=0,
        ready_timeout_seconds=1.0,
    )

    result = operator.run_supervised_operator(args)

    assert result["public_base_url"] == "https://quick.example"
    assert [item["name"] for item in result["started_processes"]] == ["cloudflare_quick_tunnel", "virtual_layer_service"]
    assert len(created) == 2
    assert all(item["process"].terminated for item in created)
    assert run_calls[0]["public_base_url"] == "https://quick.example"
    assert run_calls[0]["execute_live_checks"] is True
    assert run_calls[0]["capture_requirement"] is True
