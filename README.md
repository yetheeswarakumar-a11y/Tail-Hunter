# TailHunter

> *We don't just show that a safety function works. We show how hard we hunted for its worst case, and what we found.*

**TailHunter** (MIT-licensed, see [LICENSE](LICENSE)) is an open-source timing-evidence toolkit for **QNX 8.0** (targeting QEMU x86_64, with a POSIX/Linux baseline for comparison). Rather than validating a safety-critical task with a few hand-picked failure tests and average/percentile latencies, TailHunter hunts for worst-case tail delays under adversarial contention, quantifies deadline-miss risk with Extreme Value Theory (EVT) and explicit assumption diagnostics, and measures supervisor recovery time under fault injection.

An illustrative use case is a low-cost road-safety monitoring unit; the same framework applies to medical monitors, robotics, and other deadline-driven embedded loops.

> **Current Data Status (Honest Summary):**
> - **Real QNX 8.0 QEMU measurements** are committed under `results/real/` (`idle.txt`, `hogs.txt`, `hogs_rt.txt`, and `probe_two_loop/`), plus a single clean QNX guardian watchdog run reported from the VM console and summarized in [results/timing_evidence_report.pdf](results/timing_evidence_report.pdf) ([Markdown version](results/timing_evidence_report.md)).
> - **Host statistical validation & search artifacts** (`results/synthetic_summary.md`, `results/adversary_summary.md`, `results/mock_extrapolation.md`, `results/timing_evidence_mock.pdf`) are **SYNTHETIC** or **MOCK** runs used to validate the EVT estimator, Optuna adversary, and report pipeline. They are never presented as real QNX timing evidence.
> - **Pending items:** Optuna `--mode real` search on QNX, compiled/executed `linux_baseline/` runs in a Linux QEMU guest, end-to-end QNX `MsgSend` pipeline (`qnx_target/`), QNX `aps`, and `tracelogger` kernel tracing are not yet collected.

---

## Architecture (Four Parts)

1. **Safety Task (`qnx_gate/safety_loop.c`)**: Periodic real-time loop (`clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, ...)`), recording wake-up lateness against a deadline and optionally writing a 16-byte POSIX shared-memory heartbeat (`qnx_gate/hb.h`).
2. **AI-Guided Adversary (`host/adversary.py`)**: Optuna search (`TPESampler`, `CmaEsSampler`, `RandomSampler`) over CPU hogs, hog priority, message-flood rate, and memory pressure to maximize `p99.9` tail latency, paired with fresh-seed winner's-curse validation and a real-mode runtime budget guard.
3. **Statistical Timing Report (`host/evt.py`, `host/synthetic.py`, `host/qnx_evidence_report.py`, `host/report.py`)**: Peaks-over-Threshold (POT) Generalized Pareto Distribution (GPD) tail extrapolation with block-bootstrap confidence intervals, four explicit assumption diagnostics (threshold stability, GPD QQ, ACF/extremal-index independence, data sufficiency), 9-regime known-truth synthetic validation, and a one-page timing evidence report.
4. **Guardian Supervisor & Recovery (`qnx_gate/guardian.c`)**: High-priority watchdog monitoring the shared-memory heartbeat, killing stalled/faulting managed process groups (`SIGKILL`), restarting services with exponential backoff and a circuit breaker, and reporting stall detection and recovery times as JSON.

---

## Related Work and Scope of Novelty

TailHunter builds directly on two established research lines:
- **Adversarial / search-based timing stress testing**: Lionel C. Briand, Yvan Labiche, and Marwa Shousha (*"Stress Testing Real-Time Systems with Genetic Algorithms"*, GECCO '05, ACM, pp. 1021–1028, 2005, DOI `10.1145/1068009.1068184`) demonstrated using genetic algorithms to automatically search for arrival patterns and workloads that expose missed real-time deadlines.
- **EVT-based probabilistic timing analysis (MBPTA)**: Francisco J. Cazorla et al. (*"PROARTIS: Probabilistically Analysable Real-Time Systems"*, *ACM Transactions on Embedded Computing Systems (TECS)*, Vol. 12, Issue 2s, Article 94, pp. 94:1–94:26, May 2013, DOI `10.1145/2465787.2465796`) and researchers at the Software Engineering Institute (Jeffery P. Hansen, Scott A. Hissam, and Gabriel A. Moreno, *"Statistical-Based WCET Estimation and Validation"*, *WCET'09*, OASIcs Vol. 10, 2009, DOI `10.4230/OASIcs.WCET.2009.2291`) established measurement-based probabilistic worst-case execution time (pWCET) estimation using Extreme Value Theory and examined assumptions required for valid tail extrapolation.

**Scope of novelty:** As far as we found, no open-source tool combines OS-level adversarial interference search, Extreme Value Theory with explicit assumption diagnostics and synthetic calibration on the worst cases found, and watchdog supervisor recovery timing on QNX 8.0.

---

## Repository Layout and Source Files

### QNX Target & Fault Injectors (`qnx_gate/`)

| File | Purpose |
| --- | --- |
| [qnx_gate/safety_loop.c](qnx_gate/safety_loop.c) | Periodic safety task (`-p` period ms, `-d` duration s, `-l` deadline µs, `-r` `SCHED_FIFO` prio, `-o` CSV, `-H` shm heartbeat); records wake-up lateness |
| [qnx_gate/hb.h](qnx_gate/hb.h) | 16-byte POSIX shared-memory heartbeat (`last_ns`, `count` via `shm_open` + `mmap`) shared between `safety_loop` and `guardian` |
| [qnx_gate/guardian.c](qnx_gate/guardian.c) | Watchdog supervisor (`-d` duration s, `-n` shm name, `-t` stall threshold ms, `-i` poll ms, `-w` warmup s, `-r` `SCHED_FIFO` prio, `-S` service `SCHED_RR` prio, `-B` backoff ms, `-M` max restarts, `-o` JSON, `-x` cmd) |
| [qnx_gate/guardian_demo.sh](qnx_gate/guardian_demo.sh) | Reproducible demo script (`sh guardian_demo.sh with\|without`): 12 s `safety_loop` at `SCHED_FIFO 50` stressed by 4 s of prio-60 hogs, with or without prio-90 `guardian` |
| [qnx_gate/cpu_hog.c](qnx_gate/cpu_hog.c) | Multi-process CPU contention (`-n` processes, `-d` duration s, `-p` `SCHED_RR` priority) |
| [qnx_gate/msg_flood.c](qnx_gate/msg_flood.c) | Portable `pipe()` message-flood stand-in for native QNX `MsgSend` (`-r` msgs/s, `-d` duration s, `-z` bytes) |
| [qnx_gate/mem_pressure.c](qnx_gate/mem_pressure.c) | Page-strided memory allocation/touch stress (`-m` MB, `-d` duration s) |
| [qnx_gate/crash_after.c](qnx_gate/crash_after.c) | Timed signal injector (`-p` pid, `-t` delay ms, `-s` signal) |

*(Note: internal C identifiers such as `UB_HB_H`, `struct ub_hb`, and `/ub_demo` in `qnx_gate/` come from the project's earlier working name and are retained so existing target scripts and binaries match.)*

### Host Analysis, Runner & Baseline

| File / Directory | Purpose |
| --- | --- |
| [host/runner.py](host/runner.py) | `run_mock`, `run_mock_adversarial`, and parameterized `run_real(cfg, cmd_template)` dispatcher |
| [host/run_qnx.py](host/run_qnx.py) | SSH/local target runner executing `safety_loop` + fault injectors and writing contract-format `latencies.csv` + `summary.json` |
| [host/check_contract.py](host/check_contract.py) | Validates `latencies.csv` (positive integer µs, no header, >= 1000 rows, non-sorted time order) and `summary.json` (`CONTRACT OK`) |
| [host/evt.py](host/evt.py) | POT GPD fitting (`fit_pot`), `p_miss`, `block_bootstrap_ci`, and diagnostics (`threshold_stability`, `mean_residual_life`, `independence_diagnostics`, `gpd_qq`, `check_sufficiency`, `run_diagnostics`) |
| [host/synthetic.py](host/synthetic.py) | Known-truth synthetic validation suite across 9 regimes (`results/synthetic_summary.md`) |
| [host/adversary.py](host/adversary.py) | Optuna adversary search with `--plan real`, wall-time budget guard, and fresh-seed winner's-curse EVT evaluation |
| [host/mock_extrapolation.py](host/mock_extrapolation.py) | 20M-sample MOCK ground-truth extrapolation check at `p_miss ~ 1e-5` (`results/mock_extrapolation.md`) |
| [host/qnx_evidence_report.py](host/qnx_evidence_report.py) | Generates the one-page real QNX report ([results/timing_evidence_report.pdf](results/timing_evidence_report.pdf) and [results/timing_evidence_report.md](results/timing_evidence_report.md)) from `results/real/` |
| [host/report.py](host/report.py) | Single-run one-page PDF report generator (`results/timing_evidence_mock.pdf`, titled/footered `MOCK` for mock inputs) |
| [host/smoke_test.py](host/smoke_test.py) | Quick end-to-end smoke check on `run_mock` |
| [interface/example_config.json](interface/example_config.json) | Example JSON config matching the host/target interface contract |
| [linux_baseline/](linux_baseline/README.md) | C11 POSIX `sensor -> safety -> alert` `pipe()` baseline (`safety_loop.c`, `Makefile`; source ready, not yet built/run on a Linux guest) |
| [qnx_target/](qnx_target/.gitkeep) | Placeholder for a future native QNX `MsgSend` pipeline |
| [tests/](tests/test_evt.py) | Automated `pytest` suite (`test_evt.py`, `test_adversary.py`, `test_contract.py`, `fake_runner.py`) |

---

## Host Quickstart (Windows PowerShell 5.1)

Create and activate a virtual environment, install dependencies from [requirements.txt](requirements.txt), verify the test suite, and regenerate the one-page QNX evidence report from `results/real/`:

```powershell
python -m venv .venv
# If PowerShell blocks Activate.ps1, run once in the current shell:
# Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

pytest -v -p no:cacheprovider tests
python host\smoke_test.py
python host\check_contract.py results\real\hp10_run1\latencies.csv results\real\hp10_run1\summary.json
python host\qnx_evidence_report.py
```

Additional host validation & mock-pipeline commands (run `host\adversary.py --quick` before `host\report.py` so `results\adversary_worst_fresh.csv` exists; note that `--quick` overwrites `results\synthetic_summary.md` and `results\adversary_summary.md` locally):

```powershell
python host\synthetic.py --quick
python host\adversary.py --quick
python host\report.py
```

*(Note: if `python` is not on `PATH` on Windows, replace `python` with the full Python path when creating `.venv` and invoke `.\.venv\Scripts\python.exe` directly. On Linux/WSL, replace `.venv\Scripts\Activate.ps1` with `source .venv/bin/activate` and use `/` path separators.)*

---

## Running TailHunter on QNX 8.0 (QEMU on Windows + WSL2)

This section documents the verified QNX 8.0 setup and execution flow.

### Environment

| Item | Value |
| --- | --- |
| Host | Windows with WSL2, Ubuntu 24.04 |
| QNX | QNX SDP 8.0, free non-commercial license |
| Installer | QNX Software Center 2.0.4 (Linux host build, run inside WSL) |
| Target | QNX 8.0 x86_64 image built with `mkqnximage`, run in QEMU |
| CPU emulation | Software emulation (no KVM), 2 virtual cores, 1 GB RAM |
| Compiler target | `qcc -Vgcc_ntox86_64` |

Because QEMU emulates the CPU in software, absolute timings are not real-time hardware numbers. All results in this project are **relative comparisons under identical VM settings**.

### Prerequisites

- About 10 GB of free disk space and 8 GB of RAM
- A stable internet connection (the SDP download is several GB)
- A free myQNX account

### One-Time QNX + QEMU Setup (WSL2 Ubuntu 24.04)

**1. License.** Create a myQNX account, open <https://qnx.com/getqnx>, accept the non-commercial license terms, and make sure the license shows as **accepted and deployed** in your myQNX License Manager.

**2. WSL2 and Ubuntu.** In an administrator PowerShell:

```powershell
wsl --install -d Ubuntu-24.04
```

Reboot if asked, create a Linux username and password, then in the Ubuntu terminal (work under `~`, not `/mnt/c`):

```bash
sudo apt update && sudo apt upgrade -y
cd ~
echo $DISPLAY                    # expect :0 (needed for the QNX installer window)
grep VERSION_ID /etc/os-release  # expect 24.04
```

**3. QNX Software Center and SDP 8.0.**

1. From qnx.com, download the **QNX Software Center for Linux hosts** (a `.run` file) to your Windows Downloads folder.
2. In Ubuntu, copy and run it (do not use `sudo`):

```bash
cp /mnt/c/Users/<WindowsUser>/Downloads/qnx-setup-*-linux.run ~/
chmod +x ~/qnx-setup-*-linux.run
~/qnx-setup-*-linux.run
```

3. Accept the license and keep the default install path (`~/qnx/qnxsoftwarecenter/qnxsoftwarecenter` to launch later).
4. Sign in, click **Add Installation...**, and set the install folder to `~/qnx800` (full `/home/<linux-user>/qnx800` path).
5. Click **Manage License Keys**, select your key, and **Activate** it.
6. Open **Install New Packages**, choose the main SDP 8.0 package (`com.qnx.qnx800`), and install it. Skip the Quick Start Target Image (QEMU) package (~20 GB); the next step builds a smaller image.

Verify in a new terminal (run `source ~/qnx800/qnxsdp-env.sh` in **every** terminal that uses QNX tools):

```bash
source ~/qnx800/qnxsdp-env.sh
which qcc mkqnximage traceprinter   # expect three paths
```

**4. Build the QNX image.**

```bash
sudo apt install -y qemu-system-x86 bridge-utils
ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519   # skip if key already exists
source ~/qnx800/qnxsdp-env.sh
mkdir ~/qnxvm && cd ~/qnxvm
mkqnximage --type=qemu --arch=x86_64 --ssh-ident=$HOME/.ssh/id_ed25519.pub --build
```

The stock image needs two symlinks for `sshd` (`~/qnxvm`):

```bash
cat >> local/snippets/ifs_env.custom <<'EOF'
procmgr_symlink /system/bin/sshd-session /usr/libexec/sshd-session
procmgr_symlink /system/bin/sshd-auth /usr/libexec/sshd-auth
EOF
cat >> local/snippets/system_files.custom <<'EOF'
bin/sshd-auth=usr/libexec/sshd-auth
EOF
mkqnximage --build
ls output   # expect ifs.bin and disk-qemu.vmdk
```

**5. Launch script.** Because default `mkqnximage --run` networking fails under WSL, create `~/qnxvm/run.sh` (forwarding host port `2222` to QNX port `22`):

```bash
cat > ~/qnxvm/run.sh <<'EOF'
#!/bin/bash
cd ~/qnxvm
qemu-system-x86_64 -smp 2 --cpu max -m 1G \
  -drive file=output/disk-qemu.vmdk,if=ide,id=drv0 \
  -netdev user,id=net0,hostfwd=tcp::2222-:22 \
  -device virtio-net-pci,netdev=net0,mac=52:54:00:ff:98:86 \
  -pidfile output/qemu.pid -nographic -kernel output/ifs.bin -serial mon:stdio \
  -object rng-random,filename=/dev/urandom,id=rng0 -device virtio-rng-pci,rng=rng0
EOF
chmod +x ~/qnxvm/run.sh
```

**6. SSH inside QNX.** Boot with `~/qnxvm/run.sh` (a `Memory fault (core dumped)` line next to `Starting sshd` is expected). At the QNX `#` prompt, configure `sshd` in `/data`:

```sh
cat > /data/home/root/sshd_nopam.conf <<'EOF'
HostKey /data/var/ssh/ssh_host_ed25519_key
UsePAM no
PasswordAuthentication no
PidFile none
AuthorizedKeysFile .ssh/authorized_keys
Subsystem sftp /system/bin/sftp-server
SshdSessionPath /system/bin/sshd-session
PermitUserEnvironment yes
EOF
cat > /data/home/root/.ssh/environment <<'EOF'
PATH=/proc/boot:/system/bin
EOF
chmod 600 /data/home/root/.ssh/environment
cat > /data/home/root/start_ssh.sh <<'EOF'
/system/bin/sshd -D -e -f /data/home/root/sshd_nopam.conf > /tmp/sshd.log 2>&1 &
EOF
sh /data/home/root/start_ssh.sh
```

From a second Ubuntu terminal, verify:

```bash
ssh -p 2222 root@localhost uname -a   # expect: QNX noname 8.0.0 ...
```

**7. Gate test.** Compile and run a minimal monotonic-clock check on QNX:

```bash
mkdir -p ~/work && cd ~/work
source ~/qnx800/qnxsdp-env.sh
cat > hello.c <<'EOF'
#include <stdio.h>
#include <time.h>
int main(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    printf("hello from QNX, time = %ld.%09ld\n", (long)t.tv_sec, t.tv_nsec);
    return 0;
}
EOF
qcc -Vgcc_ntox86_64 -o hello hello.c
scp -P 2222 hello root@localhost:/tmp/
ssh -p 2222 root@localhost /tmp/hello
```

### Every Session

1. **Terminal 1 (QNX console):** Run `~/qnxvm/run.sh`, wait for `Startup complete`, press Enter, then run `sh /data/home/root/start_ssh.sh`. Shut down QNX with `Ctrl-A` then `X`.
2. **Terminal 2 (WSL Ubuntu):** Run `source ~/qnx800/qnxsdp-env.sh`, wait ~10 s after starting `sshd`, and verify `ssh -p 2222 root@localhost uname -a`.
3. `/tmp` inside QNX is cleared on reboot; re-copy binaries after every restart. Rebuilding the image with `mkqnximage --build` erases `/data`, requiring step 6 again.

### Build and Run TailHunter QNX Programs

```bash
cd ~/Tail-Hunter/qnx_gate
source ~/qnx800/qnxsdp-env.sh
for f in safety_loop guardian cpu_hog msg_flood mem_pressure crash_after; do
  qcc -Vgcc_ntox86_64 -o "$f" "$f.c" || echo "FAILED $f"
done
scp -P 2222 safety_loop guardian cpu_hog msg_flood mem_pressure crash_after guardian_demo.sh root@localhost:/tmp/
```

Run standalone loop, CPU contention, and guardian watchdog demos:

```bash
# Safety loop alone (5 s, 5000 us deadline)
ssh -n -p 2222 root@localhost 'cd /tmp && chmod +x safety_loop && ./safety_loop -d 5 -l 5000'

# Guardian demo (clear any leftover /dev/shmem/ub_demo first)
ssh -n -p 2222 root@localhost 'cd /tmp && chmod +x safety_loop guardian cpu_hog && rm -f /dev/shmem/ub_demo demo_with.* && sh guardian_demo.sh with'
ssh -n -p 2222 root@localhost 'cd /tmp && rm -f demo_without.* && sh guardian_demo.sh without'
```

If `guardian_demo.sh` fails with `bad interpreter` or `$'\r'` errors (Windows line endings), run `sed -i 's/\r$//' guardian_demo.sh` and copy it again.

### How `guardian.c` Works (and Reported QNX Shared Memory Result)

- **Shared-memory heartbeat (`qnx_gate/hb.h`):** `safety_loop -H /ub_demo` opens `/dev/shmem/ub_demo` (`shm_open` + `mmap`, 16 bytes: `CLOCK_MONOTONIC` timestamp `last_ns` and `count`) and atomically updates it each cycle. On QNX 8.0 in QEMU, Person A reported `/dev/shmem/ub_demo` appearing at 16 bytes and being read across separate processes (not re-run locally on this Windows host). Always clear stale `/dev/shmem/ub_demo` (`rm -f /dev/shmem/ub_demo`) before a run; two earlier `with guardian` runs timed out with `ERROR: no heartbeat from safety loop within 10 s` and produced no JSON (those two runs are **invalid and not used as evidence**).
- **Watchdog loop (`qnx_gate/guardian.c`):** Must run at a higher `SCHED_FIFO` priority (`-r`, e.g., `90`) than every managed process (exits `3` if priority cannot be applied). It waits up to 10 s for `count` to increment by >1, launches each `-x` command in its own process group (`setpgid`, `SCHED_RR` via `-S`), polls every `-i` ms (default `5`), and if `now - last_ns > stall_ms` (`-t`, default `50`), sends `SIGKILL` to each service's process group (`kill(-pgid, SIGKILL)`). Once the heartbeat resumes, it restarts services with exponential backoff (`-B`, default `1000 ms`) up to `-M` restarts (default `3`), then opens the circuit breaker (`circuit_open: true`) and writes a JSON report (`-o`).

### Host-Side Target Runner and Contract Check *(Pending Person B Confirmation)*

> **Pending B confirmation:** The CLI invocations below reflect the current arguments in [host/run_qnx.py](host/run_qnx.py), [host/check_contract.py](host/check_contract.py), and [host/adversary.py](host/adversary.py), and are awaiting Person B's final sign-off.

With QNX binaries copied to `/tmp` inside the VM, run a single JSON stress config from WSL using [host/run_qnx.py](host/run_qnx.py) and verify the interface contract with [host/check_contract.py](host/check_contract.py):

```bash
python3 host/run_qnx.py interface/example_config.json results/qnx_test --safety-prio 50
python3 host/check_contract.py results/qnx_test/latencies.csv results/qnx_test/summary.json
# Expect: CONTRACT OK: <N> positive integer samples ...
```

To test locally on Linux (using compiled `qnx_gate/` binaries in `DIR`), pass `--local DIR`:

```bash
python3 host/run_qnx.py interface/example_config.json results/local_test --local ./qnx_gate
```

To drive [host/adversary.py](host/adversary.py) against a real target command template *(provisional `--mode real` command, pending Person B confirmation; check wall-time budget with `--max-minutes`, default 60 min)*:

```bash
python3 host/adversary.py --mode real --plan real --deadline 5000 \
  --cmd "python3 host/run_qnx.py {cfg} {out} --safety-prio 50"
```

*(Note: `host/run_qnx.py` currently runs `safety_loop` plus the fault injectors directly and writes `restarts: 0, recovery_ms: [], dropped: 0`; it is not yet wired to launch `guardian.c`.)*

### Troubleshooting (QNX / QEMU)

| Symptom | Fix |
| --- | --- |
| `qcc` or `mkqnximage: command not found` | Run `source ~/qnx800/qnxsdp-env.sh` in that terminal |
| `Connection refused` on port 2222 | QEMU is not running, or `sshd` is not started: run `sh /data/home/root/start_ssh.sh` in the QNX console, wait 10 s, retry |
| `REMOTE HOST IDENTIFICATION HAS CHANGED` | `ssh-keygen -R '[localhost]:2222'` |
| `Address already in use` starting QEMU | `pkill qemu-system-x86_64` and start again |
| Installer window does not appear | Check `echo $DISPLAY` is `:0`; run `wsl --update` in PowerShell |
| `wsl` or `ipconfig` not found in Ubuntu | Those are Windows commands: run them in PowerShell |
| VM frozen after a high-priority hog test | Wait ~1 min; if unresponsive, `Ctrl-A` then `X`, restart QEMU, rerun `start_ssh.sh`, re-copy binaries |
| Rebuilding image with `mkqnximage --build` | Erases `/data`, so the SSH setup in step 6 must be repeated |

---

## Real QNX 8.0 Timing Findings (`results/real/`)

All real timings below come from QNX 8.0 in QEMU (2 virtual CPUs, no KVM, 1 GB RAM, WSL2 host, 1 ms timer resolution where `ClockPeriod()` returns `"Not supported"`, 10 ms `safety_loop` period). Latency here is **timer wake-up lateness of `safety_loop`**, not end-to-end `sensor -> safety -> alert` message-passing time (`qnx_target/` does not exist yet; `msg_flood` is a pipe-based stand-in). The `1000 us` and `2000 us` deadlines in the earlier runs are placeholders; the real deadline should be set from the idle distribution. See [results/timing_evidence_report.pdf](results/timing_evidence_report.pdf) and [results/timing_evidence_report.md](results/timing_evidence_report.md) for the full comparison.

- **Idle VM noise (`results/real/idle.txt`, 5 runs × 500 cycles):** Run-to-run variation is large: mean wake-up lateness ranged from `677.3` to `1383.1 us` (median `p50` `600.0`–`1344.6 us`, `p99` `1392.2`–`2155.5 us`, max `1619.5`–`3069.1 us`). Because median VM jitter is ~`0.6`–`1.3 ms`, a `1000 us` deadline trips on noise alone; use a larger reference deadline (e.g., `5000 us`) and compare percentiles and max lateness.
- **Unprotected vs. RT-protected loop (`hogs.txt` vs. `hogs_rt.txt`, 5 runs × 500 cycles, 2 ms placeholder deadline):** Under 4 CPU hogs, the loop at default priority missed 2 ms in `2,498 of 2,500` cycles (max `16.76`–`44.71 ms`); with the loop at `SCHED_FIFO 50` and hogs at default priority, it missed in `16 of 2,500` cycles (max `3.62`–`11.19 ms`, `p50` `355.4`–`1323.9 us`).
- **Two-loop priority probe (`results/real/probe_two_loop/`, 1200 cycles/run):**
  - `A1`/`A2` (hogs between `.hi` and `.lo`): `.hi` max `3.29` / `2.02 ms`; `.lo` max `15.84` / `13.80 ms`.
  - `B1`/`B2` (4 hogs at `SCHED_RR 60` above both loops for ~4 s): **worst case found in raw files**, starving `.hi` up to `3.990 s` / `3.985 s` (`3,990.4` / `3,984.6 ms`) and `.lo` up to `3.997 s` / `3.994 s` (`3,996.8` / `3,993.6 ms`).
  - *(Excluded: earlier `hp10_run1..5`, `hp50_run1..5`, `hp60_run1..5` runs (`max` `2.08`–`9.37 ms`) are committed for traceability, but excluded because the hogs started after the loop and a low-priority launcher may have been starved, so those runs may not have been attacks. `host/run_qnx.py` now starts the loop first.)*
- **Guardian watchdog demo (Person A's single clean QNX run, reported; not re-run locally; no raw console/JSON file committed yet):** With `guardian` at `SCHED_FIFO 90` (`-t 50 ms`, `-B 1000 ms`, `-M 2`) launching 4 hogs at priority 60, `safety_loop` worst lateness dropped to **`49.5 ms`** (compared with `3.98–4.00 s` in `B1`/`B2` without guardian). All 3 stalls were detected in `50`–`57 ms`, killed in ~`1 ms`, and resumed in `1`–`4 ms` (**total down times: `61.1`, `60.8`, `51.1 ms`**) before the circuit breaker opened after 2 restarts. Two earlier `with guardian` runs timed out (`ERROR: no heartbeat from safety loop within 10 s`, no JSON) and are **invalid and not used as evidence**. Person A should attach/commit the raw console output and `demo_with.json` under `results/real/` before submission, and repeat runs are required before claiming reliability.
- **EVT diagnostics on real probe runs (`host/evt.py`, `q=0.95`, `d=5000 us` — NOT reliable tail probabilities; wording pending Person B confirmation):** On `A1.hi`/`A2.hi` (`0/1200` empirical misses > 5 ms), EVT produces `2.68e-05` (`95% CI [0, 5.44e-04]`) and `1.11e-07` (`[0, 1.70e-05]`), but diagnostics flag `low confidence` (`n_exc=60 < 100`), `independence=FAIL` (`theta=0.617`, `0.550`), and `qq=FAIL` on `A1.hi` (`R^2=0.877`). On `A1.lo`/`A2.lo` and `B1`/`B2`, empirical exceedances exceed 28% (`d < u`, so `p_miss` refuses extrapolation), and `B1`/`B2` fail both `independence` (`theta=0.017`, `1` cluster) and `stability` (`xi < -1.1`) due to the 400-cycle catch-up ramp.

---

## Statistical Method (`host/evt.py`, `MOCK`/`SYNTHETIC`)

1. **Peaks-over-Threshold (POT)**: Given time-ordered latency samples $X_1, \dots, X_n$ and high threshold $u = Q_q(X)$, exceedances $Y = X - u \mid X > u$ are fit to a Generalized Pareto Distribution $\text{GPD}(\xi, \sigma)$ via MLE (`scipy.stats.genpareto.fit(..., floc=0)`). For deadline $d \ge u$,
   $$P(X > d) = \hat{\zeta}\,\left(1 + \hat{\xi}\,\frac{d - u}{\hat{\sigma}}\right)_+^{-1/\hat{\xi}}, \quad \hat{\zeta} = \frac{n_{\text{exc}}}{n}.$$
   Deadlines $d < u$ raise `ValueError` in `p_miss` so empirical counts are used instead of invalid tail extrapolation.
2. **Time-Correlated Uncertainty**: `block_bootstrap_ci` resamples contiguous blocks (default `block=200`) rather than individual points to avoid artificially narrow i.i.d. confidence intervals under bursty stalls.
3. **Diagnostics**:
   - **Threshold stability**: Pointwise 95% Wald CI check across quantiles `q..0.995` (step `0.005`, requiring `n_exc >= 50` per threshold) for pass/fail, plus `0.90..0.99` exploratory plot data.
   - **Mean residual life**: $E[X - u \mid X > u]$ with 95% CIs across thresholds.
   - **Independence & declustering**: `statsmodels` ACF on exceedance indicators and exceedance values, Ljung-Box p-value, and runs-based declustering (`run_length=5`) to estimate the extremal index $\hat{\theta} = N_{\text{clusters}} / n_{\text{exc}}$.
   - **GPD QQ**: Observed exceedances vs. theoretical GPD quantiles at plotting positions $(i - 0.5)/k$.
   - **Data sufficiency**: Warns when `n_exc < 50`, reports `"not estimable"` when $d > 3 \times \max(X)$, and flags `"low confidence"` when $n \cdot \hat{p}_{\text{miss}}(d) < 1$ or `n_exc < 100`.

### Synthetic Validation Results (`SYNTHETIC`, `q=0.97`, `target_p=1e-04`)

From `results/synthetic_summary.md` (`R=200, B=100` for `n=20000` baseline/heavy/light/dep; `R=200, B=200` for `n=2000`; `R=100, B=100` for Pure GPD and Long clusters):

| Scenario | n | xi | Blk | Deadline (us) | Median Est | Mean Est | Med log10(est/truth) | Underest Frac | Med Rel Err | P90 Rel Err | CI Coverage | Mean CI Width | Stab | QQ | Indep | theta (seed 0) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | :---: | ---: |
| SYNTHETIC: Baseline | 20000 | 0.2 | 200 | 346.57 | 9.37e-05 | 9.81e-05 | -0.028 | 56.5% | 30.1% | 70.9% | 90.0% | 1.59e-04 | PASS | PASS | PASS | 0.845 |
| SYNTHETIC: Heavier tail | 20000 | 0.5 | 200 | 954.43 | 9.37e-05 | 9.87e-05 | -0.028 | 54.5% | 27.7% | 65.2% | 91.5% | 1.46e-04 | PASS | PASS | PASS | 0.845 |
| SYNTHETIC: Short sample | 2000 | 0.2 | 200 | 346.57 | 5.06e-05 | 1.09e-04 | -0.296 | 65.5% | 84.0% | 191.5% | 78.5% | 3.94e-04 | PASS | PASS | PASS | 0.833 |
| SYNTHETIC: Short + heavy | 2000 | 0.5 | 200 | 954.43 | 5.63e-05 | 1.15e-04 | -0.249 | 61.5% | 73.0% | 191.1% | 82.5% | 4.04e-04 | PASS | FAIL | PASS | 0.833 |
| SYNTHETIC: Light tail | 20000 | -0.1 | 200 | 192.57 | 9.33e-05 | 9.54e-05 | -0.030 | 56.0% | 36.2% | 80.7% | 86.5% | 1.67e-04 | PASS | PASS | PASS | 0.845 |
| SYNTHETIC: Dependence | 20000 | 0.2 | 200 | 346.57 | 9.56e-05 | 1.01e-04 | -0.019 | 54.0% | 31.6% | 70.0% | 94.5% | 1.67e-04 | PASS | PASS | FAIL | 0.217 |
| SYNTHETIC: Pure GPD | 20000 | 0.2 | 200 | 630.96 | 9.41e-05 | 9.98e-05 | -0.026 | 54.0% | 23.8% | 67.2% | 92.0% | 1.61e-04 | PASS | PASS | PASS | 0.860 |
| SYNTHETIC: Long clusters (block=200) | 20000 | 0.2 | 200 | 346.57 | 1.43e-04 | 2.54e-04 | +0.155 | 36.0% | 65.1% | 647.9% | 93.0% | 7.50e-04 | PASS | PASS | FAIL | 0.043 |
| SYNTHETIC: Long clusters (block=1000) | 20000 | 0.2 | 1000 | 346.57 | 1.43e-04 | 2.54e-04 | +0.155 | 36.0% | 65.1% | 647.9% | 93.0% | 8.92e-04 | PASS | PASS | FAIL | 0.043 |

Key findings from synthetic validation:
- **Short-sample bias is optimistic (unsafe)**: At `n=2000` (60 exceedances), right-skewed outliers pull the mean near `1.09e-04`–`1.15e-04`, masking that **65.5%** (`Short sample`) and **61.5%** (`Short + heavy`) of individual runs underestimate the true `1.00e-04` miss probability, and CI coverage drops to `78.5%`–`82.5%`.
- **Long clusters break estimator precision**: At `p_stay=0.995` (mean burst ~200, `theta=0.043`), `independence_diagnostics` flags `FAIL`, `p90` relative error jumps to `647.9%`, and `93.0%` coverage is only achieved with uninformative mean CI widths of `7.5x` (`block=200`) and `8.9x` (`block=1000`) the truth.
- **Marginal-data flag limitation**: `"low confidence"` (`n * p_miss(d) < 1 or n_exc < 100`) catches 100% of `n=2000` runs, but on `n=20000` it only flags downward underestimates while missing large upward overestimates (in `results/synthetic_summary.md`, Long clusters show `0.68` flagged vs. `0.65` unflagged median relative error, and unflagged runs include `647.9%` P90 overestimation error).

### Adversary Search Results (`MOCK` Runner Only)

From `results/adversary_summary.md` (`60` trials x `5` repeats, objective = `p99.9`, provisional bounds, **MOCK** runner):

| Sampler | Repeats | Trials/Repeat | Median Best p99.9 (us) | Min Best | Max Best | Beats Random Median? |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| TPE | 5 | 60 | 561.46 | 489.27 | 601.25 | YES |
| CMAES | 5 | 60 | 539.88 | 490.35 | 568.65 | YES |
| RANDOM | 5 | 60 | 477.56 | 407.18 | 519.07 | baseline |

Winner's-curse control on MOCK TPE repeat 0 best (`cpu_hogs=8, hog_priority=35, flood_rate=44500, memory_mb=32`, from `results/adversary_summary.md`):
- Search-time `p99.9` (MOCK): `515.22 us` vs. 10 fresh seeds: `481.28 ± 40.87 us` (selection bias `+33.94 us`).
- Long fresh run (`n=200000`, MOCK): `p99.9 = 485.63 us`, `max = 2415.17 us`, EVT `P(miss > 200 us) = 5.83e-03` (`95% CI [5.48e-03, 6.13e-03]`, empirical `5.89e-03`), all 4 diagnostics `PASS`.

### Extrapolation Check at $p \approx 10^{-5}$ (`MOCK` Only, `results/mock_extrapolation.md`)

Because `200 us` sits inside the empirical tail on the worst MOCK config, `host/mock_extrapolation.py` simulates `20,000,000` samples (`10 x 2,000,000`) to locate a true deep-tail deadline (`1974.97 us`, `P_ref = 1.0000e-05`, `200/20000000`) and tests 30 independent `n=200000` runs (`q=0.99, B=100`):
- **Median EVT estimate**: `1.0367e-05` (`Mean: 1.1018e-05`), `median log10(est/truth) = +0.0156`, `43.3%` (`13/30`) underestimates.
- **95% block-bootstrap CI coverage**: `93.3%` (`28/30`), mean CI width `1.3664e-05`.
- **Why EVT is needed here**: `5/30` runs had `0` empirical exceedances above `1974.97 us` and `29/30` had `< 5` exceedances, where raw empirical counting cannot resolve `1e-5`.

---

## Limitations

1. **Emulated QEMU timing != bare-metal hardware WCET**: Virtualized QNX/Linux latencies in QEMU (no KVM, 2 virtual cores, 1 GB RAM, WSL2 host) include host OS scheduling jitter, virtualized timer interrupts, and emulated clock overhead (`clock_getres` is `1 ms` and `ClockPeriod()` returns `"Not supported"`). Results cannot certify physical target hardware and are valid only as **relative comparisons under identical VM settings**.
2. **Measured quantity is wake-up lateness, not end-to-end message latency**: `qnx_gate/safety_loop.c` measures `clock_nanosleep` wake-up lateness of a single periodic task. A native QNX `sensor -> safety -> alert` `MsgSend` pipeline (`qnx_target/`) is not yet implemented, and `qnx_gate/msg_flood.c` is a `pipe()` stand-in.
3. **Catch-up ramp artifact under sustained preemption**: `safety_loop.c` advances `next += period_ns` unconditionally. During a 4 s priority-60 hog burst (`B1`/`B2`), ~400 missed ticks accumulate and fire immediately in a linear descending ramp (`3.99 s -> 5 ms`), creating a single dense cluster (`theta = 0.017`) rather than independent tail samples.
4. **Guardian demonstration scope and single-run caveat**: The guardian result (`49.5 ms` max lateness; `61.1`, `60.8`, `51.1 ms` down time) comes from **one clean QNX run** in which `guardian` launches and kills its own hogs (`cpu_hog`). Two earlier runs timed out (`ERROR: no heartbeat from safety loop within 10 s`, mitigated by clearing stale `/dev/shmem/ub_demo`), so repeat runs are required before claiming reliability, and this does not prove rescue from arbitrary external faults.
5. **EVT assumptions and real-run sample size**: POT extrapolation assumes approximate i.i.d. exceedances above threshold $u$ and stable tail shape $\xi$. Real `probe_two_loop` traces have `n=1200` (flagged `low confidence` by `host/evt.py`), and bursty contention violates i.i.d. (flagged by `independence_diagnostics`). Any failure of EVT diagnostics must be reported openly alongside results.
6. **Unverified / pending components & provisional contract**:
   - **Provisional contract & bounded search**: Parameter ranges (`cpu_hogs 0–8`, `hog_priority 1–63`, `flood_rate 0–50000`, `memory_mb 0–256`), `MOCK` deadline (`200 us`), and `host/run_qnx.py` / `host/adversary.py --mode real --cmd` invocations are provisional pending confirmation with Person B and Person A; Optuna search has only been exercised against `MOCK` and `tests/fake_runner.py` and explores bounded stress configs rather than proving a formal global worst case on QNX (`host/run_qnx.py` is also not yet wired to `guardian`).
   - **Adaptive partitioning**: No `aps` binary was found in the QNX SDP 8.0 `x86_64` directory, so APS could not be tested and its applicability to QNX 8.0 / this QEMU image is unverified.
   - **Kernel tracing (`tracelogger`)**: Stretch goal; unverified in this setup.
   - **Tuned Linux baseline (`linux_baseline/`)**: C11 `pipe()` source is ready, not yet compiled or executed in a Linux QEMU guest.
7. **Image workarounds & non-certification**: The `sshd` symlinks and `sshd_nopam.conf` workarounds are specific to the stock QEMU image, not TailHunter itself. TailHunter is a hackathon/research prototype—not a certified safety product—and makes no compliance claim.
