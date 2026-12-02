import json
import pathlib
import subprocess
import tempfile

import numpy as np
from scipy.stats import genpareto


def run_mock(cfg, n=20000):
    """MOCK latencies in microseconds. Not real QNX data."""
    rng = np.random.default_rng(cfg.get("seed"))
    load = 1 + 0.3 * cfg["cpu_hogs"] + cfg["flood_rate"] / 20000
    base = rng.lognormal(mean=np.log(40), sigma=0.25, size=n)
    spikes = rng.random(n) < 0.02
    tail = genpareto.rvs(c=0.2, scale=15 * load, size=n, random_state=rng)
    return np.where(spikes, base + tail, base)


def run_real(cfg, cmd_template):
    """Invoke A's runner via a command template with {cfg} and {out} placeholders."""
    with tempfile.TemporaryDirectory() as d:
        cfg_path = pathlib.Path(d) / "cfg.json"
        cfg_path.write_text(json.dumps(cfg))
        subprocess.run(cmd_template.format(cfg=cfg_path, out=d), shell=True, check=True)
        return np.loadtxt(pathlib.Path(d) / "latencies.csv")


def run(cfg, mode="mock", **kw):
    return run_mock(cfg) if mode == "mock" else run_real(cfg, **kw)
