#!/usr/bin/env python3
"""Run one attack config on the QNX VM (over ssh) or locally; write latencies.csv +
summary.json in the host/target contract format.

Usage:
  python3 host/run_qnx.py CFG.json OUT_DIR [--safety-prio 50] [--defense none|sporadic|affinity|guardian]
          [--deadline-us 5000] [--host localhost --port 2222 --user root --remote-dir /tmp]
  python3 host/run_qnx.py CFG.json OUT_DIR --local DIR   (testing)

Defenses (all UNVERIFIED on QNX until tested):
  none      attackers run as configured
  sporadic  hogs run under SCHED_SPORADIC (3 ms budget per 10 ms, low prio 5); hog_priority floored at 6
  affinity  every attacker is pinned to CPU 1 with 'on -C 1'
  guardian  attackers are launched by the guardian (priority 90), killed when the loop's heartbeat stalls
Latency = safety_loop wake-up lateness (not an end-to-end message path).
"""
import argparse
import json
import pathlib
import subprocess
import sys

MARK, STATS, GUARD, ATK = "===CSV===", "===STATS===", "===GUARD===", "===ATK==="
WARMUP_S = 2
TAIL_S = 2
DEFENSES = ("none", "sporadic", "affinity", "guardian")


def attack_lines(cfg, defense):
    d = int(cfg["duration_s"])
    hogs = int(cfg.get("cpu_hogs", 0))
    hp = int(cfg.get("hog_priority", 0))
    flood = int(cfg.get("flood_rate", 0))
    mem = int(cfg.get("memory_mb", 0))
    crash = int(cfg.get("crash_at_ms", 0))
    pin = "on -C 1 " if defense == "affinity" else ""
    out, have_target = [], False
    if hogs > 0:
        if defense == "sporadic":
            c = f"./sporadic_hog -n {hogs} -d {d} -p {max(hp, 6)} -L 5 -b 3 -T 10"
        else:
            c = f"{pin}./cpu_hog -n {hogs} -d {d}" + (f" -p {hp}" if hp > 0 else "")
        out.append(c + " > /dev/null 2>> atk.log &")
    if flood > 0:
        out += [f"{pin}./msg_flood -r {flood} -d {d} > /dev/null 2>> atk.log &", "TARGET=$!"]
        have_target = True
    if mem > 0:
        out.append(f"{pin}./mem_pressure -m {mem} -d {d} > /dev/null 2>> atk.log &")
        if not have_target:
            out.append("TARGET=$!")
            have_target = True
    if crash > 0 and have_target:
        out.append(f"./crash_after -p $TARGET -t {crash} > /dev/null 2>> atk.log &")
    return out


def build_script(cfg, period_ms, safety_prio, defense, deadline_us):
    d = int(cfg["duration_s"])
    total = WARMUP_S + d + TAIL_S
    lines = ["rm -f lat_run.csv atk.log loop_stats.txt guard.json guard.err atk.sh /dev/shmem/ub_run",
             "touch atk.log"]
    s = f"./safety_loop -p {period_ms} -d {total} -l {deadline_us} -o lat_run.csv"
    if safety_prio > 0:
        s += f" -r {safety_prio}"
    if defense == "guardian":
        s += " -H /ub_run"
    lines += [s + " > loop_stats.txt 2>&1 &", f"sleep {WARMUP_S}"]
    atk = attack_lines(cfg, defense)
    if defense == "guardian":
        lines += ["cat > atk.sh <<'ATKEOF'"] + atk + ["wait", "ATKEOF"]
        lines.append(f"./guardian -n /ub_run -r 90 -t 50 -w 0 -d {d} -B 1000 -M 2 "
                     f"-o guard.json -x 'sh ./atk.sh' 2> guard.err")
    else:
        lines += atk
    lines += ["wait", f"echo {STATS}", "cat loop_stats.txt", f"echo {GUARD}",
              "cat guard.json guard.err 2>/dev/null", f"echo {ATK}", "cat atk.log",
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


def section(head, start, end):
    if start not in head:
        return ""
    tail = head.split(start, 1)[1]
    return (tail.split(end, 1)[0] if end and end in tail else tail).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cfg")
    ap.add_argument("out")
    ap.add_argument("--local", default=None)
    ap.add_argument("--safety-prio", type=int, default=0)
    ap.add_argument("--defense", choices=DEFENSES, default="none")
    ap.add_argument("--deadline-us", type=int, default=5000)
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
    period_ms = 10 if d >= 11 else max(1, (d * 1000) // 1100)
    script = build_script(cfg, period_ms, a.safety_prio, a.defense, a.deadline_us)

    if a.local:
        cmd, cwd = ["sh", "-c", script], a.local
    else:
        cmd = ["ssh", "-n", "-p", str(a.port), "-o", "ConnectTimeout=10",
               f"{a.user}@{a.host}", f"cd {a.remote_dir}\n" + script]
        cwd = None
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                           timeout=d + WARMUP_S + TAIL_S + 90)
    except subprocess.TimeoutExpired:
        sys.exit("run timed out")
    except OSError as e:
        sys.exit(f"could not start run: {e}")
    if r.stderr.strip():
        print(r.stderr.strip(), file=sys.stderr)
    if r.returncode != 0 and MARK not in r.stdout:
        sys.exit(f"run failed (exit {r.returncode})")

    head = r.stdout.split(MARK, 1)[0]
    stats_txt = section(head, STATS, GUARD)
    guard_txt = section(head, GUARD, ATK)
    atk_txt = section(head, ATK, None)
    if stats_txt:
        print("loop stats (whole run incl. warm-up and tail):\n" + stats_txt, file=sys.stderr)
    if atk_txt and not a.allow_warnings:
        sys.exit("ATTACKER PROBLEM - run invalid (use --allow-warnings to override):\n" + atk_txt)

    restarts, recovery = 0, []
    if a.defense == "guardian":
        first = guard_txt.splitlines()[0] if guard_txt else ""
        try:
            g = json.loads(first)
        except ValueError:
            sys.exit("guardian produced no valid JSON - run invalid:\n" + guard_txt[-400:])
        restarts = int(g.get("restarts", 0))
        recovery = [float(s["down_ms"]) for s in g.get("stalls", []) if float(s.get("down_ms", -1)) >= 0]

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
    summary = {"n_samples": len(vals), "restarts": restarts, "recovery_ms": recovery, "dropped": 0}
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"wrote {len(vals)} attack-window samples to {out} (defense={a.defense}, restarts={restarts})")


if __name__ == "__main__":
    main()
