import json
import numpy as np
from runner import run
from evt import fit_pot, p_miss, block_bootstrap_ci

cfg = json.load(open("interface/example_config.json"))
x = run(cfg, mode="mock")
DEADLINE = 200  # microseconds

print("[MOCK DATA] samples:", len(x), "| median:", round(float(np.median(x)), 1),
      "| p99.99:", round(float(np.quantile(x, 0.9999)), 1), "| max:", round(float(x.max()), 1))

fit = fit_pot(x, q=0.99)
print("GPD fit:", {k: round(float(v), 4) for k, v in fit.items()})
print("EVT P(miss > %d us): %.2e" % (DEADLINE, p_miss(DEADLINE, fit)))
print("Empirical P(miss):   %.2e" % np.mean(x > DEADLINE))
lo, hi = block_bootstrap_ci(x, DEADLINE)
print("95%% CI: [%.2e, %.2e]" % (lo, hi))

np.savetxt("results/mock_latencies.csv", x, fmt="%.1f")
