import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np

from host.check_contract import validate_contract
from host.report import generate_report
from host.report import _data_category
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


def test_report_data_categories_keep_synthetic_distinct():
    assert _data_category("SYNTHETIC EVT VALIDATION") == "SYNTHETIC"
    assert _data_category("CONTRACT TEST (MOCK)") == "MOCK"
    assert _data_category("REAL QNX") is None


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


def test_contract_rejects_invalid_minimum_row_count():
    for min_rows in (-1, 1.5, True, "1"):
        ok, message = validate_contract("unused.csv", "unused.json", min_rows=min_rows)
        assert not ok
        assert message == "CONTRACT FAIL: min_rows must be a non-negative integer"


def test_contract_rejects_non_ascii_latency_digits(tmp_path):
    lat_p = tmp_path / "lat.csv"
    sum_p = tmp_path / "sum.json"
    lat_p.write_text("١\n", encoding="utf-8")
    sum_p.write_text(json.dumps({
        "n_samples": 1, "restarts": 0, "recovery_ms": [], "dropped": 0,
    }), encoding="utf-8")

    ok, message = validate_contract(lat_p, sum_p, min_rows=1)
    assert not ok
    assert "not a strict integer" in message


def test_contract_accepts_zero_and_rejects_negative_lateness(tmp_path):
    lat_p = tmp_path / "lat.csv"
    sum_p = tmp_path / "sum.json"
    vals = np.random.default_rng(4).integers(1, 200, size=1200)
    vals[0] = 0
    np.savetxt(lat_p, vals, fmt="%d")
    sum_p.write_text(json.dumps({
        "n_samples": len(vals), "restarts": 0, "recovery_ms": [], "dropped": 0,
    }))
    assert validate_contract(lat_p, sum_p)[0] is True

    vals[0] = -1
    np.savetxt(lat_p, vals, fmt="%d")
    assert validate_contract(lat_p, sum_p)[0] is False


def test_contract_rejects_out_of_range_numeric_values(tmp_path):
    lat_p = tmp_path / "lat.csv"
    sum_p = tmp_path / "sum.json"
    vals = np.random.default_rng(7).integers(1, 200, size=1200)
    np.savetxt(lat_p, vals, fmt="%d")
    sum_p.write_text(json.dumps({
        "n_samples": len(vals), "restarts": 0, "recovery_ms": [10**400], "dropped": 0,
    }))
    ok, message = validate_contract(lat_p, sum_p)
    assert not ok
    assert "recovery_ms[0]" in message

    lat_p.write_text("9223372036854775808\n" + "\n".join(str(int(v)) for v in vals[1:]))
    sum_p.write_text(json.dumps({
        "n_samples": len(vals), "restarts": 0, "recovery_ms": [], "dropped": 0,
    }))
    ok, message = validate_contract(lat_p, sum_p)
    assert not ok
    assert "int64 range" in message


def test_adversary_real_mode_end_to_end(tmp_path):
    """End-to-end adversary --mode real against tests/fake_runner.py passes contract check."""
    cmd = f'"{sys.executable}" tests/fake_runner.py {{cfg}} {{out}}'
    proc = subprocess.run(
        [
            sys.executable,
            "host/adversary.py",
            "--mode", "real",
            "--cmd", cmd,
            "--trials", "2",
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
