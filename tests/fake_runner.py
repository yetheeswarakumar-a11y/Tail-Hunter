"""CONTRACT TEST STAND-IN for Person A's QNX runner.

Reads a JSON config path and an output directory from argv, generates MOCK latencies via
run_mock_adversarial, and writes contract-conforming latencies.csv (positive integer us,
no header, time-ordered) and summary.json. Not real QNX data.
"""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np

from host.runner import run_mock_adversarial


def main():
    if len(sys.argv) < 3:
        print("Usage: python tests/fake_runner.py <cfg.json> <out_dir>", file=sys.stderr)
        sys.exit(2)

    cfg_path = pathlib.Path(sys.argv[1])
    out_dir = pathlib.Path(sys.argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)

    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    n_samples = int(cfg.get("n_samples", 20000))
    raw = run_mock_adversarial(cfg, n=n_samples)
    lat_int = np.maximum(1, np.rint(raw).astype(np.int64))

    np.savetxt(out_dir / "latencies.csv", lat_int, fmt="%d")

    crash_ms = int(cfg.get("crash_at_ms", 0))
    restarts = 1 if crash_ms > 0 else 0
    recovery_ms = [12.4] if restarts > 0 else []
    summary = {
        "n_samples": int(len(lat_int)),
        "restarts": restarts,
        "recovery_ms": recovery_ms,
        "dropped": 0,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
