import warnings

import numpy as np
from scipy.stats import genpareto
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.tsa.stattools import acf


def fit_pot(x, q=0.99):
    """Peaks-over-threshold: fit a Generalized Pareto to exceedances."""
    x = np.asarray(x, dtype=float)
    u = float(np.quantile(x, q))
    exc = x[x > u] - u
    if len(exc) < 2:
        raise ValueError(f"too few exceedances ({len(exc)}) above u={u:.2f} to fit GPD")
    xi, _, sigma = genpareto.fit(exc, floc=0)
    return dict(u=u, xi=float(xi), sigma=float(sigma), zeta=float(np.mean(x > u)), n_exc=int(len(exc)))


def p_miss(d, fit):
    """P(latency > d). Only valid for d >= threshold u."""
    if d < fit["u"]:
        raise ValueError("deadline %.1f is below threshold u=%.1f; use the empirical estimate" % (d, fit["u"]))
    return float(fit["zeta"] * genpareto.sf(d - fit["u"], fit["xi"], scale=fit["sigma"]))


def block_bootstrap_ci(x, d, q=0.99, block=200, B=300, alpha=0.05, seed=0):
    """Block bootstrap keeps time correlation so bounds are not overconfident."""
    if B <= 0:
        raise ValueError("B must be positive")
    x = np.asarray(x, dtype=float)
    rng = np.random.default_rng(seed)
    n = len(x)
    eff_block = min(block, max(1, n // 4))
    nb = max(1, n // eff_block)
    high = max(1, n - eff_block)
    est = []
    failures = []
    for _ in range(B):
        starts = rng.integers(0, high, nb)
        xb = np.concatenate([x[s:s + eff_block] for s in starts])
        try:
            estimate = p_miss(d, fit_pot(xb, q))
            if not np.isfinite(estimate):
                raise ValueError("bootstrap estimate is not finite")
            est.append(estimate)
        except (ValueError, RuntimeError, FloatingPointError, np.linalg.LinAlgError) as exc:
            failures.append(exc)
    if failures:
        warnings.warn(
            f"bootstrap CI unavailable: {len(failures)} of {B} replicates failed "
            f"(first error: {failures[0]})",
            RuntimeWarning,
            stacklevel=2,
        )
        return np.array([np.nan, np.nan])
    if len(est) < 2:
        return np.array([np.nan, np.nan])
    return np.quantile(est, [alpha / 2, 1 - alpha / 2])


def _gpd_asymp_se(xi, sigma, u, n_exc):
    """Asymptotic standard errors for xi, sigma, and modified scale sigma* = sigma - xi*u."""
    if n_exc <= 0 or xi <= -0.5:
        return np.nan, np.nan, np.nan
    se_xi = (1.0 + xi) / np.sqrt(n_exc)
    se_sigma = sigma * np.sqrt(2.0 * (1.0 + xi) / n_exc)
    var_star = ((1.0 + xi) / n_exc) * (2.0 * sigma**2 + 2.0 * u * sigma + (u**2) * (1.0 + xi))
    se_sigma_star = np.sqrt(max(var_star, 0.0))
    return float(se_xi), float(se_sigma), float(se_sigma_star)


def _get_ax(ax, plot):
    if ax is not None:
        return ax, None
    if plot:
        import matplotlib.pyplot as plt
        fig, created_ax = plt.subplots()
        return created_ax, fig
    return None, None


def threshold_stability(x, quantiles=None, ax=None, plot=False, min_exc=50):
    """Evaluate GPD shape (xi) and modified scale (sigma* = sigma - xi*u) across threshold quantiles."""
    x = np.asarray(x, dtype=float)
    if quantiles is None:
        quantiles = np.linspace(0.90, 0.99, 10)
    quantiles = np.asarray(quantiles, dtype=float)

    thresholds, xis, sigmas, sigma_stars = [], [], [], []
    se_xis, se_sigmas, se_sigma_stars, n_excs = [], [], [], []

    for q in quantiles:
        try:
            f = fit_pot(x, float(q))
            se_xi, se_s, se_ss = _gpd_asymp_se(f["xi"], f["sigma"], f["u"], f["n_exc"])
            thresholds.append(f["u"])
            xis.append(f["xi"])
            sigmas.append(f["sigma"])
            sigma_stars.append(f["sigma"] - f["xi"] * f["u"])
            se_xis.append(se_xi)
            se_sigmas.append(se_s)
            se_sigma_stars.append(se_ss)
            n_excs.append(f["n_exc"])
        except Exception:
            thresholds.append(float(np.quantile(x, q)))
            xis.append(np.nan)
            sigmas.append(np.nan)
            sigma_stars.append(np.nan)
            se_xis.append(np.nan)
            se_sigmas.append(np.nan)
            se_sigma_stars.append(np.nan)
            n_excs.append(0)

    xis_arr = np.asarray(xis, dtype=float)
    se_xis_arr = np.asarray(se_xis, dtype=float)
    n_exc_arr = np.asarray(n_excs, dtype=int)
    valid = np.isfinite(xis_arr) & np.isfinite(se_xis_arr) & (n_exc_arr >= min_exc)
    if np.sum(valid) >= 2:
        med_xi = float(np.median(xis_arr[valid]))
        xi_spread = float(np.max(np.abs(xis_arr[valid] - med_xi)))
        stable = bool(np.all(np.abs(xis_arr[valid] - med_xi) <= 1.96 * se_xis_arr[valid]))
    else:
        xi_spread = np.nan
        stable = False

    result = {
        "quantiles": quantiles.tolist(),
        "thresholds": thresholds,
        "xi": xis,
        "sigma": sigmas,
        "sigma_star": sigma_stars,
        "se_xi": se_xis,
        "se_sigma": se_sigmas,
        "se_sigma_star": se_sigma_stars,
        "n_exc": n_excs,
        "xi_spread": xi_spread,
        "stable": stable,
    }

    fig = None
    if ax is not None or plot:
        if isinstance(ax, (tuple, list, np.ndarray)) and len(ax) == 2:
            ax_xi, ax_sig = ax[0], ax[1]
        elif ax is not None:
            ax_xi, ax_sig = ax, None
        else:
            import matplotlib.pyplot as plt
            fig, (ax_xi, ax_sig) = plt.subplots(2, 1, sharex=True, figsize=(6, 5))

        ax_xi.errorbar(quantiles, xis, yerr=1.96 * se_xis_arr, fmt="o-", capsize=3, label="xi (95% CI)")
        ax_xi.axhline(0.0, color="gray", linestyle="--", linewidth=0.8)
        ax_xi.set_ylabel("Shape xi")
        ax_xi.set_title("Threshold Stability")
        ax_xi.grid(True, alpha=0.3)

        if ax_sig is not None:
            se_ss_arr = np.asarray(se_sigma_stars, dtype=float)
            ax_sig.errorbar(quantiles, sigma_stars, yerr=1.96 * se_ss_arr, fmt="s-", color="tab:orange",
                            capsize=3, label="sigma* (95% CI)")
            ax_sig.set_ylabel("Modified scale sigma*")
            ax_sig.set_xlabel("Threshold quantile q")
            ax_sig.grid(True, alpha=0.3)
        else:
            ax_xi.set_xlabel("Threshold quantile q")

        if fig is not None:
            fig.tight_layout()
            result["fig"] = fig

    return result


def mean_residual_life(x, quantiles=None, ax=None, plot=False):
    """Compute Mean Residual Life E[X - u | X > u] across thresholds u."""
    x = np.asarray(x, dtype=float)
    if quantiles is None:
        quantiles = np.linspace(0.80, 0.99, 25)
    quantiles = np.asarray(quantiles, dtype=float)

    thresholds, mean_excess, se, ci_low, ci_high, n_excs = [], [], [], [], [], []
    for q in quantiles:
        u = float(np.quantile(x, q))
        exc = x[x > u] - u
        k = len(exc)
        thresholds.append(u)
        n_excs.append(int(k))
        if k >= 2:
            m = float(np.mean(exc))
            s = float(np.std(exc, ddof=1) / np.sqrt(k))
            mean_excess.append(m)
            se.append(s)
            ci_low.append(m - 1.96 * s)
            ci_high.append(m + 1.96 * s)
        elif k == 1:
            m = float(exc[0])
            mean_excess.append(m)
            se.append(np.nan)
            ci_low.append(np.nan)
            ci_high.append(np.nan)
        else:
            mean_excess.append(np.nan)
            se.append(np.nan)
            ci_low.append(np.nan)
            ci_high.append(np.nan)

    result = {
        "quantiles": quantiles.tolist(),
        "thresholds": thresholds,
        "mean_excess": mean_excess,
        "se": se,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "n_exc": n_excs,
    }

    target_ax, fig = _get_ax(ax, plot)
    if target_ax is not None:
        target_ax.plot(thresholds, mean_excess, "o-", markersize=3, label="Mean excess")
        target_ax.fill_between(thresholds, ci_low, ci_high, alpha=0.2, label="95% CI")
        target_ax.set_xlabel("Threshold u (us)")
        target_ax.set_ylabel("Mean excess E[X - u | X > u]")
        target_ax.set_title("Mean Residual Life Plot")
        target_ax.grid(True, alpha=0.3)
        target_ax.legend(loc="best", fontsize=8)
        if fig is not None:
            fig.tight_layout()
            result["fig"] = fig

    return result


def independence_diagnostics(x, q=0.99, nlags=20, run_length=5, ax=None, plot=False):
    """Check temporal independence via statsmodels ACF and runs-based extremal index."""
    x = np.asarray(x, dtype=float)
    u = float(np.quantile(x, q))
    exc_mask = x > u
    exc_indices = np.flatnonzero(exc_mask)
    exc_values = x[exc_mask] - u
    n = len(x)
    n_exc = len(exc_indices)

    eff_lags_ind = min(nlags, max(1, n - 1))
    acf_ind = acf(exc_mask.astype(float), nlags=eff_lags_ind, fft=True)
    bound_ind = 1.96 / np.sqrt(n) if n > 0 else np.nan

    if n_exc > 3:
        eff_lags_val = min(nlags, n_exc - 1)
        acf_val = acf(exc_values, nlags=eff_lags_val, fft=False)
        bound_val = 1.96 / np.sqrt(n_exc)
        lb_lag = min(10, eff_lags_val)
        lb_res = acorr_ljungbox(exc_values, lags=[lb_lag], return_df=True)
        ljungbox_p = float(lb_res["lb_pvalue"].iloc[0])
    else:
        acf_val = np.array([1.0])
        bound_val = np.nan
        ljungbox_p = np.nan

    # Runs-based declustering (gap > run_length non-exceedances starts a new cluster)
    if n_exc == 0:
        n_clusters = 0
        theta = np.nan
        cluster_maxima = []
        mean_cluster_size = np.nan
    else:
        clusters = [[exc_indices[0]]]
        for idx in exc_indices[1:]:
            if idx - clusters[-1][-1] <= run_length:
                clusters[-1].append(idx)
            else:
                clusters.append([idx])
        n_clusters = len(clusters)
        theta = float(n_clusters / n_exc)
        cluster_maxima = [float(np.max(x[c])) for c in clusters]
        mean_cluster_size = float(n_exc / n_clusters)

    max_acf_ind = float(np.max(np.abs(acf_ind[1:]))) if len(acf_ind) > 1 else 0.0
    max_acf_val = float(np.max(np.abs(acf_val[1:]))) if len(acf_val) > 1 else 0.0
    independent_pass = bool(
        np.isfinite(theta)
        and theta >= 0.75
        and max_acf_ind <= max(2.5 * bound_ind, 0.05)
    )

    result = {
        "u": u,
        "n_exc": int(n_exc),
        "run_length": int(run_length),
        "n_clusters": int(n_clusters),
        "extremal_index": theta,
        "mean_cluster_size": mean_cluster_size,
        "cluster_maxima": cluster_maxima,
        "acf_indicator": acf_ind.tolist(),
        "acf_indicator_bound": float(bound_ind),
        "max_acf_indicator": max_acf_ind,
        "acf_exceedances": acf_val.tolist(),
        "acf_exceedances_bound": float(bound_val),
        "max_acf_exceedances": max_acf_val,
        "ljungbox_pvalue": ljungbox_p,
        "independent_pass": independent_pass,
    }

    target_ax, fig = _get_ax(ax, plot)
    if target_ax is not None:
        lags = np.arange(1, len(acf_ind))
        target_ax.stem(lags, acf_ind[1:], basefmt=" ")
        target_ax.axhline(bound_ind, color="tab:red", linestyle="--", linewidth=0.9, label="95% white-noise bound")
        target_ax.axhline(-bound_ind, color="tab:red", linestyle="--", linewidth=0.9)
        target_ax.axhline(0.0, color="black", linewidth=0.7)
        target_ax.set_xlabel("Lag")
        target_ax.set_ylabel("ACF (exceedance indicator)")
        target_ax.set_title(f"Independence (theta={theta:.2f}, clusters={n_clusters}/{n_exc})")
        target_ax.grid(True, alpha=0.3)
        target_ax.legend(loc="best", fontsize=8)
        if fig is not None:
            fig.tight_layout()
            result["fig"] = fig

    return result


def gpd_qq(x, q=0.99, fit=None, ax=None, plot=False):
    """QQ plot of observed exceedances against fitted GPD quantiles."""
    x = np.asarray(x, dtype=float)
    if fit is None:
        fit = fit_pot(x, q=q)
    exc = np.sort(x[x > fit["u"]] - fit["u"])
    k = len(exc)
    if k < 2:
        raise ValueError(f"too few exceedances ({k}) for GPD QQ plot")

    probs = (np.arange(1, k + 1) - 0.5) / k
    theoretical = genpareto.ppf(probs, fit["xi"], scale=fit["sigma"])
    r = float(np.corrcoef(theoretical, exc)[0, 1]) if np.std(theoretical) > 0 and np.std(exc) > 0 else np.nan
    max_abs_err = float(np.max(np.abs(exc - theoretical)))

    result = {
        "u": fit["u"],
        "n_exc": int(k),
        "theoretical": theoretical.tolist(),
        "empirical": exc.tolist(),
        "r_squared": r**2 if np.isfinite(r) else np.nan,
        "max_abs_error": max_abs_err,
        "qq_pass": bool(np.isfinite(r) and r**2 >= 0.90),
    }

    target_ax, fig = _get_ax(ax, plot)
    if target_ax is not None:
        target_ax.scatter(theoretical, exc, s=16, alpha=0.75, label="Exceedances")
        lo = min(float(theoretical.min()), float(exc.min()))
        hi = max(float(theoretical.max()), float(exc.max()))
        target_ax.plot([lo, hi], [lo, hi], "r--", linewidth=1.0, label="y = x")
        target_ax.set_xlabel("Theoretical GPD exceedance (us)")
        target_ax.set_ylabel("Empirical exceedance (us)")
        target_ax.set_title(f"GPD QQ Plot (R^2={result['r_squared']:.3f})")
        target_ax.grid(True, alpha=0.3)
        target_ax.legend(loc="best", fontsize=8)
        if fig is not None:
            fig.tight_layout()
            result["fig"] = fig

    return result


def check_sufficiency(x, d, q=0.99, fit=None, min_exc=50, max_extrap_ratio=3.0):
    """Check sample size and extrapolation distance relative to observed max."""
    x = np.asarray(x, dtype=float)
    if fit is None:
        fit = fit_pot(x, q=q)

    n = int(len(x))
    n_exc = int(fit["n_exc"])
    x_max = float(np.max(x))
    extrap_ratio = float(d / x_max) if x_max > 0 else np.inf

    warn_messages = []
    if n_exc < min_exc:
        msg = f"low exceedance count: n_exc={n_exc} < {min_exc}; GPD fit may be unstable"
        warnings.warn(msg, UserWarning, stacklevel=2)
        warn_messages.append(msg)

    if d < fit["u"]:
        msg = f"deadline {d:.1f} is below threshold u={fit['u']:.1f}; use empirical estimate"
        warn_messages.append(msg)
        expected_exceed_deadline = float(n * np.mean(x > d))
    else:
        expected_exceed_deadline = float(n * p_miss(d, fit))

    if d > max_extrap_ratio * x_max:
        status = "not estimable"
        estimable = False
        msg = (
            f"not estimable: deadline {d:.1f} is {extrap_ratio:.1f}x observed max "
            f"({x_max:.1f}), exceeding {max_extrap_ratio:.1f}x limit"
        )
        warnings.warn(msg, UserWarning, stacklevel=2)
        warn_messages.append(msg)
    elif expected_exceed_deadline < 1.0 or n_exc < 100:
        status = "low confidence"
        estimable = True
        warn_messages.append(
            f"low confidence: expected_exceed_deadline={expected_exceed_deadline:.2f}, n_exc={n_exc}"
        )
    else:
        status = "ok"
        estimable = True

    return {
        "n": n,
        "n_exc": n_exc,
        "min_exc": int(min_exc),
        "sufficient_exc": bool(n_exc >= min_exc),
        "deadline": float(d),
        "threshold_u": float(fit["u"]),
        "observed_max": x_max,
        "extrap_ratio": extrap_ratio,
        "max_extrap_ratio": float(max_extrap_ratio),
        "expected_exceed_deadline": expected_exceed_deadline,
        "estimable": estimable,
        "status": status,
        "warnings": warn_messages,
    }


def run_diagnostics(x, d, q=0.99, min_exc=50, max_extrap_ratio=3.0, run_length=5):
    """Run full EVT diagnostic suite and return structured results and pass/fail flags."""
    x = np.asarray(x, dtype=float)
    fit = fit_pot(x, q=q)
    stab = threshold_stability(x, min_exc=min_exc)
    flag_quantiles = np.round(np.arange(q, 0.995 + 1e-9, 0.005), 4)
    stab_flag = threshold_stability(x, quantiles=flag_quantiles, min_exc=min_exc)
    stab["stable"] = stab_flag["stable"]
    stab["flag_quantiles"] = stab_flag["quantiles"]
    stab["flag_xi"] = stab_flag["xi"]
    stab["flag_n_exc"] = stab_flag["n_exc"]
    stab["flag_xi_spread"] = stab_flag["xi_spread"]
    mrl = mean_residual_life(x)
    indep = independence_diagnostics(x, q=q, run_length=run_length)
    qq = gpd_qq(x, q=q, fit=fit)
    suff = check_sufficiency(x, d, q=q, fit=fit, min_exc=min_exc, max_extrap_ratio=max_extrap_ratio)
    return {
        "fit": fit,
        "threshold_stability": stab,
        "mean_residual_life": mrl,
        "independence": indep,
        "qq": qq,
        "sufficiency": suff,
        "flags": {
            "stability_pass": stab_flag["stable"],
            "independence_pass": indep["independent_pass"],
            "qq_pass": qq["qq_pass"],
            "sufficiency_pass": suff["sufficient_exc"] and suff["estimable"],
        },
    }
