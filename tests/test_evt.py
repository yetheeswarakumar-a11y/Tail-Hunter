import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import matplotlib
matplotlib.use("Agg")

import numpy as np
import pytest

from host.evt import (
    block_bootstrap_ci,
    check_sufficiency,
    fit_pot,
    gpd_qq,
    independence_diagnostics,
    p_miss,
    run_diagnostics,
    threshold_stability,
)
from host.synthetic import make_truth, solve_deadline, true_p


def test_p_miss_raises_below_threshold():
    """1. p_miss must raise ValueError when deadline d < threshold u."""
    x = make_truth(n=2000, xi=0.2, sigma=20.0, u=100.0, zeta=0.05, seed=0)
    fit = fit_pot(x, q=0.97)
    with pytest.raises(ValueError, match="below threshold"):
        p_miss(fit["u"] - 1.0, fit)


def test_make_truth_and_true_p_consistency():
    """2. Solved deadline reproduces target true_p=1e-4 within 1%."""
    for xi in (-0.1, 0.2, 0.5):
        d = solve_deadline(xi=xi, sigma=20.0, u=100.0, zeta=0.05, target_p=1e-4)
        p = true_p(d, xi=xi, sigma=20.0, u=100.0, zeta=0.05)
        assert abs(p - 1e-4) / 1e-4 < 0.01


def test_recovery_moderate_probability():
    """3. Pure-GPD-tail recovery at p~1e-3 (n=20000, 30 reps): med rel err < 0.25, med log10 ratio within +-0.1."""
    xi, sigma, u, zeta = 0.2, 20.0, 100.0, 0.05
    d = solve_deadline(xi, sigma, u, zeta, target_p=1e-3)
    truth = true_p(d, xi, sigma, u, zeta)

    ests = []
    for seed in range(30):
        x = make_truth(n=20000, xi=xi, sigma=sigma, u=u, zeta=zeta, seed=seed)
        fit = fit_pot(x, q=0.97)
        ests.append(p_miss(d, fit))

    ests = np.asarray(ests)
    med_rel_err = float(np.median(np.abs(ests - truth) / truth))
    med_log10 = float(np.median(np.log10(ests / truth)))
    assert med_rel_err < 0.25
    assert abs(med_log10) <= 0.1


def test_recovery_hard_probability():
    """4. Recovery at p~1e-4 (n=20000, 30 reps): median abs rel error < 0.5 (full run observed 0.301)."""
    xi, sigma, u, zeta = 0.2, 20.0, 100.0, 0.05
    d = solve_deadline(xi, sigma, u, zeta, target_p=1e-4)
    truth = true_p(d, xi, sigma, u, zeta)

    ests = []
    for seed in range(30):
        x = make_truth(n=20000, xi=xi, sigma=sigma, u=u, zeta=zeta, seed=seed)
        fit = fit_pot(x, q=0.97)
        ests.append(p_miss(d, fit))

    ests = np.asarray(ests)
    med_rel_err = float(np.median(np.abs(ests - truth) / truth))
    assert med_rel_err < 0.5


def test_ci_coverage_smoke():
    """5. Block bootstrap 95% CI coverage smoke test (20 reps, B=40) to run under 30s total.

    Note: Full synthetic validation (R=200, B=100) observed 90.0% coverage on Baseline
    and 78.5%-82.5% on short n=2000 samples. Loose >= 0.75 threshold checks smoke behavior.
    """
    xi, sigma, u, zeta = 0.2, 20.0, 100.0, 0.05
    d = solve_deadline(xi, sigma, u, zeta, target_p=1e-4)
    truth = true_p(d, xi, sigma, u, zeta)

    covered = 0
    for seed in range(20):
        x = make_truth(n=20000, xi=xi, sigma=sigma, u=u, zeta=zeta, seed=seed)
        lo, hi = block_bootstrap_ci(x, d, q=0.98, block=200, B=40, alpha=0.05, seed=seed)
        if lo <= truth <= hi:
            covered += 1

    coverage = covered / 20.0
    assert coverage >= 0.75


def test_block_bootstrap_reports_failed_replicates(monkeypatch):
    import host.evt as evt

    def fail_fit(x, q=0.99):
        raise ValueError("injected fit failure")

    monkeypatch.setattr(evt, "fit_pot", fail_fit)
    x = make_truth(n=2000, xi=0.2, sigma=20.0, u=100.0, zeta=0.05, seed=11)
    d = solve_deadline(0.2, 20.0, 100.0, 0.05, target_p=1e-3)

    with pytest.warns(RuntimeWarning, match="8 of 8 replicates failed"):
        ci = block_bootstrap_ci(x, d, q=0.97, block=100, B=8, seed=2)

    assert np.isnan(ci).all()


def test_block_bootstrap_requires_positive_replicate_count():
    with pytest.raises(ValueError, match="B must be positive"):
        block_bootstrap_ci(np.arange(1, 10), d=20, B=0)


def test_independence_diagnostic_iid_vs_clustered():
    """6. Independence diagnostic passes on iid data and fails on clustered data."""
    x_iid = make_truth(n=20000, xi=0.2, sigma=20.0, u=100.0, zeta=0.05, seed=0, p_stay=0.0)
    x_dep = make_truth(n=20000, xi=0.2, sigma=20.0, u=100.0, zeta=0.05, seed=0, p_stay=0.85)

    res_iid = independence_diagnostics(x_iid, q=0.97)
    res_dep = independence_diagnostics(x_dep, q=0.97)

    assert res_iid["independent_pass"] is True
    assert res_iid["extremal_index"] >= 0.75
    assert res_dep["independent_pass"] is False
    assert res_dep["extremal_index"] < 0.5


def test_sufficiency_warnings_and_not_estimable():
    """7. n_exc < 50 emits UserWarning; deadline 30x observed max reports 'not estimable'."""
    x = make_truth(n=2000, xi=0.2, sigma=20.0, u=100.0, zeta=0.05, seed=0)
    fit = fit_pot(x, q=0.98)  # 40 exceedances < 50
    with pytest.warns(UserWarning, match="low exceedance count"):
        res_low = check_sufficiency(x, d=200.0, q=0.98, fit=fit, min_exc=50)
    assert res_low["sufficient_exc"] is False
    assert "expected_exceed_deadline" in res_low
    assert res_low["status"] == "low confidence"

    x_max = float(np.max(x))
    fit_full = fit_pot(x, q=0.97)
    with pytest.warns(UserWarning, match="not estimable"):
        res_far = check_sufficiency(x, d=30.0 * x_max, q=0.97, fit=fit_full, min_exc=50)
    assert res_far["status"] == "not estimable"
    assert res_far["estimable"] is False


def test_known_limitation_short_heavy_tail_diagnostics_fire():
    """8. Known limitation: with n=2000, xi=0.5, QQ or sufficiency diagnostics fire on problematic seeds."""
    d = solve_deadline(xi=0.5, sigma=20.0, u=100.0, zeta=0.05, target_p=1e-4)
    qq_fails = 0
    suff_fails = 0
    for seed in range(25):
        x = make_truth(n=2000, xi=0.5, sigma=20.0, u=100.0, zeta=0.05, seed=seed)
        fit = fit_pot(x, q=0.97)
        qq = gpd_qq(x, q=0.97, fit=fit)
        suff = check_sufficiency(x, d=d, q=0.97, fit=fit)
        if not qq["qq_pass"]:
            qq_fails += 1
        if not (suff["sufficient_exc"] and suff["estimable"]):
            suff_fails += 1

    assert (qq_fails + suff_fails) > 0


def test_threshold_stability_pure_gpd_vs_contaminated():
    """9. Threshold stability passes on Pure GPD and fails when Uniform body contaminates the scan."""
    x_pure = make_truth(n=20000, xi=0.2, sigma=20.0, u=100.0, zeta=1.0, seed=0)
    d_pure = solve_deadline(xi=0.2, sigma=20.0, u=100.0, zeta=1.0, target_p=1e-4)
    diag_pure = run_diagnostics(x_pure, d=d_pure, q=0.97)
    assert diag_pure["flags"]["stability_pass"] is True

    # Wide scan starting at 0.90 on pure GPD should also pass
    stab_pure_wide = threshold_stability(x_pure, quantiles=np.round(np.arange(0.90, 0.996, 0.005), 4))
    assert stab_pure_wide["stable"] is True

    # Contaminated scan starting at 0.90 on mixture whose tail begins at q=0.95 must fail
    x_mix = make_truth(n=20000, xi=0.2, sigma=20.0, u=100.0, zeta=0.05, seed=0)
    stab_mix_wide = threshold_stability(x_mix, quantiles=np.round(np.arange(0.90, 0.996, 0.005), 4))
    assert stab_mix_wide["stable"] is False
