# UNBREAKABLE — Final Results

This document is the consolidated source of truth for retained findings by evidence category. The matrix archive is [`matrix_20261215_full_backup.tar.gz`](../results/real/matrix_20261215_full_backup.tar.gz); its SHA-256 is `1478afc595478e379736e86fa08427c560ebff0296143eb102b4cb817b1411ae`, matching [`matrix_20261215_full_backup.sha256`](../results/real/matrix_20261215_full_backup.sha256). The archive was inspected without extracting over original results.

## REAL QNX target measurements

### Four-defense matrix protocol

- Defenses: `none`, `sporadic`, `affinity`, and `guardian`.
- One TPE search and one Random search per defense, 30 trials each (240 total); each optimizer trial was 12 seconds.
- Five fresh 12-second re-runs of the selected configuration per defense. These are configuration re-runs, not repeated optimizer searches.
- One separate 120-second validation per defense.
- 1,200 samples per optimizer trial and fresh run; 12,000 samples per long validation.
- Deadline: 5,000 µs; a miss is strictly `lateness > 5,000 µs`.
- `crash_at_ms = 0` for all matrix configs; crash recovery was not tested.
- All four matrix evidence sets are complete: 30 valid TPE trials, 30 valid Random trials, five fresh re-runs, and one long validation per defense.
- No optimizer trial failures were recorded, as reported by Person A and supported by the archived valid-trial counts and absence of `error.txt`. This does not mean there were zero deadline misses.

### Recovered run provenance

Person A reports these common invocation settings, executed separately for each defense. The command below is a runnable example for `none`; `sporadic` and `affinity` are also supported with the confirmed seed. Guardian's original sampler seed and exact command remain unverified:

```sh
python3 host/defense_matrix.py --defense none --trials 30 --duration 12 \
  --fresh 5 --long-duration 120 --deadline-us 5000 --seed 1 \
  --out results/real/matrix_20261215_full
```

The checked-in source passes `args.seed` to both Optuna samplers and defaults `--seed` to `1`. Recovered shell history supports explicit seed `1` for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified. Its archived `long/cfg.json` records seed `99999`, which is the long-run configuration seed, not the optimizer sampler seed. The archive itself does not contain shell history; do not treat the placeholder as a recovered literal Guardian command or rerun against the existing output path.

Guardian's `result.json` records a 5,000 µs deadline, 30 valid trials per optimizer, five fresh runs, a 12,000-sample/120-second validation, 22 minutes elapsed, and selected configuration `cpu_hogs=0`, `hog_priority=22`, `flood_rate=6000`, `memory_mb=160`. Guardian's original optimizer sampler seed and exact original matrix command remain unverified; the long-run config seed `99999` is separate.

The retained target log identifies QNX 8.0.0 and two processors at 2,289 MHz each (approximately 2,290 MHz). Person A reports direct `pidin syspage` output with `#Cpu=2` and `nsec_inc:000f4240`; `0x000F4240` is 1,000,000 ns, so the QNX system clock increment is 1 ms based on that reported evidence. Person B did not independently collect the output, and it is not included in the matrix archive. The system clock increment does not establish hardware timer precision, actual wake-up accuracy, determinism, or a hard-real-time guarantee.

Person A reports QEMU arguments `-smp 2 -m 1G`, specifying two virtual CPUs and 1 GB of guest memory. The recovered QEMU invocation contained no explicit KVM accelerator option. Person A could not read `/dev/kvm`, and actual KVM acceleration status was not independently measured. Therefore, KVM status remains unverified, and the launch command is not retained as a log.

The recovered repository HEAD candidate is `7d0f956ca5516a36c6aef2fff9c970d5484187b9` (2026-12-13 16:54:04 +0000, “Add guardian demo rerun x3 with fixed guardian and 5000 us deadline”). It predates the matrix; the exact experiment-time working source state is not established.

### Long-duration validation

All values are periodic wake-up lateness in microseconds. Percentiles use NumPy's default linear quantile convention. None and Sporadic values in the tens of millions are still microseconds, not milliseconds.

| Defense | Median (µs) | p99 (µs) | p99.9 (µs) | Maximum (µs) | Misses / 12,000 | Miss rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| none | 60,026,551.5 | 118,796,538.0 | 119,876,181.0 | 119,990,865 | 11,987 | 99.892% |
| sporadic | 45,477,768.0 | 89,556,769.0 | 90,636,065.0 | 90,755,918 | 11,967 | 99.725% |
| affinity | 747.0 | 1,623.1 | 6,972.1 | 14,801 | 19 | 0.158% |
| guardian | 846.0 | 1,273.0 | 1,729.025 | 3,780 | 0 | 0.000% |

### Fresh-run consistency

- None and Sporadic showed severe interference in all five selected-configuration fresh runs.
- Affinity was variable. Fresh run 2 had p99.9 `220,300.8 µs` (220.3 ms) and 26/1,200 misses (2.167%).
- Guardian had zero observed deadline misses in each of five fresh runs and in the separate 12,000-sample validation. This is finite evidence, not a guarantee.

### Optimizer searches

One search per optimizer and defense is insufficient to establish optimizer superiority. The checked-in implementation maximizes `log10(p99.9)`, so higher p99.9 is a more adverse trial. Person A reports the common invocation settings; recovered shell history supports explicit sampler seed `1` for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified. The archive does not contain shell history. The objective implementation is verified in checked-in source but cannot be tied conclusively to the executed revision.

| Defense | Optimizer | Median trial p99.9 (µs) | Highest trial p99.9 (µs) |
| --- | --- | ---: | ---: |
| none | TPE | 5,960,080.5 | 11,972,201.0 |
| none | Random | 4,975.0 | 11,971,992.6 |
| sporadic | TPE | 11,019.8 | 11,737,608.6 |
| sporadic | Random | 6,528.4 | 11,796,296.1 |
| affinity | TPE | 3,356.0 | 9,139.7 |
| affinity | Random | 3,868.1 | 33,855.2 |
| guardian | TPE | 8,708.7 | 243,459.587 |
| guardian | Random | 3,982.4 | 47,658.8 |

TPE found the highest p99.9 in the None and Guardian searches; Random did so in Sporadic and Affinity. Guardian TPE trial 14 had p99.9 `243,459.587 µs` (about 243.46 ms); the selected configuration's five fresh runs ranged from 1,287.2 to 3,096.5 µs p99.9 and its validation maximum was 3,780 µs. The outlier was not reproduced in those finite follow-ups; its cause is unknown. Different sampled workloads mean the comparison is neither perfectly matched nor a causal defense comparison.

### Other REAL QNX observations

| Separate experiment | Retained observation | Scope |
| --- | --- | --- |
| Sporadic scheduling | 37/1,200, 150/1,200, and 395/1,200 misses as competing hogs rose from 2 to 4 to 8 | Evidence of degradation in that tested configuration; not universal behavior |
| CPU affinity | Mean 1,212.7 µs; p99 1,915.6 µs; maximum 2,722.2 µs; 0/1,200 misses | One earlier run; do not generalize beyond that tested setup |
| IPC priority inheritance | Inherit: 1,200 requests, max RTT 794.8 µs, no request over 100 ms. Fixed: 801 requests, max RTT 3,992,073.8 µs, one over 100 ms | Only the tested IPC priority-inversion scenario |
| Guardian v2, 5 ms deadline | Baseline: 398, 402, 399 misses; Guardian: 19, 14, 19 misses, each out of 1,200 | Separate series from the final matrix; Guardian reduced but did not eliminate misses |
| Guardian v2 recovery | Three stalls, two restarts, circuit-open behavior; 53.6–62.8 ms heartbeat recovery downtime | Last pre-stall heartbeat to resumed heartbeat, not full application recovery |

The older Guardian 1 ms deadline series is a distinct dataset and is not combined with Guardian v2 or the 5 ms matrix.

### Environment and interpretation limits

The target log reports QNX 8.0.0 and two processors at 2,289 MHz each. Person A reports the system clock increment as 1 ms from `pidin syspage`; hardware timer precision is not established. Person A reports QEMU arguments `-smp 2 -m 1G`; actual KVM status is not independently measured. The candidate commit does not establish the executed working-tree source state.

The matrix uses a pipe-based flood stand-in, not native QNX message-channel flooding. It did not evaluate crash recovery. The metric is periodic wake-up lateness, not end-to-end response time. No adaptive partitioning implementation, successful trace analysis, hard-real-time guarantee, or certification is claimed. No physical QNX measurements are retained.

## MOCK experiments

These are not QNX measurements.

- [`adversary_summary.md`](../results/adversary_summary.md) records MOCK TPE, CMA-ES, and Random studies (five repeats of 60 trials per sampler, provisional 200 µs deadline). Median best p99.9 values reported are 561.46 µs, 539.88 µs, and 477.56 µs, respectively. The mock response surface does not establish real-target optimizer performance.
- [`mock_extrapolation.md`](../results/mock_extrapolation.md) reports a MOCK check near `p_miss = 10^-5`: median EVT estimate `1.0367e-05`, 95% block-bootstrap interval coverage 93.3% over 30 runs. These are model-specific MOCK outputs, not real-QNX reliability estimates.

## SYNTHETIC experiments

[`synthetic_summary.md`](../results/synthetic_summary.md) evaluates an EVT method on generated known-truth data. For its baseline scenario (`n=20,000`, true miss probability `1.00e-04`), median estimate was `9.37e-05`, mean `9.81e-05`, and 90.0% interval coverage. The report also shows deteriorating precision/diagnostics in short-sample and dependent scenarios. These results validate neither QNX tail behavior nor hard-real-time properties.

## Reproducibility and evidence references

- Verified archive: [`results/real/matrix_20261215_full_backup.tar.gz`](../results/real/matrix_20261215_full_backup.tar.gz)
- Checksum file: [`results/real/matrix_20261215_full_backup.sha256`](../results/real/matrix_20261215_full_backup.sha256)
- Matrix inventory, trial/fresh-run tables, and reproduction command: [EXPERIMENTS.md](EXPERIMENTS.md)
- Definitions and comparison methodology: [EVALUATION_PLAN.md](EVALUATION_PLAN.md)
- Environment and interpretation caveats: [LIMITATIONS.md](LIMITATIONS.md)

The archive retains per-defense optimizer CSVs, trial and fresh-run configurations/samples/summaries, and long-validation configurations/samples/summaries. Its checksum was verified. Person A reported the common command settings; recovered shell history supports explicit sampler seed `1` for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified. The archive does not itself contain shell history or prove the experiment-time source state.
