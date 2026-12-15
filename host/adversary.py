import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import optuna
import pandas as pd

try:
    from host.evt import block_bootstrap_ci, fit_pot, p_miss, run_diagnostics
    from host.runner import run
except ModuleNotFoundError:
    from evt import block_bootstrap_ci, fit_pot, p_miss, run_diagnostics
    from runner import run


optuna.logging.set_verbosity(optuna.logging.WARNING)

# PROVISIONAL parameter bounds; not confirmed against a retained real-target configuration.
SEARCH_SPACE = {
    "cpu_hogs": (0, 8, 1),
    "hog_priority": (1, 63, 1),
    "flood_rate": (0, 50000, 500),
    "memory_mb": (0, 256, 16),
}

FIXED_CONFIG = {
    "crash_at_ms": 2000,
    "duration_s": 30,
}


def suggest_config(trial, seed):
    """Sample a trial configuration strictly inside SEARCH_SPACE."""
    cfg = dict(FIXED_CONFIG)
    for name, (low, high, step) in SEARCH_SPACE.items():
        cfg[name] = int(trial.suggest_int(name, low, high, step=step))
    cfg["seed"] = int(seed)
    return cfg


def make_sampler(name, seed):
    if name == "tpe":
        return optuna.samplers.TPESampler(seed=seed)
    if name == "cmaes":
        return optuna.samplers.CmaEsSampler(seed=seed)
    if name == "random":
        return optuna.samplers.RandomSampler(seed=seed)
    raise ValueError(f"Unknown sampler: {name}")


def evaluate_config(cfg, mode="mock", cmd_template=None, n=20000, save_dir=None, prefix="real"):
    """Run target/mock under cfg and return (latencies, p99.9, max_latency, summary)."""
    if mode == "real":
        if not cmd_template:
            raise ValueError("Real mode requires --cmd template with {cfg} and {out} placeholders.")
        x, summary = run(cfg, mode="real", cmd_template=cmd_template, save_dir=save_dir, prefix=prefix)
    elif mode == "mock":
        x = run(cfg, mode="mock_adversarial", n=n)
        summary = None
    else:
        raise ValueError(f"Unsupported mode: {mode}")

    x = np.asarray(x, dtype=float)
    p99_9 = float(np.quantile(x, 0.999))
    max_lat = float(np.max(x))
    return x, p99_9, max_lat, summary


def run_single_study(sampler_name, repeat_idx, n_trials, mode="mock", cmd_template=None, n=20000, out_dir=None):
    """Run one Optuna optimization repeat and optionally save trials_<sampler>_<repeat>.csv."""
    sampler = make_sampler(sampler_name, seed=repeat_idx)
    study = optuna.create_study(direction="maximize", sampler=sampler)
    rows = []
    best_so_far = -np.inf

    def objective(trial):
        nonlocal best_so_far
        trial_seed = 1000 * repeat_idx + trial.number
        cfg = suggest_config(trial, seed=trial_seed)
        _, p99_9, max_lat, _ = evaluate_config(
            cfg, mode=mode, cmd_template=cmd_template, n=n,
            save_dir=out_dir if mode == "real" else None,
            prefix=f"real_{sampler_name}_r{repeat_idx}",
        )
        best_so_far = max(best_so_far, p99_9)
        rows.append({
            "trial": int(trial.number),
            "cpu_hogs": cfg["cpu_hogs"],
            "hog_priority": cfg["hog_priority"],
            "flood_rate": cfg["flood_rate"],
            "memory_mb": cfg["memory_mb"],
            "crash_at_ms": cfg["crash_at_ms"],
            "duration_s": cfg["duration_s"],
            "seed": cfg["seed"],
            "p99_9": p99_9,
            "max_latency": max_lat,
            "best_so_far": best_so_far,
        })
        return p99_9

    study.optimize(objective, n_trials=n_trials)
    df = pd.DataFrame(rows)
    if out_dir is not None:
        out_dir = pathlib.Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        df.to_csv(out_dir / f"trials_{sampler_name}_{repeat_idx}.csv", index=False)
    return study, df


def plot_convergence(all_dfs, out_path, mode_label, n_trials, n_repeats):
    """Plot median best-so-far vs trial with min-max band across repeats."""
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    colors = {"tpe": "tab:blue", "cmaes": "tab:orange", "random": "tab:green"}
    labels = {"tpe": "TPE", "cmaes": "CMA-ES", "random": "Random"}

    trials = np.arange(n_trials)
    for sname, dfs in all_dfs.items():
        mat = np.vstack([df["best_so_far"].to_numpy() for df in dfs])
        med = np.median(mat, axis=0)
        lo = np.min(mat, axis=0)
        hi = np.max(mat, axis=0)
        c = colors[sname]
        ax.plot(trials, med, color=c, linewidth=2.0, label=f"{labels[sname]} (median)")
        ax.fill_between(trials, lo, hi, color=c, alpha=0.18, label=f"{labels[sname]} min-max")

    ax.set_xlabel("Trial")
    ax.set_ylabel("Best-so-far p99.9 latency (us)")
    ax.set_title(f"{mode_label} Adversary Search Convergence ({n_trials} trials x {n_repeats} repeats)")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="lower right", fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def winners_curse_check(best_row, deadline, mode="mock", cmd_template=None, out_dir=None):
    """Re-evaluate worst TPE config on 10 fresh seeds + 1 long fresh run (n=200000) for EVT."""
    best_cfg = {
        "cpu_hogs": int(best_row["cpu_hogs"]),
        "hog_priority": int(best_row["hog_priority"]),
        "flood_rate": int(best_row["flood_rate"]),
        "memory_mb": int(best_row["memory_mb"]),
        "crash_at_ms": int(best_row["crash_at_ms"]),
        "duration_s": int(best_row["duration_s"]),
    }
    search_p99_9 = float(best_row["p99_9"])

    fresh_p99_9s = []
    for k in range(10):
        c = dict(best_cfg, seed=100000 + k)
        _, p99_9_k, _, _ = evaluate_config(
            c, mode=mode, cmd_template=cmd_template, n=20000,
            save_dir=None,
        )
        fresh_p99_9s.append(p99_9_k)

    fresh_mean = float(np.mean(fresh_p99_9s))
    fresh_std = float(np.std(fresh_p99_9s, ddof=1))
    bias = search_p99_9 - fresh_mean

    # Long fresh run for unbiased EVT (never run EVT on the selection sample)
    long_cfg = dict(best_cfg, seed=200000)
    x_long, long_p99_9, long_max, long_summary = evaluate_config(
        long_cfg, mode=mode, cmd_template=cmd_template, n=200000,
        save_dir=out_dir if mode == "real" else None,
        prefix="real_worst",
    )

    fit = fit_pot(x_long, q=0.99)
    diag = run_diagnostics(x_long, d=deadline, q=0.99)
    if deadline >= fit["u"]:
        p_evt = p_miss(deadline, fit)
        ci_lo, ci_hi = block_bootstrap_ci(x_long, deadline, q=0.99, block=200, B=200, seed=200000)
    else:
        p_evt = float(np.mean(x_long > deadline))
        ci_lo, ci_hi = np.nan, np.nan
    p_emp = float(np.mean(x_long > deadline))

    if out_dir is not None:
        out_dir = pathlib.Path(out_dir)
        csv_name = "real_adversary_worst_fresh.csv" if mode == "real" else "adversary_worst_fresh.csv"
        cfg_name = "real_adversary_worst_config.json" if mode == "real" else "adversary_worst_config.json"
        np.savetxt(out_dir / csv_name, x_long, fmt="%.2f")
        meta = {
            "mode": mode,
            "is_mock": mode == "mock",
            "config": best_cfg,
            "search_p99_9": search_p99_9,
            "fresh_10seed_mean_p99_9": fresh_mean,
            "fresh_10seed_std_p99_9": fresh_std,
            "long_n": int(len(x_long)),
            "long_p99_9": long_p99_9,
            "long_max": long_max,
            "deadline_us": float(deadline),
            "evt_p_miss": float(p_evt),
            "emp_p_miss": float(p_emp),
            "ci_low": float(ci_lo) if np.isfinite(ci_lo) else None,
            "ci_high": float(ci_hi) if np.isfinite(ci_hi) else None,
            "flags": diag["flags"],
            "summary": long_summary,
        }
        (out_dir / cfg_name).write_text(json.dumps(meta, indent=2), encoding="utf-8")

    return {
        "best_cfg": best_cfg,
        "search_p99_9": search_p99_9,
        "fresh_10seed_mean": fresh_mean,
        "fresh_10seed_std": fresh_std,
        "selection_bias": bias,
        "long_n": int(len(x_long)),
        "long_p99_9": long_p99_9,
        "long_max": long_max,
        "long_summary": long_summary,
        "fit": fit,
        "diag": diag,
        "p_evt": float(p_evt),
        "p_emp": float(p_emp),
        "ci_low": float(ci_lo),
        "ci_high": float(ci_hi),
    }


def write_adversary_summary(all_dfs, wc, out_path, mode_label, n_trials, n_repeats, deadline):
    bests = {s: [float(df["best_so_far"].iloc[-1]) for df in dfs] for s, dfs in all_dfs.items()}
    rand_med = float(np.median(bests["random"]))

    lines = [
        f"# {mode_label} Adversary Search Summary",
        "",
        f"> **Note**: Executed in `{mode_label}` mode (`{n_trials}` trials x `{n_repeats}` repeats, "
        f"objective = `p99.9` over `n=20000`, deadline = `{deadline:.1f} us` PROVISIONAL). "
        + ("This is a **MOCK** response test; it does **not** represent real QNX hardware or QEMU latencies."
           if mode_label == "MOCK" else "Real target execution."),
        "",
        "| Sampler | Repeats | Trials/Repeat | Median Best p99.9 (us) | Min Best | Max Best | Beats Random Median? |",
        "| --- | ---: | ---: | ---: | ---: | ---: | :---: |",
    ]
    for s in all_dfs:
        vals = bests[s]
        med = float(np.median(vals))
        beats = "baseline" if s == "random" else ("YES" if med > rand_med else "NO")
        lines.append(
            f"| {s.upper()} | {n_repeats} | {n_trials} | {med:.2f} | {min(vals):.2f} | {max(vals):.2f} | {beats} |"
        )

    cfg = wc["best_cfg"]
    fit = wc["fit"]
    flags = wc["diag"]["flags"]
    lines.extend([
        "",
        "## Winner's Curse & Fresh EVT Evaluation (TPE Repeat 0 Best Config)",
        "",
        f"- **Selected worst config**: `{json.dumps(cfg)}`",
        f"- **Search-time p99.9 (biased)**: `{wc['search_p99_9']:.2f} us`",
        f"- **Fresh 10-seed p99.9 mean ± std**: `{wc['fresh_10seed_mean']:.2f} ± {wc['fresh_10seed_std']:.2f} us` "
        f"(selection bias = `{wc['selection_bias']:+.2f} us`)",
        f"- **Long fresh run (`n={wc['long_n']}`)**: `p99.9 = {wc['long_p99_9']:.2f} us`, `max = {wc['long_max']:.2f} us`",
        f"- **Fresh EVT fit (`q=0.99`)**: `u={fit['u']:.2f} us`, `xi={fit['xi']:.4f}`, `sigma={fit['sigma']:.2f}`, `n_exc={fit['n_exc']}`",
        f"- **Deadline `{deadline:.1f} us`**: EVT `P(miss) = {wc['p_evt']:.2e}` "
        f"(95% block-bootstrap CI `[{wc['ci_low']:.2e}, {wc['ci_high']:.2e}]`), Empirical `P(miss) = {wc['p_emp']:.2e}`",
        f"- **Fresh diagnostics**: `stability={flags['stability_pass']}`, `qq={flags['qq_pass']}`, "
        f"`independence={flags['independence_pass']}` (`theta={wc['diag']['independence']['extremal_index']:.3f}`), "
        f"`sufficiency={flags['sufficiency_pass']}` (`status={wc['diag']['sufficiency']['status']}`)",
        "",
    ])
    out_path.write_text("\n".join(lines), encoding="utf-8")


def resolve_plan(plan, quick=False, trials=60, repeats=5):
    """Resolve (samplers, n_trials, n_repeats) for the requested execution plan."""
    if plan == "real":
        return ("tpe", "random"), 40, 1
    n_trials = 20 if quick else trials
    n_repeats = 2 if quick else repeats
    return ("tpe", "cmaes", "random"), n_trials, n_repeats


def check_real_budget(n_trials, duration_s, overhead_s, max_minutes, force=False):
    """Estimate wall time per sampler run = trials * (duration_s + overhead_s); refuse if > max_minutes."""
    est_s = float(n_trials) * (float(duration_s) + float(overhead_s))
    est_min = est_s / 60.0
    msg = (
        f"[REAL BUDGET] Estimated wall time per sampler run: "
        f"{n_trials} x ({duration_s}s + {overhead_s:.1f}s) = {est_s:.0f}s ({est_min:.1f} min) "
        f"| limit={max_minutes:.1f} min"
    )
    if est_min > max_minutes and not force:
        raise ValueError(
            f"{msg} -> Refusing to start: exceeds --max-minutes {max_minutes:.1f} (pass --force to override)."
        )
    return msg, est_min


def main():
    parser = argparse.ArgumentParser(description="Optuna adversary search over fault-injection parameters.")
    parser.add_argument("--quick", action="store_true", help="Fast check: 2 repeats, 20 trials")
    parser.add_argument("--trials", type=int, default=60, help="Trials per repeat (default 60)")
    parser.add_argument("--repeats", type=int, default=5, help="Repeats per sampler (default 5)")
    parser.add_argument("--plan", choices=["default", "real"], default="default",
                        help="Execution plan: 'real' runs TPE(40) + Random(40) + 10 fresh + 1 long")
    parser.add_argument("--overhead-s", type=float, default=10.0,
                        help="Per-run overhead seconds for real-mode wall-time estimate (default 10)")
    parser.add_argument("--max-minutes", type=float, default=60.0,
                        help="Refuse real-mode start if estimated sampler run exceeds this (default 60)")
    parser.add_argument("--force", action="store_true", help="Override real-mode budget guard")
    parser.add_argument("--deadline", type=float, default=200.0, help="Provisional deadline in us (default 200.0)")
    parser.add_argument("--mode", choices=["mock", "real"], default="mock", help="Runner mode (default mock)")
    parser.add_argument("--cmd", type=str, default=None, help="Command template for real mode ({cfg} and {out})")
    parser.add_argument("--out-dir", type=str, default="results", help="Output directory (default results)")
    args = parser.parse_args()

    if args.mode == "real" and not args.cmd:
        raise ValueError("--mode real requires --cmd with {cfg} and {out} placeholders (not guessing target invocation).")

    samplers, n_trials, n_repeats = resolve_plan(
        args.plan, quick=args.quick, trials=args.trials, repeats=args.repeats
    )

    if args.mode == "real":
        try:
            budget_msg, _ = check_real_budget(
                n_trials=n_trials,
                duration_s=FIXED_CONFIG["duration_s"],
                overhead_s=args.overhead_s,
                max_minutes=args.max_minutes,
                force=args.force,
            )
            print(budget_msg)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            sys.exit(1)

    mode_label = "MOCK" if args.mode == "mock" else "REAL"
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    all_dfs = {}
    for sname in samplers:
        dfs = []
        for r in range(n_repeats):
            _, df = run_single_study(
                sname, repeat_idx=r, n_trials=n_trials, mode=args.mode, cmd_template=args.cmd, out_dir=out_dir
            )
            dfs.append(df)
        all_dfs[sname] = dfs
        bests = [float(df["best_so_far"].iloc[-1]) for df in dfs]
        print(f"[{mode_label}] {sname.upper():6s} ({n_repeats}x{n_trials}): "
              f"median_best={np.median(bests):.2f} us | min={min(bests):.2f} | max={max(bests):.2f}")

    # Winner's curse check on TPE repeat 0 best trial
    df_tpe0 = all_dfs["tpe"][0]
    best_row = df_tpe0.loc[df_tpe0["p99_9"].idxmax()]
    wc = winners_curse_check(best_row, deadline=args.deadline, mode=args.mode, cmd_template=args.cmd, out_dir=out_dir)

    print(f"\n[{mode_label}] Winner's curse control (TPE repeat 0 best): {wc['best_cfg']}")
    print(f"  Search-time p99.9:        {wc['search_p99_9']:.2f} us")
    print(f"  Fresh 10-seed mean p99.9: {wc['fresh_10seed_mean']:.2f} +- {wc['fresh_10seed_std']:.2f} us "
          f"(selection bias: {wc['selection_bias']:+.2f} us)")
    print(f"  Fresh long run (n={wc['long_n']}): p99.9={wc['long_p99_9']:.2f} us, max={wc['long_max']:.2f} us")
    print(f"  Fresh EVT P(miss > {args.deadline:.1f} us): {wc['p_evt']:.2e} "
          f"(95% CI [{wc['ci_low']:.2e}, {wc['ci_high']:.2e}]) | Empirical: {wc['p_emp']:.2e}")
    print(f"  Fresh diagnostics: {wc['diag']['flags']} | status={wc['diag']['sufficiency']['status']}")

    if args.mode == "real":
        conv_path = out_dir / "real_adversary_convergence.png"
        summary_path = out_dir / "real_adversary_summary.md"
    else:
        conv_path = out_dir / "adversary_convergence.png"
        summary_path = out_dir / "adversary_summary.md"
    plot_convergence(all_dfs, conv_path, mode_label=mode_label, n_trials=n_trials, n_repeats=n_repeats)
    write_adversary_summary(
        all_dfs, wc, summary_path, mode_label=mode_label, n_trials=n_trials, n_repeats=n_repeats, deadline=args.deadline
    )
    print(f"\nSaved {conv_path} and {summary_path}.")


if __name__ == "__main__":
    main()
