# MOCK Adversary Search Summary

> **Note**: Executed in `MOCK` mode (`60` trials x `5` repeats, objective = `p99.9` over `n=20000`, deadline = `200.0 us` PROVISIONAL). This is a **MOCK** response test; it does **not** represent real QNX hardware or QEMU latencies.

| Sampler | Repeats | Trials/Repeat | Median Best p99.9 (us) | Min Best | Max Best | Beats Random Median? |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| TPE | 5 | 60 | 561.46 | 489.27 | 601.25 | YES |
| CMAES | 5 | 60 | 539.88 | 490.35 | 568.65 | YES |
| RANDOM | 5 | 60 | 477.56 | 407.18 | 519.07 | baseline |

## Winner's Curse & Fresh EVT Evaluation (TPE Repeat 0 Best Config)

- **Selected worst config**: `{"cpu_hogs": 8, "hog_priority": 35, "flood_rate": 44500, "memory_mb": 32, "crash_at_ms": 2000, "duration_s": 30}`
- **Search-time p99.9 (biased)**: `515.22 us`
- **Fresh 10-seed p99.9 mean ± std**: `481.28 ± 40.87 us` (selection bias = `+33.94 us`)
- **Long fresh run (`n=200000`)**: `p99.9 = 485.63 us`, `max = 2415.17 us`
- **Fresh EVT fit (`q=0.99`)**: `u=133.81 us`, `xi=0.2052`, `sigma=116.09`, `n_exc=2000`
- **Deadline `200.0 us`**: EVT `P(miss) = 5.83e-03` (95% block-bootstrap CI `[5.48e-03, 6.13e-03]`), Empirical `P(miss) = 5.89e-03`
- **Fresh diagnostics**: `stability=True`, `qq=True`, `independence=True` (`theta=0.952`), `sufficiency=True` (`status=ok`)
