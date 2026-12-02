# SYNTHETIC EVT Validation Summary

> **Note**: All results below are **SYNTHETIC** data generated from known GPD mixtures (`q=0.97`, `target_p=1e-04`, `workers=6`, runtime `1010.2s`). Single n=20000 rep at B=200 took 6.19s (est. 123.9 min seq / ~31.0 min parallel > 20 min); reduced bootstrap resamples to B=100 for slow n=20000 scenarios while keeping R=200 across all scenarios and B=200 for n=2000.

| Scenario | n | xi | R | B | Deadline (us) | Truth | Median Est | Med Rel Err | P90 Rel Err | CI Coverage | Mean CI Width | Fail Frac | Stab | QQ | Indep | Suff | theta (seed 0) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | :---: | :---: | ---: |
| SYNTHETIC: Baseline | 20000 | 0.2 | 200 | 100 | 346.57 | 1.00e-04 | 9.37e-05 | 30.1% | 70.9% | 90.0% | 1.59e-04 | 0.000 | FAIL | PASS | PASS | PASS | 0.853 |
| SYNTHETIC: Heavier tail | 20000 | 0.5 | 200 | 100 | 954.43 | 1.00e-04 | 9.37e-05 | 27.7% | 65.2% | 91.5% | 1.46e-04 | 0.000 | FAIL | PASS | PASS | PASS | 0.853 |
| SYNTHETIC: Short sample | 2000 | 0.2 | 200 | 200 | 346.57 | 1.00e-04 | 5.06e-05 | 84.0% | 191.5% | 78.5% | 3.94e-04 | 0.000 | FAIL | PASS | PASS | PASS | 0.783 |
| SYNTHETIC: Short + heavy | 2000 | 0.5 | 200 | 200 | 954.43 | 1.00e-04 | 5.63e-05 | 73.0% | 191.1% | 82.5% | 4.04e-04 | 0.000 | FAIL | FAIL | PASS | PASS | 0.783 |
| SYNTHETIC: Light tail | 20000 | -0.1 | 200 | 100 | 192.57 | 1.00e-04 | 9.33e-05 | 36.2% | 80.7% | 86.5% | 1.67e-04 | 0.000 | FAIL | PASS | PASS | PASS | 0.853 |
| SYNTHETIC: Dependence | 20000 | 0.2 | 200 | 100 | 346.57 | 1.00e-04 | 9.56e-05 | 31.6% | 70.0% | 94.5% | 1.67e-04 | 0.000 | FAIL | PASS | FAIL | PASS | 0.217 |

## Where the Estimator Breaks

Under the ideal Baseline (n=20000, xi=0.2), POT at q=0.97 achieves 90.0% CI coverage with median estimate 9.37e-05 (truth 1.00e-04, median rel. error 30.1%, p90 rel. error 70.9%, mean CI width 1.59e-04). With small samples, uncertainty grows substantially: Short sample (n=2000, 60 exceedances) yields p90 rel. error 191.5% and 78.5% coverage (mean CI width 3.94e-04); Short + heavy (n=2000, xi=0.5) yields p90 rel. error 191.1%, coverage 82.5%, and mean CI width 4.04e-04. With a heavy tail at large n (xi=0.5, n=20000, deadline 954.4 us), median rel. error is 27.7% (p90 65.2%), coverage is 91.5%, and mean CI width is 1.46e-04. With a bounded/light tail (xi=-0.1), coverage is 86.5% with median rel. error 36.2% (p90 80.7%): fitted negative-xi upper endpoints can sit near or below the target deadline. Under temporal clustering (Dependence, extremal index theta=0.217), the independence diagnostic flags the violation (diag_indep=False), and CI coverage is 94.5% (med rel. error 31.6%, p90 rel. error 70.0%, mean CI width 1.67e-04). Across all scenarios, threshold stability over q=0.90..0.99 failed on seed 0 because quantiles 0.90..0.94 mix the Uniform(20, 100) body into the fit below the true spike onset (q=0.95).
