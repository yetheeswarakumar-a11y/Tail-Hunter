# MOCK Adversary Search Summary

> **Note**: Executed in `MOCK` mode (`20` trials x `2` repeats, objective = `p99.9` over `n=20000`, deadline = `200.0 us` PROVISIONAL). This is a **MOCK** response test; it does **not** represent real QNX hardware or QEMU latencies.

| Sampler | Repeats | Trials/Repeat | Median Best p99.9 (us) | Min Best | Max Best | Beats Random Median? |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| TPE | 2 | 20 | 471.81 | 471.39 | 472.23 | YES |
| CMAES | 2 | 20 | 350.89 | 348.43 | 353.36 | NO |
| RANDOM | 2 | 20 | 427.34 | 383.29 | 471.39 | baseline |

## Winner's Curse & Fresh EVT Evaluation (TPE Repeat 0 Best Config)

- **Selected worst config**: `{"cpu_hogs": 8, "hog_priority": 30, "flood_rate": 46000, "memory_mb": 64, "crash_at_ms": 2000, "duration_s": 30}`
- **Search-time p99.9 (biased)**: `472.23 us`
- **Fresh 10-seed p99.9 mean ± std**: `480.06 ± 40.80 us` (selection bias = `-7.84 us`)
- **Long fresh run (`n=200000`)**: `p99.9 = 484.65 us`, `max = 2406.14 us`
- **Fresh EVT fit (`q=0.99`)**: `u=134.13 us`, `xi=0.2063`, `sigma=115.38`, `n_exc=2000`
- **Deadline `200.0 us`**: EVT `P(miss) = 5.83e-03` (95% block-bootstrap CI `[5.48e-03, 6.12e-03]`), Empirical `P(miss) = 5.88e-03`
- **Fresh diagnostics**: `stability=True`, `qq=True`, `independence=True` (`theta=0.952`), `sufficiency=True` (`status=ok`)
