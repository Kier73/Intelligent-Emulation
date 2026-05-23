from __future__ import annotations
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vl_connector import VLConnector, OffloadTask


def _vl(tmp_path: Path) -> VLConnector:
    return VLConnector(root=ROOT, state_root=tmp_path / "state")


# -- Python import interface tests --

def test_compute_vector_add(tmp_path):
    vl = _vl(tmp_path)
    r = vl.compute("vector_add", left=[1, 2, 3], right=[4, 5, 6])
    assert r.output == [5, 7, 9], f"Expected [5,7,9], got {r.output}"
    assert r.proven
    assert r.vl_substrate == "cpu"
    assert r.wall_time_ms > 0
    print(f"  PASS  test_compute_vector_add ({r.wall_time_ms:.1f}ms)")


def test_compute_matmul(tmp_path):
    vl = _vl(tmp_path)
    r = vl.compute("matmul", left=[1, 0, 0, 1], right=[2, 3, 4, 5], size=2)
    assert r.output == [2, 3, 4, 5], f"Expected [2,3,4,5], got {r.output}"
    assert r.proven
    print(f"  PASS  test_compute_matmul ({r.wall_time_ms:.1f}ms)")


def test_compute_unknown_gives_error(tmp_path):
    vl = _vl(tmp_path)
    r = vl.compute("nonexistent_op")
    assert not r.proven
    assert "error" in str(r.output)
    print("  PASS  test_compute_unknown_gives_error")


def test_quine_single_step(tmp_path):
    vl = _vl(tmp_path)
    r = vl.quine("affine", input_x=10, params={"a": 3, "b": 7, "p": 1000})
    assert r.output == 37, f"Expected 37, got {r.output}"
    assert r.proven
    assert r.vl_substrate == "quine"
    print(f"  PASS  test_quine_single_step ({r.wall_time_ms:.1f}ms)")


def test_quine_sequence(tmp_path):
    vl = _vl(tmp_path)
    r = vl.quine("accumulator", inputs=[10, 20, 30], params={"step": 1})
    assert r.output == [11, 21, 31], f"Expected [11,21,31], got {r.output}"
    assert r.proven
    print(f"  PASS  test_quine_sequence ({r.wall_time_ms:.1f}ms)")


def test_fpga_benchmark(tmp_path):
    vl = _vl(tmp_path)
    r = vl.fpga("benchmark", bit_scales=[4, 8], fpga_counts=[1], meta_depths=[2])
    assert r.proven
    assert r.vl_substrate == "fpga"
    print(f"  PASS  test_fpga_benchmark ({r.wall_time_ms:.1f}ms)")


def test_ram_sql_sum(tmp_path):
    vl = _vl(tmp_path)
    r = vl.ram("sum", row_count=100, column="salary")
    assert r.proven
    print(f"  PASS  test_ram_sql_sum ({r.wall_time_ms:.1f}ms)")


def test_compile(tmp_path):
    vl = _vl(tmp_path)
    r = vl.compile("x = 10\ny = x + 20")
    assert r.proven
    assert r.vl_substrate == "compiler"
    print(f"  PASS  test_compile ({r.wall_time_ms:.1f}ms)")


def test_discovery(tmp_path):
    vl = _vl(tmp_path)
    caps = vl.capabilities()
    ids = {c["capability_id"] for c in caps}
    assert "quine.spawn" in ids
    assert "fpga.benchmark" in ids
    assert "emulation.vector_add_i64" in ids
    print(f"  PASS  test_discovery ({len(caps)} capabilities)")


def test_batch(tmp_path):
    vl = _vl(tmp_path)
    tasks = [
        OffloadTask("compute", "vector_add", {"left": [1], "right": [2]}),
        OffloadTask("quine", "nop", {"input_x": 42}),
    ]
    results = vl.batch(tasks)
    assert len(results) == 2
    assert results[0].output == [3]
    assert results[1].output == 42
    assert all(r.proven for r in results)
    print("  PASS  test_batch")


def test_submit_raw_task(tmp_path):
    vl = _vl(tmp_path)
    task = OffloadTask.from_dict({
        "kind": "compute",
        "operation": "vector_add",
        "inputs": {"left": [10, 20], "right": [30, 40]},
    })
    r = vl.submit(task)
    assert r.output == [40, 60]
    assert r.proven
    print("  PASS  test_submit_raw_task")


def test_cli_discover(tmp_path):
    """Test the CLI discover command."""
    result = subprocess.run(
        [sys.executable, str(ROOT / "vl_connector.py"), "discover"],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, f"CLI failed: {result.stderr}"
    data = json.loads(result.stdout)
    assert len(data) > 0
    print(f"  PASS  test_cli_discover ({len(data)} capabilities)")


def test_cli_compute(tmp_path):
    """Test the CLI compute command."""
    payload = json.dumps({"left": [1, 2], "right": [3, 4]})
    result = subprocess.run(
        [sys.executable, str(ROOT / "vl_connector.py"),
         "compute", "vector_add", "--payload", payload],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, f"CLI failed: {result.stderr}"
    data = json.loads(result.stdout)
    assert data["output"] == [4, 6]
    assert data["proven"] is True
    print("  PASS  test_cli_compute")


if __name__ == "__main__":
    tests = [
        test_compute_vector_add,
        test_compute_matmul,
        test_compute_unknown_gives_error,
        test_quine_single_step,
        test_quine_sequence,
        test_fpga_benchmark,
        test_ram_sql_sum,
        test_compile,
        test_discovery,
        test_batch,
        test_submit_raw_task,
        test_cli_discover,
        test_cli_compute,
    ]
    failures = 0
    for t in tests:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                t(Path(tmp))
        except Exception as e:
            failures += 1
            print(f"  FAIL  {t.__name__}: {e}")
            import traceback; traceback.print_exc()

    print(f"\n{'='*60}")
    print(f"  {len(tests) - failures}/{len(tests)} passed, {failures} failed")
    if failures == 0:
        print("  ALL CONNECTOR TESTS PASSED")
    sys.exit(failures)
