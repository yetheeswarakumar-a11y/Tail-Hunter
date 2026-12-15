# UNBREAKABLE Documentation and Evidence Audit

**Audit date:** 2026-12-15
**Scope:** Documentation and retained source/evidence only. No experiments were run.

## Overall status

**VERIFIED MATRIX DATA; PARTIAL PROVENANCE RECOVERED.** The archive checksum and recalculated matrix measurements agree with retained raw samples. Person A reports direct `pidin syspage` evidence for a 1 ms QNX system clock increment, recovered QEMU arguments, and sampler seed evidence. The report does not establish Guardian's exact shell command, actual KVM status, hardware timer precision, or the exact experiment-time source state.

## Documents inspected

- [README.md](../README.md)
- [ARCHITECTURE.md](ARCHITECTURE.md)
- [EXPERIMENTS.md](EXPERIMENTS.md)
- [LIMITATIONS.md](LIMITATIONS.md)
- [DEVPOST.md](DEVPOST.md)
- [EVALUATION_PLAN.md](EVALUATION_PLAN.md)
- [PRESENTATION.md](PRESENTATION.md), [DEMO_SCRIPT.md](DEMO_SCRIPT.md), [QUESTIONS_AND_ANSWERS.md](QUESTIONS_AND_ANSWERS.md), and [FINAL_RESULTS.md](FINAL_RESULTS.md)

Implementation, orchestration, test, and evidence files inspected include:

- [`qnx_gate/safety_loop.c`](../qnx_gate/safety_loop.c), [`cpu_hog.c`](../qnx_gate/cpu_hog.c), [`sporadic_hog.c`](../qnx_gate/sporadic_hog.c), [`msg_flood.c`](../qnx_gate/msg_flood.c), [`mem_pressure.c`](../qnx_gate/mem_pressure.c), [`crash_after.c`](../qnx_gate/crash_after.c), [`ipc_pi.c`](../qnx_gate/ipc_pi.c), [`guardian.c`](../qnx_gate/guardian.c), [`hb.h`](../qnx_gate/hb.h)
- [`run_tonight.sh`](../qnx_gate/run_tonight.sh), [`core_demo.sh`](../qnx_gate/core_demo.sh), [`guardian_demo.sh`](../qnx_gate/guardian_demo.sh), [`host/run_qnx.py`](../host/run_qnx.py), [`host/defense_matrix.py`](../host/defense_matrix.py), [`host/adversary.py`](../host/adversary.py), [`interface/example_config.json`](../interface/example_config.json)
- Existing tests [`test_contract.py`](../tests/test_contract.py), [`test_adversary.py`](../tests/test_adversary.py), [`test_evt.py`](../tests/test_evt.py), and [`fake_runner.py`](../tests/fake_runner.py)
- Retained evidence under [`results/real/`](../results/real/), plus the MOCK/SYNTHETIC summaries described below.

The tests exercise host-side contracts, mock/search behavior, and synthetic EVT behavior. The fake-runner integration test is explicitly MOCK; these tests do not validate QNX timing or VM configuration.

## Verified claims and corrections

| Area | Finding and evidence | Documentation treatment |
| --- | --- | --- |
| Target OS, CPUs, and frequency | [`tonight.txt`](../results/real/tonight.txt) reports QNX 8.0.0 and lists `Processor1` and `Processor2` at 2,289 MHz each. Person A reports `pidin syspage` `#Cpu=2`. | QNX version and two processors verified in the retained log; direct syspage detail is Person A-reported. |
| QNX system clock increment | Person A reports direct `pidin syspage` field `nsec_inc:000f4240`. `0x000F4240` equals 1,000,000 ns (1 ms). The syspage output is not retained in the matrix archive. | Report the system clock increment as 1 ms, attributed to Person A's direct output. Do not equate it with hardware timer precision or wake-up accuracy. |
| QEMU and KVM | Person A reports QEMU arguments `-smp 2 -m 1G`. The recovered QEMU invocation contained no explicit KVM accelerator option. Person A could not read `/dev/kvm`, and actual KVM acceleration status was not independently measured. | Report two vCPUs and 1 GB guest memory; KVM status remains unverified. |
| Safety-loop metric | [`safety_loop.c`](../qnx_gate/safety_loop.c) sleeps to absolute `CLOCK_MONOTONIC` deadlines and records actual wake time minus the scheduled wake time. The miss test uses `lateness > deadline`, not `>=`. | Clarified the exact metric and threshold. It is not complete sensor-to-alert or application response time. |
| Older CPU-hog results | [`hogs.txt`](../results/real/hogs.txt) contains five 500-cycle records totaling 2,498/2,500 misses; [`hogs_rt.txt`](../results/real/hogs_rt.txt) contains five records totaling 16/2,500. The retained files do not include invocation/configuration metadata. | Counts retained; workload/priority attribution is now marked **NOT VERIFIED** from these result files. |
| IPC priority inheritance | [`tonight.txt`](../results/real/tonight.txt) reports inheritance mode: 1,200 requests, max RTT 794.8 µs, no request over 100 ms; fixed-priority mode: 801 requests, max RTT 3,992,073.8 µs, one over 100 ms. [`ipc_pi.c`](../qnx_gate/ipc_pi.c) confirms the server/client priorities and fixed-priority flag. | Described only as evidence for this tested IPC priority-inversion case, not general CPU-starvation protection. |
| Sporadic scheduling | [`sp_2.txt`](../results/real/core/sp_2.txt), [`sp_4.txt`](../results/real/core/sp_4.txt), [`sp_8.txt`](../results/real/core/sp_8.txt), and [`tonight.txt`](../results/real/tonight.txt) report 37, 150, and 395 misses out of 1,200 as the number of competing sporadic hogs rises from 2 to 4 to 8. | Retained with explicit degradation and configuration scope. |
| CPU affinity | [`aff.txt`](../results/real/core/aff.txt) reports mean 1,212.7 µs, p99 1,915.6 µs, maximum 2,722.2 µs, and 0/1,200 misses; [`run_tonight.sh`](../qnx_gate/run_tonight.sh) uses `on -C 1` for four priority-60 hogs. | Retained as one tested-configuration result, not a general isolation guarantee. |
| Guardian v1, 1 ms | The three baseline logs in [`results/real/guardian/`](../results/real/guardian/) report 1,200, 1,200, and 627 misses; the guardian logs report 1,198, 895, and 961 misses. Guardian JSON records three stalls, two restarts, and per-stall downtime. | Kept separate from v2; no implication that the 1 ms deadline is reliable. |
| Guardian v2, 5 ms | Three baseline logs report 398, 402, and 399 misses; three guardian logs report 19, 14, and 19 misses. Each guardian JSON records three stalls, two restarts, and `circuit_open: true`. Examples: [`without_run3.txt`](../results/real/guardian_v2/without_run3.txt), [`with_run3.txt`](../results/real/guardian_v2/with_run3.txt), [`with_run3.json`](../results/real/guardian_v2/with_run3.json). | All three repetitions on each side are retained and explicitly reported separately from the 1 ms series. Guardian reduces but does not eliminate misses. |
| Recovery downtime and circuit breaker | [`guardian.c`](../qnx_gate/guardian.c) calculates `down_ms` from the last pre-stall heartbeat timestamp to the resumed heartbeat timestamp. Across v2 runs this is 53.6–62.8 ms. The runs show two restarts and open-circuit status after the configured restart limit of two. | Defined downtime as heartbeat-to-heartbeat recovery observation, not full application recovery. Clarified that restart limiting does not prevent deadline misses. |
| Other attacker implementations | [`msg_flood.c`](../qnx_gate/msg_flood.c) uses a pipe and reader; `mem_pressure.c` allocates/touches memory; `crash_after.c` signals a PID. The later matrix archive contains measured CPU, pipe-flood, and memory-pressure configurations; it sets `crash_at_ms = 0`. | Matrix measurements now support the configured CPU/flood/memory cases. Crash-attacker measurement remains unverified. Pipe traffic is not native QNX message IPC. |
| Crash helper runner integration | [`host/run_qnx.py`](../host/run_qnx.py) launches `crash_after` only when a message-flood or memory-pressure process provides a target PID; `crash_at_ms` with CPU hogs alone does not launch it. | Documented as a runner limitation; source fix is outside this documentation-only scope. |
| MOCK and SYNTHETIC studies | [`adversary_summary.md`](../results/adversary_summary.md) labels its optimizer study MOCK; [`mock_extrapolation.md`](../results/mock_extrapolation.md) is MOCK; [`synthetic_summary.md`](../results/synthetic_summary.md) labels generated known-truth data SYNTHETIC. | Kept separate from real target measurements. |
| REAL QNX optimizer | The later checksummed matrix archive contains TPE and Random trial CSVs and raw samples for all four defenses. Older top-level `results/trials_*.csv` files still lack run-mode provenance. | The matrix archive is reported separately as REAL QNX evidence; legacy top-level trial CSVs remain unclassified without provenance. |
| Matrix completion and failures | Each defense has 30 valid TPE trials, 30 valid Random trials, five fresh runs, and one 12,000-sample validation. There are no archived `error.txt` files; Person A reports no failed optimizer trials. | Mark all four matrix evidence sets complete. Explicitly distinguish optimizer execution failures from deadline misses. |
| Recovered matrix command and seed | Source passes `args.seed` to TPE and Random samplers and defaults to `1`; shell history confirms explicit seed `1` for `none`, `sporadic`, and `affinity`. Guardian's original optimizer sampler seed and exact original matrix command remain unverified. Its archived long config records seed `99999`. | Keep sampler seed `1` evidence for the three confirmed defenses distinct from Guardian's long-run config seed `99999`; do not infer Guardian's sampler seed. |
| Guardian matrix provenance | Archived `guardian/result.json` records a 5,000 µs deadline, 30 valid trials per optimizer, five fresh runs, 12,000-sample validation, 22 minutes elapsed, and selected config `0 hogs / priority 22 / flood 6000 / memory 160 MB`. `guardian/long/cfg.json` records seed `99999`. | Report these saved settings, but do not infer the original Guardian command line or sampler seed from them. |
| Candidate source revision | Person A reports HEAD `7d0f956ca5516a36c6aef2fff9c970d5484187b9` from 2026-12-13 16:54:04 +0000. Local Git confirms the commit metadata; it predates the matrix. | Identify it as a candidate, not proof of the executed working-tree revision. |
| Kernel tracing | [`tonight.txt`](../results/real/tonight.txt) records `t.kev` and `TRACEPARSER` error code 12; `traceprinter` then cannot open `/dev/shmem/tracebuffer.kev`. | States that a trace artifact exists but successful parsing/analysis does not. |
| Adaptive partitioning and guarantees | No implementation or measurements of adaptive partitioning were found. No documentation or evidence supports a certified hard-real-time guarantee. | Claims are limited to “not implemented/not measured” and “no certified hard-real-time guarantee”; removed the unsupported platform-wide statement about QNX 8.0 support. |
| README commands | [`run_tonight.sh`](../qnx_gate/run_tonight.sh) confirms the QNX environment script, QCC target, SSH endpoint, selected builds, fixed output directory, and IPC/sporadic/affinity sequence. [`host/run_qnx.py`](../host/run_qnx.py) confirms warm-up/tail handling, deadline option, defenses, and per-config executable needs. | Commands retained with explicit scope, required binaries, and warning about fixed output paths and line-ending normalization. |

## Incorrect or unsupported statements corrected

- Updated the clock description from unverified to a 1 ms QNX system clock increment based on Person A's reported direct `pidin syspage` output; retained hardware timer precision and wake-up accuracy as unestablished.
- Updated QEMU arguments to `-smp 2 -m 1G` and stated that actual KVM acceleration status remains unverified.
- Distinguished the optimizer sampler seed from Guardian's `long/cfg.json` seed `99999`.
- Narrowed the older CPU-hog result attribution because its retained logs contain metrics but not the invocation settings.
- Clarified the deadline-miss comparison is strictly greater than the configured deadline.
- At the time of this original documentation audit, retained results did not verify memory, pipe-flood, or crash measurements; the later Phase 5 matrix archive now verifies configured CPU, memory, and pipe-flood trials, but not crash injection.
- Documented that the host runner does not launch the crash helper for CPU-hogs-only configurations.
- Added v2 recovery downtime and defined exactly what its timestamp interval means.
- Removed the claim that QNX 8.0 does not support adaptive partitioning; only the project's lack of implementation/measurement is supported by this repository.
- Reframed host scheduling jitter as a possible influence, not an evidenced cause.

## Missing evidence and items pending Person A

1. Retain the recovered QEMU invocation as a launch log and obtain direct evidence of KVM state if that claim is required. `/dev/kvm` was reported present but unreadable to the user who inspected it.
2. Provide source run notes or invocation logs for the older `hogs*.txt` datasets, if their workload/priority labels are to be asserted.
3. Recover Guardian's original optimizer sampler seed and exact original matrix command, and preserve the shell history or invocation record. Current history supports seed `1` for `none`, `sporadic`, and `affinity`.
4. Preserve evidence of the actual experiment-time source state. The recovered candidate commit predates execution and does not prove the working tree was identical.
5. Hardware timer precision and actual wake-up accuracy were not established by the reported 1 ms system clock increment. The direct syspage output itself is not retained in the archive; retain its transcript if an independently reviewable artifact is required.
6. Preserve a completed, configured real-QNX crash-injection run before describing crash recovery as measured. The four-defense matrix disabled crash injection.
7. Resolve the traceparser workflow and retain successful parse evidence before making kernel-tracing claims.
8. Decide whether to fix or formally constrain the crash-helper configuration behavior; `crash_at_ms` is ignored when the runner has no flood/memory target PID.

### Ready-to-forward technical review request

Person A reports that all four matrix evidence sets are complete and no matching experiment runner scripts were active at the time checked; QEMU remained running. The following concise confirmation request preserves the original review scope without requesting another experiment:

1. Are all four defense implementations complete?
2. Are any experiment jobs still running? The latest report found no matching runner scripts but QEMU remained active; please confirm without interrupting QEMU or WSL.
3. Can the exact matrix invocation, including Guardian's command, be recovered?
4. Can the actual sampler seed for all four searches be confirmed? Shell history confirms seed `1` for `none`, `sporadic`, and `affinity`.
5. Can the experiment-time source commit and any working-tree modifications be established? The recovered candidate HEAD predates the matrix.
6. Are direct hardware-timer precision measurements or actual KVM-state evidence available, and were there other known failures or limitations? The 1 ms system clock increment is reported from direct `pidin syspage` output. No optimizer trial failures were recorded; this is separate from deadline misses.
7. Are all raw results and logs, including optimizer and run-level samples, preserved in the verified archive?

Person A reports that no matching `defense_matrix.py`, `run_qnx.py`, or `run_tonight.sh` processes were active at the time of inspection, while the QEMU process was still running. This is a point-in-time report, not a live check or permanent process-state guarantee. Do not terminate or interact with QEMU. No additional experiment run is requested.

No experiments were run, and no source, script, configuration, or raw-evidence file was changed. The inspected target result files showed last-write times of 2026-12-15 09:56, before this audit; repository timestamps cannot establish any other contributor's live activity.

## Remaining limitations

- Small, finite run counts do not establish worst-case behavior or statistical guarantees.
- An earlier CPU-affinity result is one observed run in a target log listing two processors at 2,289 MHz; the matrix adds five fresh runs and a validation, including a large affinity outlier. Neither series should be generalized beyond its tested setup; Person A's recovered QEMU arguments are not retained as a launch log, and actual KVM state remains unverified.
- Sporadic scheduling results worsen with the tested increase in competing processes; they do not establish universal effectiveness.
- Guardian v2 leaves deadline misses and incurs measured heartbeat recovery downtime.
- Wake-up lateness is not end-to-end sensor-to-alert or full application response latency.
- No adaptive partitioning implementation, successful trace analysis, or certified hard-real-time guarantee is established. The new optimizer matrix has one TPE and Random search per defense and is not a statistical optimizer comparison.

## Verified matrix evidence integration

The archive [`matrix_20261215_full_backup.tar.gz`](../results/real/matrix_20261215_full_backup.tar.gz) exists and its SHA-256 (`1478afc595478e379736e86fa08427c560ebff0296143eb102b4cb817b1411ae`) matches both the supplied digest and [`matrix_20261215_full_backup.sha256`](../results/real/matrix_20261215_full_backup.sha256). Its listing contains all four defense trees under `results/real/matrix_20261215_full/`, plus a smoke run. The matrix directory was not extracted over the original results; no standalone matrix directory was present.

For each defense, inspected `result.json`, `trials_tpe.csv`, `trials_random.csv`, all 30 TPE and 30 Random trial `cfg.json` / `run/latencies.csv` / `run/summary.json` sets, all five `fresh/f0`–`fresh/f4` configs and raw latency files, and `long/cfg.json` with `long/run/latencies.csv` and `summary.json`. Also inspected `results/real/tonight.txt`, `host/defense_matrix.py`, and all 11 project documentation files. All 240 optimizer trial CSV statistics matched independently recalculated raw samples; each had 1,200 samples, each result JSON reported 30 valid trials per optimizer, and no archived `error.txt` was present.

The verified 12,000-sample validation metrics, in microseconds, are: None median/p99/p99.9/max 60,026,551.5 / 118,796,538.0 / 119,876,181.0 / 119,990,865, with 11,987 misses (99.892%); Sporadic 45,477,768.0 / 89,556,769.0 / 90,636,065.0 / 90,755,918, with 11,967 misses (99.725%); Affinity 747 / 1,623.1 / 6,972.1 / 14,801, with 19 misses (0.158%); Guardian 846 / 1,273 / 1,729.025 / 3,780, with zero misses. The miss rule is strict `lateness > 5,000 µs`; percentiles use NumPy's default linear quantile convention.

Five 1,200-sample fresh configuration re-runs are retained per defense. Guardian had no misses in these five runs. Affinity's second re-run had p99.9 220,300.8 µs (220.3 ms) and 26 misses (2.167%). The Guardian TPE search's highest p99.9 was trial 14 at 243,459.587 µs; this was not reproduced in its five fresh re-runs or validation. The complete optimizer aggregates and per-repetition figures are in [EVALUATION_PLAN.md](EVALUATION_PLAN.md) and [EXPERIMENTS.md](EXPERIMENTS.md).

The checked-in search source maximizes `log10(p99.9)` and seeds each sampler from `args.seed` (default `1`). Shell history confirms seed `1` for three defenses; Guardian's exact command and sampler CLI seed remain unrecovered. Its long-run config records seed `99999`, a separate setting. The archive itself does not include shell history. The recovered candidate HEAD predates the matrix and does not bind the experiment to an exact source state. Person A reports QEMU arguments `-smp 2 -m 1G`; actual KVM state is not measured. The 1 ms system clock increment is reported from direct syspage output, but hardware timer precision is not established. With `crash_at_ms = 0`, matrix crash recovery was not tested. Search workloads vary, only one search per optimizer/defense is available, and no causal or statistical-significance claim is made. No optimizer trial failures were recorded; that does not mean no deadline misses occurred.

## Final completion update

The documentation now reconciles the archive with Person A's final environment investigation. The 1 ms system clock increment is attributed to reported direct `pidin syspage` output; hardware timer precision remains unestablished. Source confirms the optimizer seed default, shell history supports seed `1` for `none`, `sporadic`, and `affinity` only, and Guardian's long-run config seed `99999` is distinct from its unverified optimizer sampler seed. Guardian's exact original matrix command also remains unverified. QEMU arguments are Person A-reported; actual KVM status and experiment-time source state remain unverified. The five fresh runs are selected-configuration re-runs, not repeated searches; crash recovery was not tested in the matrix.

Only documentation files were changed in this completion task. The source code, tests, runner scripts, configurations, dependencies, archive/checksum, and original raw evidence were left untouched. No QNX experiment or optimizer search was run; no files were staged, committed, or pushed. A focused host contract test and documentation consistency checks are reported in the completion summary.
