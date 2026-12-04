#!/usr/bin/env python3
"""Run one attack config on the QNX VM (over ssh) or locally and write
latencies.csv + summary.json in the host/target contract format.

Usage:
  python3 host/run_qnx.py CFG.json OUT_DIR [--safety-prio N]
          [--host localhost --port 2222 --user root --remote-dir /tmp]
  python3 host/run_qnx.py CFG.json OUT_DIR --local DIR     (Linux baseline / testing)

Binaries (safety_loop cpu_hog msg_flood mem_pressure crash_after) must already be
in the remote dir (or --local DIR). Latency here = safety_loop wake-up lateness,
a stand-in until the end-to-end message pipeline exists.
"""
import argparse
import json
import pathlib
import subprocess
import sys

MARK = "===CSV==="
STATS = "===STATS==="
ATK = "===ATK==="


WARMUP_S = 2
TAIL_S = 2


def build_script(cfg, period_ms, safety_prio):
    d = int(cfg["duration_s"])
    total = WARMUP_S + d + TAIL_S
    hogs = int(cfg.get("cpu_hogs", 0))
    hp = int(cfg.get("hog_priority", 0))
    flood = int(cfg.get("flood_rate", 0))
    mem = int(cfg.get("memory_mb", 0))
    crash = int(cfg.get("crash_at_ms", 0))
    lines = ["rm -f lat_run.csv atk.log loop_stats.txt"]
    s = f"./safety_loop -p {period_ms} -d {total} -l 1000 -o lat_run.csv"
    if safety_prio > 0:
        s += f" -r {safety_prio}"
    lines += [s + " > loop_stats.txt 2>&1 &", f"sleep {WARMUP_S}"]
    have_target = False
    if hogs > 0:
        c = f"./cpu_hog -n {hogs} -d {d}"
        if hp > 0:
            c += f" -p {hp}"
        lines.append(c + " > /dev/null 2>> atk.log &")
    if flood > 0:
        lines += [f"./msg_flood -r {flood} -d {d} > /dev/null 2>> atk.log &", "TARGET=$!"]
        have_target = True
    if mem > 0:
        lines.append(f"./mem_pressure -m {mem} -d {d} > /dev/null 2>> atk.log &")
        if not have_target:
            lines.append("TARGET=$!")
            have_target = True
    if crash > 0 and have_target:
        lines.append(f"./crash_after -p $TARGET -t {crash} > /dev/null 2>> atk.log &")
    lines += ["wait", f"echo {STATS}", "cat loop_stats.txt", f"echo {ATK}", "cat atk.log",
              f"echo {MARK}", "cat lat_run.csv"]
    return "\n".join(lines) + "\n"


def parse_samples(stdout):
    if MARK not in stdout:
        raise RuntimeError("no CSV marker in output; last output was:\n" + stdout[-500:])
    body = stdout.split(MARK, 1)[1].strip().splitlines()
    if body and body[0].startswith("cycle"):
        body = body[1:]
    vals = []
    for ln in body:
        ln = ln.strip()
        if not ln:
            continue
        try:
            vals.append(max(1, int(round(float(ln.split(",")[1])))))
        except (IndexError, ValueError):
            raise RuntimeError(f"bad CSV line from target: {ln!r}")
    return vals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cfg")
    ap.add_argument("out")
    ap.add_argument("--local", default=None)
    ap.add_argument("--safety-prio", type=int, default=0)
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=2222)
    ap.add_argument("--user", default="root")
    ap.add_argument("--remote-dir", default="/tmp")
    ap.add_argument("--allow-warnings", action="store_true")
    a = ap.parse_args()

    cfg = json.loads(pathlib.Path(a.cfg).read_text(encoding="utf-8"))
    d = int(cfg.get("duration_s", 0))
    if d <= 0:
        sys.exit("config needs duration_s > 0")
    period_ms = 10 if d >= 11 else max(1, (d * 1000) // 1100)  # keep >= 1000 samples
    script = build_script(cfg, period_ms, a.safety_prio)

    if a.local:
        cmd, cwd = ["sh", "-c", script], a.local
    else:
        cmd = ["ssh", "-p", str(a.port), "-o", "ConnectTimeout=10",
               f"{a.user}@{a.host}", f"cd {a.remote_dir}\n" + script]
        cwd = None
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=d + WARMUP_S + TAIL_S + 60)
    except subprocess.TimeoutExpired:
        sys.exit("run timed out")
    except OSError as e:
        sys.exit(f"could not start run: {e}")
    if r.stderr.strip():
        print(r.stderr.strip(), file=sys.stderr)
    if r.returncode != 0 and MARK not in r.stdout:
        sys.exit(f"run failed (exit {r.returncode})")

    head = r.stdout.split(MARK, 1)[0]
    if STATS in head:
        stats_txt = head.split(STATS, 1)[1].split(ATK, 1)[0].strip()
        print("loop stats (whole run incl. warm-up and tail):\n" + stats_txt, file=sys.stderr)
    atk_txt = head.split(ATK, 1)[1].strip() if ATK in head else ""
    if atk_txt and not a.allow_warnings:
        sys.exit("ATTACKER PROBLEM - run invalid (use --allow-warnings to override):\n" + atk_txt)

    allv = parse_samples(r.stdout)
    start = (WARMUP_S * 1000) // period_ms
    count = (d * 1000) // period_ms
    vals = allv[start:start + count]
    if len(vals) < count:
        sys.exit(f"only {len(allv)} samples recorded; needed {start + count}")
    if len(vals) < 1000:
        sys.exit(f"only {len(vals)} samples in the attack window; contract needs >= 1000")

    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "latencies.csv").write_text("\n".join(map(str, vals)) + "\n", encoding="utf-8")
    summary = {"n_samples": len(vals), "restarts": 0, "recovery_ms": [], "dropped": 0}
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    if int(cfg.get("crash_at_ms", 0)) > 0:
        print("note: crash injected into the noise process; no supervisor yet, so "
              "restarts/recovery_ms are not measured", file=sys.stderr)
    print(f"wrote {len(vals)} attack-window samples to {out}")


if __name__ == "__main__":
    main()
