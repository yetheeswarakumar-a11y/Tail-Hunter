# TailHunter Timing Evidence Report (QNX 8.0 QEMU)

> **Scope & Data Provenance:** Measured QNX results come directly from `results/real/` (`idle.txt`, `hogs.txt`, `hogs_rt.txt`, and `probe_two_loop/`), EVT statistics and diagnostics come from running `host/evt.py` on those files, and the single clean guardian run metrics come from Person A's QNX 8.0 console report. No numbers are invented; uncollected targets (`linux_baseline`, QNX `aps`, `tracelogger`, and real-mode Optuna search) are marked as not yet run.

## 1. Configuration Comparison (Real QNX 8.0 in QEMU, 2 vCPU, no KVM, 1 ms tick)

| Configuration | Samples / Runs | Median `p50` (µs) | `p99` (µs) | Max Lateness | Status / Notes |
| --- | --- | ---: | ---: | ---: | --- |
| Idle baseline (`idle.txt`) | 500 × 5 | 600.0-1344.6 | 1392.2-2155.5 | 1619.5–3069.1 µs | Baseline VM timer jitter |
| Default prio + 4 CPU hogs (`hogs.txt`) | 500 × 5 | 6347.9-7055.3 | 14747.1-36519.7 | 16.76–44.71 ms | 499–500/500 misses at 2 ms |
| `SCHED_FIFO 50` + default hogs (`hogs_rt.txt`) | 500 × 5 | 355.4-1323.9 | 948.4-2393.6 | 3.62–11.19 ms | RT priority shields loop |
| Two-loop `A1`/`A2` `.hi` (hogs below loop) | 1200 × 2 | 659.3–959.5 | 1124.8–1340.5 | 2.02–3.29 ms | Protected loop stays near idle |
| Two-loop `A1`/`A2` `.lo` (hogs above loop) | 1200 × 2 | 1025.4–1217.7 | 11691.7–12820.1 | 13.80–15.84 ms | Lower-priority loop degraded |
| Two-loop `B1`/`B2` `.hi` (hogs prio 60 > loop) | 1200 × 2 | 1095.3–1352.6 | 3867–3874 ms | **3.98–3.99 s** | **Worst case found** (~4 s burst + catch-up ramp) |
| Two-loop `B1`/`B2` `.lo` (hogs prio 60 > loop) | 1200 × 2 | 615.5–1262.3 | 3884–3889 ms | **3.99–4.00 s** | Preempted for full ~4 s hog burst |
| Guardian watchdog (`guardian.c`, prio 90) | 1 clean run (12 s) | Not recorded | Not recorded | **49.5 ms** | Reported by Person A (unrepeated) |
| Tuned Linux baseline (`linux_baseline/`) | Source ready | — | — | **Not yet run** | Pending Linux QEMU guest execution |

*Excluded from comparison:* `hp10_run1..5`, `hp50_run1..5`, `hp60_run1..5` (`max` `2.08`–`9.37 ms`) are excluded per [README.md](../README.md) because hogs were launched after the loop and a low-priority launcher could be starved.

## 2. EVT Tail Estimates & Diagnostics (`host/evt.py`, `q=0.95`, reference deadline `5000 µs`)

| Run | `n` | Empirical `> 5 ms` | EVT `u` (µs) | `xi` | EVT `P(miss > 5 ms)` | 95% Block-Bootstrap CI | Diagnostics (`Stab / QQ / Indep / Suff`) |
| --- | ---: | --- | ---: | ---: | --- | --- | --- |
| `A1.hi` | 1200 | 0/1200 (`0.00e+00`) | 1173.5 | 0.385 | 2.68e-05 | `[0.00e+00, 5.44e-04]` | PASS / FAIL / FAIL (`theta=0.617`) / `low confidence` |
| `A2.hi` | 1200 | 0/1200 (`0.00e+00`) | 901.7 | 0.128 | 1.11e-07 | `[0.00e+00, 1.70e-05]` | PASS / PASS / FAIL (`theta=0.550`) / `low confidence` |
| `A1+A2.hi (pooled)` | 2400 | 0/2400 (`0.00e+00`) | 1119.6 | 0.349 | 1.21e-05 | `[0.00e+00, 1.54e-04]` | PASS / PASS / FAIL (`theta=0.492`) / `low confidence` |
| `A1.lo` | 1200 | 339/1200 (`2.82e-01`) | 8913.7 | 0.465 | N/A (`d < u`) | Use empirical | PASS / FAIL / FAIL (`theta=0.383`) / `low confidence` |
| `A2.lo` | 1200 | 334/1200 (`2.78e-01`) | 7705.9 | -0.384 | N/A (`d < u`) | Use empirical | FAIL / PASS / FAIL (`theta=0.383`) / `low confidence` |
| `B1.hi` | 1200 | 400/1200 (`3.33e-01`) | 3394852.7 | -1.112 | N/A (`d < u`) | Use empirical | FAIL / PASS / FAIL (`theta=0.017`) / `low confidence` |
| `B2.hi` | 1200 | 399/1200 (`3.33e-01`) | 3388306.2 | -1.188 | N/A (`d < u`) | Use empirical | FAIL / PASS / FAIL (`theta=0.017`) / `low confidence` |

**Diagnostic interpretation (not reliable tail-miss probabilities; wording subject to Person B confirmation):**
- **Do not treat the `A1.hi`/`A2.hi` EVT values above as reliable deadline-miss probabilities:** `probe_two_loop` traces have only `n=1200` samples (`n_exc=60` at `q=0.95`, `12` at `q=0.99`), so `check_sufficiency` flags `low confidence` (`n_exc < 100`), `independence_diagnostics` fails (`theta=0.617` and `0.550`), `A1.hi` fails `gpd_qq` (`R^2=0.877`), and the 95% block-bootstrap intervals include zero (`[0.00e+00, 5.44e-04]`). Synthetic validation ([synthetic_summary.md](synthetic_summary.md)) confirms that small samples (`n=2000`) suffer optimistic median underestimation (`65.5%` underestimates) and degraded CI coverage (`78.5%`).
- **On `B1`/`B2` (and `A1.lo`/`A2.lo`), `5 ms` lies below the POT threshold `u` (`d < u`) and assumptions fail:** in `B1`/`B2`, one ~4 s priority-60 hog burst preempts the loop and causes ~400 consecutive missed cycles waking in a linear `-10 ms/cycle` catch-up ramp (`3.99 s -> 5 ms`). Both `independence_diagnostics` (`theta = 0.017`, `1` cluster) and `threshold_stability` (`xi < -1.1`) fail, so `host/evt.py` reports no extrapolated tail probability.

## 3. Guardian Supervisor & Recovery (Person A's Single Clean QNX Run)

- **Setup:** `safety_loop` at `SCHED_FIFO 50` writing 16-byte POSIX shared memory heartbeat (`/dev/shmem/ub_demo`); `guardian` at `SCHED_FIFO 90` with `50 ms` stall threshold (`-t 50`), `1000 ms` initial backoff (`-B 1000`), and circuit breaker at `2` restarts (`-M 2`), managing `cpu_hog -n 4 -d 4 -p 60`.
- **Result (Person A's 1 clean run, not re-run locally):** Worst lateness dropped to **`49.5 ms`** (compared with `3.98–4.00 s` across raw `B1`/`B2` runs without guardian). All `3` stalls were detected in `50-57 ms`, process groups killed in `~1 ms`, and loop resumed in `1-4 ms`, giving total down times of **`61.1, 60.8, 51.1 ms`**. After `2` restarts, the circuit breaker opened.
- **Missing raw files (action for Person A):** There is currently no raw console log or JSON file committed under `results/real/` backing these guardian numbers (`49.5 ms`, `61.1 / 60.8 / 51.1 ms`); they come solely from Person A's handoff report. Commit `demo_with.txt` and `demo_with.json` under `results/real/` before submission so reviewers can inspect the raw outputs directly.
- **Invalid earlier runs excluded:** Two earlier `with guardian` runs printed `ERROR: no heartbeat from safety loop within 10 s` and produced no JSON (likely due to leftover `/dev/shmem/ub_demo`; cleared via `rm -f /dev/shmem/ub_demo`). Those two runs are **invalid and not used as evidence**. Repeat clean runs are still needed before claiming reliability.

## 4. What This Does Not Show (Limitations)

- QEMU (no KVM, 2 vCPU, 1 ms tick): relative comparisons only; not bare-metal WCET.
- Measured wake-up lateness of safety_loop, not end-to-end QNX MsgSend latency.
- Guardian result (49.5 ms max; 51.1-61.1 ms down) is 1 clean run launching its own hogs.
- Probe runs have n=1200 (small for EVT); B1/B2 include a 400-cycle catch-up ramp (theta=0.017).
- Tuned Linux baseline (linux_baseline/) not yet compiled/run; aps and tracelogger unverified.
- Not a certified safety product; no compliance claim.
