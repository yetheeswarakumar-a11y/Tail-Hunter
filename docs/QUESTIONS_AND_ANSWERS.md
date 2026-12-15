# UNBREAKABLE — Technical Questions and Answers

## System and measurement

### 1. What problem does UNBREAKABLE address?

It measures how competing workloads affect a periodic safety loop on a QNX target and records observations under several defense configurations.

### 2. What is the latency metric?

Periodic wake-up lateness: actual wake time minus scheduled wake time, measured in microseconds by the safety loop.

### 3. Is this end-to-end response time?

No. It does not include sensing, application processing, alert generation, or delivery.

### 4. How is a deadline miss defined?

For the four-defense matrix, a sample is a miss only when lateness is strictly greater than 5,000 µs. Equality is not a miss.

### 5. Why report p99.9?

It describes the empirical upper tail of the retained sample set. With finite samples it is not a worst-case bound or a guarantee.

### 6. Why are some None and Sporadic measurements so large?

The archived values are microseconds. For example, 119,990,865 µs is about 119.991 seconds. The source data and units were checked; the cause should not be inferred beyond the retained evidence.

### 7. How many samples are in the matrix?

There are 1,200 samples per 12-second optimizer trial and fresh run, and 12,000 samples in each separate 120-second validation.

### 8. What does `none` mean?

It is the matrix configuration without one of the named defenses; it is a comparison condition, not an assurance that every other system setting was absent.

## Defenses and implementation

### 9. What does the Sporadic configuration test?

It applies QNX `SCHED_SPORADIC` to CPU-hog attackers. In a separate experiment, misses increased from 37/1,200 to 150/1,200 to 395/1,200 as competing hogs rose from 2 to 4 to 8. The result is configuration-specific and shows degradation under that test.

### 10. What does the Affinity configuration test?

It pins supported attackers to CPU 1 in the tested QNX configuration. One earlier run recorded mean 1,212.7 µs, p99 1,915.6 µs, maximum 2,722.2 µs, and 0/1,200 misses. This does not establish general CPU isolation or predict behavior on other CPU counts or systems.

### 11. Does affinity always avoid misses?

No. The matrix Affinity validation had 19 misses, and one of five fresh runs had 26/1,200 misses (2.167%) with p99.9 of 220.3 ms.

### 12. What does Guardian do?

The implementation watches a shared-memory heartbeat, detects stalls, and can terminate and restart managed services. It manages only services it launches.

### 13. Did Guardian eliminate deadline misses?

Not universally. In earlier Guardian v2 tests at a 5 ms deadline, runs recorded 19, 14, and 19 misses out of 1,200. The final matrix Guardian validation recorded zero misses in 12,000 samples, but a finite zero-miss observation is not a guarantee.

### 14. What does Guardian recovery downtime represent?

In the earlier v2 runs, the reported 53.6–62.8 ms interval is from the last heartbeat before a stall to resumed heartbeat activity. It is not complete application recovery time.

### 15. Was crash recovery evaluated in the four-defense matrix?

No. All matrix configs used `crash_at_ms = 0`; crash injection was disabled.

### 16. What did the priority-inheritance experiment show?

Only the tested QNX IPC priority-inversion scenario. Inheritance mode completed 1,200 requests with a 794.8 µs maximum RTT and no request over 100 ms; fixed-priority mode completed 801 requests with a 3,992,073.8 µs maximum RTT and one request over 100 ms. This is not a general CPU-starvation guarantee.

### 17. Is the message flood a native QNX message-channel test?

No. The retained helper floods a pipe to a reader process. It is a stand-in, not native QNX message-channel flooding.

### 18. Was adaptive partitioning implemented?

No. The project does not implement or measure QNX adaptive partitioning.

## Evaluation and evidence

### 19. What was the optimizer budget?

One TPE and one Random search per defense, 30 trials each: 240 trials across four defenses. Each trial lasted 12 seconds.

### 20. Does the matrix compare TPE and Random conclusively?

No. There is only one search per optimizer/defense, and sampled workloads differ. The comparisons are descriptive and do not establish optimizer superiority or statistical significance.

### 21. What direction did the search objective use?

The checked-in implementation maximizes `log10(p99.9)`, so it searches for more adverse configurations. Person A reports recovered HEAD `7d0f956ca5516a36c6aef2fff9c970d5484187b9`, dated 2026-12-13, before the matrix. That candidate does not prove the exact working-tree source state used during execution.

### 22. What do the five fresh runs represent?

They are five re-runs of the selected configuration for each defense, not five independent optimizer searches.

### 23. Why call out the Guardian optimizer outlier?

Guardian TPE trial 14 recorded p99.9 of 243,459.587 µs (about 243.46 ms). It was not reproduced in the five selected-configuration fresh runs or the long validation; the evidence does not establish its cause.

### 24. Are the defense workloads matched?

No. Optimizers and defenses sampled different configurations. The matrix compares observed defense-plus-search procedures and does not isolate a causal effect of the defense alone.

### 25. Is the target environment fully verified?

No. The retained target log identifies QNX 8.0.0 and lists two processors at 2,289 MHz each. Person A reports QEMU arguments `-smp 2 -m 1G`. The recovered QEMU invocation contained no explicit KVM accelerator option. Person A could not read `/dev/kvm`, and actual KVM acceleration status was not independently measured. Therefore, KVM status remains unverified. Person A reports the system clock increment is 1 ms from direct `pidin syspage` output; this does not establish hardware timer precision.

### 26. Is the sampler seed known?

Partly. The checked-in source defaults `--seed` to `1` and passes it to both Optuna samplers; recovered shell history supports explicit seed `1` for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified. Its long-run config seed `99999` is a separate setting, not proof of the sampler seed. The archive itself does not preserve shell history.

### 27. What matrix command was recovered?

Person A reports the common invocation settings: `python3 host/defense_matrix.py`, 30 trials, 12-second duration, five fresh re-runs, 120-second validation, 5,000 µs deadline, and output path `results/real/matrix_20261215_full`, run separately per defense. The checked-in source defaults the sampler seed to `1`; recovered shell history supports explicit seed `1` for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified; do not treat a placeholder defense name as a recovered literal command. Guardian's archived long-run config records seed `99999`.

### 28. Are REAL, MOCK, and SYNTHETIC results combined?

No. REAL QNX target observations, MOCK experiments, and SYNTHETIC generated-data studies are separate evidence categories and must not be pooled.

### 29. Did kernel tracing produce analyzed results?

No. A trace artifact was created, but the recorded traceparser operation failed; no successful kernel-trace analysis is claimed.

### 30. Does the project guarantee hard-real-time behavior or certification?

No. The project reports finite empirical observations and claims neither a hard-real-time guarantee nor safety certification.

### 31. Do zero optimizer failures mean zero deadline misses?

No. All 240 optimizer trials are recorded as valid with no trial error files, but the long validations include many deadline misses. Trial execution success and timing-deadline compliance are different measures.

### 32. What should be improved next?

Preserve the reported `pidin syspage` output if an auditable artifact is needed, establish hardware timer precision only if that claim is required, recover Guardian's exact shell command and sampler seed if possible, preserve the experiment-time source state, repeat searches across independent seeds, use matched workloads where causal comparison is needed, and test crash recovery separately.

### 33. What does `nsec_inc:000f4240` mean?

Person A reports this value from `pidin syspage`. Interpreted as hexadecimal `0x000F4240`, it equals 1,000,000 ns, so the QNX system clock increment is 1 ms.

### 34. Does a 1 ms system clock increment prove 1 ms hardware timer precision?

No. It establishes the reported QNX system clock increment only. It does not measure hardware timer precision, actual wake-up accuracy, scheduling determinism, or a hard-real-time guarantee.

### 35. Why is Guardian's long-run seed `99999` not the optimizer seed?

The archived `guardian/long/cfg.json` records `99999` for the separate long validation configuration. The optimizer samplers are seeded from the CLI `args.seed`, whose source default is `1`; recovered evidence supports explicit seed `1` for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified.
