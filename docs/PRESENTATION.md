# UNBREAKABLE — Presentation Storyboard

This storyboard is grounded in the retained project documentation and evidence. It is not a claim of hard-real-time performance or certification.

## Slide 1 — The problem

**Runaway workloads can disrupt timing-sensitive services.**

- High priority alone does not ensure every periodic wake-up meets its deadline.
- The project measures scheduler outcomes under defined competing workloads.
- The goal is to compare practical defense configurations using retained evidence.

**Speaker note:** Frame this as an empirical QNX timing study, not a safety certification.

## Slide 2 — What is measured

- The safety loop sleeps to absolute `CLOCK_MONOTONIC` deadlines.
- Each sample is `actual wake time - scheduled wake time`, in microseconds.
- A miss is strictly `lateness > 5,000 µs` in the four-defense matrix.
- This is periodic wake-up lateness—not sensor-to-alert or end-to-end response time.

**Speaker note:** The 120-second validation contains 12,000 wake-up samples.

## Slide 3 — System architecture

1. QNX safety loop records wake-up lateness and publishes a heartbeat.
2. Workload helpers create CPU, pipe-traffic, and memory pressure.
3. Optional defense configuration changes scheduling, affinity, or supervision.
4. The host runner collects attack-window samples and JSON summaries.
5. Archived CSV/configuration evidence is recalculated separately from MOCK and SYNTHETIC studies.

**Speaker note:** The pipe-based flood is a stand-in; it is not native QNX message-channel flooding.

## Slide 4 — Four defense configurations

| Configuration | What was enabled |
| --- | --- |
| `none` | No matrix defense |
| `sporadic` | Sporadic scheduling for CPU-hog attackers |
| `affinity` | CPU affinity for supported attackers in the tested configuration |
| `guardian` | Heartbeat guardian configuration |

**Speaker note:** Affinity and scheduling evidence is configuration-specific. The matrix set `crash_at_ms = 0`, so it did not test crash/restart recovery.

## Slide 5 — Evaluation design

- Four defenses; one TPE and one Random search per defense.
- 30 trials per optimizer/defense: 240 total optimizer trials.
- 12-second trials; five 12-second re-runs of the selected configuration per defense.
- One separate 120-second validation per defense.
- Deadline: 5,000 µs; 1,200 samples per trial/fresh run and 12,000 per long validation.
- `crash_at_ms = 0` throughout.
- All four matrix evidence sets are complete; no optimizer trial failures were recorded.

**Speaker note:** The five fresh runs are configuration re-runs, not five repeated optimizer searches. Zero optimizer trial failures does not mean zero deadline misses.

## Slide 6 — Long-validation results

**REAL QNX target observations; all values are wake-up lateness in microseconds.**

| Defense | Median | p99 | p99.9 | Maximum | Misses / 12,000 |
| --- | ---: | ---: | ---: | ---: | ---: |
| none | 60,026,551.5 | 118,796,538.0 | 119,876,181.0 | 119,990,865 | 11,987 |
| sporadic | 45,477,768.0 | 89,556,769.0 | 90,636,065.0 | 90,755,918 | 11,967 |
| affinity | 747.0 | 1,623.1 | 6,972.1 | 14,801 | 19 |
| guardian | 846.0 | 1,273.0 | 1,729.025 | 3,780 | 0 |

**Speaker note:** None and Sporadic values are microseconds; their maximums are about 119.991 s and 90.756 s, respectively. Zero observed misses is not a guarantee.

## Slide 7 — Repeats and optimizer observations

- Guardian had zero observed misses in all five fresh runs and in its separate long validation.
- Affinity varied; one fresh run had p99.9 `220,300.8 µs` (220.3 ms) and 26/1,200 misses (2.167%).
- TPE found the highest p99.9 in the None and Guardian searches; Random did so in Sporadic and Affinity.
- Guardian TPE trial 14 had p99.9 `243,459.587 µs` (about 243.46 ms), not reproduced in the selected-configuration fresh runs or validation.

**Speaker note:** There was one search per optimizer/defense, sampled workloads differed, and the archive does not establish statistical significance or the cause of the Guardian outlier.

## Slide 8 — Other retained QNX observations

- In the separate sporadic experiment, misses rose from 37/1,200 to 150/1,200 to 395/1,200 as competing hogs increased from 2 to 4 to 8.
- One historical affinity run recorded mean 1,212.7 µs, p99 1,915.6 µs, maximum 2,722.2 µs, and 0/1,200 misses.
- In the tested IPC priority-inversion scenario, inheritance mode completed 1,200 requests with 794.8 µs maximum RTT; fixed-priority mode completed 801 with 3,992,073.8 µs maximum RTT and one request over 100 ms.
- Earlier Guardian v2 runs reduced misses but did not eliminate them; measured heartbeat recovery downtime was 53.6–62.8 ms.

**Speaker note:** These are separate experiments with their own settings. Priority inheritance only demonstrates the tested IPC scenario; Guardian v2 results are not the four-defense matrix.

## Slide 9 — Evidence and limitations

- The archive checksum is verified; raw matrix samples and per-run configurations are retained in the archive.
- A separate target log identifies QNX 8.0.0 and two processors at 2,289 MHz each.
- Person A reports `pidin syspage` output `#Cpu=2`, `nsec_inc:000f4240`, a 1 ms QNX system clock increment. This does not establish hardware timer precision or wake-up accuracy.
- Person A reports QEMU arguments `-smp 2 -m 1G`. The recovered QEMU invocation contained no explicit KVM accelerator option. Person A could not read `/dev/kvm`, and actual KVM acceleration status was not independently measured. Therefore, KVM status remains unverified.
- The source defaults the optimizer seed to `1`; recovered shell history supports explicit seed `1` for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified; its long-run config seed `99999` is distinct from the sampler seed.
- Candidate HEAD `7d0f956ca5516a36c6aef2fff9c970d5484187b9` predates the matrix; exact experiment-time source state is not established.
- Adaptive partitioning was not implemented; trace parsing failed.
- No physical-QNX result set, hard-real-time guarantee, or certification is claimed.

## Slide 10 — Conclusion and future work

The retained observations show substantial differences among these selected configurations. They do not isolate a causal defense effect because optimizer workloads differed. Guardian had the lowest p99.9 and maximum in the long validation and no observed misses in its finite follow-ups, while Affinity showed a large fresh-run outlier; neither establishes universal behavior.

**Future work:** preserve exact run provenance, repeat searches across independent seeds, compare matched workloads where causal attribution is needed, verify the environment, and test crash recovery separately.

## Evidence references

- [Experiments and raw-evidence references](EXPERIMENTS.md)
- [Evaluation methodology and full matrix tables](EVALUATION_PLAN.md)
- [Limitations](LIMITATIONS.md)
- [Consolidated REAL, MOCK, and SYNTHETIC results](FINAL_RESULTS.md)
