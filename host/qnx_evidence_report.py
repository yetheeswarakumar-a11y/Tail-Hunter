#!/usr/bin/env python3
"""Compile TailHunter's one-page QNX 8.0 timing evidence report from results/real/.

Reads committed real QNX measurements in results/real/ (idle.txt, hogs.txt, hogs_rt.txt,
and probe_two_loop/{A1,A2,B1,B2}.{hi,lo}.csv), runs EVT POT + diagnostics via host/evt.py,
incorporates the single-run guardian watchdog recovery numbers reported from QNX 8.0 QEMU,
and renders a one-page PDF (results/timing_evidence_report.pdf) plus Markdown summary
(results/timing_evidence_report.md). Never invents missing baseline data.
"""

import argparse
import pathlib
import re
import sys
import textwrap
import warnings

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import matplotlib
matplotlib.use("Agg")
from matplotlib.backends.backend_pdf import PdfPages
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

try:
    from host.evt import block_bootstrap_ci, fit_pot, p_miss, run_diagnostics
except ModuleNotFoundError:
    from evt import block_bootstrap_ci, fit_pot, p_miss, run_diagnostics


# Single clean QNX 8.0 guardian demo run (priority 90, stall threshold 50 ms,
# 4 CPU hogs at priority 60 for 4 s, -M 2 circuit breaker). Reported from QNX console;
# raw demo_with.* files were not committed under results/real/.
GUARDIAN_DEMO_REPORTED = {
    "worst_lateness_ms": 49.5,
    "stalls": 3,
    "detect_ms_range": "50-57",
    "kill_ms_approx": 1.0,
    "resume_ms_range": "1-4",
    "down_ms": [61.1, 60.8, 51.1],
    "restarts": 2,
    "circuit_open": True,
}

LIMITATIONS_ITEMS = [
    "- QEMU (no KVM, 2 vCPU, 1 ms tick): relative comparisons only; not bare-metal WCET.",
    "- Measured wake-up lateness of safety_loop, not end-to-end QNX MsgSend latency.",
    "- Guardian result (49.5 ms max; 51.1-61.1 ms down) is 1 clean run launching its own hogs.",
    "- Probe runs have n=1200 (small for EVT); B1/B2 include a 400-cycle catch-up ramp (theta=0.017).",
    "- Tuned Linux baseline (linux_baseline/) not yet compiled/run; aps and tracelogger unverified.",
    "- Not a certified safety product; no compliance claim.",
]


def parse_summary_txt(path):
    """Parse p50, p99, max, and mean from multi-run safety_loop stdout captures."""
    text = pathlib.Path(path).read_text(encoding="utf-8")
    runs = []
    for line in text.splitlines():
        m = re.search(
            r"mean=([\d.]+)\s+p50=([\d.]+)\s+p99=([\d.]+)\s+p99\.99=([\d.]+)\s+max=([\d.]+)",
            line,
        )
        if m:
            runs.append({
                "mean": float(m.group(1)),
                "p50": float(m.group(2)),
                "p99": float(m.group(3)),
                "p9999": float(m.group(4)),
                "max": float(m.group(5)),
            })
    return runs


def load_probe_csv(path):
    df = pd.read_csv(path)
    return df["lateness_us"].to_numpy(dtype=float)


def analyze_probe(arr, deadline_us=5000.0, q=0.95, B=200):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = fit_pot(arr, q=q)
        diag = run_diagnostics(arr, d=deadline_us, q=q)
        emp = float(np.mean(arr > deadline_us))
        if deadline_us >= fit["u"]:
            pevt = p_miss(deadline_us, fit)
            ci_lo, ci_hi = block_bootstrap_ci(arr, deadline_us, q=q, block=200, B=B, seed=0)
        else:
            pevt = None
            ci_lo, ci_hi = np.nan, np.nan
    return {
        "n": int(len(arr)),
        "p50": float(np.median(arr)),
        "p99": float(np.quantile(arr, 0.99)),
        "max": float(np.max(arr)),
        "emp_p": emp,
        "emp_cnt": int(np.sum(arr > deadline_us)),
        "fit": fit,
        "diag": diag,
        "p_evt": pevt,
        "ci_lo": float(ci_lo) if np.isfinite(ci_lo) else None,
        "ci_hi": float(ci_hi) if np.isfinite(ci_hi) else None,
    }


def _fmt_range(runs, key):
    vals = [r[key] for r in runs]
    return f"{min(vals):.1f}-{max(vals):.1f}"


def _fmt_evt_row(name, res):
    flags = res["diag"]["flags"]
    theta = res["diag"]["independence"]["extremal_index"]
    if res["p_evt"] is None:
        evt_s = "N/A(d<u)"
        ci_s = f"emp={res['emp_p']:.2f}"
    else:
        evt_s = f"{res['p_evt']:.2e}"
        ci_s = f"[{res['ci_lo']:.0e},{res['ci_hi']:.1e}]"
    diag_s = (
        f"S:{'P' if flags['stability_pass'] else 'F'} "
        f"Q:{'P' if flags['qq_pass'] else 'F'} "
        f"I:{'P' if flags['independence_pass'] else 'F'}({theta:.2f})"
    )
    emp_s = f"{res['emp_cnt']}/{res['n']}"
    return f"{name:<8s} {emp_s:<9s} {evt_s:<9s} {ci_s:<14s} {diag_s}"


def _wrap_lines(lines, width=54):
    out = []
    for ln in lines:
        sub = "  " if ln.startswith("- ") else ""
        out.extend(textwrap.wrap(ln, width=width, subsequent_indent=sub))
    return out


def build_report(real_dir="results/real", out_pdf="results/timing_evidence_report.pdf",
                 out_md="results/timing_evidence_report.md", deadline_us=5000.0, B=200):
    real_p = pathlib.Path(real_dir)
    idle_runs = parse_summary_txt(real_p / "idle.txt")
    hogs_runs = parse_summary_txt(real_p / "hogs.txt")
    hogs_rt_runs = parse_summary_txt(real_p / "hogs_rt.txt")

    probe_dir = real_p / "probe_two_loop"
    probes = {
        "A1.hi": load_probe_csv(probe_dir / "A1.hi.csv"),
        "A2.hi": load_probe_csv(probe_dir / "A2.hi.csv"),
        "A1.lo": load_probe_csv(probe_dir / "A1.lo.csv"),
        "A2.lo": load_probe_csv(probe_dir / "A2.lo.csv"),
        "B1.hi": load_probe_csv(probe_dir / "B1.hi.csv"),
        "B2.hi": load_probe_csv(probe_dir / "B2.hi.csv"),
        "B1.lo": load_probe_csv(probe_dir / "B1.lo.csv"),
        "B2.lo": load_probe_csv(probe_dir / "B2.lo.csv"),
    }
    evt_res = {k: analyze_probe(v, deadline_us=deadline_us, q=0.95, B=B) for k, v in probes.items()}
    pooled_hi = analyze_probe(np.concatenate([probes["A1.hi"], probes["A2.hi"]]),
                              deadline_us=deadline_us, q=0.95, B=B)

    worst_b_us = max(evt_res["B1.hi"]["max"], evt_res["B2.hi"]["max"],
                     evt_res["B1.lo"]["max"], evt_res["B2.lo"]["max"])

    # --- Render One-Page PDF ---
    out_pdf_p = pathlib.Path(out_pdf)
    out_pdf_p.parent.mkdir(parents=True, exist_ok=True)

    fig = plt.figure(figsize=(8.5, 11.0))
    gs = fig.add_gridspec(4, 2, height_ratios=[0.62, 1.48, 1.48, 1.28], hspace=0.38, wspace=0.22)

    # Header banner
    ax_hdr = fig.add_subplot(gs[0, :])
    ax_hdr.axis("off")
    ax_hdr.add_patch(
        plt.Rectangle((0, 0), 1, 1, transform=ax_hdr.transAxes,
                      facecolor="#e8f4f8", edgecolor="#1e40af", linewidth=1.4)
    )
    ax_hdr.text(
        0.02, 0.74, "TAILHUNTER  |  ONE-PAGE TIMING EVIDENCE REPORT (QNX 8.0 QEMU)",
        fontsize=11.0, fontweight="bold", va="center", color="#0f172a",
    )
    ax_hdr.text(
        0.02, 0.43,
        "Target: QNX 8.0 x86_64 (QEMU no-KVM, 2 vCPU, 1 GB, 1 ms tick) | Period: 10 ms | Ref deadline: 5.0 ms",
        fontsize=7.8, va="center", color="#1e293b",
    )
    ax_hdr.text(
        0.02, 0.14,
        f"Worst case (B1/B2): {worst_b_us/1e6:.2f} s ({worst_b_us:,.0f} us, prio-60 hogs) | "
        f"Guardian (1 run*): {GUARDIAN_DEMO_REPORTED['worst_lateness_ms']:.1f} ms | "
        f"Down: {', '.join(str(x) for x in GUARDIAN_DEMO_REPORTED['down_ms'])} ms",
        fontsize=7.4, fontweight="bold", va="center", color="#991b1b",
    )

    # Panel 1 (top-left): Worst-case latency across configurations (log scale, ms)
    ax_cmp = fig.add_subplot(gs[1, 0])
    labels = [
        "Idle (5x500)",
        "FIFO 50 + def",
        "Probe A .hi",
        "Probe A .lo",
        "Def + hogs",
        "Guardian*",
        "Probe B",
    ]
    max_ms = [
        max(r["max"] for r in idle_runs) / 1000.0,
        max(r["max"] for r in hogs_rt_runs) / 1000.0,
        max(evt_res["A1.hi"]["max"], evt_res["A2.hi"]["max"]) / 1000.0,
        max(evt_res["A1.lo"]["max"], evt_res["A2.lo"]["max"]) / 1000.0,
        max(r["max"] for r in hogs_runs) / 1000.0,
        GUARDIAN_DEMO_REPORTED["worst_lateness_ms"],
        worst_b_us / 1000.0,
    ]
    colors = ["#2b6cb0", "#3182ce", "#2f855a", "#d69e2e", "#dd6b20", "#0d9488", "#c53030"]
    y_pos = np.arange(len(labels))
    x_left = 0.5
    widths = [max(0.0, v - x_left) for v in max_ms]
    bars = ax_cmp.barh(
        y_pos, widths, left=x_left, height=0.62,
        color=colors, alpha=0.88, edgecolor="#1e293b", linewidth=0.5,
    )
    ax_cmp.set_xscale("log")
    ax_cmp.axvline(5.0, color="#334155", linestyle="--", linewidth=1.0, label="5 ms ref")
    ax_cmp.set_yticks(y_pos)
    ax_cmp.set_yticklabels(labels, fontsize=7.5)
    ax_cmp.invert_yaxis()
    ax_cmp.set_xlabel("Max wake-up lateness (ms, log scale)", fontsize=7.8)
    ax_cmp.set_title("Configuration Comparison (Max)", fontsize=9.0, fontweight="bold")
    ax_cmp.set_xlim(x_left, 45000.0)
    ax_cmp.grid(True, axis="x", alpha=0.28)
    ax_cmp.legend(fontsize=7.2, loc="upper right")
    ax_cmp.tick_params(labelsize=7.4)
    for bar, val in zip(bars, max_ms):
        txt = f"{val/1000:.2f} s" if val >= 1000 else f"{val:.1f} ms"
        ax_cmp.text(val * 1.15, bar.get_y() + bar.get_height() / 2.0, txt,
                    va="center", ha="left", fontsize=7.0, fontweight="bold")

    # Panel 2 (top-right): Probe B1.hi time series showing 4s preemption & catch-up ramp vs A1.hi
    ax_ts = fig.add_subplot(gs[1, 1])
    cyc = np.arange(len(probes["B1.hi"]))
    ax_ts.plot(cyc, probes["B1.hi"] / 1000.0, color="#c53030", linewidth=1.0, label="B1.hi (prio 60 > loop)")
    ax_ts.plot(cyc, probes["A1.hi"] / 1000.0, color="#2f855a", linewidth=0.9, label="A1.hi (hogs < loop)")
    ax_ts.set_yscale("log")
    ax_ts.axhline(5.0, color="#334155", linestyle="--", linewidth=0.9, label="5 ms ref")
    ax_ts.set_xlabel("Cycle index (10 ms period)", fontsize=7.8)
    ax_ts.set_ylabel("Lateness (ms, log scale)", fontsize=7.8)
    ax_ts.set_title("Starvation & Catch-Up Ramp (B1.hi vs A1.hi)", fontsize=9.0, fontweight="bold")
    ax_ts.grid(True, alpha=0.28)
    ax_ts.legend(fontsize=7.0, loc="upper right")
    ax_ts.tick_params(labelsize=7.4)

    # Panel 3 (middle-left): Summary comparison table (incl. Linux baseline status)
    ax_tbl = fig.add_subplot(gs[2, 0])
    ax_tbl.axis("off")
    ax_tbl.add_patch(
        plt.Rectangle((0, 0), 1, 1, transform=ax_tbl.transAxes,
                      facecolor="#f8fafc", edgecolor="#64748b", linewidth=0.9)
    )
    tbl_lines = [
        "MEASURED CONFIGURATIONS (QNX 8.0 QEMU)",
        "Config             n (runs)  p50 (us)     max (ms)",
        "-" * 52,
        f"Idle               500 (x5)  600-1345     1.62-3.07",
        f"Def + 4 hogs       500 (x5)  6348-7055    16.8-44.7",
        f"FIFO 50 + def      500 (x5)  355-1324     3.62-11.2",
        f"Probe A1/A2 .hi   1200 (x2)  659-960      2.02-3.29",
        f"Probe A1/A2 .lo   1200 (x2)  1025-1218    13.8-15.8",
        f"Probe B1/B2 .hi   1200 (x2)  1095-1353    3985-3990",
        f"Probe B1/B2 .lo   1200 (x2)  616-1262     3994-3997",
        f"Guardian (p90)*    1 run     N/A          49.5",
        f"Linux baseline     src ready --           NOT RUN",
        "Excluded: hp10/50/60 (starved launcher; <=9.37 ms)",
    ]
    ax_tbl.text(0.025, 0.94, "\n".join(tbl_lines), va="top", ha="left",
                fontsize=6.4, family="monospace", linespacing=1.42)

    # Panel 4 (middle-right): EVT tail-risk & diagnostics on real QNX CSVs
    ax_evt = fig.add_subplot(gs[2, 1])
    ax_evt.axis("off")
    ax_evt.add_patch(
        plt.Rectangle((0, 0), 1, 1, transform=ax_evt.transAxes,
                      facecolor="#f8fafc", edgecolor="#64748b", linewidth=0.9)
    )
    evt_lines = [
        f"EVT POT (q=0.95) AT d={deadline_us:.0f} us & DIAGNOSTICS",
        "Run      Emp>5ms   EVT P     95% CI         Flags",
        "-" * 58,
        _fmt_evt_row("A1.hi", evt_res["A1.hi"]),
        _fmt_evt_row("A2.hi", evt_res["A2.hi"]),
        _fmt_evt_row("A1+2.hi", pooled_hi),
        _fmt_evt_row("A1.lo", evt_res["A1.lo"]),
        _fmt_evt_row("A2.lo", evt_res["A2.lo"]),
        _fmt_evt_row("B1.hi", evt_res["B1.hi"]),
        _fmt_evt_row("B2.hi", evt_res["B2.hi"]),
        "S=Stab Q=QQ I=Indep(theta); P=PASS F=FAIL.",
        "EVT estimates are NOT reliable deadline-miss probabilities",
        "(pending B): n=1200 -> low conf (n_exc=60), Indep=FAIL;",
        "B1/B2 fail Stab+Indep (d<u).",
    ]
    ax_evt.text(0.025, 0.95, "\n".join(evt_lines), va="top", ha="left",
                fontsize=5.45, family="monospace", linespacing=1.30)

    # Panel 5 (bottom-left): Guardian Watchdog Recovery
    ax_rec = fig.add_subplot(gs[3, 0])
    ax_rec.axis("off")
    ax_rec.add_patch(
        plt.Rectangle((0, 0), 1, 1, transform=ax_rec.transAxes,
                      facecolor="#f0fdfa", edgecolor="#0d9488", linewidth=1.0)
    )
    rec_raw = [
        "GUARDIAN: ONE CLEAN RUN (NOT RE-RUN LOCALLY)*",
        "Setup: safety_loop (FIFO 50, /dev/shmem/ub_demo) + guardian (FIFO 90, -t 50 ms, -B 1000 ms, -M 2) + 4 hogs (prio 60, 4 s).",
        f"- Worst lateness: {GUARDIAN_DEMO_REPORTED['worst_lateness_ms']:.1f} ms (vs 3.98-4.00 s in B1/B2).",
        f"- Stalls: {GUARDIAN_DEMO_REPORTED['stalls']} detected ({GUARDIAN_DEMO_REPORTED['detect_ms_range']} ms), kill ~{GUARDIAN_DEMO_REPORTED['kill_ms_approx']:.0f} ms, resume {GUARDIAN_DEMO_REPORTED['resume_ms_range']} ms.",
        f"- Down times: {', '.join(str(x) for x in GUARDIAN_DEMO_REPORTED['down_ms'])} ms; {GUARDIAN_DEMO_REPORTED['restarts']} restarts (-M 2), circuit open.",
        "- No raw console/JSON file in repo yet (reported by A).",
        "- Two invalid earlier runs (no heartbeat/JSON) excluded.",
    ]
    rec_lines = [rec_raw[0]] + _wrap_lines(rec_raw[1:], width=56)
    ax_rec.text(0.025, 0.94, "\n".join(rec_lines), va="top", ha="left",
                fontsize=6.0, family="monospace", linespacing=1.28)

    # Panel 6 (bottom-right): Honest Limitations
    ax_lim = fig.add_subplot(gs[3, 1])
    ax_lim.axis("off")
    ax_lim.add_patch(
        plt.Rectangle((0, 0), 1, 1, transform=ax_lim.transAxes,
                      facecolor="#fff5f5", edgecolor="#c53030", linewidth=1.0)
    )
    lim_lines = ["HONEST LIMITATIONS & UNVERIFIED ITEMS"] + _wrap_lines(LIMITATIONS_ITEMS, width=54)
    ax_lim.text(0.025, 0.94, "\n".join(lim_lines), va="top", ha="left",
                fontsize=6.3, linespacing=1.32)

    fig.subplots_adjust(left=0.11, right=0.97, top=0.96, bottom=0.048)
    fig.text(
        0.5, 0.014,
        "TailHunter | Generated by host/qnx_evidence_report.py from results/real/ + QNX guardian run (*reported by Person A)",
        ha="center", va="bottom", fontsize=7.4, color="#334155",
    )

    with PdfPages(out_pdf_p) as pdf:
        pdf.savefig(fig)
    plt.close(fig)

    # --- Write companion Markdown report ---
    md_lines = [
        "# TailHunter Timing Evidence Report (QNX 8.0 QEMU)",
        "",
        "> **Scope & Data Provenance:** Measured QNX results come directly from `results/real/` (`idle.txt`, `hogs.txt`, `hogs_rt.txt`, and `probe_two_loop/`), EVT statistics and diagnostics come from running `host/evt.py` on those files, and the single clean guardian run metrics come from Person A's QNX 8.0 console report. No numbers are invented; uncollected targets (`linux_baseline`, QNX `aps`, `tracelogger`, and real-mode Optuna search) are marked as not yet run.",
        "",
        "## 1. Configuration Comparison (Real QNX 8.0 in QEMU, 2 vCPU, no KVM, 1 ms tick)",
        "",
        "| Configuration | Samples / Runs | Median `p50` (µs) | `p99` (µs) | Max Lateness | Status / Notes |",
        "| --- | --- | ---: | ---: | ---: | --- |",
        f"| Idle baseline (`idle.txt`) | 500 × 5 | {_fmt_range(idle_runs, 'p50')} | {_fmt_range(idle_runs, 'p99')} | {min(r['max'] for r in idle_runs):.1f}–{max(r['max'] for r in idle_runs):.1f} µs | Baseline VM timer jitter |",
        f"| Default prio + 4 CPU hogs (`hogs.txt`) | 500 × 5 | {_fmt_range(hogs_runs, 'p50')} | {_fmt_range(hogs_runs, 'p99')} | {min(r['max'] for r in hogs_runs)/1e3:.2f}–{max(r['max'] for r in hogs_runs)/1e3:.2f} ms | 499–500/500 misses at 2 ms |",
        f"| `SCHED_FIFO 50` + default hogs (`hogs_rt.txt`) | 500 × 5 | {_fmt_range(hogs_rt_runs, 'p50')} | {_fmt_range(hogs_rt_runs, 'p99')} | {min(r['max'] for r in hogs_rt_runs)/1e3:.2f}–{max(r['max'] for r in hogs_rt_runs)/1e3:.2f} ms | RT priority shields loop |",
        f"| Two-loop `A1`/`A2` `.hi` (hogs below loop) | 1200 × 2 | 659.3–959.5 | 1124.8–1340.5 | 2.02–3.29 ms | Protected loop stays near idle |",
        f"| Two-loop `A1`/`A2` `.lo` (hogs above loop) | 1200 × 2 | 1025.4–1217.7 | 11691.7–12820.1 | 13.80–15.84 ms | Lower-priority loop degraded |",
        f"| Two-loop `B1`/`B2` `.hi` (hogs prio 60 > loop) | 1200 × 2 | 1095.3–1352.6 | 3867–3874 ms | **3.98–3.99 s** | **Worst case found** (~4 s burst + catch-up ramp) |",
        f"| Two-loop `B1`/`B2` `.lo` (hogs prio 60 > loop) | 1200 × 2 | 615.5–1262.3 | 3884–3889 ms | **3.99–4.00 s** | Preempted for full ~4 s hog burst |",
        f"| Guardian watchdog (`guardian.c`, prio 90) | 1 clean run (12 s) | Not recorded | Not recorded | **49.5 ms** | Reported by Person A (unrepeated) |",
        "| Tuned Linux baseline (`linux_baseline/`) | Source ready | — | — | **Not yet run** | Pending Linux QEMU guest execution |",
        "",
        "*Excluded from comparison:* `hp10_run1..5`, `hp50_run1..5`, `hp60_run1..5` (`max` `2.08`–`9.37 ms`) are excluded per [README.md](../README.md) because hogs were launched after the loop and a low-priority launcher could be starved.",
        "",
        f"## 2. EVT Tail Estimates & Diagnostics (`host/evt.py`, `q=0.95`, reference deadline `{deadline_us:.0f} µs`)",
        "",
        "| Run | `n` | Empirical `> 5 ms` | EVT `u` (µs) | `xi` | EVT `P(miss > 5 ms)` | 95% Block-Bootstrap CI | Diagnostics (`Stab / QQ / Indep / Suff`) |",
        "| --- | ---: | --- | ---: | ---: | --- | --- | --- |",
    ]
    for name, res in [("A1.hi", evt_res["A1.hi"]), ("A2.hi", evt_res["A2.hi"]), ("A1+A2.hi (pooled)", pooled_hi),
                      ("A1.lo", evt_res["A1.lo"]), ("A2.lo", evt_res["A2.lo"]),
                      ("B1.hi", evt_res["B1.hi"]), ("B2.hi", evt_res["B2.hi"])]:
        f = res["fit"]
        fl = res["diag"]["flags"]
        th = res["diag"]["independence"]["extremal_index"]
        st = res["diag"]["sufficiency"]["status"]
        pe = f"{res['p_evt']:.2e}" if res["p_evt"] is not None else "N/A (`d < u`)"
        ci = f"`[{res['ci_lo']:.2e}, {res['ci_hi']:.2e}]`" if res["ci_lo"] is not None else "Use empirical"
        diag_str = (
            f"{'PASS' if fl['stability_pass'] else 'FAIL'} / "
            f"{'PASS' if fl['qq_pass'] else 'FAIL'} / "
            f"{'PASS' if fl['independence_pass'] else 'FAIL'} (`theta={th:.3f}`) / "
            f"`{st}`"
        )
        md_lines.append(
            f"| `{name}` | {res['n']} | {res['emp_cnt']}/{res['n']} (`{res['emp_p']:.2e}`) | "
            f"{f['u']:.1f} | {f['xi']:.3f} | {pe} | {ci} | {diag_str} |"
        )

    md_lines.extend([
        "",
        "**Diagnostic interpretation (not reliable tail-miss probabilities; wording subject to Person B confirmation):**",
        "- **Do not treat the `A1.hi`/`A2.hi` EVT values above as reliable deadline-miss probabilities:** `probe_two_loop` traces have only `n=1200` samples (`n_exc=60` at `q=0.95`, `12` at `q=0.99`), so `check_sufficiency` flags `low confidence` (`n_exc < 100`), `independence_diagnostics` fails (`theta=0.617` and `0.550`), `A1.hi` fails `gpd_qq` (`R^2=0.877`), and the 95% block-bootstrap intervals include zero (`[0.00e+00, 5.44e-04]`). Synthetic validation ([synthetic_summary.md](synthetic_summary.md)) confirms that small samples (`n=2000`) suffer optimistic median underestimation (`65.5%` underestimates) and degraded CI coverage (`78.5%`).",
        "- **On `B1`/`B2` (and `A1.lo`/`A2.lo`), `5 ms` lies below the POT threshold `u` (`d < u`) and assumptions fail:** in `B1`/`B2`, one ~4 s priority-60 hog burst preempts the loop and causes ~400 consecutive missed cycles waking in a linear `-10 ms/cycle` catch-up ramp (`3.99 s -> 5 ms`). Both `independence_diagnostics` (`theta = 0.017`, `1` cluster) and `threshold_stability` (`xi < -1.1`) fail, so `host/evt.py` reports no extrapolated tail probability.",
        "",
        "## 3. Guardian Supervisor & Recovery (Person A's Single Clean QNX Run)",
        "",
        "- **Setup:** `safety_loop` at `SCHED_FIFO 50` writing 16-byte POSIX shared memory heartbeat (`/dev/shmem/ub_demo`); `guardian` at `SCHED_FIFO 90` with `50 ms` stall threshold (`-t 50`), `1000 ms` initial backoff (`-B 1000`), and circuit breaker at `2` restarts (`-M 2`), managing `cpu_hog -n 4 -d 4 -p 60`.",
        f"- **Result (Person A's 1 clean run, not re-run locally):** Worst lateness dropped to **`{GUARDIAN_DEMO_REPORTED['worst_lateness_ms']:.1f} ms`** (compared with `3.98–4.00 s` across raw `B1`/`B2` runs without guardian). All `{GUARDIAN_DEMO_REPORTED['stalls']}` stalls were detected in `{GUARDIAN_DEMO_REPORTED['detect_ms_range']} ms`, process groups killed in `~{GUARDIAN_DEMO_REPORTED['kill_ms_approx']:.0f} ms`, and loop resumed in `{GUARDIAN_DEMO_REPORTED['resume_ms_range']} ms`, giving total down times of **`{', '.join(str(x) for x in GUARDIAN_DEMO_REPORTED['down_ms'])} ms`**. After `{GUARDIAN_DEMO_REPORTED['restarts']}` restarts, the circuit breaker opened.",
        "- **Missing raw files (action for Person A):** There is currently no raw console log or JSON file committed under `results/real/` backing these guardian numbers (`49.5 ms`, `61.1 / 60.8 / 51.1 ms`); they come solely from Person A's handoff report. Commit `demo_with.txt` and `demo_with.json` under `results/real/` before submission so reviewers can inspect the raw outputs directly.",
        "- **Invalid earlier runs excluded:** Two earlier `with guardian` runs printed `ERROR: no heartbeat from safety loop within 10 s` and produced no JSON (likely due to leftover `/dev/shmem/ub_demo`; cleared via `rm -f /dev/shmem/ub_demo`). Those two runs are **invalid and not used as evidence**. Repeat clean runs are still needed before claiming reliability.",
        "",
        "## 4. What This Does Not Show (Limitations)",
        "",
        *LIMITATIONS_ITEMS,
        "",
    ])
    pathlib.Path(out_md).write_text("\n".join(md_lines), encoding="utf-8")

    return {
        "pdf": str(out_pdf_p),
        "md": str(out_md),
        "worst_b_us": worst_b_us,
        "a1_hi_p5ms": evt_res["A1.hi"]["p_evt"],
        "a2_hi_p5ms": evt_res["A2.hi"]["p_evt"],
        "pooled_hi_p5ms": pooled_hi["p_evt"],
    }


def main():
    parser = argparse.ArgumentParser(description="Build TailHunter one-page QNX timing evidence report.")
    parser.add_argument("--real-dir", default="results/real")
    parser.add_argument("--out-pdf", default="results/timing_evidence_report.pdf")
    parser.add_argument("--out-md", default="results/timing_evidence_report.md")
    parser.add_argument("--deadline", type=float, default=5000.0)
    parser.add_argument("--boot", type=int, default=200)
    args = parser.parse_args()
    res = build_report(
        real_dir=args.real_dir,
        out_pdf=args.out_pdf,
        out_md=args.out_md,
        deadline_us=args.deadline,
        B=args.boot,
    )
    print("Generated:", res)


if __name__ == "__main__":
    main()
