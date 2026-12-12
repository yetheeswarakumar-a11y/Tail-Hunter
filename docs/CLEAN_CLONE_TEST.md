# Clean-Clone Verification, Statistics Review & Submission Checklist

Prepared by Person C on 12 December 2026.

---

## 1. Clean-Clone Test Log (Windows PowerShell 5.1)

**Setup:** Created a fresh directory from all git-tracked files plus the updated `README.md`, `host/qnx_evidence_report.py`, and `results/timing_evidence_report.{pdf,md}` inside scratch (`clean_clone_test/`), created a fresh `.venv` using Python 3.14.10, and installed `requirements.txt` (via local `uv` cache).

### Results

| Command | Outcome | Notes |
| --- | --- | --- |
| `.\.venv\Scripts\Activate.ps1` | **FAIL (initial)** | Blocked by default Windows PowerShell `Restricted` execution policy (`PSSecurityException: running scripts is disabled on this system`). |
| `python host\smoke_test.py` (bare `python`) | **FAIL (initial)** | Bare `python` hit the `WindowsApps\python.exe` Store stub on this machine where Python 3.14 was not added to `PATH`. |
| `.\.venv\Scripts\python.exe host\smoke_test.py` | **PASS** (`exit 0`) | Mock data smoke check + `fit_pot` + `block_bootstrap_ci` succeeded. |
| `.\.venv\Scripts\python.exe host\check_contract.py results\real\hp10_run1\latencies.csv results\real\hp10_run1\summary.json` | **PASS** (`exit 0`) | Printed `CONTRACT OK: 1200 positive integer samples (min=853, max=6428 us), n_samples=1200, restarts=0, dropped=0`. |
| `.\.venv\Scripts\python.exe host\qnx_evidence_report.py --boot 50` | **PASS** (`exit 0`) | Regenerated `results/timing_evidence_report.pdf` and `.md` from `results/real/`. |
| `.\.venv\Scripts\python.exe host\synthetic.py --quick` | **PASS** (`exit 0`) | Ran all 9 scenarios (`R=20, B=50`) and wrote `results/synthetic_validation.csv` + `results/synthetic_summary.md`. |
| `.\.venv\Scripts\python.exe host\adversary.py --quick` | **PASS** (`exit 0`) | Ran TPE/CMA-ES/Random (`2x20`) + fresh-seed winner's-curse check and wrote `results/adversary_worst_fresh.csv`. |
| `.\.venv\Scripts\python.exe host\report.py` | **PASS** (`exit 0`) | Rendered `results/timing_evidence_mock.pdf` (`n=200000`, all 4 diagnostics `True`). |
| `.\.venv\Scripts\python.exe -m pytest -v -p no:cacheprovider tests` | **PASS** (`exit 0`) | `18 passed, 2 warnings in 215.10s` inside `clean_clone_test` (also `18 passed, 2 warnings in 243.47s` in main workspace `.venv`). |

### Clean-Clone Fixes Applied & Remaining Warnings

1. **PowerShell execution policy & `PATH`:** Updated `README.md` Quickstart to document `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` and direct `.\.venv\Scripts\python.exe` usage.
2. **Order dependency for `host/report.py`:** `results/adversary_worst_fresh.csv` is gitignored (`results/*.csv`), so running `host/report.py` in a fresh clone requires running `host/adversary.py` (or `--quick`) first, or passing `--latencies`. Documented explicitly in `README.md`.
3. **Warning on `--quick` overwriting full summaries:** `synthetic.py --quick` and `adversary.py --quick` overwrite `results/synthetic_summary.md` and `results/adversary_summary.md` locally with smaller quick-run results. Documented in `README.md`.
4. **Shell script line endings (`qnx_gate/guardian_demo.sh`):** Stored as `LF` in git index (`i/lf`), checked out `CRLF` on Windows under `core.autocrlf=true`. Kept the `sed -i 's/\r$//'` safeguard in `README.md` rather than adding `.gitattributes` (so Person B's existing Windows checkout is not affected).
5. **QNX / Linux VM steps:** Could not be executed on this Windows-only machine (no WSL + QNX SDP 8.0 installed locally); verified by inspecting `qnx_gate/*.c`, `guardian_demo.sh`, `host/run_qnx.py`, and `linux_baseline/`.

---

## 2. Statistics Review Notes (for Person B)

Inspected [host/evt.py](../host/evt.py), [host/synthetic.py](../host/synthetic.py), [host/adversary.py](../host/adversary.py), [host/report.py](../host/report.py), and [host/run_qnx.py](../host/run_qnx.py), and ran `host/evt.py` on `results/real/probe_two_loop/`:

1. **Known-truth synthetic validation & assumption diagnostics are sound:**
   - `host/synthetic.py` checks 9 regimes including `Short sample`, `Short + heavy`, `Light tail`, `Dependence`, `Pure GPD`, and `Long clusters` (`block=200` and `block=1000`), explicitly exposing optimistic short-sample bias (`65.5%` underestimates at `n=2000`) and block-bootstrap breakdown (`7.5x`–`8.9x` CI width at `theta=0.043`).
   - `host/evt.py` enforces `d >= u` in `p_miss`, guards asymptotic SEs at `xi <= -0.5`, computes runs-based extremal index + ACF + Ljung-Box, and checks extrapolation distance (`d > 3 * max(X)` -> `"not estimable"`).
2. **Real QNX `probe_two_loop` findings under `host/evt.py`:**
   - Because `n=1200`, `q=0.99` leaves only `12` exceedances (`< 50`) and `q=0.97` leaves `36`; at `q=0.95` (`n_exc=60`), `check_sufficiency` flags `low confidence` (`< 100`).
   - In `B1`/`B2`, `safety_loop.c`'s `next += period_ns` catch-up loop turns one 4 s preemption into ~400 linearly decaying misses (`3.99 s -> 5 ms`), yielding `theta = 0.017`, `1` cluster, and `xi < -1.1`. `host/evt.py` flags both `independence=FAIL` and `stability=FAIL`.
3. **Minor integration items to confirm with Person B:**
   - `host/report.py` expects headerless single-column `np.loadtxt` input (contract format), whereas `safety_loop.c -o` writes `cycle,lateness_us` (handled by `host/run_qnx.py`).
   - `host/run_qnx.py` currently writes `restarts: 0, recovery_ms: [], dropped: 0` without launching `guardian.c`.
   - `qnx_gate/hb.h`, `guardian.c`, and `guardian_demo.sh` still use `ub_hb` / `/ub_demo` symbols and `UNVERIFIED` header comments; left untouched per feature freeze / coordination rules.

---

## 3. Submission Checklist (Deadline: 15 Dec 2026, 2:00 PM EST / 16 Dec 12:30 AM IST)

- [x] Public GitHub repo with MIT [LICENSE](../LICENSE)
- [x] [README.md](../README.md) with QNX `8.0`, target (`QEMU x86_64`), toolchain (`qcc -Vgcc_ntox86_64`), and exact build/run steps
- [x] Pointers to QNX-specific source files (`qnx_gate/` table in `README.md`)
- [x] Reproducible benchmark + one-page timing evidence report ([host/qnx_evidence_report.py](../host/qnx_evidence_report.py), [results/timing_evidence_report.pdf](../results/timing_evidence_report.pdf), [results/timing_evidence_report.md](../results/timing_evidence_report.md))
- [x] Dedicated Limitations section & Related Work (Briand et al.; Cazorla et al. / SEI; honest *"as far as we found"* novelty framing)
- [x] Repo hygiene verified (no built binaries, `.tar.gz` archives, or tokens committed; `git status` checked)
- [x] 3-minute demo video script drafted ([docs/DEMO_SCRIPT.md](DEMO_SCRIPT.md))
- [ ] **Team action (Person A):** Send/commit the raw QNX console output and `demo_with.json` for the `49.5 ms` / `61.1, 60.8, 51.1 ms` guardian run under `results/real/`, and record the 3-minute demo video ([docs/DEMO_SCRIPT.md](DEMO_SCRIPT.md))
- [ ] **Team action (Person B):** Confirm final `host/run_qnx.py` + `host/adversary.py --mode real` CLI usage (and replace `[Pending Person B confirmation]` markers in `README.md` before submission), confirm EVT wording in `README.md` and `results/timing_evidence_report.{pdf,md}`, confirm whether any statistics code changes are needed, and decide with Person A whether to collect repeated guardian runs or `linux_baseline/` runs before merging
