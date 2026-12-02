import argparse
import pathlib
import time
import warnings

import numpy as np
import pandas as pd
from scipy.stats import genpareto

try:
    from host.evt import block_bootstrap_ci, fit_pot, p_miss, run_diagnostics
except ModuleNotFoundError:
    from evt import block_bootstrap_ci, fit_pot, p_miss, run_diagnostics


TARGET_P_MISS = 1e-4
FIT_QUANTILE = 0.97


def make_truth(n, xi, sigma, u, zeta, seed, p_stay=0.0):
    """Generate SYNTHETIC latencies: body ~ Uniform(20, u) with prob 1-zeta, else u + GPD(xi, sigma).

    When p_stay > 0, exceedance indicators follow a stationary 2-state Markov chain with
    marginal exceedance probability zeta and mean cluster length 1 / (1 - p_stay).
    """
    rng = np.random.default_rng(seed)
    body = rng.uniform(20.0, u, size=n)
    tail = u + genpareto.rvs(c=xi, scale=sigma, size=n, random_state=rng)

    if p_stay <= 0.0:
        spikes = rng.random(n) < zeta
    else:
        p01 = zeta * (1.0 - p_stay) / (1.0 - zeta)
        spikes = np.empty(n, dtype=bool)
        state = bool(rng.random() < zeta)
        for t in range(n):
            spikes[t] = state
            if state:
                state = bool(rng.random() < p_stay)
            else:
                state = bool(rng.random() < p01)

    return np.where(spikes, tail, body)


def true_p(d, xi, sigma, u, zeta):
    """Exact tail probability P(X > d) for the synthetic mixture (valid for d >= u)."""
    if d < u:
        raise ValueError(f"deadline {d:.2f} < u={u:.2f}")
    return float(zeta * genpareto.sf(d - u, xi, scale=sigma))


def solve_deadline(xi, sigma, u, zeta, target_p=TARGET_P_MISS):
    """Solve for deadline d such that true_p(d) == target_p."""
    return float(u + genpareto.isf(target_p / zeta, xi, scale=sigma))


SCENARIOS = [
    {"name": "SYNTHETIC: Baseline", "xi": 0.2, "sigma": 20.0, "u": 100.0, "zeta": 0.05, "n": 20000, "p_stay": 0.0},
    {"name": "SYNTHETIC: Heavier tail", "xi": 0.5, "sigma": 20.0, "u": 100.0, "zeta": 0.05, "n": 20000, "p_stay": 0.0},
    {"name": "SYNTHETIC: Short sample", "xi": 0.2, "sigma": 20.0, "u": 100.0, "zeta": 0.05, "n": 2000, "p_stay": 0.0},
    {"name": "SYNTHETIC: Short + heavy", "xi": 0.5, "sigma": 20.0, "u": 100.0, "zeta": 0.05, "n": 2000, "p_stay": 0.0},
    {"name": "SYNTHETIC: Light tail", "xi": -0.1, "sigma": 20.0, "u": 100.0, "zeta": 0.05, "n": 20000, "p_stay": 0.0},
    {"name": "SYNTHETIC: Dependence", "xi": 0.2, "sigma": 20.0, "u": 100.0, "zeta": 0.05, "n": 20000, "p_stay": 0.85},
]


def run_single_rep(sc, d, truth, seed, q=FIT_QUANTILE, B=200):
    """Run one synthetic replication of POT fit + block bootstrap CI."""
    x = make_truth(sc["n"], sc["xi"], sc["sigma"], sc["u"], sc["zeta"], seed=seed, p_stay=sc["p_stay"])
    try:
        fit = fit_pot(x, q=q)
        est = p_miss(d, fit)
        lo, hi = block_bootstrap_ci(x, d, q=q, block=200, B=B, alpha=0.05, seed=seed)
        valid = np.isfinite(est) and np.isfinite(lo) and np.isfinite(hi)
        if not valid:
            return {
                "scenario": sc["name"],
                "seed": seed,
                "n": sc["n"],
                "xi_true": sc["xi"],
                "sigma_true": sc["sigma"],
                "u_true": sc["u"],
                "zeta_true": sc["zeta"],
                "p_stay": sc["p_stay"],
                "deadline": d,
                "truth": truth,
                "estimate": np.nan,
                "abs_rel_error": np.nan,
                "ci_low": np.nan,
                "ci_high": np.nan,
                "ci_width": np.nan,
                "covered": False,
                "failed": True,
                "xi_hat": fit["xi"],
                "sigma_hat": fit["sigma"],
                "u_hat": fit["u"],
                "n_exc": fit["n_exc"],
            }
        rel_err = abs(est - truth) / truth
        return {
            "scenario": sc["name"],
            "seed": seed,
            "n": sc["n"],
            "xi_true": sc["xi"],
            "sigma_true": sc["sigma"],
            "u_true": sc["u"],
            "zeta_true": sc["zeta"],
            "p_stay": sc["p_stay"],
            "deadline": d,
            "truth": truth,
            "estimate": float(est),
            "abs_rel_error": float(rel_err),
            "ci_low": float(lo),
            "ci_high": float(hi),
            "ci_width": float(hi - lo),
            "covered": bool(lo <= truth <= hi),
            "failed": False,
            "xi_hat": float(fit["xi"]),
            "sigma_hat": float(fit["sigma"]),
            "u_hat": float(fit["u"]),
            "n_exc": int(fit["n_exc"]),
        }
    except Exception:
        return {
            "scenario": sc["name"],
            "seed": seed,
            "n": sc["n"],
            "xi_true": sc["xi"],
            "sigma_true": sc["sigma"],
            "u_true": sc["u"],
            "zeta_true": sc["zeta"],
            "p_stay": sc["p_stay"],
            "deadline": d,
            "truth": truth,
            "estimate": np.nan,
            "abs_rel_error": np.nan,
            "ci_low": np.nan,
            "ci_high": np.nan,
            "ci_width": np.nan,
            "covered": False,
            "failed": True,
            "xi_hat": np.nan,
            "sigma_hat": np.nan,
            "u_hat": np.nan,
            "n_exc": 0,
        }


def summarize_scenario(sc, df_sc, diag):
    """Compute per-scenario summary metrics from replication rows and seed-0 diagnostics."""
    valid = df_sc[~df_sc["failed"]]
    n_total = len(df_sc)
    fail_frac = float(df_sc["failed"].mean())
    if len(valid) > 0:
        med_est = float(valid["estimate"].median())
        med_rel_err = float(valid["abs_rel_error"].median())
        p90_rel_err = float(valid["abs_rel_error"].quantile(0.90))
        coverage = float(valid["covered"].mean())
        mean_ci_width = float(valid["ci_width"].mean())
    else:
        med_est = np.nan
        med_rel_err = np.nan
        p90_rel_err = np.nan
        coverage = 0.0
        mean_ci_width = np.nan

    flags = diag["flags"]
    return {
        "scenario": sc["name"],
        "n": sc["n"],
        "xi": sc["xi"],
        "R": n_total,
        "deadline_us": round(float(df_sc["deadline"].iloc[0]), 2),
        "truth": float(df_sc["truth"].iloc[0]),
        "median_est": med_est,
        "med_rel_err": med_rel_err,
        "p90_rel_err": p90_rel_err,
        "ci_coverage": coverage,
        "mean_ci_width": mean_ci_width,
        "fail_frac": fail_frac,
        "diag_stability": flags["stability_pass"],
        "diag_qq": flags["qq_pass"],
        "diag_indep": flags["independence_pass"],
        "diag_suff": flags["sufficiency_pass"],
        "theta_seed0": round(float(diag["independence"]["extremal_index"]), 3),
        "diag_status": diag["sufficiency"]["status"],
    }


def format_breaks_paragraph(summary_rows):
    """Generate an honest 'Where the Estimator Breaks' summary directly from observed metrics."""
    by_name = {r["scenario"]: r for r in summary_rows}
    parts = []

    base = by_name.get("SYNTHETIC: Baseline")
    if base:
        parts.append(
            f"Under the ideal Baseline (n={base['n']}, xi={base['xi']}), POT at q={FIT_QUANTILE} achieves "
            f"{base['ci_coverage']*100:.1f}% CI coverage with median estimate {base['median_est']:.2e} "
            f"(truth {base['truth']:.2e}, median rel. error {base['med_rel_err']*100:.1f}%)."
        )

    short = by_name.get("SYNTHETIC: Short sample")
    short_heavy = by_name.get("SYNTHETIC: Short + heavy")
    if short or short_heavy:
        sub = []
        if short:
            sub.append(
                f"Short sample (n={short['n']}, 60 exceedances) yields p90 rel. error "
                f"{short['p90_rel_err']*100:.1f}% and {short['ci_coverage']*100:.1f}% coverage "
                f"(mean CI width {short['mean_ci_width']:.2e})"
            )
        if short_heavy:
            sub.append(
                f"Short + heavy (n={short_heavy['n']}, xi={short_heavy['xi']}) degrades to "
                f"p90 rel. error {short_heavy['p90_rel_err']*100:.1f}%, coverage "
                f"{short_heavy['ci_coverage']*100:.1f}%, and mean CI width {short_heavy['mean_ci_width']:.2e}"
            )
        parts.append("With small samples, variance explodes: " + "; ".join(sub) + ".")

    heavy = by_name.get("SYNTHETIC: Heavier tail")
    if heavy:
        parts.append(
            f"With a heavy tail at large n (xi={heavy['xi']}, n={heavy['n']}), median rel. error is "
            f"{heavy['med_rel_err']*100:.1f}% (p90 {heavy['p90_rel_err']*100:.1f}%) and coverage is "
            f"{heavy['ci_coverage']*100:.1f}%, while wide CIs (mean width {heavy['mean_ci_width']:.2e}) reflect extreme-tail uncertainty."
        )

    light = by_name.get("SYNTHETIC: Light tail")
    if light:
        parts.append(
            f"With a bounded/light tail (xi={light['xi']}), coverage is {light['ci_coverage']*100:.1f}% "
            f"with median rel. error {light['med_rel_err']*100:.1f}% (p90 {light['p90_rel_err']*100:.1f}%): "
            f"fitted negative-xi upper endpoints occasionally sit below or near the target deadline."
        )

    dep = by_name.get("SYNTHETIC: Dependence")
    if dep:
        parts.append(
            f"Under temporal clustering (Dependence, extremal index theta={dep['theta_seed0']}), "
            f"the independence diagnostic flags the violation (diag_indep={dep['diag_indep']}), "
            f"and CI coverage is {dep['ci_coverage']*100:.1f}% (p90 rel. error {dep['p90_rel_err']*100:.1f}%), "
            f"showing how clustering reduces the effective sample size of independent tail excursions."
        )

    return " ".join(parts)


def write_summary_md(summary_rows, path, elapsed_s, R, B):
    lines = [
        "# SYNTHETIC EVT Validation Summary",
        "",
        f"> **Note**: All results below are **SYNTHETIC** data generated from known GPD mixtures "
        f"(`q={FIT_QUANTILE}`, `target_p={TARGET_P_MISS:.0e}`, `R={R}`, `B={B}`, runtime `{elapsed_s:.1f}s`).",
        "",
        "| Scenario | n | xi | Deadline (us) | Truth | Median Est | Med Rel Err | P90 Rel Err | CI Coverage | Mean CI Width | Fail Frac | Stab | QQ | Indep | Suff | theta (seed 0) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | :---: | :---: | ---: |",
    ]
    for r in summary_rows:
        lines.append(
            f"| {r['scenario']} | {r['n']} | {r['xi']:.1f} | {r['deadline_us']:.2f} | "
            f"{r['truth']:.2e} | {r['median_est']:.2e} | {r['med_rel_err']*100:.1f}% | "
            f"{r['p90_rel_err']*100:.1f}% | {r['ci_coverage']*100:.1f}% | "
            f"{r['mean_ci_width']:.2e} | {r['fail_frac']:.3f} | "
            f"{'PASS' if r['diag_stability'] else 'FAIL'} | "
            f"{'PASS' if r['diag_qq'] else 'FAIL'} | "
            f"{'PASS' if r['diag_indep'] else 'FAIL'} | "
            f"{'PASS' if r['diag_suff'] else 'FAIL'} | "
            f"{r['theta_seed0']:.3f} |"
        )

    lines.extend([
        "",
        "## Where the Estimator Breaks",
        "",
        format_breaks_paragraph(summary_rows),
        "",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Run SYNTHETIC EVT validation suite.")
    parser.add_argument("--quick", action="store_true", help="Fast check with R=20, B=50")
    parser.add_argument("--reps", type=int, default=200, help="Number of replications R per scenario (default 200)")
    parser.add_argument("--boot", type=int, default=200, help="Bootstrap resamples B per replication (default 200)")
    args = parser.parse_args()

    R = 20 if args.quick else args.reps
    B = 50 if args.quick else args.boot

    # Time one replication of Baseline first to estimate total runtime
    base_sc = SCENARIOS[0]
    base_d = solve_deadline(base_sc["xi"], base_sc["sigma"], base_sc["u"], base_sc["zeta"], TARGET_P_MISS)
    base_truth = true_p(base_d, base_sc["xi"], base_sc["sigma"], base_sc["u"], base_sc["zeta"])
    t0 = time.perf_counter()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        run_single_rep(base_sc, base_d, base_truth, seed=0, B=B)
    single_s = time.perf_counter() - t0
    est_total_s = single_s * len(SCENARIOS) * R
    print(f"[SYNTHETIC] 1 rep (n={base_sc['n']}, B={B}) took {single_s:.3f}s; "
          f"estimated total for {len(SCENARIOS)}x{R} reps: {est_total_s:.1f}s ({est_total_s/60:.2f} min)")

    all_rows = []
    summary_rows = []
    t_start = time.perf_counter()

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for sc in SCENARIOS:
            d = solve_deadline(sc["xi"], sc["sigma"], sc["u"], sc["zeta"], TARGET_P_MISS)
            truth = true_p(d, sc["xi"], sc["sigma"], sc["u"], sc["zeta"])
            print(f"\n[{sc['name']}] n={sc['n']} xi={sc['xi']} sigma={sc['sigma']} u={sc['u']} "
                  f"zeta={sc['zeta']} -> solved deadline d={d:.2f} us (true_p={truth:.2e})")

            # Diagnostics once on seed 0
            x0 = make_truth(sc["n"], sc["xi"], sc["sigma"], sc["u"], sc["zeta"], seed=0, p_stay=sc["p_stay"])
            diag = run_diagnostics(x0, d, q=FIT_QUANTILE)

            sc_rows = [run_single_rep(sc, d, truth, seed=s, B=B) for s in range(R)]
            all_rows.extend(sc_rows)
            df_sc = pd.DataFrame(sc_rows)
            summary = summarize_scenario(sc, df_sc, diag)
            summary_rows.append(summary)

            print(
                f"  median_est={summary['median_est']:.2e} (truth={truth:.2e}) | "
                f"med_err={summary['med_rel_err']*100:.1f}% | p90_err={summary['p90_rel_err']*100:.1f}% | "
                f"CI_cov={summary['ci_coverage']*100:.1f}% | width={summary['mean_ci_width']:.2e} | "
                f"fail={summary['fail_frac']:.3f} | diag(stab={summary['diag_stability']}, "
                f"qq={summary['diag_qq']}, indep={summary['diag_indep']}, suff={summary['diag_suff']}, "
                f"theta={summary['theta_seed0']})"
            )

    elapsed_s = time.perf_counter() - t_start
    out_dir = pathlib.Path("results")
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "synthetic_validation.csv"
    md_path = out_dir / "synthetic_summary.md"

    pd.DataFrame(all_rows).to_csv(csv_path, index=False)
    write_summary_md(summary_rows, md_path, elapsed_s, R=R, B=B)
    print(f"\n[SYNTHETIC] Completed in {elapsed_s:.1f}s. Saved {csv_path} and {md_path}.")


if __name__ == "__main__":
    main()
