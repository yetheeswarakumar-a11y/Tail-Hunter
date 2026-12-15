# UNBREAKABLE — QNX Runaway Defenses

**Measure how competing workloads disrupt a periodic safety loop, then test practical defenses on a QNX target.**

UNBREAKABLE is an experimental timing-evidence toolkit. It pairs a small QNX periodic loop and workload attackers with host-side orchestration, output-contract checks, and separate statistical research. Its QNX target measurements are empirical observations, not hardware guarantees or safety certification. Person A reports direct system-page evidence of a 1 ms QNX system clock increment; this does not establish hardware timer precision or wake-up accuracy. The reported QEMU configuration is two virtual CPUs and 1 GB of guest memory; actual KVM status was not independently measured.

## The problem

Runaway or competing workloads can disrupt timing-sensitive services even when priority scheduling is used. A periodic task can still wake late under CPU contention, and a priority setting alone does not ensure every configured deadline is met.

## What we built

The target programs measure periodic wake-up lateness and include controlled CPU, memory, pipe-traffic, and process-crash workloads. Retained target evidence covers CPU contention, sporadic scheduling, affinity, QNX IPC priority behavior, guardian runs, and matrix trials with CPU, flood, and memory workloads. Crash injection was disabled in the four-defense matrix. Host tools can run experiments over SSH, extract attack-window samples, and check the output contract. The separate adversary study is MOCK; the four-defense matrix is retained as REAL QNX evidence and reported separately.

### Capabilities

- The target log identifies QNX 8.0.0 and lists two processors at 2,289 MHz each. Person A reports `pidin syspage` with `#Cpu=2` and `nsec_inc:000f4240`, a 1 ms system clock increment. Person A reports QEMU arguments `-smp 2 -m 1G`; actual KVM status is not independently measured.
- Periodic safety-loop lateness measurement using absolute monotonic-clock sleeps.
- CPU, sporadic-CPU, pipe-based message-flood, memory-pressure, and delayed-process-signal helpers. The matrix includes measured CPU, pipe-flood, and memory-pressure configurations; crash injection was disabled.
- QNX IPC priority-inheritance comparison.
- CPU-affinity isolation and `SCHED_SPORADIC` CPU-budget experiments.
- Shared-memory heartbeat watchdog and guardian-managed attacker termination/restart.
- SSH-based experiment runner, attack-window sample output, and a standalone output-contract validator.
- Completed REAL QNX four-defense matrix: 30 TPE and 30 Random trials per defense, five selected-configuration re-runs, and one 120-second validation per defense. No optimizer trial failures were recorded; this is distinct from deadline misses. See [Evaluation Plan](docs/EVALUATION_PLAN.md) and [Experiments](docs/EXPERIMENTS.md).
- TPE/random search implementation and separate MOCK adversary research; MOCK and SYNTHETIC findings are not QNX measurements.
- Separate EVT/statistical research. The current EVT estimator has **not** been validated on real-QNX measurements.

> **Scope:** The measured latency is periodic wake-up lateness, not sensor-to-alert or full application response latency. This project does not implement QNX adaptive partitioning, provide hard real-time guarantees, or claim safety certification. A kernel trace file is present, but its parsing failed.

## Architecture

The target loop records the difference between its scheduled wake time and the time it actually wakes. Attackers create configurable contention. The guardian watches the loop's heartbeat and manages only the services it launches. Host scripts configure and launch a run, parse its output, discard warm-up/tail windows, and save attack samples.

See [Architecture](docs/ARCHITECTURE.md) for component and data-flow details, [Experiments](docs/EXPERIMENTS.md) for measured outcomes and their evidence, [Limitations](docs/LIMITATIONS.md) for scope and caveats, and the [Evidence Audit](docs/AUDIT_REPORT.md) for provenance and verification status.

For evaluation methodology and delivery materials, see the [Evaluation Plan](docs/EVALUATION_PLAN.md), [Presentation](docs/PRESENTATION.md), [Demo Script](docs/DEMO_SCRIPT.md), [Questions and Answers](docs/QUESTIONS_AND_ANSWERS.md), and [Final Results](docs/FINAL_RESULTS.md).

## Repository map

| Path | Contents |
| --- | --- |
| [qnx_gate/](qnx_gate/) | QNX loop, workload programs, IPC test, guardian, and experiment scripts |
| [host/](host/) | SSH runner, contract validator, statistical analysis, and search tools |
| [interface/](interface/) | Example JSON workload configuration |
| [results/real/](results/real/) | QNX target logs, measured CSVs, summaries, trace artifact, and the checksummed four-defense matrix backup; the 1 ms system clock increment is Person A-reported, while KVM status and hardware timer precision are not independently measured |
| [results/adversary_summary.md](results/adversary_summary.md) | **MOCK** adversary-search study; not QNX measurements |
| [results/synthetic_summary.md](results/synthetic_summary.md) | **SYNTHETIC** EVT validation; not QNX measurements |
| [results/mock_extrapolation.md](results/mock_extrapolation.md) | **MOCK** extrapolation study; not QNX measurements |
| [linux_baseline/](linux_baseline/) | POSIX baseline source; not built or measured as part of these results |
| [tests/](tests/) | Host analysis and contract tests, plus a compiler-optional C CLI-parser test |
| [docs/DEVPOST.md](docs/DEVPOST.md) | Competition submission draft |
| [docs/AUDIT_REPORT.md](docs/AUDIT_REPORT.md) | Evidence audit and pending provenance items |
| [docs/EVALUATION_PLAN.md](docs/EVALUATION_PLAN.md) | Verified matrix protocol, results, and interpretation rules |
| [docs/PRESENTATION.md](docs/PRESENTATION.md) | Presentation storyboard and evidence-based speaker notes |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | Offline evidence walkthrough; no live QNX run |
| [docs/QUESTIONS_AND_ANSWERS.md](docs/QUESTIONS_AND_ANSWERS.md) | Technical evaluation preparation |
| [docs/FINAL_RESULTS.md](docs/FINAL_RESULTS.md) | Consolidated REAL, MOCK, and SYNTHETIC findings |
| [LICENSE](LICENSE) | MIT License |

## Environment and setup

The retained target log identifies QNX 8.0.0 and lists two processors at 2,289 MHz each (approximately 2,290 MHz). Person A reports `pidin syspage` evidence with `#Cpu=2` and `nsec_inc:000f4240`; interpreted as hexadecimal `0x000F4240`, this is a 1,000,000 ns (1 ms) QNX system clock increment. This is reported direct system-page evidence, not an independent measurement by Person B. It does not establish hardware timer precision, wake-up accuracy, scheduling determinism, or a hard-real-time guarantee. Person A reports QEMU arguments `-smp 2 -m 1G`, specifying two virtual CPUs and 1 GB of guest memory. The recovered QEMU invocation contained no explicit KVM accelerator option. Person A could not read `/dev/kvm`, and actual KVM acceleration status was not independently measured. Therefore, KVM status remains unverified. These launch details are reported from Person A's investigation, not retained as a launch log. To reproduce target-side runs, you need a QNX SDP/QCC toolchain, a separately provisioned QNX image/VM, SSH access to the guest (the checked-in script expects `root@localhost:2222`), and a Linux/WSL shell for the QNX scripts. Host analysis requires Python and the packages in [requirements.txt](requirements.txt).

On Windows, create/activate a Python environment and install host dependencies:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q -p no:cacheprovider tests
```

These commands run host-side tests only; they do not build or measure QNX.

## Build and run

The checked-in target experiment script is intended for the QNX development environment and uses `~/qnx800/qnxsdp-env.sh` and `qcc -Vgcc_ntox86_64`. From the repository root in WSL/Linux, with the QNX guest running and SSH available:

```sh
bash qnx_gate/run_tonight.sh
```

This script builds selected programs, transfers them to the guest, runs the IPC, sporadic-budget, and affinity experiments, and writes under `results/real/core/`. **It reuses fixed output paths** (and normalizes shell-script line endings in `qnx_gate/`); do not run it over evidence you need to preserve without first backing up those paths. It does not build every attacker program. In particular, a parameterized run using message flooding or memory pressure requires those executables to be built and transferred. The host runner invokes `crash_after` only when a message-flood or memory-pressure target is also configured; a CPU-hogs-only crash setting has no target.

For a parameterized SSH run, build and transfer all required QNX executables to a directory on the guest first. Then, from the host-side Python environment in WSL/Linux, run (the example config uses a 30-second attack window):

```sh
python3 host/run_qnx.py interface/example_config.json results/real/manual_run \
  --host localhost --port 2222 --user root --remote-dir /tmp/unbreakable \
  --safety-prio 50 --deadline-us 5000
```

The destination must be new or disposable: the runner writes `latencies.csv` and `summary.json` there. The remote directory must already exist and contain the required target executables. Each SSH invocation creates an exclusive, run-specific child workspace and uses a unique `/dev/shmem/ub_<run-id>` heartbeat name; intermediate files and cleanup are scoped to that invocation. A shell exit/signal trap attempts to remove its workspace and heartbeat, but abrupt connection loss or uncatchable termination may prevent cleanup. The runner requires at least 1,000 attack-window samples and rejects attacker warnings by default. `--defense` accepts `none`, `sporadic`, `affinity`, or `guardian`; see `python3 host/run_qnx.py --help` for all options. `--local DIR` is a runner/testing mode, not a QNX measurement. To check a saved contract output, run:

```sh
python3 host/check_contract.py results/real/manual_run/latencies.csv results/real/manual_run/summary.json
```

The checksummed four-defense REAL QNX matrix is summarized in [Experiments](docs/EXPERIMENTS.md). Person A reports the common invocation settings below, run separately per defense. This is a shell-ready example for a new `none` run, not the recovered literal historical command; use a new output directory and replace `none` with the requested defense. Sampler seed `1` is supported by recovered evidence only for `none`, `sporadic`, and `affinity`:

```sh
python3 host/defense_matrix.py --defense none \
  --trials 30 --duration 12 --fresh 5 --long-duration 120 \
  --deadline-us 5000 --seed 1 --out results/real/matrix_reproduction
```

The checked-in source seeds both Optuna samplers from `args.seed` and defaults `--seed` to `1`; recovered shell history supports explicit seed `1` for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified. Its archived long-run `cfg.json` records seed `99999`, which is the long-run configuration seed, not the optimizer sampler seed. This is historical provenance—do not rerun against the existing output path. The recovered repository HEAD candidate is `7d0f956ca5516a36c6aef2fff9c970d5484187b9` (2026-12-13 16:54:04 +0000, “Add guardian demo rerun x3 with fixed guardian and 5000 us deadline”). It predates the matrix; the exact experiment-time working source state is not established.

## Results at a glance

Values below are **REAL QNX target observations** from retained logs and the matrix backup archive. No physical-hardware result set is present in the repository. The retained log identifies QNX 8.0.0 and two processors at 2,289 MHz each; Person A reports the system clock increment is 1 ms from `pidin syspage`. Hardware timer precision is not established. Person A reports QEMU arguments `-smp 2 -m 1G`; actual KVM status is not independently measured. The two Guardian folders use different deadlines and are reported separately.

- Under a 5 ms deadline, the 1,200-cycle `SCHED_SPORADIC` runs missed 37/1,200 deadlines with 2 hogs, 150/1,200 with 4, and 395/1,200 with 8.
- In one historical affinity run, mean lateness was 1,212.7 µs, p99 was 1,915.6 µs, maximum was 2,722.2 µs, and there were 0/1,200 misses. This single result is configuration-specific.
- With priority inheritance enabled in the tested IPC scenario, 1,200 requests completed with 794.8 µs maximum RTT and no request over 100 ms. Fixed-priority mode completed 801 requests, with a 3,992,073.8 µs maximum RTT and one request over 100 ms.
- Guardian v2's three baseline runs recorded 398, 402, and 399 misses at a 5 ms deadline; its separate three guardian runs recorded 19, 14, and 19 misses. Each guardian run recorded three stalls, two restarts, circuit-open behavior, and heartbeat recovery downtime between 53.6 and 62.8 ms. Downtime is measured from the last heartbeat before the stall to resumed heartbeat activity, not full application recovery.
- The separate four-defense matrix's 120-second validations (12,000 samples each) recorded p99.9 lateness of 119.876 s for `none`, 90.636 s for `sporadic`, 6.972 ms for `affinity`, and 1,729.025 µs for `guardian`; deadline-miss rates were 99.892%, 99.725%, 0.158%, and 0%, respectively. Guardian also had zero misses in five 1,200-sample fresh re-runs, while Affinity had a 220.3 ms p99.9 / 2.167% miss-rate outlier in one fresh run. The matrix recorded no optimizer trial failures, but that does not mean zero deadline misses. These are configuration-specific observations: sampled workloads differed, and the matrix used `crash_at_ms=0`, so crash recovery was not tested.

Full run-by-run figures, archive references, methodology, and caveats are in [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md) and [docs/EVALUATION_PLAN.md](docs/EVALUATION_PLAN.md). Statistical research remains separate: the adversary summary is **MOCK**, the EVT validation is **SYNTHETIC**, and the extrapolation study is **MOCK**. None should be merged with or described as real-QNX results.

## Limitations

Person A reports a 1 ms QNX system clock increment, but this does not establish hardware timer precision or wake-up accuracy. The recovered QEMU invocation contained no explicit KVM accelerator option. Person A could not read `/dev/kvm`, and actual KVM acceleration status was not independently measured. Therefore, KVM status remains unverified. The observed value is wake-up lateness, not end-to-end response latency. Matrix comparisons use different sampled configurations, have one search per optimizer/defense, and do not test crash recovery. Guardian's zero observed misses in the fresh runs and validation do not guarantee future performance; its optimizer search also had a much larger p99.9 outlier. No successful kernel-trace analysis or adaptive-partitioning implementation is claimed. This is research/prototyping work, not a certified product or a source of hard real-time guarantees. See [Limitations](docs/LIMITATIONS.md).

## Team contributions

Names remain to be confirmed. Current responsibilities:

- **Person A** — explicitly requested WSL/QNX toolchain checks and validation commands; producing and editing the project demo video.
- **Person B** — repository owner: source integration and implementation decisions, README and documentation, tests and QA, release preparation, and GitHub delivery.

## License

Distributed under the [MIT License](LICENSE).
