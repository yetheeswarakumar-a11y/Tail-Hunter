#!/usr/bin/env python3
"""Search for the attack that hurts the safety loop most, for ONE defense.

  python host/defense_matrix.py --defense sporadic --trials 30
Runs TPE and random search (same budget), saves each trial as soon as it finishes,
re-runs the worst config a few times, then does one long run of it.
All latencies are wake-up lateness in us from host/run_qnx.py. Empirical statistics only.
"""
import argparse
import json
import pathlib
import subprocess
import sys
import time

import numpy as np
import optuna

optuna.logging.set_verbosity(optuna.logging.WARNING)

SPACE = {"cpu_hogs": (0, 16, 1), "hog_priority": (1, 63, 1),
         "flood_rate": (0, 20000, 500), "memory_mb": (0, 256, 16)}


def run_cfg(cfg, outdir, template, defense):
    outdir.mkdir(parents=True, exist_ok=True)
    cfgp = outdir / "cfg.json"
    cfgp.write_text(json.dumps(cfg), encoding="utf-8")
    cmd = template.format(cfg=cfgp, out=outdir / "run", defense=defense)
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if r.returncode != 0:
        (outdir / "error.txt").write_text((r.stdout + r.stderr)[-2000:], encoding="utf-8")
        return None
    x = np.loadtxt(outdir / "run" / "latencies.csv")
    return x


def stats(x, deadline):
    return {"n": int(len(x)), "median": float(np.median(x)), "p99": float(np.quantile(x, .99)),
            "p99_9": float(np.quantile(x, .999)), "max": float(x.max()),
            "frac_over_deadline": float(np.mean(x > deadline))}


def search(name, args, root, state):
    sampler = optuna.samplers.TPESampler(seed=args.seed) if name == "tpe" \
        else optuna.samplers.RandomSampler(seed=args.seed)
    study = optuna.create_study(direction="maximize", sampler=sampler)
    rows, csvp = [], root / f"trials_{name}.csv"
    csvp.write_text("trial,cpu_hogs,hog_priority,flood_rate,memory_mb,median,p99,p99_9,max,frac_over_deadline\n")

    def objective(trial):
        cfg = {k: trial.suggest_int(k, lo, hi, step=st) for k, (lo, hi, st) in SPACE.items()}
        cfg.update({"crash_at_ms": 0, "duration_s": args.duration, "seed": trial.number})
        x = run_cfg(cfg, root / name / f"t{trial.number:03d}", args.cmd, args.defense)
        if x is None:
            state["fails"] += 1
            if state["fails"] >= 3:
                sys.exit("3 failed runs in a row - stopping (VM down? see error.txt in the trial folder)")
            raise optuna.TrialPruned()
        state["fails"] = 0
        s = stats(x, args.deadline_us)
        row = dict(cfg, **s, score=float(np.log10(s["p99_9"])))
        rows.append(row)
        with open(csvp, "a", encoding="utf-8") as f:
            f.write(",".join(str(v) for v in [trial.number, cfg["cpu_hogs"], cfg["hog_priority"],
                    cfg["flood_rate"], cfg["memory_mb"], s["median"], s["p99"], s["p99_9"], s["max"],
                    s["frac_over_deadline"]]) + "\n")
        print(f"[{args.defense}/{name}] trial {trial.number}: hogs={cfg['cpu_hogs']} prio={cfg['hog_priority']} "
              f"flood={cfg['flood_rate']} mem={cfg['memory_mb']} -> p99.9={s['p99_9']:.0f} us max={s['max']:.0f} us",
              flush=True)
        return row["score"]

    study.optimize(objective, n_trials=args.trials)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--defense", required=True, choices=["none", "sporadic", "affinity", "guardian"])
    ap.add_argument("--trials", type=int, default=30)
    ap.add_argument("--duration", type=int, default=12, help="attack window per run, seconds")
    ap.add_argument("--fresh", type=int, default=5, help="re-runs of the worst config")
    ap.add_argument("--long-duration", type=int, default=120)
    ap.add_argument("--deadline-us", type=float, default=5000.0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="results/real/matrix")
    ap.add_argument("--cmd", default="python3 host/run_qnx.py {cfg} {out} --safety-prio 50 --defense {defense}")
    args = ap.parse_args()
    root = pathlib.Path(args.out) / args.defense
    root.mkdir(parents=True, exist_ok=True)
    state, allrows, best = {"fails": 0}, {}, {}
    t0 = time.time()
    for name in ("tpe", "random"):
        allrows[name] = search(name, args, root, state)
        if allrows[name]:
            best[name] = max(allrows[name], key=lambda r: r["p99_9"])
    if not best:
        sys.exit("no valid trials")
    worst_name = max(best, key=lambda n: best[n]["p99_9"])
    w = best[worst_name]
    cfg = {k: w[k] for k in SPACE}
    cfg.update({"crash_at_ms": 0, "duration_s": args.duration})
    fresh = []
    for i in range(args.fresh):
        x = run_cfg(dict(cfg, seed=9000 + i), root / "fresh" / f"f{i}", args.cmd, args.defense)
        if x is not None:
            fresh.append(stats(x, args.deadline_us))
    xl = run_cfg(dict(cfg, duration_s=args.long_duration, seed=99999), root / "long", args.cmd, args.defense)
    long_s = stats(xl, args.deadline_us) if xl is not None else None

    def med(name):
        v = [r["p99_9"] for r in allrows.get(name, [])]
        return (float(np.median(v)), float(np.max(v)), len(v)) if v else (None, None, 0)
    result = {"defense": args.defense, "deadline_us": args.deadline_us, "worst_config": cfg,
              "worst_found_by": worst_name, "search_p99_9_of_worst": w["p99_9"],
              "fresh_reruns": fresh, "long_run": long_s,
              "tpe": dict(zip(("median_p99_9", "max_p99_9", "valid_trials"), med("tpe"))),
              "random": dict(zip(("median_p99_9", "max_p99_9", "valid_trials"), med("random"))),
              "elapsed_min": round((time.time() - t0) / 60, 1),
              "caveats": "VM timing, no KVM, 1 ms tick; empirical stats; fresh reruns test selection bias"}
    (root / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
