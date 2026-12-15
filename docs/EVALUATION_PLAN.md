# Phase 5 — Verified Four-Defense Matrix Results

## Objectives and scope

This document records the independently recalculated REAL QNX evidence for the four-defense matrix (`none`, `sporadic`, `affinity`, `guardian`). It separates optimizer trials, five fresh re-runs of the selected configuration, and the separate 120-second validation. Results are empirical observations, not timing guarantees.

The metric is periodic timer wake-up lateness, not sensor-to-alert latency or complete application response time. The verified source archive is [`matrix_20261215_full_backup.tar.gz`](../results/real/matrix_20261215_full_backup.tar.gz), with checksum in [`matrix_20261215_full_backup.sha256`](../results/real/matrix_20261215_full_backup.sha256). Archive members are inspected directly; the `matrix_20261215_full/` directory is not separately extracted in the working tree. Other experiment series remain separately described in [EXPERIMENTS.md](EXPERIMENTS.md).

## Confirmed experiment design

| Setting | Verified matrix evidence/configuration |
| --- | --- |
| Defenses | `none`, `sporadic`, `affinity`, `guardian` |
| Optimizers | One TPE search and one Random search per defense |
| Search budget | 30 trials for each optimizer and defense (240 total) |
| Search space | CPU hogs 0–16; hog priority 1–63; flood rate 0–20,000; memory pressure 0–256 MB |
| Trial configuration | 12 seconds and 1,200 retained wake-up samples per trial |
| Fresh repetitions | Five 12-second re-runs of the selected worst-observed configuration per defense, 1,200 samples each |
| Long-duration validation | One separate 120-second run per defense, 12,000 samples |
| Deadline | 5,000 µs |
| Crash injection | `crash_at_ms = 0` for optimizer, fresh, and validation configurations |
| Recovered invocation | Person A reports `python3 host/defense_matrix.py` with the settings above and `--out results/real/matrix_20261215_full`, run separately for each defense |
| Sampler seed | Source defaults `--seed` to `1` and passes it to both Optuna samplers; shell history confirms explicit seed `1` for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified |
| Experiment-time source revision | Candidate HEAD `7d0f956ca5516a36c6aef2fff9c970d5484187b9` (2026-12-13 16:54:04 +0000) is identified, but predates the matrix; the executed working-tree revision is **NOT VERIFIED** |
| Guardian long-run seed | Guardian `long/cfg.json` records `99999`; its original optimizer sampler seed remains unverified |
| QNX clock and CPU | `tonight.txt` lists two processors at 2,289 MHz each. Person A reports `pidin syspage` `#Cpu=2` and `nsec_inc:000f4240`, a 1 ms system clock increment; hardware timer precision is not established |
| QEMU invocation | Person A reports `-smp 2 -m 1G`. The recovered QEMU invocation contained no explicit KVM accelerator option. Person A could not read `/dev/kvm`, and actual KVM acceleration status was not independently measured. Therefore, KVM status remains unverified |

The checked-in [`host/defense_matrix.py`](../host/defense_matrix.py) defines the same search-space bounds and steps (1 hog, 1 priority, 500 messages/s, 16 MB) for both samplers and uses `TPESampler(seed=args.seed)` and `RandomSampler(seed=args.seed)`, with CLI default `--seed 1`. All archived trial configurations are within those bounds and steps. Person A reports the invocation pattern above; recovered shell history supports sampler seed `1` for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified. Guardian's `long/cfg.json` records seed `99999`, the long-run configuration seed, not its sampler seed. Sampled configurations differ between optimizers and defenses; TPE is adaptive, so this is not a matched workload comparison.

The archive layout confirms 30 trial directories for each optimizer, five `fresh/f0`–`fresh/f4` runs, and one `long` run under each defense. Each optimizer trial has a `cfg.json`, `run/latencies.csv`, and `run/summary.json`; the trial CSVs agree with metrics recalculated from those raw samples. All 30 trials per optimizer have valid 1,200-sample files, no trial `error.txt` is present, and each `result.json` records 30 valid trials for both optimizers. Person A also reports no failed optimizer trials. This means no optimizer run failures were recorded; it does **not** mean there were no deadline misses.

`result.json`'s selected worst configuration matches the five fresh-run configurations and the long-run configuration (apart from seed/duration). Guardian's `result.json` records the 5,000 µs deadline, 30 valid trials per optimizer, five fresh runs, 12,000-sample long validation, 22 minutes elapsed, and selected configuration (`cpu_hogs=0`, priority 22, flood rate 6,000, memory 160 MB). Its `long/cfg.json` records seed `99999`. The five fresh runs are configuration re-runs, **not** five independent full optimizer searches. Recovered shell history supports sampler seed `1` for `none`, `sporadic`, and `affinity` only; Guardian's original optimizer sampler seed and exact original matrix command remain unverified.

## Metric definitions

[`qnx_gate/safety_loop.c`](../qnx_gate/safety_loop.c) records lateness as actual wake time minus scheduled wake time, in microseconds. The deadline-miss test is strict: lateness **greater than** the configured deadline is a miss; equality is not a miss.

For optimizer trials, calculate every metric from the saved attack-window samples produced by [`host/run_qnx.py`](../host/run_qnx.py), using the same sample handling and deadline for every defense:

- **p99.9 wake-up lateness (µs):** empirical 99.9th percentile of the attack-window samples. The current search script uses NumPy's `quantile(x, 0.999)`.
- **Maximum wake-up lateness (µs):** maximum attack-window sample.
- **Mean latency (µs):** arithmetic mean of attack-window samples when those samples are retained. The current search CSV does not include a mean; compute it from the saved samples or mark it `PENDING`. Do not substitute the loop's whole-run mean, which includes warm-up and tail.
- **Deadline-miss count:** number of attack-window samples strictly greater than the fixed deadline.
- **Deadline-miss percentage:** `100 × miss count / attack-window sample count`.
- **Performance variability:** retain each of the five repetition-level results. Summarize repetition-level distributions and ranges; do not treat individual serial samples or adaptive optimizer trials as independent repetitions.

The QNX loop also prints whole-run aggregate statistics. Those include cycles outside the runner's attack window and must not be substituted for attack-window metrics in the comparison tables. The current search script writes a miss fraction, not an explicit miss count; derive the count from the retained samples when possible.

## Optimizer comparison

The checked-in implementation creates a maximizing Optuna study and returns `log10(p99.9)` as its objective. Thus a higher p99.9 is the more adverse configuration found, not better defense performance. The source establishes the checked-in implementation's objective direction; the archive does not pin the exact executed source revision.

For each defense, the table below summarizes the 30 TPE and 30 Random trial results separately. The median columns are medians across the 30 trials; the maximum p99.9 is the worst-latency trial observed. Trial miss percentage is the median of per-trial miss percentages, derived from raw samples. These are within-search descriptive statistics, not independent-repetition estimates.

TPE and Random do not show one consistent advantage across the four searches. TPE found the highest p99.9 in None and Guardian; Random did so in Sporadic and Affinity. TPE's Guardian maximum was driven by trial 14. The maximum was reached by trials 14/5 (None TPE/Random), 13/6 (Sporadic), 0/1 (Affinity), and 14/7 (Guardian). There is only one search per optimizer and defense, so no statistical-significance claim or consistency-across-search-repetitions claim is supported.

## Four-defense comparison

Compare the five fresh re-runs and long-duration validations separately from optimizer trials. The long validation shows severe seconds-scale lateness for None and Sporadic, lower but nonzero deadline misses for Affinity, and zero observed deadline misses for Guardian in this one 12,000-sample run. These outcomes compare the selected configurations, not matched workloads; do not attribute causation to the defense alone. No defense overhead is measured in this matrix.

The optimizers may select different configurations for different defenses. These results therefore compare the observed defense-plus-search procedures; they do not isolate a causal defense effect. Do not attribute an improvement to a defense without evidence from matched configurations or another controlled comparison.

## Repetitions and long-duration validation

For each defense, the five fresh runs re-evaluate the highest-p99.9 configuration found across its TPE and Random searches using distinct run seeds `9000`–`9004`. The 120-second run uses the same selected configuration with seed `99999`. Keep both evaluation sets separate from optimizer-trial statistics. `crash_at_ms = 0` throughout, so crash recovery behavior was not tested.

## Evidence classification and provenance

Keep all reported results in separate categories:

1. **REAL QNX:** target measurements with traceable run configuration, defense, optimizer, repetition, trial, deadline, duration, and original output files.
2. **MOCK:** simulated or fake-runner results; useful only for host-side or model-specific checks.
3. **SYNTHETIC:** generated known-truth data used for statistical-method validation.

Never pool these categories or use MOCK/SYNTHETIC data to fill a REAL QNX table. The matrix archive contains traceable per-trial configurations and raw samples. Person A reports the common command settings; recovered shell history supports explicit sampler seed `1` for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified. The archive does not include shell history. Older top-level `results/trials_*.csv` files lack run-mode provenance and are not classified as REAL QNX. The existing summaries and their caveats are documented in [EXPERIMENTS.md](EXPERIMENTS.md).

## Comparison tables — REAL QNX matrix

Evidence below is independently recalculated from archived `run/latencies.csv` files using NumPy's default linear quantile convention, matching the checked-in search code. A miss is strictly `lateness > 5,000 µs`. None and Sporadic values are retained in microseconds; their very large values are also described in seconds in [EXPERIMENTS.md](EXPERIMENTS.md).

### Table 1 — Defense overview

| Defense | Matrix status | TPE status | Random status | Fresh runs | Validation status |
| --- | --- | --- | --- | --- | --- |
| none | Complete | 30 valid, no failure recorded | 30 valid, no failure recorded | 5/5 complete | Verified, 12,000 samples |
| sporadic | Complete | 30 valid, no failure recorded | 30 valid, no failure recorded | 5/5 complete | Verified, 12,000 samples |
| affinity | Complete | 30 valid, no failure recorded | 30 valid, no failure recorded | 5/5 complete | Verified, 12,000 samples |
| guardian | Complete | 30 valid, no failure recorded | 30 valid, no failure recorded | 5/5 complete | Verified, 12,000 samples |

Optimizer trial completion and deadline compliance are separate outcomes: the matrix recorded no optimizer trial failures, but it contains many deadline misses, including 11,987 for `none` and 11,967 for `sporadic` in long validation.

### Table 2 — Optimizer performance

| Defense | Optimizer | Median trial p99.9 (µs) | Highest trial p99.9 (µs) | Median trial max (µs) | Median trial miss rate |
| --- | --- | ---: | ---: | ---: | ---: |
| none | TPE | 5,960,080.5 | 11,972,201.0 | 5,969,849.5 | 51.708% |
| none | Random | 4,975.0 | 11,971,992.6 | 7,104.5 | 0.125% |
| sporadic | TPE | 11,019.8 | 11,737,608.6 | 16,451.5 | 0.750% |
| sporadic | Random | 6,528.4 | 11,796,296.1 | 10,511.0 | 0.250% |
| affinity | TPE | 3,356.0 | 9,139.7 | 4,626.5 | 0.000% |
| affinity | Random | 3,868.1 | 33,855.2 | 5,372.5 | 0.083% |
| guardian | TPE | 8,708.7 | 243,459.587 | 11,378.0 | 0.500% |
| guardian | Random | 3,982.4 | 47,658.8 | 5,769.5 | 0.083% |

### Table 3 — Repetition consistency

| Defense | Fresh run | p99.9 (µs) | Deadline misses / 1,200 | Miss rate |
| --- | ---: | ---: | ---: | ---: |
| none | 1 | 11,951,164.0 | 1,190 | 99.167% |
| none | 2 | 11,969,324.5 | 1,189 | 99.083% |
| none | 3 | 11,959,954.8 | 1,189 | 99.083% |
| none | 4 | 11,974,821.9 | 1,187 | 98.917% |
| none | 5 | 11,968,493.8 | 1,193 | 99.417% |
| sporadic | 1 | 11,899,754.4 | 1,187 | 98.917% |
| sporadic | 2 | 10,663,802.6 | 1,185 | 98.750% |
| sporadic | 3 | 10,159,290.2 | 1,188 | 99.000% |
| sporadic | 4 | 11,811,096.0 | 1,183 | 98.583% |
| sporadic | 5 | 11,891,002.2 | 1,177 | 98.083% |
| affinity | 1 | 4,081.7 | 1 | 0.083% |
| affinity | 2 | 220,300.8 | 26 | 2.167% |
| affinity | 3 | 10,313.7 | 5 | 0.417% |
| affinity | 4 | 12,678.4 | 6 | 0.500% |
| affinity | 5 | 3,295.0 | 0 | 0.000% |
| guardian | 1 | 3,096.5 | 0 | 0.000% |
| guardian | 2 | 1,583.7 | 0 | 0.000% |
| guardian | 3 | 1,287.2 | 0 | 0.000% |
| guardian | 4 | 2,058.5 | 0 | 0.000% |
| guardian | 5 | 2,690.4 | 0 | 0.000% |

### Table 4 — Long-duration validation

| Defense | Median (µs) | p99 (µs) | p99.9 (µs) | Maximum (µs) | Deadline misses / 12,000 | Miss rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| none | 60,026,551.5 | 118,796,538.0 | 119,876,181.0 | 119,990,865 | 11,987 | 99.892% |
| sporadic | 45,477,768.0 | 89,556,769.0 | 90,636,065.0 | 90,755,918 | 11,967 | 99.725% |
| affinity | 747.0 | 1,623.1 | 6,972.1 | 14,801 | 19 | 0.158% |
| guardian | 846.0 | 1,273.0 | 1,729.025 | 3,780 | 0 | 0.000% |

The None and Sporadic latencies correspond to tens of seconds (for example, 119,990,865 µs = 119.991 s); they are not milliseconds.

### Selected configurations

| Defense | CPU hogs | Hog priority | Flood rate | Memory (MB) |
| --- | ---: | ---: | ---: | ---: |
| none | 7 | 52 | 5,000 | 0 |
| sporadic | 14 | 57 | 1,500 | 0 |
| affinity | 2 | 6 | 3,500 | 80 |
| guardian | 0 | 22 | 6,000 | 160 |

All selected configurations have `crash_at_ms = 0`. Guardian's 243,459.587 µs TPE trial p99.9 is from trial 14; the corresponding selected configuration did not reproduce that extreme in its five fresh re-runs or 120-second validation. Its fresh-run p99.9 values ranged from 1,287.2 to 3,096.5 µs, and validation maximum was 3,780 µs. This is a non-reproduction in these finite samples, not an explanation of the optimizer outlier.

## Known limitations

- The source defaults optimizer sampler seed to `1`; shell history confirms the explicit seed for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified. Its long-run config records seed `99999`, not its sampler seed. The archive itself does not contain shell history.
- Person A reports QNX `pidin syspage` `nsec_inc:000f4240`, a 1 ms system clock increment. This does not establish hardware timer precision or wake-up accuracy, and the output is not retained in the matrix archive.
- Person A reports QEMU arguments `-smp 2 -m 1G`. The recovered QEMU invocation contained no explicit KVM accelerator option. Person A could not read `/dev/kvm`, and actual KVM acceleration status was not independently measured. Therefore, KVM status remains unverified.
- The recovered candidate HEAD `7d0f956ca5516a36c6aef2fff9c970d5484187b9` predates matrix execution and does not establish the exact experiment-time working source state. The checked-in objective is verified in source, but the archived run is not bound to that source version.
- The matrix has one TPE and one Random search per defense; the five fresh repetitions re-run the selected configuration rather than repeat the optimizer. Statistical significance or optimizer consistency across independent searches cannot be established.
- The search summary does not include mean latency or explicit miss counts; the archived trial samples permit their recalculation. No defense overhead is measured.
- Optimizer workloads differ across defenses and between TPE and Random. Results are not matched-config causal comparisons.
- The matrix does not test crash/restart behavior because `crash_at_ms = 0`.
- No optimizer trial failures were recorded; that does not imply zero deadline misses.
- Results are finite empirical observations for the tested QNX environment. They do not establish worst-case behavior, hard-real-time guarantees, or certification.

## Interpretation rules

- Lower p99.9, maximum, and miss rate indicate better observed timing performance for a fixed workload/configuration. The adversary-search objective instead maximizes p99.9; its highest value is the worst-latency configuration found.
- Compare deadline-miss rates only under the same deadline, sample window, and miss rule (`lateness > deadline`).
- Keep optimizer trials, fresh repetitions, and 120-second validation runs distinct.
- Do not infer a defense caused an improvement when sampled configurations differ.
- Label every result REAL QNX, MOCK, or SYNTHETIC and link it to its original files. Leave unsupported values `PENDING`; do not fill gaps from estimates, screenshots, or another evidence category.
- Do not interpret wake-up lateness as end-to-end application response time or make hard-real-time or certification claims.
