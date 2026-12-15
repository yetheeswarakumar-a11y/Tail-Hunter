# Architecture

UNBREAKABLE has a QNX target side and a host-side orchestration and analysis side. The retained target log identifies QNX 8.0.0; Person A reports the QNX system clock increment and QEMU arguments for the matrix. These are configuration-specific observations, not evidence representative of physical QNX hardware.

## Reported QEMU/QNX test environment

[`results/real/tonight.txt`](../results/real/tonight.txt) identifies QNX 8.0.0 and lists two processors at 2,289 MHz each. Person A reports `pidin syspage` output with `#Cpu=2` and `nsec_inc:000f4240`; `0x000F4240` is 1,000,000 ns, so the QNX system clock increment is 1 ms based on that reported direct output. This does not establish hardware timer precision or wake-up accuracy, and the output is not retained in the matrix archive. Person A reports QEMU arguments `-smp 2 -m 1G`, specifying two virtual CPUs and 1 GB guest memory. The recovered QEMU invocation contained no explicit KVM accelerator option. Person A could not read `/dev/kvm`, and actual KVM acceleration status was not independently measured. Therefore, KVM status remains unverified. The recovered invocation is not retained as a launch log.

## Target components

### Periodic safety loop

[`qnx_gate/safety_loop.c`](../qnx_gate/safety_loop.c) uses `CLOCK_MONOTONIC` and absolute `clock_nanosleep` deadlines. At each wake it records:

`lateness = actual wake time - scheduled wake time`

It writes cycle-indexed `lateness_us` values to a CSV and prints aggregate statistics and deadline-miss counts. At each wake it computes `actual wake time - scheduled wake time`; the miss counter increments only when lateness is strictly greater than the configured deadline. An optional `-r` requests `SCHED_FIFO`; if the request fails, the loop marks the run invalid and exits nonzero. The measurement is periodic wake-up lateness—not sensor-to-alert time, message-processing time, or complete application response latency.

### Attackers

- [`cpu_hog.c`](../qnx_gate/cpu_hog.c) forks CPU-intensive processes and can request a round-robin scheduling priority.
- [`sporadic_hog.c`](../qnx_gate/sporadic_hog.c) forks CPU-intensive processes configured with `SCHED_SPORADIC`; the recorded experiment used a 3 ms budget per 10 ms replenishment period.
- [`msg_flood.c`](../qnx_gate/msg_flood.c) writes repeated payloads through a pipe to a reader process. It is a pipe-based stand-in, not a native QNX message-channel flood.
- [`mem_pressure.c`](../qnx_gate/mem_pressure.c) allocates and repeatedly touches a configured amount of memory.
- [`crash_after.c`](../qnx_gate/crash_after.c) sends a selected signal to a process after a delay.

The archived REAL QNX four-defense matrix contains configured and measured CPU, pipe-flood, and memory-pressure trials, with per-run configs and latency samples. It does not contain a crash-attacker measurement: `crash_at_ms` was zero throughout that matrix. `msg_flood` writes through a pipe and is not a QNX message-channel flood. The host runner invokes `crash_after` only when a flood or memory-pressure process supplies a target PID; a CPU-hogs-only config with `crash_at_ms` does not launch it. The host runner can pin its supported attackers to CPU 1 using QNX `on -C 1`. Affinity evidence is specific to the tested configurations and does not establish a general isolation guarantee.

### IPC priority inheritance

[`ipc_pi.c`](../qnx_gate/ipc_pi.c) creates a QNX channel and a lower-priority server (priority 10) with a higher-priority client (priority 50). The client periodically sends a message and records round-trip time. The `inherit` mode uses the channel's default behavior; `fixed` sets `_NTO_CHF_FIXED_PRIORITY`. The experiment also runs four priority-30 CPU hogs. This demonstrates only the tested IPC priority-inversion scenario; it does not demonstrate universal protection against CPU starvation.

### Guardian and shared-memory heartbeat

[`hb.h`](../qnx_gate/hb.h) defines a POSIX shared-memory structure containing the safety loop's last heartbeat timestamp and count. When configured with `-H`, the loop updates these after each wake.

[`guardian.c`](../qnx_gate/guardian.c) maps that shared memory, detects heartbeat stalls, and manages the process groups created for its service commands. It checks direct-child exit state without reaping the group leader first, signals the managed group, and bounds both child reaping and group-disappearance checks. A timeout or wait/signal failure marks the Guardian run invalid. Its startup handshake confirms that the shell executed and its direct process was alive at the check; it does not prove application readiness. Descendants that deliberately leave the managed process group are outside this mechanism. Separate earlier Guardian v2 runs (not the final four-defense matrix) report three stalls, two restarts, and an open circuit; the configured restart limit is two, so later detected stalls are not followed by additional restarts. New JSON output distinguishes `restart_attempts` from `restart_launches`; the legacy `restarts` field aliases launch-confirmed restarts. Neither count is an application-readiness assertion. Its `down_ms` is the interval from the timestamp of the last heartbeat before the stall to the resumed heartbeat timestamp. It is not complete service/application recovery time. The guardian only manages processes launched through its service command options; it is not a general system-wide workload manager.

## Host runner lifecycle

[`host/run_qnx.py`](../host/run_qnx.py) follows this sequence:

1. **Configuration:** Read the JSON config and choose a loop period based on attack duration. Select the requested defense and deadline from command-line options.
2. **Warm-up:** Start the safety loop for the warm-up + attack + tail duration; wait for its 2-second warm-up.
3. **Attack:** Launch configured attackers. For the guardian mode, the guardian launches the configured attacker script.
4. **Tail:** Leave a 2-second tail after the attack window.
5. **Output parsing:** Collect stdout sections for loop statistics, guardian output, attacker diagnostics, and the CSV. Round finite, non-negative lateness values to integer microseconds; reject negative or non-finite samples.
6. **Contract checks:** Reject attacker warnings by default, require valid guardian JSON in guardian mode, and require at least 1,000 samples in the attack window. The separate [`host/check_contract.py`](../host/check_contract.py) validates a saved `latencies.csv`/`summary.json` pair.
7. **Saved samples:** Exclude warm-up and tail windows, write attack-window `latencies.csv`, and write a `summary.json` containing sample count, restart count, recovery observations, and dropped count.

The runner's samples are wake-up lateness. Its SSH mode invokes a shell script on the target; its `--local` option supports testing but does not establish a QNX result.

## Search architecture

[`host/defense_matrix.py`](../host/defense_matrix.py) orchestrates TPE and random Optuna samplers for one selected defense. It samples CPU-hog count/priority, flood rate, and memory size; launches each trial through a caller-supplied command template; scores `log10(p99.9)` while maximizing the objective; and saves trial data. It then re-runs the highest-p99.9 configuration in five fresh runs and performs one longer run. The checksummed archive [`matrix_20261215_full_backup.tar.gz`](../results/real/matrix_20261215_full_backup.tar.gz) retains completed REAL QNX trial, fresh-run, and long-validation evidence for all four defenses: 30 valid TPE and 30 valid Random trials, five fresh runs, and one long validation per defense. No optimizer trial failures were recorded; that is separate from deadline misses.

Person A reports the common invocation settings `python3 host/defense_matrix.py --trials 30 --duration 12 --fresh 5 --long-duration 120 --deadline-us 5000 --seed 1 --out results/real/matrix_20261215_full`, run separately for each defense. The checked-in source passes `args.seed` to both Optuna samplers and defaults it to `1`; recovered shell history supports explicit seed `1` for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified. Its archived `long/cfg.json` records seed `99999`, distinct from the sampler seed. The archive does not contain shell history. The recovered repository HEAD candidate is `7d0f956ca5516a36c6aef2fff9c970d5484187b9` (2026-12-13 16:54:04 +0000, “Add guardian demo rerun x3 with fixed guardian and 5000 us deadline”). It predates the matrix, so the exact experiment-time working source state is not established.

The separate [`host/adversary.py`](../host/adversary.py) also implements mock and real-run modes. Committed adversary-search research is from its **MOCK** response surface, not QNX.

## Data flow

```mermaid
flowchart LR
    CFG[JSON config and CLI options] --> RUN[host/run_qnx.py]
    RUN -->|SSH| VM[QNX 8.0 target; VM provenance unverified]
    VM --> LOOP[safety_loop]
    VM --> ATT[attacker processes]
    LOOP -->|wake-up lateness CSV and summary| VMOUT[remote stdout and files]
    LOOP -->|shared-memory heartbeat| GUARD[guardian]
    GUARD -->|manages only launched services| ATT
    VMOUT -->|SSH output| RUN
    RUN -->|attack-window samples| DATA[latencies.csv and summary.json]
    DATA --> CONTRACT[host/check_contract.py]
    DATA --> SEARCH[host/defense_matrix.py]
    SEARCH -->|repeated configurations| RUN
    DATA --> REAL[results/real/]
    STAT[EVT and synthetic research] --> SYN[MOCK / SYNTHETIC outputs]
```

`results/real/` contains the checked-in QNX run logs and their saved CSV/JSON artifacts. The committed mock and synthetic research files are separate and labeled by their own scope; they are not inputs to the real-QNX result tables in [EXPERIMENTS.md](EXPERIMENTS.md).
