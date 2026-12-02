# MOCK Extrapolation Check (p_miss ~ 1e-5)

> **Note**: This is a **MOCK** check using `run_mock_adversarial` on the TPE repeat-0 worst config (`results/adversary_worst_config.json`). It does **not** represent real QNX latencies.

- **Worst config (MOCK)**: `{"cpu_hogs": 8, "hog_priority": 35, "flood_rate": 44500, "memory_mb": 32, "crash_at_ms": 2000, "duration_s": 30}`
- **20M-sample reference**: `10 x 2,000,000` samples (seeds `500000..500009`), deadline `d = 1974.97 us`, `200/20000000` exceedances -> `P_ref(miss) = 1.0000e-05`
- **Fresh EVT runs**: `R=30` independent runs (`n=200000`, `q=0.99`, `B=100`, seeds `600000..600029`, runtime `30.0s`)

| Metric | Value (MOCK) |
| --- | ---: |
| Reference P(miss > 1974.97 us) | 1.0000e-05 |
| Median EVT estimate | 1.0367e-05 |
| Mean EVT estimate | 1.1018e-05 |
| Median log10(est / truth) | +0.0156 |
| Fraction underestimating truth | 43.3% (13/30) |
| 95% block-bootstrap CI coverage | 93.3% (28/30) |
| Mean CI width | 1.3664e-05 |
| Runs with 0 empirical exceedances | 5/30 |
| Runs with < 5 empirical exceedances | 29/30 |
