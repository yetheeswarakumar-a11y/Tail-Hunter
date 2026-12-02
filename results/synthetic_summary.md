# SYNTHETIC EVT Validation Summary

> **Note**: All results below are **SYNTHETIC** data generated from known GPD mixtures (`q=0.97`, `target_p=1e-04`, `R=20`, `B=50`, runtime `165.3s`).

| Scenario | n | xi | Deadline (us) | Truth | Median Est | Med Rel Err | P90 Rel Err | CI Coverage | Mean CI Width | Fail Frac | Stab | QQ | Indep | Suff | theta (seed 0) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | :---: | :---: | ---: |
| SYNTHETIC: Baseline | 20000 | 0.2 | 346.57 | 1.00e-04 | 9.33e-05 | 34.9% | 71.1% | 90.0% | 1.59e-04 | 0.000 | FAIL | PASS | PASS | PASS | 0.853 |
| SYNTHETIC: Heavier tail | 20000 | 0.5 | 954.43 | 1.00e-04 | 9.57e-05 | 29.0% | 67.9% | 95.0% | 1.46e-04 | 0.000 | FAIL | PASS | PASS | PASS | 0.853 |
| SYNTHETIC: Short sample | 2000 | 0.2 | 346.57 | 1.00e-04 | 7.79e-05 | 78.2% | 132.0% | 85.0% | 3.63e-04 | 0.000 | FAIL | PASS | PASS | PASS | 0.783 |
| SYNTHETIC: Short + heavy | 2000 | 0.5 | 954.43 | 1.00e-04 | 8.50e-05 | 76.0% | 112.8% | 85.0% | 3.69e-04 | 0.000 | FAIL | FAIL | PASS | PASS | 0.783 |
| SYNTHETIC: Light tail | 20000 | -0.1 | 192.57 | 1.00e-04 | 8.59e-05 | 41.6% | 81.1% | 80.0% | 1.63e-04 | 0.000 | FAIL | PASS | PASS | PASS | 0.853 |
| SYNTHETIC: Dependence | 20000 | 0.2 | 346.57 | 1.00e-04 | 9.88e-05 | 33.6% | 52.2% | 100.0% | 1.60e-04 | 0.000 | FAIL | PASS | FAIL | PASS | 0.217 |

## Where the Estimator Breaks

Under the ideal Baseline (n=20000, xi=0.2), POT at q=0.97 achieves 90.0% CI coverage with median estimate 9.33e-05 (truth 1.00e-04, median rel. error 34.9%). With small samples, variance explodes: Short sample (n=2000, 60 exceedances) yields p90 rel. error 132.0% and 85.0% coverage (mean CI width 3.63e-04); Short + heavy (n=2000, xi=0.5) degrades to p90 rel. error 112.8%, coverage 85.0%, and mean CI width 3.69e-04. With a heavy tail at large n (xi=0.5, n=20000), median rel. error is 29.0% (p90 67.9%) and coverage is 95.0%, while wide CIs (mean width 1.46e-04) reflect extreme-tail uncertainty. With a bounded/light tail (xi=-0.1), coverage is 80.0% with median rel. error 41.6% (p90 81.1%): fitted negative-xi upper endpoints occasionally sit below or near the target deadline. Under temporal clustering (Dependence, extremal index theta=0.217), the independence diagnostic flags the violation (diag_indep=False), and CI coverage is 100.0% (p90 rel. error 52.2%), showing how clustering reduces the effective sample size of independent tail excursions.
