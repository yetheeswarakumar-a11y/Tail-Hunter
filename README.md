# QNX Timing Evidence Toolkit

Host-side statistical timing-evidence toolkit for a safety-critical `sensor -> safety -> alert` pipeline (targeting QNX 8.0 in QEMU, alongside a POSIX/Linux baseline). It estimates tail-latency deadline-miss probabilities under adversarial stress using Extreme Value Theory (EVT), checks modeling assumptions with explicit diagnostics, validates estimator behavior against known synthetic ground truth, and compiles a one-page PDF evidence report.

> **IMPORTANT DATA STATUS**: All results currently committed under `results/` come from **MOCK** runners and **SYNTHETIC** ground-truth generators. No real QNX 8.0 or Linux QEMU measurements have been collected yet (`qnx_target/` is owned by Person A; `linux_baseline/` has not yet been compiled or executed on a Linux guest). Mock outputs are never presented as real QNX timing evidence.

## Repository Layout

- `host/runner.py`: `run_mock`, `run_mock_adversarial`, and parameterized `run_real(cfg, cmd_template)` dispatcher.
- `host/evt.py`: Peaks-over-Threshold GPD fitting (`fit_pot`), miss probability (`p_miss`), `block_bootstrap_ci`, and diagnostics (`threshold_stability`, `mean_residual_life`, `independence_diagnostics`, `gpd_qq`, `check_sufficiency`, `run_diagnostics`).
- `host/synthetic.py`: Known-truth synthetic validation suite across 9 regimes (`results/synthetic_summary.md`).
- `host/adversary.py`: Optuna adversary search (`TPESampler`, `CmaEsSampler`, `RandomSampler`) with winner's-curse fresh-seed & long-run EVT control (`results/adversary_summary.md`, `results/adversary_convergence.png`, `results/adversary_worst_config.json`).
- `host/mock_extrapolation.py`: 20M-sample MOCK ground-truth extrapolation test at `p_miss ~ 1e-5` (`results/mock_extrapolation.md`).
- `host/report.py`: One-page PDF timing evidence report generator (`results/timing_evidence_mock.pdf`, titled and footered `MOCK`).
- `host/smoke_test.py`: Quick end-to-end smoke check on `run_mock`.
- `interface/example_config.json`: Provisional JSON config matching the host/target interface contract.
- `linux_baseline/`: Simplified C11 POSIX safety loop (`pipe()`, `CLOCK_MONOTONIC`, `SCHED_FIFO`) and `Makefile` (source ready; not yet built/run locally).
- `qnx_target/`: Placeholder for Person A's QNX 8.0 pipeline, fault injectors, and supervisor.
- `tests/`: Automated `pytest` suites (`tests/test_evt.py`, `tests/test_adversary.py`).

## Statistical Method (`host/evt.py`)

1. **Peaks-over-Threshold (POT)**: Given time-ordered latency samples $X_1, \dots, X_n$ and high threshold $u = Q_q(X)$, exceedances $Y = X - u \mid X > u$ are fit to a Generalized Pareto Distribution $\text{GPD}(\xi, \sigma)$ via MLE (`scipy.stats.genpareto.fit(..., floc=0)`). For deadline $d \ge u$,
   $$P(X > d) = \hat{\zeta}\,\left(1 + \hat{\xi}\,\frac{d - u}{\hat{\sigma}}\right)_+^{-1/\hat{\xi}}, \quad \hat{\zeta} = \frac{n_{\text{exc}}}{n}.$$
   Deadlines $d < u$ raise `ValueError` in `p_miss` so empirical counts are used instead of invalid tail extrapolation.
2. **Time-Correlated Uncertainty**: `block_bootstrap_ci` resamples contiguous blocks (default `block=200`) rather than individual points to avoid artificially narrow i.i.d. confidence intervals under bursty stalls.
3. **Diagnostics**:
   - **Threshold stability**: Pointwise 95% Wald CI check across quantiles `q..0.995` (step `0.005`, requiring `n_exc >= 50` per threshold) for pass/fail, plus `0.90..0.99` exploratory plot data.
   - **Mean residual life**: $E[X - u \mid X > u]$ with 95% CIs across thresholds.
   - **Independence & declustering**: `statsmodels` ACF on exceedance indicators and exceedance values, Ljung-Box p-value, and runs-based declustering (`run_length=5`) to estimate the extremal index $\hat{\theta} = N_{\text{clusters}} / n_{\text{exc}}$.
   - **GPD QQ**: Observed exceedances vs. theoretical GPD quantiles at plotting positions $(i - 0.5)/k$.
   - **Data sufficiency**: Warns when `n_exc < 50`, reports `"not estimable"` when $d > 3 \times \max(X)$, and flags `"low confidence"` when $n \cdot \hat{p}_{\text{miss}}(d) < 1$ or `n_exc < 100`.

## Synthetic Validation Results (`SYNTHETIC`, `q=0.97`, `target_p=1e-04`)

From `results/synthetic_summary.md` (`R=200, B=100` for `n=20000` baseline/heavy/light/dep; `R=200, B=200` for `n=2000`; `R=100, B=100` for Pure GPD and Long clusters):

| Scenario | n | xi | Blk | Deadline (us) | Median Est | Mean Est | Med log10(est/truth) | Underest Frac | Med Rel Err | P90 Rel Err | CI Coverage | Mean CI Width | Stab | QQ | Indep | theta (seed 0) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | :---: | ---: |
| SYNTHETIC: Baseline | 20000 | 0.2 | 200 | 346.57 | 9.37e-05 | 9.81e-05 | -0.028 | 56.5% | 30.1% | 70.9% | 90.0% | 1.59e-04 | PASS | PASS | PASS | 0.845 |
| SYNTHETIC: Heavier tail | 20000 | 0.5 | 200 | 954.43 | 9.37e-05 | 9.87e-05 | -0.028 | 54.5% | 27.7% | 65.2% | 91.5% | 1.46e-04 | PASS | PASS | PASS | 0.845 |
| SYNTHETIC: Short sample | 2000 | 0.2 | 200 | 346.57 | 5.06e-05 | 1.09e-04 | -0.296 | 65.5% | 84.0% | 191.5% | 78.5% | 3.94e-04 | PASS | PASS | PASS | 0.833 |
| SYNTHETIC: Short + heavy | 2000 | 0.5 | 200 | 954.43 | 5.63e-05 | 1.15e-04 | -0.249 | 61.5% | 73.0% | 191.1% | 82.5% | 4.04e-04 | PASS | FAIL | PASS | 0.833 |
| SYNTHETIC: Light tail | 20000 | -0.1 | 200 | 192.57 | 9.33e-05 | 9.54e-05 | -0.030 | 56.0% | 36.2% | 80.7% | 86.5% | 1.67e-04 | PASS | PASS | PASS | 0.845 |
| SYNTHETIC: Dependence | 20000 | 0.2 | 200 | 346.57 | 9.56e-05 | 1.01e-04 | -0.019 | 54.0% | 31.6% | 70.0% | 94.5% | 1.67e-04 | PASS | PASS | FAIL | 0.217 |
| SYNTHETIC: Pure GPD | 20000 | 0.2 | 200 | 630.96 | 9.41e-05 | 9.98e-05 | -0.026 | 54.0% | 23.8% | 67.2% | 92.0% | 1.61e-04 | PASS | PASS | PASS | 0.860 |
| SYNTHETIC: Long clusters (block=200) | 20000 | 0.2 | 200 | 346.57 | 1.43e-04 | 2.54e-04 | +0.155 | 36.0% | 65.1% | 647.9% | 93.0% | 7.50e-04 | PASS | PASS | FAIL | 0.043 |
| SYNTHETIC: Long clusters (block=1000) | 20000 | 0.2 | 1000 | 346.57 | 1.43e-04 | 2.54e-04 | +0.155 | 36.0% | 65.1% | 647.9% | 93.0% | 8.92e-04 | PASS | PASS | FAIL | 0.043 |

Key findings from synthetic validation:
- **Short-sample bias is optimistic (unsafe)**: At `n=2000` (60 exceedances), right-skewed outliers pull the mean near `1.09e-04`–`1.15e-04`, masking that **65.5%** (`Short sample`) and **61.5%** (`Short + heavy`) of individual runs underestimate the true `1.00e-04` miss probability, and CI coverage drops to `78.5%`–`82.5%`.
- **Long clusters break estimator precision**: At `p_stay=0.995` (mean burst ~200, `theta=0.043`), `independence_diagnostics` flags `FAIL`, `p90` relative error jumps to `647.9%`, and `93.0%` coverage is only achieved with uninformative mean CI widths of `7.5x` (`block=200`) and `8.9x` (`block=1000`) the truth.
- **Marginal-data flag limitation**: `"low confidence"` (`n * p_miss(d) < 1 or n_exc < 100`) catches 100% of `n=2000` runs, but on `n=20000` it only flags downward underestimates while missing large upward overestimates (in `results/synthetic_summary.md`, Long clusters show `0.68` flagged vs. `0.65` unflagged median relative error, and unflagged runs include `647.9%` P90 overestimation error).

## Adversary Search Results (`MOCK` Runner Only)

From `results/adversary_summary.md` (`60` trials x `5` repeats, objective = `p99.9`, provisional bounds, **MOCK** runner):

| Sampler | Repeats | Trials/Repeat | Median Best p99.9 (us) | Min Best | Max Best | Beats Random Median? |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| TPE | 5 | 60 | 561.46 | 489.27 | 601.25 | YES |
| CMAES | 5 | 60 | 539.88 | 490.35 | 568.65 | YES |
| RANDOM | 5 | 60 | 477.56 | 407.18 | 519.07 | baseline |

Winner's-curse control on MOCK TPE repeat 0 best (`cpu_hogs=8, hog_priority=35, flood_rate=44500, memory_mb=32`, from `results/adversary_summary.md`):
- Search-time `p99.9` (MOCK): `515.22 us` vs. 10 fresh seeds: `481.28 ± 40.87 us` (selection bias `+33.94 us`).
- Long fresh run (`n=200000`, MOCK): `p99.9 = 485.63 us`, `max = 2415.17 us`, EVT `P(miss > 200 us) = 5.83e-03` (`95% CI [5.48e-03, 6.13e-03]`, empirical `5.89e-03`), all 4 diagnostics `PASS`.

## Extrapolation Check at $p \approx 10^{-5}$ (`MOCK` Only, `results/mock_extrapolation.md`)

Because `200 us` sits inside the empirical tail on the worst MOCK config, `host/mock_extrapolation.py` simulates `20,000,000` samples (`10 x 2,000,000`) to locate a true deep-tail deadline (`1974.97 us`, `P_ref = 1.0000e-05`, `200/20000000`) and tests 30 independent `n=200000` runs (`q=0.99, B=100`):
- **Median EVT estimate**: `1.0367e-05` (`Mean: 1.1018e-05`), `median log10(est/truth) = +0.0156`, `43.3%` (`13/30`) underestimates.
- **95% block-bootstrap CI coverage**: `93.3%` (`28/30`), mean CI width `1.3664e-05`.
- **Why EVT is needed here**: `5/30` runs had `0` empirical exceedances above `1974.97 us` and `29/30` had `< 5` exceedances, where raw empirical counting cannot resolve `1e-5`.

## Quickstart (Windows PowerShell 5.1)

```powershell
.\.venv\Scripts\Activate.ps1
python host\smoke_test.py
python host\synthetic.py --quick
python host\adversary.py --quick
python host\report.py
pytest -v -p no:cacheprovider tests
```

## Limitations (Jointly Maintained with Person A)

1. **QEMU timing != bare-metal hardware WCET**: Virtualized QNX/Linux latencies in QEMU include host OS scheduling jitter, virtualized timer interrupts, and emulated clock overhead, and cannot certify physical target hardware.
2. **Mock and synthetic data only (pre-integration)**: Current outputs verify the host statistics, optimizer, and report pipeline; real QNX 8.0 and Linux baseline comparisons will be added once Person A delivers the QEMU target runner and `linux_baseline` is built/run on a Linux guest.
3. **EVT extrapolation & sample-size limits**: POT fits can be optimistically biased on short samples (`n=2000`) and are flagged `"not estimable"` if the deadline exceeds `3x` the observed maximum.
4. **Temporal dependence**: Strong burst clustering (`theta << 1`) shrinks effective tail sample size and inflates block-bootstrap intervals to `7.5x–8.9x` truth when bursts reach the block scale.
5. **QNX instrumentation under QEMU**: Adaptive Partitioning Scheduler (APS) behavior and `tracelogger` kernel tracing may differ or be unavailable in QEMU emulation.
6. **Provisional contract & bounded search**: Parameter ranges (`cpu_hogs 0–8`, `hog_priority 1–63`, `flood_rate 0–50000`, `memory_mb 0–256`), deadline (`200 us`), and `run_real --cmd` invocation are provisional pending confirmation with Person A; Optuna search has only been exercised against the MOCK response surface and explores bounded stress configs rather than proving a formal global worst case on QNX.

## Real QNX 8.0 measurements and limitations (as of 4 Dec 2026)

- Target: QNX 8.0 in QEMU with 2 virtual CPUs on a WSL host. All timing is relative, not absolute hardware numbers.
- Timer resolution: clock_getres reports 1,000,000 ns (1 ms). ClockPeriod() returns "Not supported" in this VM, so the tick cannot be changed. All comparisons use the same 1 ms tick.
- Run-to-run variation is large: mean wake-up lateness across 5 idle runs ranged from 677 to 1,383 us.
- Observed (5 runs of 500 cycles each, 2 ms placeholder deadline): 4 CPU hogs with the loop at default priority missed it in 2,498 of 2,500 cycles; with the loop at SCHED_FIFO 50 and hogs at default priority, 16 of 2,500.
- Excluded: an earlier "priority ladder" (hogs at 10, 50, 60). The hogs started after the loop and a low-priority launcher may have been starved, so those runs may not have been attacks. The runner now starts the loop first.
- Latency is currently safety_loop wake-up lateness, not end-to-end sensor-to-alert time.
- msg_flood is a pipe-based stand-in for native message traffic. No supervisor exists yet, so restarts and recovery times are not measured.
- The 1000 us and 2000 us deadlines in current runs are placeholders. The real deadline will be set from the idle distribution.
