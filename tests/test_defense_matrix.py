import json
import pathlib
import sys
from argparse import Namespace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np
import pytest

from host import defense_matrix


def _args(tmp_path, fresh=2):
    return Namespace(
        trials=1,
        duration=12,
        fresh=fresh,
        long_duration=12,
        deadline_us=5000.0,
        out=str(tmp_path),
        defense="none",
        seed=1,
        cmd="unused",
    )


def _runner(fail_fresh=(), fail_long=False, incomplete_long=False):
    def run(cfg, outdir, template, defense):
        if outdir.parent.name == "fresh" and int(outdir.name[1:]) in fail_fresh:
            outdir.mkdir(parents=True, exist_ok=True)
            (outdir / "error.txt").write_text("injected fresh failure", encoding="utf-8")
            return None
        if outdir.name == "long" and fail_long:
            outdir.mkdir(parents=True, exist_ok=True)
            (outdir / "error.txt").write_text("injected long failure", encoding="utf-8")
            return None
        count = defense_matrix._expected_samples(cfg["duration_s"])
        if outdir.name == "long" and incomplete_long:
            count -= 1
        return np.full(count, 100.0)

    return run


def _result(tmp_path):
    return json.loads((tmp_path / "none" / "result.json").read_text(encoding="utf-8"))


def test_matrix_records_complete_success(tmp_path):
    assert defense_matrix.run_matrix(_args(tmp_path), _runner()) == 0
    result = _result(tmp_path)
    assert result["status"] == "complete"
    assert result["trials"]["tpe"]["valid"] == 1
    assert result["trials"]["random"]["valid"] == 1
    assert [run["status"] for run in result["fresh_reruns"]] == ["complete", "complete"]
    assert result["long_run"]["status"] == "complete"


def test_matrix_accepts_zero_lateness_samples(tmp_path):
    def zero_runner(cfg, outdir, template, defense):
        return np.zeros(defense_matrix._expected_samples(cfg["duration_s"]))

    assert defense_matrix.run_matrix(_args(tmp_path, fresh=0), zero_runner) == 0
    result = _result(tmp_path)
    assert result["status"] == "complete"
    assert result["search_p99_9_of_worst"] == 0
    assert result["long_run"]["p99_9"] == 0


def test_matrix_rejects_negative_lateness_samples():
    cfg = {"duration_s": 12}
    samples = np.zeros(defense_matrix._expected_samples(cfg["duration_s"]))
    samples[0] = -1
    with pytest.raises(ValueError, match="non-negative finite"):
        defense_matrix._validate_samples(samples, cfg)


@pytest.mark.parametrize("bad_value", [np.nan, np.inf, -np.inf])
def test_matrix_rejects_nonfinite_lateness_samples(bad_value):
    cfg = {"duration_s": 12}
    samples = np.zeros(defense_matrix._expected_samples(cfg["duration_s"]))
    samples[0] = bad_value
    with pytest.raises(ValueError, match="non-negative finite"):
        defense_matrix._validate_samples(samples, cfg)


def test_matrix_rejects_incomplete_sample_set():
    cfg = {"duration_s": 12}
    samples = np.zeros(defense_matrix._expected_samples(cfg["duration_s"]) - 1)
    with pytest.raises(ValueError, match="expected 1200"):
        defense_matrix._validate_samples(samples, cfg)


@pytest.mark.parametrize("deadline", [np.nan, np.inf, -np.inf])
def test_matrix_rejects_nonfinite_deadline(tmp_path, deadline, capsys):
    args = _args(tmp_path)
    args.deadline_us = deadline
    assert defense_matrix.run_matrix(args, _runner()) == 1
    assert "deadline-us must be finite and positive" in capsys.readouterr().err
    assert not (tmp_path / "none").exists()


def test_matrix_records_one_failed_fresh_run(tmp_path):
    assert defense_matrix.run_matrix(_args(tmp_path), _runner(fail_fresh=(0,))) == 1
    result = _result(tmp_path)
    assert result["status"] == "partial"
    assert [run["status"] for run in result["fresh_reruns"]] == ["failed", "complete"]
    assert result["fresh_reruns"][0]["error"] == "injected fresh failure"


def test_matrix_records_all_failed_fresh_runs(tmp_path):
    assert defense_matrix.run_matrix(_args(tmp_path), _runner(fail_fresh=(0, 1))) == 1
    result = _result(tmp_path)
    assert result["status"] == "partial"
    assert [run["status"] for run in result["fresh_reruns"]] == ["failed", "failed"]


def test_matrix_records_unstarted_fresh_runs_when_search_fails(tmp_path):
    def failed_run(cfg, outdir, template, defense):
        outdir.mkdir(parents=True, exist_ok=True)
        (outdir / "error.txt").write_text("injected optimizer failure", encoding="utf-8")
        return None

    assert defense_matrix.run_matrix(_args(tmp_path), failed_run) == 1
    result = _result(tmp_path)
    assert result["status"] == "failed"
    assert [run["status"] for run in result["fresh_reruns"]] == ["not_run", "not_run"]
    assert result["long_run"]["status"] == "not_run"


@pytest.mark.parametrize("incomplete", [False, True])
def test_matrix_rejects_failed_or_incomplete_long_run(tmp_path, incomplete):
    runner = _runner(fail_long=not incomplete, incomplete_long=incomplete)
    assert defense_matrix.run_matrix(_args(tmp_path, fresh=0), runner) == 1
    result = _result(tmp_path)
    assert result["status"] == "partial"
    assert result["long_run"]["status"] == "failed"


def test_matrix_refuses_existing_output_directory(tmp_path):
    (tmp_path / "none").mkdir()
    assert defense_matrix.run_matrix(_args(tmp_path), _runner()) == 1
    assert not (tmp_path / "none" / "result.json").exists()


def test_matrix_reports_result_write_failure(tmp_path, monkeypatch, capsys):
    def fail_write(root, result):
        raise OSError("injected disk write failure")

    monkeypatch.setattr(defense_matrix, "_write_result", fail_write)
    assert defense_matrix.run_matrix(_args(tmp_path), _runner()) == 1
    assert "could not write result.json" in capsys.readouterr().err
