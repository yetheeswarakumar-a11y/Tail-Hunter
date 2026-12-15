import argparse
import json
import math
import pathlib
import re
import sys

import numpy as np


REQUIRED_SUMMARY_KEYS = ("n_samples", "restarts", "recovery_ms", "dropped")
_INT_RE = re.compile(r"^[+-]?[0-9]+$")
_MAX_LATENCY = int(np.iinfo(np.int64).max)


def validate_contract(latencies_path, summary_path, min_rows=1000):
    """Validate latencies.csv and summary.json against the target/host interface contract."""
    if not isinstance(min_rows, int) or isinstance(min_rows, bool) or min_rows < 0:
        return False, "CONTRACT FAIL: min_rows must be a non-negative integer"

    lat_p = pathlib.Path(latencies_path)
    sum_p = pathlib.Path(summary_path)

    if not lat_p.exists():
        return False, f"CONTRACT FAIL: latencies file not found: {lat_p}"
    if not sum_p.exists():
        return False, f"CONTRACT FAIL: summary file not found: {sum_p}"

    raw_lines = lat_p.read_text(encoding="utf-8").splitlines()
    if not raw_lines:
        return False, f"CONTRACT FAIL: latencies file is empty: {lat_p}"

    values = []
    for idx, line in enumerate(raw_lines, start=1):
        s = line.strip()
        if not s:
            return False, f"CONTRACT FAIL: blank line at line {idx} in {lat_p}"
        if not _INT_RE.match(s):
            return False, (
                f"CONTRACT FAIL: line {idx} in {lat_p} is not a strict integer ({s!r}); "
                "must have no header, no floats, and no NaN"
            )
        try:
            val = int(s)
        except ValueError:
            return False, f"CONTRACT FAIL: line {idx} in {lat_p} is outside the supported integer range"
        if val < 0:
            return False, f"CONTRACT FAIL: negative latency {val} at line {idx} in {lat_p}"
        if val > _MAX_LATENCY:
            return False, f"CONTRACT FAIL: latency at line {idx} exceeds the supported int64 range"
        values.append(val)

    n_rows = len(values)
    if n_rows < min_rows:
        return False, f"CONTRACT FAIL: expected at least {min_rows} rows in {lat_p}, got {n_rows}"

    arr = np.asarray(values, dtype=np.int64)
    if arr.max() > arr.min() and n_rows >= 100:
        diffs = np.diff(arr)
        if np.all(diffs >= 0) or np.all(diffs <= 0):
            return False, (
                f"CONTRACT FAIL: {lat_p} appears value-sorted (monotonic); "
                "latencies must be in time order for independence diagnostics"
            )

    try:
        summary = json.loads(sum_p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return False, f"CONTRACT FAIL: invalid JSON in {sum_p}: {exc}"

    if not isinstance(summary, dict):
        return False, f"CONTRACT FAIL: {sum_p} must be a JSON object"

    missing = [k for k in REQUIRED_SUMMARY_KEYS if k not in summary]
    if missing:
        return False, f"CONTRACT FAIL: missing required keys in {sum_p}: {missing}"

    n_samples = summary["n_samples"]
    if not isinstance(n_samples, int) or isinstance(n_samples, bool):
        return False, f"CONTRACT FAIL: n_samples must be an int, got {type(n_samples).__name__}"
    if n_samples != n_rows:
        return False, f"CONTRACT FAIL: n_samples ({n_samples}) != CSV row count ({n_rows})"

    for key in ("restarts", "dropped"):
        val = summary[key]
        if not isinstance(val, int) or isinstance(val, bool) or val < 0:
            return False, f"CONTRACT FAIL: {key} must be a non-negative int, got {val!r}"

    rec = summary["recovery_ms"]
    if not isinstance(rec, list):
        return False, f"CONTRACT FAIL: recovery_ms must be a list, got {type(rec).__name__}"
    for i, item in enumerate(rec):
        if not isinstance(item, (int, float)) or isinstance(item, bool) or item < 0:
            return False, f"CONTRACT FAIL: recovery_ms[{i}] must be a finite non-negative number, got {item!r}"
        try:
            finite = math.isfinite(float(item))
        except OverflowError:
            finite = False
        if not finite:
            return False, f"CONTRACT FAIL: recovery_ms[{i}] must be a finite non-negative number, got {item!r}"

    return True, (
        f"CONTRACT OK: {n_rows} non-negative integer samples (min={int(arr.min())}, max={int(arr.max())} us), "
        f"n_samples={n_samples}, restarts={summary['restarts']}, dropped={summary['dropped']}"
    )


def main():
    parser = argparse.ArgumentParser(description="Validate target latencies.csv and summary.json contract.")
    parser.add_argument("pos_latencies", nargs="?", help="Optional positional path to latencies.csv")
    parser.add_argument("pos_summary", nargs="?", help="Optional positional path to summary.json")
    parser.add_argument("--latencies", default=None, help="Path to latencies.csv")
    parser.add_argument("--summary", default=None, help="Path to summary.json")
    parser.add_argument("--min-rows", type=int, default=1000, help="Minimum required CSV rows (default 1000)")
    args = parser.parse_args()

    lat_path = args.latencies or args.pos_latencies or "results/real_worst_latencies.csv"
    sum_path = args.summary or args.pos_summary or "results/real_worst_summary.json"

    ok, msg = validate_contract(lat_path, sum_path, min_rows=args.min_rows)
    print(msg)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
