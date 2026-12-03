import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np
import pytest

from host.adversary import (
    FIXED_CONFIG,
    SEARCH_SPACE,
    check_real_budget,
    evaluate_config,
    resolve_plan,
    run_single_study,
)
from host.runner import run_mock_adversarial


def test_sampled_configs_within_bounds():
    """All Optuna-sampled configs stay within SEARCH_SPACE bounds and steps."""
    _, df = run_single_study("tpe", repeat_idx=0, n_trials=12, mode="mock", out_dir=None)
    for name, (low, high, step) in SEARCH_SPACE.items():
        vals = df[name].to_numpy()
        assert np.all(vals >= low)
        assert np.all(vals <= high)
        assert np.all((vals - low) % step == 0)
    for k, v in FIXED_CONFIG.items():
        assert np.all(df[k].to_numpy() == v)


def test_same_seed_reproduces_same_trials():
    """Re-running with the same repeat_idx/seed reproduces identical configs and objectives."""
    _, df1 = run_single_study("tpe", repeat_idx=2, n_trials=10, mode="mock", out_dir=None)
    _, df2 = run_single_study("tpe", repeat_idx=2, n_trials=10, mode="mock", out_dir=None)
    cols = ["cpu_hogs", "hog_priority", "flood_rate", "memory_mb", "seed", "p99_9"]
    assert df1[cols].equals(df2[cols])


def test_run_mock_adversarial_responds_to_hog_priority():
    """hog_priority must materially affect tail latency (below 20 vs optimal band ~32 vs 63)."""
    base = {"cpu_hogs": 8, "flood_rate": 38000, "memory_mb": 160, "crash_at_ms": 2000, "duration_s": 30, "seed": 7}
    x_low = run_mock_adversarial(dict(base, hog_priority=10), n=20000)
    x_mid = run_mock_adversarial(dict(base, hog_priority=32), n=20000)
    x_high = run_mock_adversarial(dict(base, hog_priority=63), n=20000)

    q_low = float(np.quantile(x_low, 0.999))
    q_mid = float(np.quantile(x_mid, 0.999))
    q_high = float(np.quantile(x_high, 0.999))

    assert q_mid > 1.5 * q_low
    assert q_mid > 1.5 * q_high


def test_best_config_is_not_all_max():
    """The worst config found by TPE is not all-parameters-at-maximum."""
    _, df = run_single_study("tpe", repeat_idx=0, n_trials=25, mode="mock", out_dir=None)
    best = df.loc[df["p99_9"].idxmax()]
    all_max = all(int(best[k]) == high for k, (_, high, _) in SEARCH_SPACE.items())
    assert not all_max


def test_real_mode_requires_cmd():
    """Real mode raises a clear error if --cmd template is missing."""
    cfg = {"cpu_hogs": 1, "hog_priority": 10, "flood_rate": 0, "memory_mb": 0, "crash_at_ms": 2000, "duration_s": 30, "seed": 0}
    with pytest.raises(ValueError, match="--cmd"):
        evaluate_config(cfg, mode="real", cmd_template=None)


def test_real_mode_budget_guard_and_plan_real():
    """Budget guard refuses > max_minutes unless --force; --plan real selects TPE(40) + Random(40)."""
    samplers, n_trials, n_repeats = resolve_plan("real")
    assert samplers == ("tpe", "random")
    assert n_trials == 40
    assert n_repeats == 1

    with pytest.raises(ValueError, match="Refusing to start"):
        check_real_budget(n_trials=120, duration_s=30, overhead_s=10.0, max_minutes=60.0, force=False)

    msg, est_min = check_real_budget(n_trials=120, duration_s=30, overhead_s=10.0, max_minutes=60.0, force=True)
    assert est_min == pytest.approx(80.0)
    assert "80.0 min" in msg

    proc = subprocess.run(
        [
            sys.executable, "host/adversary.py",
            "--mode", "real",
            "--cmd", "echo unused",
            "--trials", "120",
            "--max-minutes", "60",
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1
    assert "Refusing to start" in proc.stderr
