from concurrent.futures import ProcessPoolExecutor
import json
import os
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd

try:
    from host.evt import block_bootstrap_ci, fit_pot, p_miss
    from host.runner import run_mock_adversarial
except ModuleNotFoundError:
    from evt import block_bootstrap_ci, fit_pot, p_miss
    from runner import run_mock_adversarial


def _eval_one_fresh(args):
    cfg, d_ref, p_ref, seed, n, q, B = args
    c = dict(cfg, seed=seed)
    x = run_mock_adversarial(c, n=n)
    emp_exc = int(np.sum(x > d_ref))
    fit = fit_pot(x, q=q)
    est = p_miss(d_ref, fit)
    lo, hi = block_bootstrap_ci(x, d_ref, q=q, block=200, B=B, alpha=0.05, seed=seed)
    covered = bool(np.isfinite(lo) and np.isfinite(hi) and (lo <= p_ref <= hi))
    return {
        "seed": seed,
        "n": n,
        "deadline_us": d_ref,
        "reference_p_miss": p_ref,
        "estimate": float(est),
        "log10_est_over_truth": float(np.log10(max(est, 1e-300) / p_ref)),
        "underestimated": bool(est < p_ref),
        "ci_low": float(lo),
        "ci_high": float(hi),
        "ci_width": float(hi - lo),
        "covered": covered,
        "emp_exceedances": emp_exc,
        "u_hat": float(fit["u"]),
        "xi_hat": float(fit["xi"]),
        "sigma_hat": float(fit["sigma"]),
        "n_exc": int(fit["n_exc"]),
    }


def main():
    cfg_path = pathlib.Path("results/adversary_worst_config.json")
    meta = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg = meta["config"]

    n_chunks = 10
    chunk_n = 2_000_000
    total_n = n_chunks * chunk_n
    target_rank = int(round(1e-5 * total_n))  # 200 out of 20,000,000

    t0 = time.perf_counter()
    top_chunks = []
    for k in range(n_chunks):
        c = dict(cfg, seed=500000 + k)
        xk = run_mock_adversarial(c, n=chunk_n)
        # Global top 200 must reside in each chunk's top 500
        idx = np.argpartition(xk, -500)[-500:]
        top_chunks.append(xk[idx])

    merged = np.sort(np.concatenate(top_chunks))[::-1]
    d_ref = float(0.5 * (merged[target_rank - 1] + merged[target_rank]))

    # Exact verification across all 20M samples
    exc_total = 0
    for k in range(n_chunks):
        c = dict(cfg, seed=500000 + k)
        xk = run_mock_adversarial(c, n=chunk_n)
        exc_total += int(np.sum(xk > d_ref))
    p_ref = exc_total / total_n
    ref_s = time.perf_counter() - t0

    print(f"[MOCK EXTRAPOLATION] 20M reference ({n_chunks}x{chunk_n}, seeds 500000..500009) in {ref_s:.1f}s")
    print(f"[MOCK EXTRAPOLATION] Config: {json.dumps(cfg)}")
    print(f"[MOCK EXTRAPOLATION] Solved deadline d_ref = {d_ref:.2f} us | "
          f"Reference exceedances = {exc_total}/{total_n} -> P_ref(miss) = {p_ref:.4e}")

    R = 30
    n_run = 200_000
    B = 100
    q = 0.99
    workers = min(6, os.cpu_count() or 1)
    tasks = [(cfg, d_ref, p_ref, 600000 + i, n_run, q, B) for i in range(R)]

    t1 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as ex:
        rows = list(ex.map(_eval_one_fresh, tasks))
    eval_s = time.perf_counter() - t1

    df = pd.DataFrame(rows)
    out_dir = pathlib.Path("results")
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_dir / "mock_extrapolation.csv", index=False)

    med_est = float(df["estimate"].median())
    mean_est = float(df["estimate"].mean())
    med_log10 = float(df["log10_est_over_truth"].median())
    under_frac = float(df["underestimated"].mean())
    cov = float(df["covered"].mean())
    mean_w = float(df["ci_width"].mean())
    zero_exc = int((df["emp_exceedances"] == 0).sum())
    lt5_exc = int((df["emp_exceedances"] < 5).sum())

    print(f"\n[MOCK EXTRAPOLATION] {R} fresh runs (n={n_run}, q={q}, B={B}, seeds 600000..600029) in {eval_s:.1f}s:")
    print(f"  Reference P(miss > {d_ref:.2f} us): {p_ref:.4e}")
    print(f"  Median EVT estimate:               {med_est:.4e} (Mean: {mean_est:.4e})")
    print(f"  Median log10(est / truth):         {med_log10:+.4f}")
    print(f"  Fraction underestimating truth:    {under_frac*100:.1f}% ({int(df['underestimated'].sum())}/{R})")
    print(f"  95% block-bootstrap CI coverage:   {cov*100:.1f}% ({int(df['covered'].sum())}/{R}), mean CI width: {mean_w:.4e}")
    print(f"  Runs with 0 empirical exceedances: {zero_exc}/{R}")
    print(f"  Runs with <5 empirical exceedances:{lt5_exc}/{R}")

    md_lines = [
        "# MOCK Extrapolation Check (p_miss ~ 1e-5)",
        "",
        "> **Note**: This is a **MOCK** check using `run_mock_adversarial` on the TPE repeat-0 worst config "
        "(`results/adversary_worst_config.json`). It does **not** represent real QNX latencies.",
        "",
        f"- **Worst config (MOCK)**: `{json.dumps(cfg)}`",
        f"- **20M-sample reference**: `10 x 2,000,000` samples (seeds `500000..500009`), deadline `d = {d_ref:.2f} us`, "
        f"`{exc_total}/{total_n}` exceedances -> `P_ref(miss) = {p_ref:.4e}`",
        f"- **Fresh EVT runs**: `R={R}` independent runs (`n={n_run}`, `q={q}`, `B={B}`, seeds `600000..600029`, runtime `{eval_s:.1f}s`)",
        "",
        "| Metric | Value (MOCK) |",
        "| --- | ---: |",
        f"| Reference P(miss > {d_ref:.2f} us) | {p_ref:.4e} |",
        f"| Median EVT estimate | {med_est:.4e} |",
        f"| Mean EVT estimate | {mean_est:.4e} |",
        f"| Median log10(est / truth) | {med_log10:+.4f} |",
        f"| Fraction underestimating truth | {under_frac*100:.1f}% ({int(df['underestimated'].sum())}/{R}) |",
        f"| 95% block-bootstrap CI coverage | {cov*100:.1f}% ({int(df['covered'].sum())}/{R}) |",
        f"| Mean CI width | {mean_w:.4e} |",
        f"| Runs with 0 empirical exceedances | {zero_exc}/{R} |",
        f"| Runs with < 5 empirical exceedances | {lt5_exc}/{R} |",
        "",
    ]
    (out_dir / "mock_extrapolation.md").write_text("\n".join(md_lines), encoding="utf-8")
    print("Saved results/mock_extrapolation.csv and results/mock_extrapolation.md.")


if __name__ == "__main__":
    main()
