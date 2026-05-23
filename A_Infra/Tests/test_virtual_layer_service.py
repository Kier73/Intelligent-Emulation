from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from virtual_layer_service import ServiceSettings, create_app


A_INFRA = Path(__file__).resolve().parents[1]

WAT_ADD_MUL = (
    "(module "
    "(func $add_mul (export \"add_mul\") "
    "(param $a i32) (param $b i32) (result i32) "
    "local.get $a local.get $b i32.add i32.const 3 i32.mul)"
    ")"
)

CHIP_AND_TRUTH = {"0": 0, "1": 0, "2": 0, "3": 1}


def _client(tmp_path: Path, *, api_keys: tuple[str, ...] = ()) -> TestClient:
    # Math: each test gets an isolated service state root, so usage and receipt
    # coordinates cannot leak across tests.
    settings = ServiceSettings(
        root=A_INFRA,
        state_root=tmp_path / "state",
        api_keys=api_keys,
        unit_price_usd=0.01,
    )
    return TestClient(create_app(settings))


def test_index_and_shallow_health_are_machine_readable(tmp_path: Path) -> None:
    client = _client(tmp_path)
    index = client.get("/").json()
    health = client.get("/health").json()
    assert index["service"] == "Intelligent Emulation"
    assert index["routes"]["call"] == "/v1/call/{capability_id}"
    assert health["status"] == "ok"
    assert health["emulation_present"] is True


def test_api_key_required_when_configured(tmp_path: Path) -> None:
    client = _client(tmp_path, api_keys=("secret-dev-key",))
    denied = client.get("/v1/metering/usage")
    allowed = client.get("/v1/metering/usage", headers={"Authorization": "Bearer secret-dev-key"})
    assert denied.status_code == 401
    assert allowed.status_code == 200
    assert allowed.json()["row_count"] == 0


def test_capability_call_returns_receipt_and_usage(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.post(
        "/v1/call/emulation.vector_add_i64",
        json={"left": [1, 2], "right": [3, 4]},
        headers={"X-Request-ID": "svc-test-vector-add"},
    )
    data = response.json()
    assert response.status_code == 200
    assert data["status"] == "modeled"
    assert data["result"]["result"] == [4, 6]
    assert data["receipt"]["proof"]["proven"] is True
    assert data["usage"]["request_id"] == "svc-test-vector-add"
    assert data["usage"]["billable_units"] > 0

    usage = client.get("/v1/metering/usage").json()
    assert usage["row_count"] == 1
    assert usage["estimated_revenue_usd"] > 0


def test_receipt_lookup_by_digest(tmp_path: Path) -> None:
    client = _client(tmp_path)
    call = client.post("/v1/call/os.boot_proof", json={}).json()
    digest = call["receipt"]["receipt_digest"]
    receipt = client.get(f"/v1/receipts/{digest}").json()
    assert receipt["receipt_digest"] == digest
    assert receipt["proof"]["digest_match"] is True


def test_agent_manifest_exposes_protocol_basis(tmp_path: Path) -> None:
    client = _client(tmp_path)
    manifest = client.get("/v1/agent/manifest").json()
    assert manifest["kind"] == "agent_protocol_manifest"
    assert manifest["node"] == "Virtual Layer Node"
    assert manifest["capability_count"] >= 10
    assert manifest["routes"]["batch"] == "/v1/batch"
    assert manifest["routes"]["procedural_blueprint"] == "/v1/procedural/blueprint"
    assert "mathbyte_model_interpreter" in manifest["goal_vector"]["layers"]
    assert manifest["proof_policy"]["failure_policy"] == "treat_failed_calls_as_route_refinement_data"
    assert manifest["procedural_blueprint_contract"]["call_capability"] == "procedural.blueprint"
    assert manifest["interactive_mathbyte_contract"]["proof_demo_route"] == "/v1/procedural/proof-demo"
    assert manifest["mathbyte10t_contract"]["stream_generate_route"] == "/v1/mathbyte/10t/generate"
    assert manifest["gpu_process_contract"]["run_route"] == "/v1/gpu/processes/{process_id}/run"
    assert "sharded_vector_add" in manifest["self_offload_contract"]["modes"]
    assert manifest["wasm_contract"]["invoke_route"] == "/v1/wasm/invoke"
    assert "browser" in manifest["translation_contract"]["accepted_envelopes"]
    assert manifest["chip_contract"]["compile_route"] == "/v1/chip/compile"
    assert manifest["scaffold_audit_contract"]["route"] == "/v1/scaffold/audit"


def test_route_plan_ranks_vector_add_for_vector_objective(tmp_path: Path) -> None:
    client = _client(tmp_path)
    plan = client.post(
        "/v1/agent/route-plan",
        json={
            "objective": "add two integer vectors with proof",
            "payload": {"left": [1, 2], "right": [3, 4]},
            "limit": 3,
        },
    ).json()
    assert plan["kind"] == "route_plan"
    assert plan["routes"][0]["capability_id"] == "emulation.vector_add_i64"
    assert plan["routes"][0]["payload_template"] == {"left": [], "right": []}


def test_route_plan_surfaces_distributed_agent_frame(tmp_path: Path) -> None:
    # Math: route ranking is a score order over capability text features; the
    # distributed-frame terms should lift the frame route for agent-node work.
    client = _client(tmp_path)
    plan = client.post(
        "/v1/agent/route-plan",
        json={
            "objective": "distributed vector compute for agents across nodes",
            "task": {"kind": "compute", "operation": "vector_add"},
            "payload": {"left": [1, 2], "right": [3, 4], "nodes": []},
            "limit": 5,
        },
    ).json()

    assert plan["kind"] == "route_plan"
    assert "fabric.distributed_agent_frame" in [route["capability_id"] for route in plan["routes"][:2]]


def test_wasm_compile_and_invoke_mathbyte_structure(tmp_path: Path) -> None:
    client = _client(tmp_path)
    compile_response = client.post("/v1/wasm/compile", json={"wat": WAT_ADD_MUL}).json()
    assert compile_response["status"] == "modeled"
    assert compile_response["receipt"]["proof"]["proven"] is True
    compilation = compile_response["result"]
    assert compilation["export_count"] == 1
    assert compilation["instruction_count"] == 8
    codons = compilation["module"]["functions"][0]["codon_chain"]
    assert "ad" in codons
    assert "mu" in codons

    invoke_response = client.post(
        "/v1/wasm/invoke",
        json={"wat": WAT_ADD_MUL, "export": "add_mul", "args": [4, 5]},
    ).json()
    assert invoke_response["status"] == "modeled"
    assert invoke_response["receipt"]["proof"]["proven"] is True
    assert invoke_response["result"]["exact"]["invocation"]["result"] == 27
    assert invoke_response["result"]["navigated_invocation"]["result"] == 27


def test_wasm_invokes_generated_cagi_kernel(tmp_path: Path) -> None:
    # Math: C_AGI builds a finite kernel f:{0,1}^6->{0,1}^2, CHIP lowers its
    # ANF law into WAT, and the A_Infra host replays the same stack program.
    from c_agi.model_vl_compression import ModelVLCompressionEngine

    client = _client(tmp_path)
    engine = ModelVLCompressionEngine(tmp_path / "cagi_state", workspace=A_INFRA.parent / "VL_Dev Folder")
    artifact, _artifact_path, _manifest_path, sidecars = engine.build_and_write(
        model_name="service_test_model",
        architecture=("transformer", "attention", "linear"),
        input_bits=6,
        output_bits=2,
    )
    assert artifact.metrics["chip_target_count"] >= 3
    wat = Path(sidecars["wasm_wat"]).read_text(encoding="utf-8")
    response = client.post("/v1/wasm/invoke", json={"wat": wat, "export": "evaluate", "args": [63]}).json()
    assert response["status"] == "modeled"
    assert response["receipt"]["proof"]["proven"] is True
    assert response["result"]["exact"]["invocation"]["result"] == 3
    assert response["result"]["exact"]["invocation"]["step_count"] == 115


def test_chip_compile_promotes_truth_table_to_targets(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.post(
        "/v1/chip/compile",
        json={"input_bits": 2, "output_bits": 1, "truth_table": CHIP_AND_TRUTH, "module_name": "VL_AND_Cell"},
    ).json()
    assert response["status"] == "modeled"
    assert response["receipt"]["proof"]["proven"] is True
    result = response["result"]
    assert result["program"]["anf_terms"] == ["y0=x0*x1"]
    assert result["validation"]["mismatch_count"] == 0
    assert "assign out[0]" in result["targets"]["verilog"]["code"]
    assert "(export \"evaluate\")" in result["targets"]["wasm"]["wat"]
    assert "ret" in result["targets"]["asm"]["code"]


def test_scaffold_audit_exposes_ranked_debt_frontier(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.post("/v1/scaffold/audit", json={"include_vendor": False, "limit": 10}).json()
    assert response["status"] == "modeled"
    assert response["receipt"]["proof"]["proven"] is True
    result = response["result"]
    assert result["item_count"] >= len(result["items"])
    assert result["frontier_digest"]
    assert "Industry Forms and Approaches" not in json.dumps(result["items"])


def test_translation_accepts_browser_kernel_and_host_task_envelopes(tmp_path: Path) -> None:
    client = _client(tmp_path)
    browser = client.post(
        "/v1/translate/execute",
        json={
            "origin": "browser",
            "browser_event": {"type": "wasm.invoke", "wat": WAT_ADD_MUL, "export": "add_mul", "args": [2, 6]},
        },
    ).json()
    assert browser["status"] == "modeled"
    assert browser["receipt"]["proof"]["proven"] is True
    assert browser["result"]["route"] == "wasm.invoke"
    assert browser["result"]["response"]["result"]["exact"]["invocation"]["result"] == 24

    kernel = client.post("/v1/translate/plan", json={"origin": "kernel", "syscall": "getpid"}).json()
    assert kernel["status"] == "modeled"
    assert kernel["result"]["route"] == "os.syscall_getpid"
    assert kernel["result"]["normalized"]["kind"] == "kernel_event"

    host = client.post(
        "/v1/translate/execute",
        json={
            "origin": "host",
            "task": {"kind": "compute", "operation": "vector_add", "inputs": {"left": [1, 2], "right": [10, 20]}},
            "constraints": {"max_shard_items": 1},
        },
    ).json()
    assert host["status"] == "modeled"
    assert host["result"]["route"] == "self.offload_execute"
    assert host["result"]["response"]["result"]["execution"]["output"] == [11, 22]


def test_batch_call_aggregates_receipts_and_usage(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.post(
        "/v1/batch",
        json={
            "calls": [
                {"label": "add", "capability_id": "emulation.vector_add_i64", "payload": {"left": [1], "right": [2]}},
                {"label": "boot", "capability_id": "os.boot_proof", "payload": {}},
            ]
        },
    ).json()
    assert response["status"] == "modeled"
    assert response["aggregate_proof"]["all_proven"] is True
    assert response["aggregate_proof"]["call_count"] == 2
    assert len(response["aggregate_proof"]["receipt_digests"]) == 2
    assert response["result"]["calls"][0]["response"]["result"]["result"] == [3]


def test_receipt_replay_verifies_stable_proof_coordinate(tmp_path: Path) -> None:
    client = _client(tmp_path)
    call = client.post(
        "/v1/call/emulation.vector_add_i64",
        json={"left": [8, 13], "right": [21, 34]},
    ).json()
    digest = call["receipt"]["receipt_digest"]
    replay = client.post(f"/v1/receipts/{digest}/replay").json()
    assert replay["status"] == "modeled"
    assert replay["comparison"]["replay_verified"] is True
    assert replay["comparison"]["same_receipt_digest"] is True
    assert replay["replay"]["result"]["result"] == [29, 47]


def test_receipt_compare_detects_equivalent_repeated_calls(tmp_path: Path) -> None:
    client = _client(tmp_path)
    first = client.post("/v1/call/os.boot_proof", json={}).json()
    second = client.post("/v1/call/os.boot_proof", json={}).json()
    compare = client.post(
        "/v1/receipts/compare",
        json={"receipt_digests": [first["receipt"]["receipt_digest"], second["receipt"]["receipt_digest"]]},
    ).json()
    assert compare["status"] == "modeled"
    assert compare["equivalent"] is True
    assert compare["receipt_count"] == 2
    assert compare["capability_set"] == ["os.boot_proof"]


def test_operation_graph_executes_referenced_payloads(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.post(
        "/v1/graphs/execute",
        json={
            "nodes": [
                {
                    "id": "seed_vector",
                    "capability_id": "emulation.vector_add_i64",
                    "payload": {"left": [1, 1], "right": [2, 3]},
                },
                {
                    "id": "add_again",
                    "capability_id": "emulation.vector_add_i64",
                    "depends_on": ["seed_vector"],
                    "payload": {
                        "left": {"$from": "seed_vector", "path": "result.result"},
                        "right": [5, 8],
                    },
                },
            ]
        },
    ).json()
    assert response["status"] == "modeled"
    assert response["aggregate_proof"]["all_proven"] is True
    assert response["aggregate_proof"]["executed_count"] == 2
    assert response["steps"][1]["payload"]["left"] == [3, 4]
    assert response["steps"][1]["response"]["result"]["result"] == [8, 12]


def test_operation_graph_rejects_cycles(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.post(
        "/v1/graphs/execute",
        json={
            "nodes": [
                {"id": "a", "capability_id": "emulation.status", "depends_on": ["b"], "payload": {}},
                {"id": "b", "capability_id": "emulation.status", "depends_on": ["a"], "payload": {}},
            ]
        },
    )
    assert response.status_code == 400
    assert "cycle" in response.json()["detail"]


def test_mathbyte_search_finds_attention_chain(tmp_path: Path) -> None:
    client = _client(tmp_path)
    index = client.get("/v1/mathbyte/index").json()
    assert index["status"] == "modeled"
    assert index["result"]["document_count"] >= 100

    response = client.post("/v1/mathbyte/search", json={"query": "attention mechanism", "limit": 3}).json()
    assert response["status"] == "modeled"
    assert response["receipt"]["proof"]["proven"] is True
    results = response["result"]["results"]
    assert results
    assert any("Attention" in item["title"] for item in results)
    attention = next(item for item in results if "Attention" in item["title"])
    chains = attention["codonic_chains"]
    assert any("mm3" in chain["atoms"] and "mt3" in chain["atoms"] for chain in chains)


def test_procedural_blueprint_generates_digest_and_sources(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.post(
        "/v1/procedural/blueprint",
        json={
            "objective": "byte model agent emulation with MathByte interpreter",
            "constraints": {"budget_mode": "zero_upfront", "d_model": 384, "n_heads": 6, "n_layers": 4},
        },
    ).json()
    assert response["status"] == "modeled"
    assert response["receipt"]["proof"]["digest_match"] is True
    blueprint = response["result"]
    assert blueprint["kind"] == "procedural_ai_model_agent_blueprint"
    assert blueprint["blueprint_digest"]
    assert blueprint["dimensions"]["d_model"] == 384
    assert blueprint["model_family"] in {"mathbyte_blt_language_model", "mathbyte_emulation_model", "mathbyte_agent_operator"}
    assert blueprint["mathbyte_sources"]
    assert blueprint["source_references"]["procedural_architecture"][0]["present"] is True
    assert "receipt_only_blueprint" in blueprint["build_modes"]


def test_operation_graph_can_generate_procedural_blueprint(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.post(
        "/v1/graphs/execute",
        json={
            "nodes": [
                {
                    "id": "blueprint",
                    "capability_id": "procedural.blueprint",
                    "payload": {
                        "objective": "agent procedural architecture",
                        "constraints": {"d_model": 256, "n_heads": 4},
                    },
                }
            ]
        },
    ).json()
    assert response["status"] == "modeled"
    assert response["steps"][0]["response"]["result"]["blueprint_digest"]


def test_synthesized_mathbyte_model_interacts_with_lcg(tmp_path: Path) -> None:
    client = _client(tmp_path)
    synth = client.post(
        "/v1/procedural/synthesize",
        json={
            "description": "emulate a linear congruential generator as an interactable MathByte model",
            "constraints": {"system_kind": "linear_congruential_generator", "a": 5, "c": 1, "m": 16},
        },
    ).json()
    assert synth["status"] == "modeled"
    model = synth["result"]["model"]
    assert model["interactable"] is True
    assert model["system_kind"] == "linear_congruential_generator"
    assert model["mathbyte_program"]["codon_atoms"] == ["mu", "ad", "mo"]

    interact = client.post(
        "/v1/procedural/interact",
        json={"model": model, "input": {"seed": 7, "steps": 5}},
    ).json()
    assert interact["status"] == "modeled"
    assert interact["receipt"]["proof"]["proven"] is True
    assert interact["result"]["output"]["sequence"] == [4, 5, 10, 3, 0]
    assert interact["result"]["output"]["final_state"] == 0
    assert interact["result"]["navigation_trace"][0]["op"] == "mu->ad->mo"


def test_procedural_proof_demo_proves_generate_and_emulate_path(tmp_path: Path) -> None:
    client = _client(tmp_path)
    demo = client.post(
        "/v1/procedural/proof-demo",
        json={
            "description": "generate an interactable model that emulates elementwise vector addition",
            "constraints": {"system_kind": "vector_add_i64"},
            "input": {"left": [2, 3, 5], "right": [7, 11, 13]},
        },
    ).json()
    assert demo["status"] == "modeled"
    assert demo["receipt"]["proof"]["digest_match"] is True
    result = demo["result"]
    assert result["proof_claims"]["generated_from_description"] is True
    assert result["proof_claims"]["interactable"] is True
    assert result["proof_claims"]["exact_shadow_verified"] is True
    assert result["interaction"]["output"]["result"] == [9, 14, 18]


def test_operation_graph_synthesizes_then_interacts_with_mathbyte_model(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.post(
        "/v1/graphs/execute",
        json={
            "nodes": [
                {
                    "id": "synthesize",
                    "capability_id": "procedural.synthesize_model",
                    "payload": {
                        "description": "emulate a linear congruential generator",
                        "constraints": {"system_kind": "linear_congruential_generator", "a": 5, "c": 1, "m": 16},
                    },
                },
                {
                    "id": "interact",
                    "capability_id": "procedural.interact_model",
                    "depends_on": ["synthesize"],
                    "payload": {
                        "model": {"$from": "synthesize", "path": "result.model"},
                        "input": {"seed": 7, "steps": 3},
                    },
                },
            ]
        },
    ).json()
    assert response["status"] == "modeled"
    assert response["aggregate_proof"]["all_proven"] is True
    assert response["steps"][1]["response"]["result"]["output"]["sequence"] == [4, 5, 10]


def test_mathbyte10t_architecture_is_streaming_and_reaches_target(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.post("/v1/mathbyte/10t/architecture", json={"constraints": {}}).json()
    assert response["status"] == "modeled"
    summary = response["result"]["summary"]
    assert summary["streaming"] is True
    assert summary["total_parameters"] >= 10_000_000_000_000
    assert summary["target_reached"] is True
    assert summary["tensor_count"] > 10_000
    assert "tensors" not in response["result"]["model"]
    assert "sharding" not in response["result"]["model"]


def test_mathbyte10t_windows_and_parameter_pages_are_coordinate_stable(tmp_path: Path) -> None:
    client = _client(tmp_path)
    model = client.post("/v1/mathbyte/10t/architecture", json={"constraints": {}}).json()["result"]["model"]
    tensor_window = client.post("/v1/mathbyte/10t/tensor-window", json={"model": model, "start": 0, "limit": 4}).json()
    shard_window = client.post("/v1/mathbyte/10t/shard-window", json={"model": model, "start": 10_000, "limit": 2}).json()
    assert tensor_window["status"] == "modeled"
    assert tensor_window["result"]["tensors"][0]["name"] == "local.byte_embedding.weight"
    assert shard_window["status"] == "modeled"
    assert shard_window["result"]["shards"][0]["shard_id"] == 10_000

    page = client.post(
        "/v1/mathbyte/10t/parameter-page",
        json={"model": model, "tensor_name": "layers.0.attn.q_proj.weight", "start": 0, "length": 6},
    ).json()
    single = client.post(
        "/v1/mathbyte/10t/parameter-page",
        json={"model": model, "tensor_name": "layers.0.attn.q_proj.weight", "start": 5, "length": 1},
    ).json()
    assert page["status"] == "modeled"
    assert page["result"]["values"][5] == single["result"]["values"][0]


def test_mathbyte10t_projection_and_state_journal(tmp_path: Path) -> None:
    client = _client(tmp_path)
    model = client.post("/v1/mathbyte/10t/architecture", json={"constraints": {}}).json()["result"]["model"]
    projection = client.post(
        "/v1/mathbyte/10t/prefix-projection",
        json={"model": model, "tensor_name": "layers.0.attn.q_proj.weight", "vector": [1, 0.5], "row_count": 2},
    ).json()
    assert projection["status"] == "modeled"
    assert projection["receipt"]["proof"]["proven"] is True
    assert len(projection["result"]["projection"]["outputs"]) == 2

    commit = client.post(
        "/v1/mathbyte/10t/state/commit",
        json={"model": model, "state": {"cursor": 1, "note": "persist"}, "label": "test"},
    ).json()
    read = client.get(f"/v1/mathbyte/10t/state/{model['model_id']}").json()
    assert commit["status"] == "modeled"
    assert read["status"] == "modeled"
    assert read["result"]["chain_valid"] is True
    assert read["result"]["journal_length"] == 1


def test_mathbyte10t_generate_streams_jsonl_and_persists_session(tmp_path: Path) -> None:
    client = _client(tmp_path)
    with client.stream(
        "POST",
        "/v1/mathbyte/10t/generate",
        json={"prompt": "VL", "steps": 2, "width": 4, "constraints": {}},
    ) as response:
        assert response.status_code == 200
        rows = [json.loads(line) for line in response.iter_lines() if line]
    assert rows[0]["event"] == "session_start"
    assert rows[1]["event"] == "byte"
    assert rows[2]["event"] == "byte"
    assert rows[-1]["event"] == "final"
    assert rows[-1]["result"]["status"] == "modeled"
    assert rows[-1]["result"]["result"]["event_count"] == 2


def test_gpu_process_runs_kernel_and_commits_mathbyte_state(tmp_path: Path) -> None:
    client = _client(tmp_path)
    create = client.post(
        "/v1/gpu/processes",
        json={"description": {"purpose": "self-emulated GPU process"}, "config": {"process_id": "gpu_process_test"}},
    ).json()
    assert create["status"] == "modeled"
    process_id = create["result"]["process"]["process_id"]

    run = client.post(
        f"/v1/gpu/processes/{process_id}/run",
        json={"operation": "vector_add_i64", "inputs": {"left": [1, 2, -3], "right": [4, 5, 6]}},
    ).json()
    assert run["status"] == "modeled"
    assert run["result"]["output"]["result"] == [5, 7, 3]
    assert run["receipt"]["proof"]["proven"] is True
    assert run["result"]["chain_valid"] is True

    matmul = client.post(
        f"/v1/gpu/processes/{process_id}/run",
        json={"operation": "matmul_i64", "inputs": {"size": 2, "left": [1, 2, 3, 4], "right": [5, 6, 7, 8]}},
    ).json()
    assert matmul["status"] == "modeled"
    assert matmul["result"]["output"]["result"] == [19, 22, 43, 50]
    assert matmul["receipt"]["proof"]["proven"] is True

    read = client.get(f"/v1/gpu/processes/{process_id}", params={"limit": 2}).json()
    assert read["status"] == "modeled"
    assert read["result"]["event_count"] == 2
    assert read["result"]["chain_valid"] is True

    commit = client.post(
        f"/v1/gpu/processes/{process_id}/commit-mathbyte-state",
        json={"constraints": {}, "label": "gpu-process-test"},
    ).json()
    assert commit["status"] == "modeled"
    model_id = commit["result"]["mathbyte_commit"]["commit"]["model_id"]
    state = client.get(f"/v1/mathbyte/10t/state/{model_id}").json()
    assert state["status"] == "modeled"
    assert state["result"]["chain_valid"] is True
    assert state["result"]["journal_length"] == 1


def test_self_offload_shards_work_and_records_trace(tmp_path: Path) -> None:
    client = _client(tmp_path)
    payload = {
        "objective": "scale vector addition through recursive self-offload",
        "task": {
            "kind": "compute",
            "operation": "vector_add",
            "inputs": {"left": [1, 2, 3, 4, 5], "right": [10, 20, 30, 40, 50]},
        },
        "constraints": {"max_shard_items": 2},
    }
    plan = client.post("/v1/self/offload-plan", json=payload).json()
    assert plan["status"] == "modeled"
    assert plan["result"]["mode"] == "sharded_vector_add"
    assert plan["result"]["child_call_count"] == 3

    execute = client.post("/v1/self/offload", json=payload).json()
    assert execute["status"] == "modeled"
    assert execute["receipt"]["proof"]["proven"] is True
    assert execute["result"]["execution"]["output"] == [11, 22, 33, 44, 55]
    assert execute["result"]["execution"]["shard_count"] == 3
    assert len(execute["result"]["child_receipt_digests"]) == 3

    trace = client.get("/v1/self/offload-trace", params={"limit": 1}).json()
    assert trace["status"] == "modeled"
    assert trace["result"]["event_count"] == 1
    assert trace["result"]["chain_valid"] is True


def test_self_offload_can_route_into_gpu_process_layer(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.post(
        "/v1/self/offload",
        json={
            "objective": "offload matrix multiply onto the internal GPU process layer",
            "task": {
                "kind": "compute",
                "operation": "matmul",
                "inputs": {"size": 2, "left": [1, 2, 3, 4], "right": [5, 6, 7, 8]},
            },
            "constraints": {"layer": "gpu_process", "process_id": "self_offload_gpu_test"},
        },
    ).json()
    assert response["status"] == "modeled"
    assert response["receipt"]["proof"]["proven"] is True
    assert response["result"]["plan"]["mode"] == "gpu_process"
    assert response["result"]["execution"]["output"] == [19, 22, 43, 50]
