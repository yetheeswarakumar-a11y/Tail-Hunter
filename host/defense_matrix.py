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


def _expected_samples(duration_s):
    if duration_s <= 0:
        raise ValueError("duration must be positive")
    period_ms = 10 if duration_s >= 11 else max(1, (duration_s * 1000) // 1100)
    return (duration_s * 1000) // period_ms


def _validate_samples(x, cfg):
    x = np.asarray(x, dtype=float)
    expected = _expected_samples(int(cfg["duration_s"]))
    actual = len(x) if x.ndim == 1 else 0
    if x.ndim != 1 or actual != expected or not np.isfinite(x).all() or np.any(x < 0):
        raise ValueError(
            f"invalid sample set: expected {expected} non-negative finite samples, got {actual}"
        )
    return x


def run_cfg(cfg, outdir, template, defense):
    outdir.mkdir(parents=True, exist_ok=True)
    cfgp = outdir / "cfg.json"
    cfgp.write_text(json.dumps(cfg), encoding="utf-8")
    cmd = template.format(cfg=cfgp, out=outdir / "run", defense=defense)
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if r.returncode != 0:
        (outdir / "error.txt").write_text((r.stdout + r.stderr)[-2000:], encoding="utf-8")
        return None
    try:
        x = np.loadtxt(outdir / "run" / "latencies.csv")
    except (OSError, ValueError) as exc:
        (outdir / "error.txt").write_text(str(exc), encoding="utf-8")
        return None
    return np.atleast_1d(x)


def stats(x, deadline):
    if len(x) == 0 or not np.isfinite(x).all():
        raise ValueError("cannot calculate statistics for empty or non-finite samples")
    return {"n": int(len(x)), "median": float(np.median(x)), "p99": float(np.quantile(x, .99)),
            "p99_9": float(np.quantile(x, .999)), "max": float(x.max()),
            "frac_over_deadline": float(np.mean(x > deadline))}


def search(name, args, root, state, run_cfg_fn):
    sampler = optuna.samplers.TPESampler(seed=args.seed) if name == "tpe" \
        else optuna.samplers.RandomSampler(seed=args.seed)
    study = optuna.create_study(direction="maximize", sampler=sampler)
    rows, csvp = [], root / f"trials_{name}.csv"
    csvp.write_text("trial,cpu_hogs,hog_priority,flood_rate,memory_mb,median,p99,p99_9,max,frac_over_deadline\n")

    def objective(trial):
        cfg = {k: trial.suggest_int(k, lo, hi, step=st) for k, (lo, hi, st) in SPACE.items()}
        cfg.update({"crash_at_ms": 0, "duration_s": args.duration, "seed": trial.number})
        x = run_cfg_fn(cfg, root / name / f"t{trial.number:03d}", args.cmd, args.defense)
        if x is None:
            state["fails"] += 1
            if state["fails"] >= 3:
                state["aborted"] = True
                trial.study.stop()
            raise optuna.TrialPruned()
        state["fails"] = 0
        s = stats(x, args.deadline_us)
        row = dict(cfg, **s, score=float(np.log10(max(s["p99_9"], np.finfo(float).tiny))))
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


def _run_checked(run_cfg_fn, cfg, outdir, template, defense):
    try:
        x = run_cfg_fn(cfg, outdir, template, defense)
        if x is None:
            return None
        return _validate_samples(x, cfg)
    except (OSError, ValueError, RuntimeError, TypeError, OverflowError,
            subprocess.SubprocessError) as exc:
        try:
            outdir.mkdir(parents=True, exist_ok=True)
            (outdir / "error.txt").write_text(str(exc), encoding="utf-8")
        except OSError as write_exc:
            print(f"could not save run diagnostic in {outdir}: {write_exc}", file=sys.stderr)
        return None


def _failure_text(outdir):
    error_path = outdir / "error.txt"
    if error_path.exists():
        try:
            return error_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return f"could not read runner diagnostic: {exc}"
    return "runner failed without an error.txt diagnostic"


def _write_result(root, result):
    (root / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


def run_matrix(args, run_cfg_fn=run_cfg):
    if args.trials <= 0 or args.duration <= 0 or args.long_duration <= 0 or args.fresh < 0:
        print("trials, durations, and fresh-run count must be valid positive/non-negative values", file=sys.stderr)
        return 1
    if not np.isfinite(args.deadline_us) or args.deadline_us <= 0:
        print("deadline-us must be finite and positive", file=sys.stderr)
        return 1

    root = pathlib.Path(args.out) / args.defense
    if root.exists():
        print(f"refusing to overwrite existing output directory: {root}", file=sys.stderr)
        return 1
    try:
        root.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        print(f"could not create output directory {root}: {exc}", file=sys.stderr)
        return 1

    state, allrows, best = {"fails": 0, "aborted": False}, {}, {}
    trial_status = {
        name: {"requested": args.trials, "valid": 0, "status": "not_run"}
        for name in ("tpe", "random")
    }
    t0 = time.time()
    checked_runner = lambda cfg, outdir, template, defense: _run_checked(
        run_cfg_fn, cfg, outdir, template, defense
    )
    for name in ("tpe", "random"):
        try:
            allrows[name] = search(name, args, root, state, checked_runner)
        except (OSError, ValueError, RuntimeError) as exc:
            trial_status[name] = {
                "requested": args.trials,
                "valid": len(allrows.get(name, [])),
                "status": "failed",
                "error": str(exc),
            }
            break
        valid = len(allrows[name])
        trial_status[name] = {
            "requested": args.trials,
            "valid": valid,
            "status": "complete" if valid == args.trials else "partial",
        }
        if allrows[name]:
            best[name] = max(allrows[name], key=lambda r: r["p99_9"])
        if state["aborted"]:
            break

    fresh_results = []
    long_result = {"status": "not_run", "error": "no valid optimizer configuration"}
    if best:
        worst_name = max(best, key=lambda n: best[n]["p99_9"])
        worst = best[worst_name]
        cfg = {k: worst[k] for k in SPACE}
        cfg.update({"crash_at_ms": 0, "duration_s": args.duration})

        for i in range(args.fresh):
            run_dir = root / "fresh" / f"f{i}"
            x = checked_runner(dict(cfg, seed=9000 + i), run_dir, args.cmd, args.defense)
            if x is None:
                fresh_results.append({
                    "run": i,
                    "status": "failed",
                    "error": _failure_text(run_dir),
                })
            else:
                fresh_results.append({"run": i, "status": "complete", **stats(x, args.deadline_us)})

        long_dir = root / "long"
        long_cfg = dict(cfg, duration_s=args.long_duration, seed=99999)
        xl = checked_runner(long_cfg, long_dir, args.cmd, args.defense)
        if xl is None:
            long_result = {"status": "failed", "error": _failure_text(long_dir)}
        else:
            long_result = {"status": "complete", **stats(xl, args.deadline_us)}
    else:
        fresh_results = [
            {"run": i, "status": "not_run", "error": "no valid optimizer configuration"}
            for i in range(args.fresh)
        ]

    requested_trials = 2 * args.trials
    completed_trials = sum(len(rows) for rows in allrows.values())
    completed_fresh = sum(r["status"] == "complete" for r in fresh_results)
    completed_long = long_result["status"] == "complete"
    completed_work = completed_trials + completed_fresh + int(completed_long)
    requested_work = requested_trials + args.fresh + 1
    if completed_work == 0:
        status = "failed"
    elif completed_work == requested_work:
        status = "complete"
    else:
        status = "partial"

    result = {
        "status": status,
        "defense": args.defense,
        "deadline_us": args.deadline_us,
        "trials": trial_status,
        "worst_config": cfg if best else None,
        "worst_found_by": worst_name if best else None,
        "search_p99_9_of_worst": worst["p99_9"] if best else None,
        "fresh_reruns": fresh_results,
        "long_run": long_result,
        "tpe": dict(zip(("median_p99_9", "max_p99_9", "valid_trials"), (
            float(np.median([r["p99_9"] for r in allrows.get("tpe", [])])),
            float(np.max([r["p99_9"] for r in allrows.get("tpe", [])])),
            len(allrows.get("tpe", [])),
        ))) if allrows.get("tpe") else {"median_p99_9": None, "max_p99_9": None, "valid_trials": 0},
        "random": dict(zip(("median_p99_9", "max_p99_9", "valid_trials"), (
            float(np.median([r["p99_9"] for r in allrows.get("random", [])])),
            float(np.max([r["p99_9"] for r in allrows.get("random", [])])),
            len(allrows.get("random", [])),
        ))) if allrows.get("random") else {"median_p99_9": None, "max_p99_9": None, "valid_trials": 0},
        "elapsed_min": round((time.time() - t0) / 60, 1),
        "caveats": "VM timing, KVM status unverified, empirical stats; fresh reruns test selection bias",
    }
    if state["aborted"]:
        result["search_aborted"] = "three failed runs in a row"

    try:
        _write_result(root, result)
    except OSError as exc:
        print(f"could not write result.json in {root}: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0 if status == "complete" else 1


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
    return run_matrix(args)


if __name__ == "__main__":
    sys.exit(main())
