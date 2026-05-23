from __future__ import annotations

"""Launch helper for exposing the Virtual Layer x402 surface to Bazaar agents."""

import argparse
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA = "intelligent_emulation.x402_bazaar_launch.v1"
TRYCLOUDFLARE_RE = re.compile(r"https://[A-Za-z0-9-]+\.trycloudflare\.com")


def canonical_json(value: Any) -> str:
    # Math: stable JSON serialization C(x) makes launch packets comparable
    # across repeated runs even when dict insertion order differs.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def parse_cloudflared_url(text: str) -> str:
    # Math: tunnel discovery is a regex projection from process log text to the
    # first public HTTPS origin coordinate.
    match = TRYCLOUDFLARE_RE.search(str(text or ""))
    return match.group(0) if match else ""


def service_environment(
    *,
    public_base_url: str,
    state_root: str = "",
    price_table: Mapping[str, Any] | None = None,
) -> dict[str, str]:
    # Math: deployment env E is a finite map; Bazaar readiness depends on the
    # public origin, facilitator settlement mode, network, asset, and dev-pay=0.
    env = {
        "VL_PUBLIC_BASE_URL": str(public_base_url or "").rstrip("/"),
        "VL_X402_NETWORK": os.environ.get("VL_X402_NETWORK", "eip155:8453"),
        "VL_X402_ASSET": os.environ.get("VL_X402_ASSET", "USDC"),
        "VL_X402_MODE": "facilitator",
        "VL_X402_FACILITATOR_URL": os.environ.get(
            "VL_X402_FACILITATOR_URL",
            "https://api.cdp.coinbase.com/platform/v2/x402",
        ),
        "VL_X402_ENABLE_DEV_PAY": "0",
    }
    if state_root:
        env["VL_STATE_ROOT"] = str(state_root)
    if price_table:
        env["VL_X402_PRICE_TABLE"] = canonical_json(dict(price_table))
    return env


def service_command(port: int) -> list[str]:
    # Math: the service command fixes the local origin L=(host,port) that the
    # public tunnel maps to a Bazaar-visible HTTPS origin.
    return [
        sys.executable,
        "-m",
        "uvicorn",
        "virtual_layer_service:app",
        "--host",
        "0.0.0.0",
        "--port",
        str(int(port)),
    ]


def cloudflared_command(port: int, executable: str = "cloudflared") -> list[str]:
    # Math: the tunnel function T maps local HTTP L to public HTTPS P while the
    # x402 requirement resource remains P/v1/x402/call/{capability_id}.
    return [executable, "tunnel", "--url", f"http://127.0.0.1:{int(port)}"]


def find_cloudflared(workspace: str | Path) -> str:
    # Math: executable discovery is an ordered finite search over PATH and the
    # repo-local tools directory; the first existing coordinate is selected.
    path_hit = shutil.which("cloudflared")
    if path_hit:
        return path_hit
    workspace_path = Path(workspace)
    for candidate in (
        workspace_path / ".tools" / "cloudflared.exe",
        workspace_path / ".tools" / "cloudflared",
    ):
        if candidate.exists():
            return str(candidate)
    return ""


def fetch_json(url: str, *, timeout: float = 10.0) -> tuple[int, dict[str, Any] | None, str]:
    # Math: remote check is a partial function URL->JSON; failures are returned
    # as data so launch packets remain auditable.
    try:
        request = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            text = response.read().decode("utf-8")
            body = json.loads(text) if text else {}
            return int(response.status), body if isinstance(body, dict) else None, ""
    except urllib.error.HTTPError as exc:
        return int(exc.code), None, f"HTTPError: {exc}"
    except Exception as exc:
        return 0, None, f"{type(exc).__name__}: {exc}"


def _pipe_lines(stream: Any, sink: "queue.Queue[str]") -> None:
    # Math: process output is an event sequence; each line is queued so the URL
    # parser can observe the tunnel coordinate without blocking forever.
    try:
        for line in iter(stream.readline, ""):
            if not line:
                break
            sink.put(str(line))
    finally:
        try:
            stream.close()
        except Exception:
            pass


def wait_for_tunnel_url(process: subprocess.Popen[str], *, timeout_seconds: float = 45.0) -> str:
    # Math: URL wait folds a finite prefix of log lines until a public origin
    # appears or the timeout bound is reached.
    lines: "queue.Queue[str]" = queue.Queue()
    for stream in (process.stdout, process.stderr):
        if stream is not None:
            threading.Thread(target=_pipe_lines, args=(stream, lines), daemon=True).start()
    deadline = time.time() + timeout_seconds
    collected = ""
    while time.time() < deadline:
        if process.poll() is not None:
            break
        try:
            line = lines.get(timeout=0.25)
        except queue.Empty:
            continue
        collected += line
        url = parse_cloudflared_url(collected)
        if url:
            return url
    return parse_cloudflared_url(collected)


def readiness_summary(public_base_url: str) -> dict[str, Any]:
    # Math: the quick readiness vector checks the public manifest and resource
    # count before deeper CDP/settlement checks are run.
    base = str(public_base_url or "").rstrip("/")
    health_status, health, health_error = fetch_json(f"{base}/health")
    manifest_status, manifest, manifest_error = fetch_json(f"{base}/v1/x402/manifest")
    resources = manifest.get("resources", []) if isinstance(manifest, Mapping) else []
    return {
        "public_base_url": base,
        "health_status": health_status,
        "health_ok": health_status == 200,
        "health_error": health_error,
        "manifest_status": manifest_status,
        "manifest_reachable": manifest_status == 200 and isinstance(manifest, Mapping),
        "manifest_error": manifest_error,
        "resource_count": int(manifest.get("resource_count") or len(resources) or 0) if isinstance(manifest, Mapping) else 0,
        "dev_pay_enabled": bool(manifest.get("local_development", {}).get("enabled")) if isinstance(manifest, Mapping) else False,
    }


def wait_for_readiness(public_base_url: str, *, timeout_seconds: float = 30.0) -> dict[str, Any]:
    # Math: readiness wait samples the public origin until both health and
    # manifest predicates are true or the finite timeout budget is exhausted.
    deadline = time.time() + timeout_seconds
    latest: dict[str, Any] = {"manifest_reachable": False, "health_ok": False}
    while time.time() < deadline:
        latest = readiness_summary(public_base_url)
        if latest.get("health_ok") and latest.get("manifest_reachable"):
            return latest
        time.sleep(0.5)
    return latest


def write_packet(packet: Mapping[str, Any], output_root: str | Path) -> Path:
    # Math: writing the packet persists the exact launch/readiness vector whose
    # fields decide whether the Bazaar handoff is complete.
    root = Path(output_root)
    root.mkdir(parents=True, exist_ok=True)
    path = root / "latest_x402_bazaar_launch.json"
    path.write_text(json.dumps(dict(packet), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def run_settlement_capture(
    *,
    workspace: Path,
    public_base_url: str,
    payment_signature_file: str,
    output_root: str | Path,
) -> dict[str, Any]:
    # Math: funded settlement capture evaluates pay(PAYMENT-SIGNATURE,
    # resource) and then reduces the transcript to a redacted proof artifact.
    command = [
        sys.executable,
        str(workspace / "A_Infra" / "agent_market_settlement_capture.py"),
        "--base-url",
        str(public_base_url).rstrip("/"),
        "--payment-signature-file",
        str(payment_signature_file),
        "--output-root",
        str(output_root),
    ]
    completed = subprocess.run(command, cwd=str(workspace), text=True, capture_output=True)
    try:
        body = json.loads(completed.stdout)
    except Exception:
        body = {"stdout": completed.stdout}
    return {
        "command": command,
        "returncode": completed.returncode,
        "stderr": completed.stderr,
        "result": body,
    }


def run_requirement_capture(
    *,
    workspace: Path,
    public_base_url: str,
    output_root: str | Path,
    capability_id: str = "",
) -> dict[str, Any]:
    # Math: unpaid capture evaluates the first leg of x402, resource+payload ->
    # PAYMENT-REQUIRED, yielding the exact vector a funded payer must satisfy.
    command = [
        sys.executable,
        str(workspace / "A_Infra" / "agent_market_settlement_capture.py"),
        "--base-url",
        str(public_base_url).rstrip("/"),
        "--output-root",
        str(output_root),
    ]
    if capability_id:
        command.extend(["--capability-id", str(capability_id)])
    completed = subprocess.run(command, cwd=str(workspace), text=True, capture_output=True)
    try:
        body = json.loads(completed.stdout)
    except Exception:
        body = {"stdout": completed.stdout}
    return {
        "command": command,
        "returncode": completed.returncode,
        "stderr": completed.stderr,
        "result": body,
        "latest_requirement_path": str(Path(output_root) / "latest_payment_requirement.json"),
    }


def build_dry_run_packet(*, workspace: Path, port: int, public_base_url: str = "") -> dict[str, Any]:
    # Math: a dry-run packet is the same deployment graph without starting the
    # long-lived service or tunnel processes.
    cloudflared = find_cloudflared(workspace)
    base_url = str(public_base_url or "https://your-trycloudflare-or-host.example").rstrip("/")
    env = service_environment(public_base_url=base_url)
    return {
        "schema": SCHEMA,
        "mode": "dry_run",
        "workspace": str(workspace),
        "cloudflared_found": bool(cloudflared),
        "cloudflared_path": cloudflared,
        "service_command": service_command(port),
        "cloudflared_command": cloudflared_command(port, cloudflared or "cloudflared"),
        "environment": env,
        "readiness_command": [
            sys.executable,
            str(workspace / "A_Infra" / "agent_market_live_check.py"),
            "--public-base-url",
            "${VL_PUBLIC_BASE_URL}",
            "--check-cdp-supported",
            "--discover-cdp-evm-accounts",
            "--verify-coinbase-app-receive-address",
        ],
        "settlement_capture_command": [
            sys.executable,
            str(workspace / "A_Infra" / "agent_market_settlement_capture.py"),
            "--base-url",
            "${VL_PUBLIC_BASE_URL}",
            "--payment-signature-file",
            "payment_signature.json",
        ],
        "payment_requirement_capture_command": [
            sys.executable,
            str(workspace / "A_Infra" / "agent_market_settlement_capture.py"),
            "--base-url",
            "${VL_PUBLIC_BASE_URL}",
        ],
        "first_transaction_note": "Run settlement_capture_command with a funded PAYMENT-SIGNATURE to create the first Bazaar-indexable receipt.",
    }


def launch_with_cloudflared(
    *,
    workspace: Path,
    port: int,
    output_root: str | Path,
    payment_signature_file: str = "",
    capture_requirement: bool = False,
    keep_running: bool = False,
) -> dict[str, Any]:
    # Math: launch composes service S and tunnel T; readiness is evaluated on
    # the discovered public coordinate P=T(S).
    cloudflared = find_cloudflared(workspace)
    if not cloudflared:
        raise FileNotFoundError("cloudflared executable not found")
    tunnel_proc = subprocess.Popen(
        cloudflared_command(port, cloudflared),
        cwd=str(workspace),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    public_url = wait_for_tunnel_url(tunnel_proc)
    service_proc = subprocess.Popen(
        service_command(port),
        cwd=str(workspace / "A_Infra"),
        env={**os.environ, **service_environment(public_base_url=public_url)},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    packet = {
        "schema": SCHEMA,
        "mode": "launched",
        "workspace": str(workspace),
        "service_pid": service_proc.pid,
        "tunnel_pid": tunnel_proc.pid,
        "public_base_url": public_url,
        "environment": service_environment(public_base_url=public_url),
        "readiness": wait_for_readiness(public_url) if public_url else {"manifest_reachable": False},
        "keep_running": keep_running,
    }
    if payment_signature_file and public_url:
        packet["settlement_capture"] = run_settlement_capture(
            workspace=workspace,
            public_base_url=public_url,
            payment_signature_file=payment_signature_file,
            output_root=Path(output_root).parent / "agent_market_settlement",
        )
    elif capture_requirement and public_url:
        packet["payment_requirement_capture"] = run_requirement_capture(
            workspace=workspace,
            public_base_url=public_url,
            output_root=Path(output_root).parent / "agent_market_settlement",
        )
        packet["payment_requirement_capture"]["active_after_command_returns"] = bool(keep_running)
        packet["payment_requirement_capture"]["activity_note"] = (
            "The invoice remains payable only while the service process that issued it is still running."
        )
    packet["packet_path"] = str(write_packet(packet, output_root))
    if not keep_running:
        for proc in (tunnel_proc, service_proc):
            if proc.poll() is None:
                proc.terminate()
    return packet


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI exit is 0 when it produced a launch packet; live-market success
    # remains gated by readiness and funded settlement evidence.
    parser = argparse.ArgumentParser(description="Prepare or launch the Virtual Layer x402 Bazaar surface")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--public-base-url", default="")
    parser.add_argument("--output-root", default=str(Path(__file__).resolve().parents[1] / ".benchmarks" / "x402_bazaar_launch"))
    parser.add_argument("--capture-requirement", action="store_true", help="Capture the unpaid PAYMENT-REQUIRED vector for the first funded transaction.")
    parser.add_argument("--payment-signature-file", default="", help="Optional funded x402 payment payload for first settlement capture.")
    parser.add_argument("--start", action="store_true", help="Start uvicorn and a Cloudflare quick tunnel if cloudflared is installed.")
    parser.add_argument("--keep-running", action="store_true", help="Leave launched service and tunnel processes running after writing the packet.")
    args = parser.parse_args(argv)

    workspace = Path(args.workspace).resolve()
    if args.start:
        packet = launch_with_cloudflared(
            workspace=workspace,
            port=args.port,
            output_root=args.output_root,
            payment_signature_file=args.payment_signature_file,
            capture_requirement=args.capture_requirement,
            keep_running=args.keep_running,
        )
    else:
        packet = build_dry_run_packet(workspace=workspace, port=args.port, public_base_url=args.public_base_url)
        if args.payment_signature_file and args.public_base_url:
            packet["settlement_capture"] = run_settlement_capture(
                workspace=workspace,
                public_base_url=args.public_base_url,
                payment_signature_file=args.payment_signature_file,
                output_root=Path(args.output_root).parent / "agent_market_settlement",
            )
        elif args.capture_requirement and args.public_base_url:
            packet["payment_requirement_capture"] = run_requirement_capture(
                workspace=workspace,
                public_base_url=args.public_base_url,
                output_root=Path(args.output_root).parent / "agent_market_settlement",
            )
            packet["payment_requirement_capture"]["active_after_command_returns"] = "external_service_dependent"
            packet["payment_requirement_capture"]["activity_note"] = (
                "The invoice remains payable only if the external public service that issued it is still running."
            )
        packet["packet_path"] = str(write_packet(packet, args.output_root))
    print(json.dumps(packet, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
