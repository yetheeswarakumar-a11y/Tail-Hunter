# Experiments and measured results

This page separates **REAL QNX target measurements** from **MOCK** and **SYNTHETIC** studies. Person A reports recovering the matrix QEMU arguments, but KVM status and timer resolution are not independently measured. The measured target metric is periodic wake-up lateness in microseconds, not end-to-end application latency. All results are empirical and specific to the tested configurations.

## Environment

- QNX 8.0.0 and two processor entries are recorded in [`tonight.txt`](../results/real/tonight.txt).
- The retained target log identifies QNX 8.0.0 and lists two processors at 2,289 MHz each. Person A reports `pidin syspage` with `#Cpu=2` and `nsec_inc:000f4240`, which is 1,000,000 ns (1 ms); this verifies the system clock increment based on reported direct output, not hardware timer precision or wake-up accuracy. Person A reports QEMU arguments `-smp 2 -m 1G`. The recovered QEMU invocation contained no explicit KVM accelerator option. Person A could not read `/dev/kvm`, and actual KVM acceleration status was not independently measured. Therefore, KVM status remains unverified. The syspage output and recovered launch arguments are not retained as launch logs.
- The project describes a virtualized setup, but its provenance is not independently verified here. No physical-hardware result set is present, and these finite observations are not guarantees.

## A. CPU hog and priority experiments — REAL QNX

The older logs record five 500-cycle runs per condition at a 10 ms period and a 2,000 µs deadline. The retained text files contain the counts below, but do not include the full invocation/configuration metadata. Earlier documentation attributed specific workloads and priorities to these logs, but those settings cannot be independently confirmed from the retained evidence and should be treated as **NOT VERIFIED** unless invocation notes are supplied.

| Evidence | Cycles | Deadline misses | Aggregate |
| --- | ---: | ---: | ---: |
| [`hogs.txt`](../results/real/hogs.txt): workload/configuration attribution not verified from retained log | 5 × 500 | 2,498 / 2,500 | 99.92% |
| [`hogs_rt.txt`](../results/real/hogs_rt.txt): workload/configuration attribution not verified from retained log | 5 × 500 | 16 / 2,500 | 0.64% |

These are older 500-cycle experiments. They must not be conflated with the later 1,200-cycle experiments in the `core/` and `guardian_v2/` evidence. The separately archived `hp10_run*`, `hp50_run*`, and `hp60_run*` CSVs each contain 1,200 samples, but their matching full invocation logs and deadline/config metadata are not present; they are therefore not used here to claim a priority comparison.

The later guardian-v2 baseline (section E) provides an independently logged example of a priority-50 periodic loop facing four priority-60 CPU hogs: at a 5 ms deadline it missed between 398 and 402 cycles out of 1,200 across three runs. Higher priority for the loop is therefore not sufficient to prevent all deadline misses in every tested workload.

## B. IPC priority inheritance — REAL QNX

Evidence: [`tonight.txt`](../results/real/tonight.txt), [`pi_inherit.csv`](../results/real/core/pi_inherit.csv), and [`pi_fixed.csv`](../results/real/core/pi_fixed.csv). The QNX IPC test used a priority-10 server, priority-50 client, and four priority-30 CPU hogs. The CSV files contain individual request round-trip times.

| Channel mode | Requests | Maximum RTT | Requests over 100 ms |
| --- | ---: | ---: | ---: |
| Inheritance enabled | 1,200 | 794.8 µs | 0 |
| Fixed priority | 801 | 3,992,073.8 µs | 1 |

This demonstrates priority-inversion behavior only in this tested IPC scenario. It does not establish universal protection from CPU starvation, nor does the request RTT equal the safety loop's wake-up lateness.

## C. `SCHED_SPORADIC` budget — REAL QNX

The loop ran at `SCHED_FIFO` priority 50 with a 10 ms period and 5 ms deadline. Hog processes ran at priority 60 with low priority 5 and a budget of 3 ms per 10 ms period. Each run recorded 1,200 cycles.

| Hog processes | Maximum lateness | Deadline misses |
| ---: | ---: | ---: |
| 2 | 10.660 ms | 37 / 1,200 (3.083%) |
| 4 | 24.276 ms | 150 / 1,200 (12.500%) |
| 8 | 2.389 s | 395 / 1,200 (32.917%) |

The checked-in logs show substantial degradation as the number of competing sporadic hogs increased, despite the configured per-process budget. This is an observation for these parameters and the two-processor target reported in the log. Person A reports a QEMU invocation using `-smp 2`; the recovered launch arguments are not retained as a log, so results should not be generalized beyond this setup.

Evidence: [`sp_2.txt`](../results/real/core/sp_2.txt), [`sp_4.txt`](../results/real/core/sp_4.txt), [`sp_8.txt`](../results/real/core/sp_8.txt), and their corresponding CSVs in [`results/real/core/`](../results/real/core/).

## D. CPU affinity — REAL QNX

Four priority-60 hogs were pinned to CPU 1 using QNX `on -C 1`. The periodic loop ran at `SCHED_FIFO` priority 50, with a 10 ms period, a 5 ms deadline, and 1,200 cycles.

| Mean lateness | p99 lateness | Maximum lateness | Deadline misses |
| ---: | ---: | ---: | ---: |
| 1,212.7 µs | 1,915.6 µs | 2,722.2 µs | 0 / 1,200 |

This is one observed result in the tested configuration, not a general isolation guarantee. The separate target log shows two processors. Person A reports a recovered QEMU invocation with `-smp 2`; its reported KVM status remains unmeasured, and affinity results must not be generalized beyond the tested setup.

Evidence: [`aff.txt`](../results/real/core/aff.txt), [`aff.csv`](../results/real/core/aff.csv), and [`tonight.txt`](../results/real/tonight.txt).

## E. Guardian experiments — REAL QNX

Guardian v1 and v2 are separate experiment series, use different deadlines, and must not be pooled.

### Guardian v1 — 1,000 µs deadline

Folder: [`results/real/guardian/`](../results/real/guardian/). Each loop run recorded 1,200 cycles. The guardian runs each recorded three stall events, two restarts, and circuit-open behavior.

| Run | Baseline misses | Baseline max lateness | Guardian misses | Guardian max lateness | Guardian recovery downtime observations |
| ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 1,200 / 1,200 (100.000%) | 3,982,372.1 µs | 1,198 / 1,200 (99.833%) | 49,159.3 µs | 55.4, 57.6, 60.4 ms |
| 2 | 1,200 / 1,200 (100.000%) | 3,981,048.8 µs | 895 / 1,200 (74.583%) | 48,029.8 µs | 56.9, 54.5, 56.6 ms |
| 3 | 627 / 1,200 (52.250%) | 3,979,244.2 µs | 961 / 1,200 (80.083%) | 45,490.4 µs | 56.5, 53.6, 54.3 ms |

The guardian's recovery observations are reported per run from its JSON logs; `down_ms` spans the last heartbeat before the stall to resumed heartbeat activity and is not a guarantee or measurement of complete application recovery time. The high miss counts also show that guardian v1 did not make the 1 ms deadline reliable.

### Guardian v2 — 5,000 µs deadline

Folder: [`results/real/guardian_v2/`](../results/real/guardian_v2/). Each run recorded 1,200 cycles.

| Run | Baseline misses | Guardian misses | Guardian recovery downtime observations |
| ---: | ---: | ---: | --- |
| 1 | 398 / 1,200 (33.167%) | 19 / 1,200 (1.583%) | 55.0–62.8 ms |
| 2 | 402 / 1,200 (33.500%) | 14 / 1,200 (1.167%) | 53.6–59.1 ms |
| 3 | 399 / 1,200 (33.250%) | 19 / 1,200 (1.583%) | 53.7–56.7 ms |

Each guardian-v2 run recorded three stall events and two restarts, with circuit-open behavior after the configured restart limit of two was reached. Recorded heartbeat recovery downtime ranged from 53.6 to 62.8 ms across these runs; this is last-heartbeat-to-resumed-heartbeat time, not full application recovery. The mechanism detects stalled heartbeat activity and terminates/restarts the attacker process group it manages. It does not prevent every initial deadline miss, instantly recover work, or supervise workloads it did not launch. It reduced but did not eliminate misses (19, 14, and 19 of 1,200). The observed improvement is for this workload and configuration only.

Run logs and guardian JSON are stored alongside each run in the folder above. The corresponding CSV files preserve the measured loop samples.

## F. Four-defense optimizer matrix — REAL QNX

The independently inspected backup [`matrix_20261215_full_backup.tar.gz`](../results/real/matrix_20261215_full_backup.tar.gz) has SHA-256 `1478afc595478e379736e86fa08427c560ebff0296143eb102b4cb817b1411ae`, matching [`matrix_20261215_full_backup.sha256`](../results/real/matrix_20261215_full_backup.sha256). The archive contains `results/real/matrix_20261215_full/{none,sporadic,affinity,guardian}/`; it was read without extracting over the original results. The standalone `results/real/matrix_20261215_full/` directory is not present in this checkout.

Each defense directory is complete: it contains `trials_tpe.csv`, `trials_random.csv`, 30 trial subdirectories for each optimizer (`<optimizer>/t000`–`t029/`), five fresh runs (`fresh/f0`–`fresh/f4/`), one long run (`long/`), and `result.json`. Trial and run directories contain `cfg.json`, `run/latencies.csv`, and `run/summary.json`. All 240 optimizer trials have 1,200 samples, match their trial CSV statistics when independently recalculated, and have no archived `error.txt`; `result.json` reports 30 valid trials for each optimizer in each defense. Person A also reports no failed optimizer trials. Guardian's `result.json` records 22 minutes elapsed, the 5,000 µs deadline, five fresh 1,200-sample runs, one 12,000-sample/120-second validation, and worst selected configuration `cpu_hogs=0`, `hog_priority=22`, `flood_rate=6000`, `memory_mb=160`. Its `long/cfg.json` records seed `99999`; this does not establish Guardian's optimizer CLI seed. No optimizer trial failures is not equivalent to zero deadline misses: the raw matrix records 11,987 misses for `none` and 11,967 for `sporadic` in long validation.

The retained configs show 12-second trials and fresh re-runs, 120-second validation, and `crash_at_ms = 0` throughout. `result.json` records the 5,000 µs deadline. The checked-in [`host/defense_matrix.py`](../host/defense_matrix.py) defines the documented search bounds, defaults to sampler seed 1, and maximizes `log10(p99.9)`.

Person A reports the common invocation settings below, run separately for each defense. This shell-ready representation shows `none`; it is not a recovered literal historical command and must not be rerun against the historical output path. The checked-in source defaults `--seed` to `1` and passes it to both Optuna samplers; recovered shell history supports explicit seed `1` for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified. Its long-run `cfg.json` records seed `99999`, which is distinct from the sampler seed. The archive itself does not contain shell history.

```sh
python3 host/defense_matrix.py --defense none --trials 30 --duration 12 \
  --fresh 5 --long-duration 120 --deadline-us 5000 --seed 1 \
  --out results/real/matrix_20261215_full
```

The recovered repository HEAD candidate is `7d0f956ca5516a36c6aef2fff9c970d5484187b9` (2026-12-13 16:54:04 +0000, “Add guardian demo rerun x3 with fixed guardian and 5000 us deadline”). It predates the matrix; the exact experiment-time working source state is not established. Sampled configurations differ; the comparisons are not matched-workload or causal defense comparisons.

The stored CSV values are microseconds. Percentiles below use NumPy's default linear quantile convention, matching the checked-in search implementation; misses are samples strictly greater than 5,000 µs.

### Long-duration validation

Each row is a separate 12,000-sample, 120-second validation of the highest-p99.9 configuration selected across that defense's TPE and Random trials. Large None and Sporadic values are in microseconds (119,990,865 µs is about 119.991 seconds).

| Defense | Median (µs) | p99 (µs) | p99.9 (µs) | Maximum (µs) | Misses / 12,000 | Miss rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| none | 60,026,551.5 | 118,796,538.0 | 119,876,181.0 | 119,990,865 | 11,987 | 99.892% |
| sporadic | 45,477,768.0 | 89,556,769.0 | 90,636,065.0 | 90,755,918 | 11,967 | 99.725% |
| affinity | 747.0 | 1,623.1 | 6,972.1 | 14,801 | 19 | 0.158% |
| guardian | 846.0 | 1,273.0 | 1,729.025 | 3,780 | 0 | 0.000% |

### Five fresh re-runs

The five runs per defense are re-runs of the selected configuration, not five repeated optimizer searches. Per-run p99.9 values and miss counts are listed in [EVALUATION_PLAN.md](EVALUATION_PLAN.md). None and Sporadic had severe interference in every fresh run. Guardian had zero misses in all five 1,200-sample fresh runs and in its separate 12,000-sample validation. Affinity was not uniform: its second fresh run had p99.9 220,300.8 µs (220.3 ms) and 26/1,200 misses (2.167%), while the other four ranged from 0 to 6 misses.

### Optimizer trial comparison

The table gives median and highest p99.9 across the 30 trials for each optimizer, plus the median trial maximum and median per-trial miss percentage recalculated from archived samples. Since the checked-in objective maximizes p99.9, “highest” means the most adverse trial found.

| Defense | Optimizer | Median p99.9 (µs) | Highest p99.9 (µs) | Median maximum (µs) | Median miss rate |
| --- | --- | ---: | ---: | ---: | ---: |
| none | TPE | 5,960,080.5 | 11,972,201.0 | 5,969,849.5 | 51.708% |
| none | Random | 4,975.0 | 11,971,992.6 | 7,104.5 | 0.125% |
| sporadic | TPE | 11,019.8 | 11,737,608.6 | 16,451.5 | 0.750% |
| sporadic | Random | 6,528.4 | 11,796,296.1 | 10,511.0 | 0.250% |
| affinity | TPE | 3,356.0 | 9,139.7 | 4,626.5 | 0.000% |
| affinity | Random | 3,868.1 | 33,855.2 | 5,372.5 | 0.083% |
| guardian | TPE | 8,708.7 | 243,459.587 | 11,378.0 | 0.500% |
| guardian | Random | 3,982.4 | 47,658.8 | 5,769.5 | 0.083% |

TPE found the highest p99.9 for None and Guardian; Random found the highest for Sporadic and Affinity. The best-so-far maxima were reached by zero-based trials 14/5 (None TPE/Random), 13/6 (Sporadic), 0/1 (Affinity), and 14/7 (Guardian). There is one optimizer search per optimizer/defense, so these results do not establish consistent optimizer superiority or statistical significance.

Guardian TPE trial 14 recorded p99.9 243,459.587 µs (about 243.46 ms); trial 15 was also elevated at 209,645.6 µs. The selected configuration's five fresh runs had p99.9 from 1,287.2 to 3,096.5 µs, and its final validation maximum was 3,780 µs. The extreme optimizer observation was not reproduced in those finite follow-up samples; its cause is not established.

### Environment and reproduction

The separate [`tonight.txt`](../results/real/tonight.txt) log records QNX 8.0.0 and two processors at 2,289 MHz each. Person A reports direct `pidin syspage` evidence that `nsec_inc:000f4240`, a 1 ms system clock increment. This does not establish hardware timer precision or wake-up accuracy, and the syspage output is not retained in the archive. Person A reports QEMU arguments `-smp 2 -m 1G`. The recovered QEMU invocation contained no explicit KVM accelerator option. Person A could not read `/dev/kvm`, and actual KVM acceleration status was not independently measured. Therefore, KVM status remains unverified. These are QNX target observations in the reported environment, not hard-real-time guarantees. `crash_at_ms = 0` means crash/restart recovery was not tested in this matrix.

The checked-in script runs one defense per invocation. To reproduce a defense matrix in a **new output directory** (do not reuse the evidence archive path), run from the repository root in the host environment with QNX access. This is a new-run example, not the historical invocation; it explicitly selects seed `1` and does not establish Guardian's original sampler seed or command:

```sh
python3 host/defense_matrix.py --defense none --trials 30 --duration 12 --fresh 5 \
  --long-duration 120 --deadline-us 5000 --seed 1 --out results/real/matrix_reproduction \
  --cmd 'python3 host/run_qnx.py {cfg} {out} --safety-prio 50 --deadline-us 5000 --defense {defense}'
```

Repeat with `--defense sporadic`, `affinity`, and `guardian`. This is a reproduction instruction only; no experiment was run for this documentation update. Historical sampler seed `1` is supported by recovered evidence for `none`, `sporadic`, and `affinity` only; Guardian's original optimizer sampler seed and exact original matrix command remain unverified.

## G. How to interpret real measurements

- Latency samples are wake-up lateness in microseconds, as recorded by `safety_loop`.
- `host/run_qnx.py` excludes the 2-second warm-up and 2-second tail from the saved attack-window samples.
- The runner requires at least 1,000 attack-window samples before it saves output.
- Deadline misses depend on the configured deadline. Do not compare miss percentages across different deadline settings as if they were equivalent.
- Each run is a finite empirical observation. These limited repeats do not establish statistical guarantees or worst-case behavior.
- `results/real/tonight.txt` records a QNX trace file, but the trace parser failed; no successful kernel-trace analysis is claimed.
- The log shows `tracelogger` created `t.kev`, then `traceprinter` reported parser error code 12 and could not open `/dev/shmem/tracebuffer.kev`. A trace artifact is not a successful trace analysis.

## Separate statistical research — not real-QNX results

- [`adversary_summary.md`](../results/adversary_summary.md) — **MOCK** search against a simulated response surface.
- [`synthetic_summary.md`](../results/synthetic_summary.md) — **SYNTHETIC** EVT estimator validation on generated known-truth data. This does not validate EVT for real-QNX measurements.
- [`mock_extrapolation.md`](../results/mock_extrapolation.md) — **MOCK** extrapolation study.

These studies are not combined with any real-QNX measurement or table above.
The committed adversary summary explicitly identifies its TPE/CMA-ES/random trials as **MOCK**. The matrix archive above is a separate REAL QNX dataset. The older top-level `results/trials_*.csv` files lack run-mode provenance and are not classified as REAL QNX from those files alone.
