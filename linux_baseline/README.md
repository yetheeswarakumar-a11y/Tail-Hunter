# Linux Baseline Safety Loop

Simplified POSIX/Linux baseline implementing the same JSON config and CSV/JSON output contract as the QNX 8.0 target (`sensor -> safety -> alert` over `pipe()`, `CLOCK_MONOTONIC`, `SCHED_FIFO`, plus fault injectors and `SIGKILL` supervisor restart).

> **Status**: Source written and ready to build; **not yet compiled or executed** on this Windows host (no WSL/Linux guest or GCC toolchain installed locally). Do not compare until built and run inside the tuned Linux QEMU guest with identical VM settings to QNX.

## Build & Run (inside Linux guest)

```bash
cd linux_baseline
make
sudo ./safety_loop --cfg ../interface/example_config.json --out ../results/linux_run
```

(`sudo` or `CAP_SYS_NICE` is needed for `SCHED_FIFO`; without it the binary warns and falls back to `SCHED_OTHER`.)

## Host Integration (from Windows host via `run_real`)

Once SSH or shared-folder invocation is wired up with Person A, the same host scripts (`host/adversary.py --mode real --cmd ...`, `host/report.py`) run unchanged against `linux_baseline` output (`latencies.csv` and `summary.json`).
