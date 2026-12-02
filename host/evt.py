import numpy as np
from scipy.stats import genpareto


def fit_pot(x, q=0.99):
    """Peaks-over-threshold: fit a Generalized Pareto to exceedances."""
    u = np.quantile(x, q)
    exc = x[x > u] - u
    xi, _, sigma = genpareto.fit(exc, floc=0)
    return dict(u=u, xi=xi, sigma=sigma, zeta=float(np.mean(x > u)), n_exc=len(exc))


def p_miss(d, fit):
    """P(latency > d). Only valid for d >= threshold u."""
    if d < fit["u"]:
        raise ValueError("deadline %.1f is below threshold u=%.1f; use the empirical estimate" % (d, fit["u"]))
    return fit["zeta"] * genpareto.sf(d - fit["u"], fit["xi"], scale=fit["sigma"])


def block_bootstrap_ci(x, d, q=0.99, block=200, B=300, alpha=0.05, seed=0):
    """Block bootstrap keeps time correlation so bounds are not overconfident."""
    rng = np.random.default_rng(seed)
    n = len(x)
    nb = n // block
    est = []
    for _ in range(B):
        starts = rng.integers(0, n - block, nb)
        xb = np.concatenate([x[s:s + block] for s in starts])
        try:
            est.append(p_miss(d, fit_pot(xb, q)))
        except Exception:
            pass
    return np.quantile(est, [alpha / 2, 1 - alpha / 2])
