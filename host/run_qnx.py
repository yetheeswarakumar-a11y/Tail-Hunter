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


def build_script(cfg, period_ms, safety_prio):
    d = int(cfg["duration_s"])
    dd = d + 3
    hogs = int(cfg.get("cpu_hogs", 0))
    hp = int(cfg.get("hog_priority", 0))
    flood = int(cfg.get("flood_rate", 0))
    mem = int(cfg.get("memory_mb", 0))
    crash = int(cfg.get("crash_at_ms", 0))
    lines = ["rm -f lat_run.csv"]
    have_target = False
    if hogs > 0:
        c = f"./cpu_hog -n {hogs} -d {dd}"
        if hp > 0:
            c += f" -p {hp}"
        lines.append(c + " >/dev/null 2>&1 &")
    if flood > 0:
        lines += [f"./msg_flood -r {flood} -d {dd} >/dev/null 2>&1 &", "TARGET=$!"]
        have_target = True
    if mem > 0:
        lines.append(f"./mem_pressure -m {mem} -d {dd} >/dev/null 2>&1 &")
        if not have_target:
            lines.append("TARGET=$!")
            have_target = True
    if crash > 0 and have_target:
        lines.append(f"./crash_after -p $TARGET -t {crash} >/dev/null 2>&1 &")
    lines.append("sleep 1")
    s = f"./safety_loop -p {period_ms} -d {d} -l 1000 -o lat_run.csv"
    if safety_prio > 0:
        s += f" -r {safety_prio}"
    lines += [s + " 1>&2", f"echo {MARK}", "cat lat_run.csv", "wait"]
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
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=d + 60)
    except subprocess.TimeoutExpired:
        sys.exit("run timed out")
    except OSError as e:
        sys.exit(f"could not start run: {e}")
    if r.stderr.strip():
        print(r.stderr.strip(), file=sys.stderr)
    if r.returncode != 0 and MARK not in r.stdout:
        sys.exit(f"run failed (exit {r.returncode})")

    vals = parse_samples(r.stdout)
    if len(vals) < 1000:
        sys.exit(f"only {len(vals)} samples; contract needs >= 1000")

    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "latencies.csv").write_text("\n".join(map(str, vals)) + "\n", encoding="utf-8")
    summary = {"n_samples": len(vals), "restarts": 0, "recovery_ms": [], "dropped": 0}
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    if int(cfg.get("crash_at_ms", 0)) > 0:
        print("note: crash injected into the noise process; no supervisor yet, so "
              "restarts/recovery_ms are not measured", file=sys.stderr)
    print(f"wrote {len(vals)} samples to {out}")


if __name__ == "__main__":
    main()
