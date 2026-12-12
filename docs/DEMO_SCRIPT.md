# TailHunter 3-Minute Demo Video Script & Recording Guide

**Target length:** 3:00 (180 seconds)
**Required visual proof:** Real QNX 8.0 QEMU console / SSH output (`guardian_demo.sh`), plus the one-page timing evidence report ([results/timing_evidence_report.pdf](../results/timing_evidence_report.pdf)).

---

## Pre-Recording Setup (Person A + Person C)

1. Boot QNX 8.0 in QEMU (`~/qnxvm/run.sh`) and start SSH (`sh /data/home/root/start_ssh.sh`).
2. In the WSL Ubuntu terminal:
   ```bash
   cd ~/Tail-Hunter/qnx_gate
   source ~/qnx800/qnxsdp-env.sh
   for f in safety_loop guardian cpu_hog; do qcc -Vgcc_ntox86_64 -o "$f" "$f.c"; done
   sed -i 's/\r$//' guardian_demo.sh
   scp -P 2222 safety_loop guardian cpu_hog guardian_demo.sh root@localhost:/tmp/
   ssh -n -p 2222 root@localhost 'cd /tmp && chmod +x safety_loop guardian cpu_hog && uname -a'
   ```
3. Clear any leftover shared-memory file before recording:
   ```bash
   ssh -n -p 2222 root@localhost 'cd /tmp && rm -f /dev/shmem/ub_demo demo_with.* demo_without.*'
   ```
4. Prepare two clean views to record:
   - **View 1:** Large-font terminal showing QNX 8.0 SSH session (`uname -a`, `sh guardian_demo.sh without`, `sh guardian_demo.sh with`).
   - **View 2:** [results/timing_evidence_report.pdf](../results/timing_evidence_report.pdf) open at full-page view (plus optional quick terminal shot of `pytest` / `check_contract.py`).

---

## Timed Narration & Visual Script

### 0:00 – 0:30 | Problem & What TailHunter Is
- **Visual:** Title slide or `README.md` header + architecture diagram / `timing_evidence_report.pdf` overview.
- **Narration:**
  > "Teams often validate safety-critical loops with a handful of manual tests and average latencies. That misses rare extreme delays—and in safety systems, a late alert is a failed alert.
  > **TailHunter** is an open-source timing-evidence toolkit for **QNX 8.0**. We don't just show that a safety function works—we show how hard we hunted for its worst case, what we found, and how fast a supervisor recovers."

### 0:30 – 1:15 | Real QNX 8.0 Starvation Demo (`guardian_demo.sh without`)
- **Visual:** Terminal running `uname -a` on QNX 8.0, then running:
  ```bash
  ssh -n -p 2222 root@localhost 'cd /tmp && rm -f demo_without.* && sh guardian_demo.sh without'
  ```
- **What appears on screen:** `QNX noname 8.0.0 ...`, `running with SCHED_FIFO priority 50`, and `demo_without.txt` showing multi-second worst-case lateness (`3.98–4.00 s` in raw `B1`/`B2` runs when priority-60 hogs starve the priority-50 safety loop for 4 s).
- **Narration:**
  > "Here is our periodic safety loop running on QNX 8.0 inside QEMU at `SCHED_FIFO` priority 50. On an idle VM, wake-up lateness stays around 0.6 to 1.4 milliseconds.
  > Now we inject four CPU hogs at priority 60—higher than the safety loop—for 4 seconds. Without a watchdog, the safety loop is completely starved for almost the entire 4-second burst, peaking near 4 seconds of lateness and piling up hundreds of consecutive missed ticks."

### 1:15 – 2:00 | Guardian Watchdog & Recovery (`guardian_demo.sh with`)
- **Visual:** Terminal running:
  ```bash
  ssh -n -p 2222 root@localhost 'cd /tmp && rm -f /dev/shmem/ub_demo demo_with.* && sh guardian_demo.sh with'
  ```
- **What appears on screen:** `safety_loop` writing to `/dev/shmem/ub_demo`, `guardian` (FIFO 90) printing `3 stall(s), 2 restart(s), circuit open`, `demo_with.txt` (`max 49.5 ms` in Person A's 1 clean reference run), and `demo_with.json` showing `stall_start_ms`, `detected_ms`, `killed_ms`, `resumed_ms`, and `down_ms` (`61.1`, `60.8`, `51.1 ms` in Person A's 1 clean reference run).
- **Narration:**
  > "Next we run the same attack under TailHunter's **guardian** watchdog at priority 90, watching a 16-byte POSIX shared-memory heartbeat at `/dev/shmem/ub_demo`.
  > When the heartbeat stalls past 50 milliseconds, the guardian kills the offending process group within about a millisecond, waits for the loop to resume, and restarts services with exponential backoff before opening a circuit breaker after two restarts. Worst-case lateness drops from nearly 4 seconds down to ~50 milliseconds, with measured down times of 51 to 61 milliseconds."

### 2:00 – 2:40 | AI Adversary, EVT Statistics & One-Page Report
- **Visual:** Switch to [results/timing_evidence_report.pdf](../results/timing_evidence_report.pdf) (zoom briefly on Panel 1 comparison bars, Panel 2 `B1.hi` vs `A1.hi` spike plot, and Panel 4 EVT table + diagnostics).
- **Narration:**
  > "On the host side, our Optuna adversary searches over CPU hogs, priorities, message floods, and memory pressure—validated with fresh-seed winner's-curse checks and a 9-regime synthetic test suite.
  > Our Extreme Value Theory module fits Peaks-over-Threshold GPD tails with block-bootstrap confidence intervals, and compiles everything into a one-page timing evidence report. Crucially, our diagnostics refuse silent extrapolation: on short 1,200-sample QNX traces they flag `low confidence`, and on the 4-second catch-up ramp in `B1`/`B2` they flag burst dependence (`theta = 0.017`) rather than printing misleading tail numbers."

### 2:40 – 3:00 | Honest Limitations & Wrap-Up
- **Visual:** Panel 6 (*Honest Limitations*) of `timing_evidence_report.pdf` or `README.md` Limitations section + GitHub repo link.
- **Narration:**
  > "We report our limitations openly: these timings come from QNX 8.0 under non-KVM QEMU emulation, so they are relative comparisons—not bare-metal WCET. We currently measure loop wake-up lateness rather than an end-to-end `MsgSend` pipeline, the guardian test is a single-run mechanism demonstration, and the Linux baseline is ready in C but not yet run in a Linux guest.
  > TailHunter is MIT-licensed and reproducible from the repository. Thank you."
