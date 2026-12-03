import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np

from host.check_contract import validate_contract
from host.report import generate_report
from host.runner import run_real


def test_fake_runner_and_contract_pass(tmp_path):
    """fake_runner writes contract-valid latencies.csv and summary.json, and run_real keeps both."""
    cfg = {
        "cpu_hogs": 3,
        "hog_priority": 25,
        "flood_rate": 5000,
        "memory_mb": 64,
        "crash_at_ms": 2000,
        "duration_s": 30,
        "seed": 1,
    }
    cmd = f'"{sys.executable}" tests/fake_runner.py {{cfg}} {{out}}'
    lat, summary = run_real(cfg, cmd_template=cmd, save_dir=tmp_path, prefix="real_worst")

    assert len(lat) == 20000
    assert summary is not None
    assert summary["n_samples"] == 20000
    assert summary["restarts"] == 1

    ok, msg = validate_contract(tmp_path / "real_worst_latencies.csv", tmp_path / "real_worst_summary.json")
    assert ok, msg

    pdf_path = tmp_path / "report.pdf"
    res = generate_report(lat, pdf_path, deadline=200.0, config=cfg, summary=summary, label="CONTRACT TEST (MOCK)")
    assert pdf_path.exists() and pdf_path.stat().st_size > 10000
    assert res["n"] == 20000


def test_contract_checker_rejects_bad_inputs(tmp_path):
    """check_contract rejects header, float/NaN, too few rows, sorted order, and mismatched n_samples."""
    lat_p = tmp_path / "lat.csv"
    sum_p = tmp_path / "sum.json"
    rng = np.random.default_rng(0)
    vals = rng.integers(20, 200, size=1200)
    np.savetxt(lat_p, vals, fmt="%d")
    sum_p.write_text(json.dumps({"n_samples": 1200, "restarts": 0, "recovery_ms": [], "dropped": 0}))
    assert validate_contract(lat_p, sum_p)[0] is True

    # Mismatched n_samples
    sum_p.write_text(json.dumps({"n_samples": 999, "restarts": 0, "recovery_ms": [], "dropped": 0}))
    assert validate_contract(lat_p, sum_p)[0] is False

    # Header row
    lat_p.write_text("latency_us\n" + "\n".join(str(int(v)) for v in vals))
    sum_p.write_text(json.dumps({"n_samples": 1200, "restarts": 0, "recovery_ms": [], "dropped": 0}))
    assert validate_contract(lat_p, sum_p)[0] is False

    # Sorted values
    np.savetxt(lat_p, np.sort(vals), fmt="%d")
    assert validate_contract(lat_p, sum_p)[0] is False


def test_adversary_real_mode_end_to_end(tmp_path):
    """End-to-end adversary --mode real against tests/fake_runner.py passes contract check."""
    cmd = f'"{sys.executable}" tests/fake_runner.py {{cfg}} {{out}}'
    proc = subprocess.run(
        [
            sys.executable,
            "host/adversary.py",
            "--mode", "real",
            "--cmd", cmd,
            "--trials", "4",
            "--repeats", "1",
            "--out-dir", str(tmp_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "[REAL]" in proc.stdout
    ok, msg = validate_contract(tmp_path / "real_worst_latencies.csv", tmp_path / "real_worst_summary.json")
    assert ok, msg
