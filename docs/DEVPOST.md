# UNBREAKABLE — Devpost submission draft

> Draft for team review. Replace bracketed placeholders only with confirmed information.

## Project name

**UNBREAKABLE**

## Tagline

**Runaway workloads meet measured defenses for timing-sensitive QNX services.**

## Problem

In a real-time system, setting a task to a high priority is not a complete defense against every competing workload. CPU-intensive attackers and other forms of contention can cause a periodic safety loop to wake later than expected. Teams need evidence about what the scheduler actually did under a defined workload—not assumptions based on priority labels alone.

## What it does

UNBREAKABLE instruments a periodic loop on a QNX target and records wake-up lateness while configurable workloads compete for resources. It explores priority scheduling, CPU affinity, sporadic CPU budgets, message-passing priority inheritance, and a heartbeat-driven guardian that manages attacker processes. The retained target log identifies QNX 8.0.0 and two processors at 2,289 MHz each. Person A reports direct `pidin syspage` evidence for a 1 ms QNX system clock increment; this does not establish hardware timer precision. Person A reports QEMU arguments `-smp 2 -m 1G`; actual KVM status was not independently measured.

The host-side runner can configure an experiment over SSH, separate warm-up and attack samples, and save data in a validated output format. A checksummed archive retains the completed REAL QNX four-defense TPE/Random matrix. Source defaults both samplers to seed `1`; recovered shell history supports explicit seed `1` for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified. Its long-run config seed `99999` is a distinct setting. The archive itself does not store shell history. The recovered repository HEAD candidate predates the matrix and does not establish the exact experiment-time working source state.

## How we built it

The target-side C programs use QNX scheduling and IPC APIs alongside POSIX monotonic timing and shared memory. The periodic loop uses absolute monotonic-clock sleeps and records `actual wake time - scheduled wake time`; it measures wake-up lateness, not sensor-to-alert response. The retained matrix includes measured CPU, memory-pressure, and pipe-based flood configurations. Crash injection was disabled in that matrix; another experiment compares QNX channel priority behavior.

The guardian reads a shared-memory heartbeat, detects stalls, and terminates and restarts the process groups of services it launched. Python host tools drive runs through SSH, parse target output, enforce sample-count requirements, and check the `latencies.csv`/`summary.json` contract. Statistical and synthetic tools are kept separate from target measurements.

## Technical architecture

1. The target log reports QNX 8.0.0 and two processors at 2,289 MHz each. Person A reports `pidin syspage` output `#Cpu=2`, `nsec_inc:000f4240`, a 1 ms system clock increment. This does not establish hardware timer precision or wake-up accuracy. Person A reports QEMU arguments `-smp 2 -m 1G`. The recovered QEMU invocation contained no explicit KVM accelerator option. Person A could not read `/dev/kvm`, and actual KVM acceleration status was not independently measured. Therefore, KVM status remains unverified.
2. `safety_loop` wakes periodically and measures wake-up lateness.
3. Attacker processes contend for resources, or the IPC program exercises client/server priority behavior.
4. For guardian runs, the loop updates a POSIX shared-memory heartbeat and the guardian manages its launched attackers.
5. The SSH runner collects output, removes warm-up/tail samples, and saves attack-window samples and run metadata.

This prototype measures wake-up lateness, not sensor-to-alert or full application response latency.

## Key experiments and measured outcomes

All numbers below are **REAL QNX target-log observations**; no physical-hardware result set is present in the repository. Person A reports the QNX system clock increment is 1 ms from direct syspage output; hardware timer precision is not established. QEMU arguments `-smp 2 -m 1G` are Person A-reported, not retained as a launch log. The recovered QEMU invocation contained no explicit KVM accelerator option. Person A could not read `/dev/kvm`, and actual KVM acceleration status was not independently measured. Therefore, KVM status remains unverified:

- With a 3 ms-per-10 ms `SCHED_SPORADIC` budget, the 5 ms deadline was missed in 37/1,200 cycles with 2 hogs, 150/1,200 with 4, and 395/1,200 with 8.
- One historical affinity run recorded mean lateness 1,212.7 µs, p99 1,915.6 µs, maximum 2,722.2 µs, and zero misses in 1,200 cycles. Do not generalize this result beyond its tested setup.
- In the tested QNX IPC scenario, inheritance mode completed 1,200 requests with a 794.8 µs maximum RTT and no request over 100 ms. Fixed-priority mode completed 801 requests, had a 3,992,073.8 µs maximum RTT, and one request over 100 ms.
- In guardian v2's three runs at a 5 ms deadline, baseline misses were 398, 402, and 399 out of 1,200. Guardian runs recorded 19, 14, and 19 misses, respectively. Each guardian run recorded three stall events, two restarts, circuit-open behavior, and 53.6–62.8 ms from last heartbeat before a stall to resumed heartbeat activity. This is not complete application recovery time.
- In the separate 120-second four-defense matrix (12,000 samples each), p99.9 lateness was 119.876 s (`none`), 90.636 s (`sporadic`), 6.972 ms (`affinity`), and 1.729025 ms (`guardian`); miss rates were 99.892%, 99.725%, 0.158%, and 0%. Guardian had zero misses in five fresh 1,200-sample runs and a 3,780 µs validation maximum. Affinity had a fresh-run outlier of 220.3 ms p99.9 and 2.167% misses. Guardian's TPE search also found a 243,459.587 µs (about 243.46 ms) p99.9 trial that did not recur in those finite follow-ups. No optimizer trial failures were recorded; that does not imply zero deadline misses. See [the evidence tables](EXPERIMENTS.md) for optimizer summaries and run-level values.

These observations support a constrained conclusion: **priority alone was not sufficient for every tested workload, while isolation, scheduling budgets, IPC inheritance, and recovery had different trade-offs.** Matrix-selected workloads differed across defenses, so the comparison is not perfectly matched and does not isolate a causal defense effect. The matrix used `crash_at_ms=0`; it did not test crash recovery. The guardian did not prevent every initial miss in earlier runs or guarantee instantaneous recovery. Each result is specific to its experiment and tested configuration; the environment provenance caveat above applies.

## What makes it different

UNBREAKABLE puts measured scheduler behavior beside the defense configuration and preserves raw run artifacts. It distinguishes target measurements from mock optimizer runs and synthetic estimator tests, rather than presenting modeled data as hardware evidence.

## Challenges

- The QNX system clock increment is 1 ms according to Person A's reported syspage output, but hardware timer precision is not established. QEMU arguments are Person A-reported and no launch log is retained. The recovered QEMU invocation contained no explicit KVM accelerator option. Person A could not read `/dev/kvm`, and actual KVM acceleration status was not independently measured. Therefore, KVM status remains unverified. Host scheduling jitter is a possible timing influence, not an isolated or measured cause in the retained evidence.
- A file was captured by `tracelogger`, but parsing failed, so kernel-trace analysis could not be completed.
- The guardian demonstrated process recovery behavior but still allowed initial deadline misses and was limited to managed workloads.
- We had to keep empirical wake-up lateness, mock search outputs, and synthetic statistical validation clearly separated.

## What we learned

Scheduling configuration matters, but it does not remove every source of timing disruption. The observed affinity run was strong in its tested two-processor target, whereas increasing the count of sporadic hogs degraded results; the log does not independently establish that these were virtual CPUs. Priority inheritance helped in the tested IPC inversion scenario, but that is not the same as protection from CPU starvation. A watchdog can recover managed work after a detected stall, but detection and restart take time and do not undo missed deadlines.

## Future improvements

Repeat the searches across independent optimizer seeds, recover Guardian's exact shell command and sampler seed if possible, preserve the experiment-time source revision, add matched-configuration comparisons if causal defense effects are required, measure hardware timer precision if that claim is needed, test broader configurations and physical QNX hardware, complete tail analysis across real measurements, analyze kernel traces after fixing the parser workflow, and test crash injection separately with preserved raw evidence.

## Demo video

**Not recorded.** Add a demo-video link only after an actual recording has been produced and reviewed; no screenshot or video is claimed here.

## Repository

[UNBREAKABLE repository](https://github.com/yetheeswarakumar-a11y/Tail-Hunter)

## Team

Names remain to be confirmed:

- **Person A** — explicitly requested WSL/QNX toolchain checks and validation commands; producing and editing the project demo video.
- **Person B** — repository owner: source integration and implementation decisions, README and documentation, tests and QA, release preparation, and GitHub delivery.
