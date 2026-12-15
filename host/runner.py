import json
import pathlib
import shutil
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


def run_mock_adversarial(cfg, n=20000):
    """MOCK latencies in microseconds with non-monotone / interacting stress response. Not real QNX data.

    Response model (MOCK):
    - Priority & core threshold: hogs only contend when hog_priority >= 20 (assumed safety priority)
      and cpu_hogs > 2 (assumed cores).
    - Non-monotone priority band: prio_factor = exp(-((hog_priority - 32) / 14)^2) for hog_priority >= 20,
      else 0.0 (peaks near 32; at 63 hogs starve the flooder/background instead of hitting safety IPC).
    - Non-monotone IPC flood: flood_stress = (flood_rate / 20000) * exp(-0.5 * (max(0, flood_rate - 38000) / 12000)^2)
      (queueing peaks near 38k msg/s; extreme rates trigger drop-early backpressure).
    - Superlinear interaction: effective_hogs = max(0, cpu_hogs - 2) * prio_factor interacts with flood_stress
      via 0.25 * effective_hogs * flood_stress in the GPD spike scale (2% spikes, xi=0.22).
    - Memory pressure threshold: memory_mb > 160 triggers a rare (0.5%) large GPD spike mode (xi=0.25,
      scale=55 + 0.35 * (memory_mb - 160)).
    """
    rng = np.random.default_rng(cfg.get("seed"))
    cpu_hogs = int(cfg["cpu_hogs"])
    hog_priority = int(cfg["hog_priority"])
    flood_rate = float(cfg["flood_rate"])
    memory_mb = float(cfg["memory_mb"])

    if hog_priority >= 20 and cpu_hogs > 2:
        prio_factor = float(np.exp(-((hog_priority - 32.0) / 14.0) ** 2))
        eff_hogs = (cpu_hogs - 2) * prio_factor
    else:
        eff_hogs = 0.0

    flood_excess = max(0.0, flood_rate - 38000.0)
    flood_stress = (flood_rate / 20000.0) * float(np.exp(-0.5 * (flood_excess / 12000.0) ** 2))

    base = rng.lognormal(mean=np.log(38.0 + 3.0 * eff_hogs), sigma=0.25, size=n)

    scale_main = 15.0 * (1.0 + 0.35 * eff_hogs + 0.40 * flood_stress + 0.25 * eff_hogs * flood_stress)
    spikes_main = rng.random(n) < 0.02
    tail_main = genpareto.rvs(c=0.22, scale=scale_main, size=n, random_state=rng)

    if memory_mb > 160.0:
        scale_mem = 55.0 + 0.35 * (memory_mb - 160.0)
        spikes_mem = rng.random(n) < 0.005
        tail_mem = genpareto.rvs(c=0.25, scale=scale_mem, size=n, random_state=rng)
    else:
        spikes_mem = np.zeros(n, dtype=bool)
        tail_mem = 0.0

    return base + np.where(spikes_main, tail_main, 0.0) + np.where(spikes_mem, tail_mem, 0.0)


def run_real(cfg, cmd_template, save_dir="results", prefix="real"):
    """Invoke the target runner via a command template with {cfg} and {out} placeholders.

    Copies latencies.csv and summary.json (if produced) to save_dir and returns (latencies, summary).
    """
    with tempfile.TemporaryDirectory() as d:
        tmp_dir = pathlib.Path(d)
        cfg_path = tmp_dir / "cfg.json"
        cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
        subprocess.run(cmd_template.format(cfg=cfg_path, out=d), shell=True, check=True)

        lat_src = tmp_dir / "latencies.csv"
        sum_src = tmp_dir / "summary.json"
        latencies = np.loadtxt(lat_src)
        summary = json.loads(sum_src.read_text(encoding="utf-8")) if sum_src.exists() else None

        if save_dir is not None:
            dest_dir = pathlib.Path(save_dir)
            dest_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(lat_src, dest_dir / f"{prefix}_latencies.csv")
            if sum_src.exists():
                shutil.copy2(sum_src, dest_dir / f"{prefix}_summary.json")

        return latencies, summary


def run(cfg, mode="mock", **kw):
    if mode == "mock":
        return run_mock(cfg)
    if mode == "mock_adversarial":
        n = kw.get("n", 20000)
        return run_mock_adversarial(cfg, n=n)
    return run_real(cfg, **kw)
