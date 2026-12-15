import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import matplotlib
matplotlib.use("Agg")
from matplotlib.backends.backend_pdf import PdfPages
import matplotlib.pyplot as plt
import numpy as np

try:
    from host.evt import (
        block_bootstrap_ci,
        gpd_qq,
        independence_diagnostics,
        p_miss,
        run_diagnostics,
        threshold_stability,
    )
    from host.runner import run_real
except ModuleNotFoundError:
    from evt import (
        block_bootstrap_ci,
        gpd_qq,
        independence_diagnostics,
        p_miss,
        run_diagnostics,
        threshold_stability,
    )
    from runner import run_real


WHAT_THIS_DOES_NOT_SHOW = [
    "- QEMU timing != bare-metal hardware WCET (host scheduling, virtualized interrupts/clocks).",
    "- EVT extrapolation beyond observed max is uncertain; short samples underestimate risk.",
    "- Correlated bursts (theta < 1) reduce effective independent tail sample count.",
    "- Adaptive partitioning & kernel tracing may behave differently or be unavailable in QEMU.",
    "- Adversary search tests bounded fault configs only; it is not formal worst-case proof.",
]


def _format_cfg(cfg):
    if not cfg:
        return "Config: not provided"
    inner = cfg.get("config", cfg) if isinstance(cfg, dict) else cfg
    keys = ["cpu_hogs", "hog_priority", "flood_rate", "memory_mb", "crash_at_ms", "duration_s"]
    parts = [f"{k}={inner[k]}" for k in keys if k in inner]
    return "Config: " + (", ".join(parts) if parts else json.dumps(inner))


def _format_recovery(summary):
    if not summary:
        return "Recovery (summary.json): not provided (mock run)"
    restarts = summary.get("restarts", "N/A")
    dropped = summary.get("dropped", "N/A")
    rec = summary.get("recovery_ms", [])
    if rec:
        rec_arr = np.asarray(rec, dtype=float)
        rec_str = f"n={len(rec_arr)}, med={np.median(rec_arr):.1f} ms, max={np.max(rec_arr):.1f} ms"
    else:
        rec_str = "none recorded"
    return f"Recovery (summary.json): restarts={restarts}, dropped={dropped}, recovery_ms=[{rec_str}]"


def _data_category(label):
    normalized = label.upper()
    if "SYNTHETIC" in normalized:
        return "SYNTHETIC"
    if "MOCK" in normalized:
        return "MOCK"
    return None


def generate_report(
    latencies,
    out_pdf,
    deadline=200.0,
    q=0.99,
    config=None,
    summary=None,
    label="MOCK DATA (NOT REAL QNX)",
    B=200,
):
    """Generate a one-page PDF timing evidence report via matplotlib PdfPages."""
    x = np.asarray(latencies, dtype=float)
    diag = run_diagnostics(x, d=deadline, q=q)
    fit = diag["fit"]
    flags = diag["flags"]
    suff = diag["sufficiency"]
    indep = diag["independence"]
    qq = diag["qq"]

    p_emp = float(np.mean(x > deadline))
    if deadline >= fit["u"]:
        p_evt = p_miss(deadline, fit)
        ci_lo, ci_hi = block_bootstrap_ci(x, deadline, q=q, block=200, B=B, seed=0)
    else:
        p_evt = p_emp
        ci_lo, ci_hi = np.nan, np.nan

    out_pdf = pathlib.Path(out_pdf)
    out_pdf.parent.mkdir(parents=True, exist_ok=True)

    fig = plt.figure(figsize=(8.5, 11.0))
    gs = fig.add_gridspec(4, 2, height_ratios=[0.55, 1.55, 1.55, 1.25], hspace=0.42, wspace=0.28)

    # Header banner
    ax_hdr = fig.add_subplot(gs[0, :])
    ax_hdr.axis("off")
    data_category = _data_category(label)
    is_non_target = data_category is not None
    hdr_bg = "#fff3cd" if is_non_target else "#e8f4f8"
    hdr_edge = "#d39e00" if is_non_target else "#2b6cb0"
    ax_hdr.add_patch(
        plt.Rectangle((0, 0), 1, 1, transform=ax_hdr.transAxes, facecolor=hdr_bg, edgecolor=hdr_edge, linewidth=1.5)
    )
    ax_hdr.text(
        0.02, 0.72, f"TIMING EVIDENCE REPORT  |  {label}",
        fontsize=12, fontweight="bold", va="center", color="#7c2d12" if is_non_target else "#1a365d",
    )
    ax_hdr.text(
        0.02, 0.40, _format_cfg(config),
        fontsize=8.2, va="center", family="monospace",
    )
    ax_hdr.text(
        0.02, 0.14,
        f"Samples: n={len(x)} | Deadline: {deadline:.1f} us | Median: {np.median(x):.1f} us | "
        f"p99.9: {np.quantile(x, 0.999):.1f} us | Max: {np.max(x):.1f} us",
        fontsize=8.5, va="center",
    )

    # Panel 1: Log-axis histogram
    ax_hist = fig.add_subplot(gs[1, 0])
    bins = np.linspace(float(np.min(x)), float(np.max(x)), 60)
    ax_hist.hist(x, bins=bins, log=True, color="steelblue", alpha=0.8, edgecolor="white", linewidth=0.3)
    ax_hist.axvline(fit["u"], color="darkorange", linestyle="--", linewidth=1.3, label=f"POT u={fit['u']:.1f} us")
    ax_hist.axvline(deadline, color="crimson", linestyle="-", linewidth=1.6, label=f"Deadline={deadline:.1f} us")
    ax_hist.set_xlabel("Latency (us)", fontsize=8.5)
    ax_hist.set_ylabel("Count (log scale)", fontsize=8.5)
    ax_hist.set_title("Latency Distribution", fontsize=9.5, fontweight="bold")
    ax_hist.legend(fontsize=7.5, loc="upper right")
    ax_hist.grid(True, alpha=0.25)

    # Panel 2: GPD QQ plot
    ax_qq = fig.add_subplot(gs[1, 1])
    gpd_qq(x, q=q, fit=fit, ax=ax_qq)
    ax_qq.set_title(
        f"GPD QQ (xi={fit['xi']:.3f}, sigma={fit['sigma']:.1f}, R^2={qq['r_squared']:.3f})",
        fontsize=9.5, fontweight="bold",
    )
    ax_qq.tick_params(labelsize=8)

    # Panel 3: Threshold stability
    ax_stab = fig.add_subplot(gs[2, 0])
    threshold_stability(x, ax=ax_stab)
    ax_stab.axvline(q, color="purple", linestyle=":", linewidth=1.2, label=f"fit q={q}")
    ax_stab.set_title(
        f"Threshold Stability (flag={'PASS' if flags['stability_pass'] else 'FAIL'})",
        fontsize=9.5, fontweight="bold",
    )
    ax_stab.legend(fontsize=7.5, loc="best")
    ax_stab.tick_params(labelsize=8)

    # Panel 4: Independence / ACF
    ax_acf = fig.add_subplot(gs[2, 1])
    independence_diagnostics(x, q=q, ax=ax_acf)
    ax_acf.set_title(
        f"Independence ACF (theta={indep['extremal_index']:.3f}, {'PASS' if flags['independence_pass'] else 'FAIL'})",
        fontsize=9.5, fontweight="bold",
    )
    ax_acf.tick_params(labelsize=8)

    # Panel 5 (bottom-left): EVT summary + diagnostics + recovery
    ax_sum = fig.add_subplot(gs[3, 0])
    ax_sum.axis("off")
    ax_sum.add_patch(
        plt.Rectangle((0, 0), 1, 1, transform=ax_sum.transAxes, facecolor="#f8fafc", edgecolor="#64748b", linewidth=1.0)
    )
    if np.isfinite(ci_lo) and np.isfinite(ci_hi):
        ci_str = f"[{ci_lo:.2e}, {ci_hi:.2e}]"
    elif deadline < fit["u"]:
        ci_str = "[N/A (d < u)]"
    else:
        ci_str = "[N/A (bootstrap unavailable)]"
    diag_line = (
        f"Stab={'PASS' if flags['stability_pass'] else 'FAIL'} | "
        f"QQ={'PASS' if flags['qq_pass'] else 'FAIL'} | "
        f"Indep={'PASS' if flags['independence_pass'] else 'FAIL'} | "
        f"Suff={'PASS' if flags['sufficiency_pass'] else 'FAIL'}"
    )
    sum_text = "\n".join([
        "EVT & RECOVERY EVIDENCE",
        f"EVT P(miss > {deadline:.1f} us): {p_evt:.2e}   95% CI: {ci_str}",
        f"Empirical P(miss):        {p_emp:.2e}   (n_exc={fit['n_exc']}, u={fit['u']:.1f} us)",
        f"Diagnostics: {diag_line}",
        f"Sufficiency: status='{suff['status']}', E[exceed]={suff['expected_exceed_deadline']:.1f}",
        _format_recovery(summary),
    ])
    ax_sum.text(0.03, 0.92, sum_text, va="top", ha="left", fontsize=7.6, family="monospace", linespacing=1.45)

    # Panel 6 (bottom-right): What this does not show
    ax_lim = fig.add_subplot(gs[3, 1])
    ax_lim.axis("off")
    ax_lim.add_patch(
        plt.Rectangle((0, 0), 1, 1, transform=ax_lim.transAxes, facecolor="#fff5f5", edgecolor="#c53030", linewidth=1.0)
    )
    lim_lines = ["WHAT THIS DOES NOT SHOW"]
    if is_non_target:
        lim_lines.append(f"- THIS REPORT USES {data_category} DATA (not real QNX or QEMU latencies).")
    lim_lines.extend(WHAT_THIS_DOES_NOT_SHOW)
    ax_lim.text(0.03, 0.92, "\n".join(lim_lines), va="top", ha="left", fontsize=7.4, linespacing=1.42)

    fig.subplots_adjust(left=0.08, right=0.97, top=0.96, bottom=0.055)
    footer_text = (
        f"{data_category} DATA ONLY - NOT REAL QNX OR QEMU MEASUREMENTS | Generated by host/report.py | {label}"
        if is_non_target
        else f"Generated by host/report.py | {label}"
    )
    fig.text(
        0.5, 0.018, footer_text,
        ha="center", va="bottom", fontsize=8.0, fontweight="bold" if is_non_target else "normal",
        color="#7c2d12" if is_non_target else "#334155",
    )
    with PdfPages(out_pdf) as pdf:
        pdf.savefig(fig)
    plt.close(fig)

    return {
        "pdf": str(out_pdf),
        "n": int(len(x)),
        "deadline": float(deadline),
        "p_evt": float(p_evt),
        "p_emp": float(p_emp),
        "ci_low": float(ci_lo) if np.isfinite(ci_lo) else None,
        "ci_high": float(ci_hi) if np.isfinite(ci_hi) else None,
        "flags": flags,
        "status": suff["status"],
    }


def _resolve_summary(latencies_path, summary_arg):
    if summary_arg:
        sp = pathlib.Path(summary_arg)
        return json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else None
    lp = pathlib.Path(latencies_path)
    candidates = []
    if lp.name.endswith("_latencies.csv"):
        candidates.append(lp.with_name(lp.name.replace("_latencies.csv", "_summary.json")))
    candidates.append(lp.with_name("summary.json"))
    for cand in candidates:
        if cand.exists():
            return json.loads(cand.read_text(encoding="utf-8"))
    return None


def main():
    parser = argparse.ArgumentParser(description="Generate one-page PDF timing evidence report.")
    parser.add_argument("--latencies", default="results/adversary_worst_fresh.csv", help="Path to latencies CSV")
    parser.add_argument("--config", default="results/adversary_worst_config.json", help="Optional config JSON path")
    parser.add_argument("--summary", default=None, help="Optional summary.json path (from target runner)")
    parser.add_argument("--mode", choices=["file", "real"], default="file", help="Load from file or invoke run_real")
    parser.add_argument("--cmd", default=None, help="Command template with {cfg} and {out} when --mode real")
    parser.add_argument("--deadline", type=float, default=200.0, help="Deadline in microseconds (default 200.0)")
    parser.add_argument("--q", type=float, default=0.99, help="POT threshold quantile (default 0.99)")
    parser.add_argument("--label", default="MOCK DATA (NOT REAL QNX)", help="Report source label")
    parser.add_argument("--out", default="results/timing_evidence_mock.pdf", help="Output PDF path")
    args = parser.parse_args()

    cfg = json.loads(pathlib.Path(args.config).read_text(encoding="utf-8")) if args.config and pathlib.Path(args.config).exists() else None
    if args.mode == "real":
        if not args.cmd:
            raise ValueError("--mode real requires --cmd template with {cfg} and {out} placeholders.")
        if not cfg:
            raise ValueError("--mode real requires a valid --config JSON file.")
        lat, summ = run_real(cfg, args.cmd, save_dir=pathlib.Path(args.out).parent, prefix="real_report")
    else:
        lat = np.loadtxt(args.latencies)
        summ = _resolve_summary(args.latencies, args.summary)

    res = generate_report(
        lat,
        out_pdf=args.out,
        deadline=args.deadline,
        q=args.q,
        config=cfg,
        summary=summ,
        label=args.label,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
