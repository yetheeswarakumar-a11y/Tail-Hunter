# UNBREAKABLE — Demo Script

## Demo objective

Walk through the retained four-defense REAL QNX evidence and show how to verify its archive without extracting over original results or running an experiment. A live QNX run is optional and is **not represented as tested or currently safe to start**.

## Offline evidence walkthrough

Run these commands from the repository root in WSL/Linux:

```sh
sha256sum -c results/real/matrix_20261215_full_backup.sha256
tar -tzf results/real/matrix_20261215_full_backup.tar.gz \
  | grep -E 'matrix_20261215_full/(none|sporadic|affinity|guardian)/(result\.json|trials_(tpe|random)\.csv|long/(cfg\.json|run/(latencies\.csv|summary\.json)))$'
```

**Expected:** checksum `1478afc595478e379736e86fa08427c560ebff0296143eb102b4cb817b1411ae`; the listing filter returns 24 optimizer/validation files across the four defense trees. These commands only read the archive; they do not extract it.

**Explain:** the archive contains all four completed matrix evidence sets: 30 valid trials per optimizer, five fresh re-runs, and one long validation. No optimizer trial failures were recorded; that does not mean there were no deadline misses.

To display a retained validation summary without extracting it:

```sh
tar -xOf results/real/matrix_20261215_full_backup.tar.gz \
  results/real/matrix_20261215_full/guardian/long/run/summary.json
```

To show the beginning of the underlying sample file (the archive member itself is larger):

```sh
tar -xOf results/real/matrix_20261215_full_backup.tar.gz \
  results/real/matrix_20261215_full/guardian/long/run/latencies.csv \
  | sed -n '1,8p'
```

Then open [FINAL_RESULTS.md](FINAL_RESULTS.md) and [EVALUATION_PLAN.md](EVALUATION_PLAN.md). Explain that the values are in microseconds, that a miss is strictly `lateness > 5,000 µs`, and that wake-up lateness is not end-to-end response time.

**Environment note:** Person A reports QNX 8.0.0, two CPUs at approximately 2,290 MHz each, and `pidin syspage` `nsec_inc:000f4240`, a 1 ms system clock increment. That increment does not establish hardware timer precision. Person A also reports QEMU arguments `-smp 2 -m 1G`; actual KVM status was not independently measured. Keep these reported environment facts separate from the archive's raw timing results.

### Windows PowerShell checksum alternative

From the repository root:

```powershell
Get-FileHash .\results\real\matrix_20261215_full_backup.tar.gz -Algorithm SHA256
Get-Content .\results\real\matrix_20261215_full_backup.sha256
```

Compare the hash output with `1478afc595478e379736e86fa08427c560ebff0296143eb102b4cb817b1411ae`.

## Showing the defense configurations

Use the four rows in [PRESENTATION.md](PRESENTATION.md) and the four archived directory names (`none`, `sporadic`, `affinity`, `guardian`). The configurations represent the defenses used in the matrix; they do not prove general effectiveness or matched-workload causality.

## Live QNX demonstration status

This demonstration is designed to work entirely offline and does not depend on a live QNX target. Person A's latest inspection reported that QEMU was still running, while no matching matrix/runner script processes were found at that inspection time. Do not start a live run or interact with or terminate that QEMU process for this demo. This is a point-in-time report, not a permanent process-state guarantee. Any future live run needs separate Person A approval and is a new experiment, not reproduction of the archived matrix.

## Fallback if live QNX is unavailable

Use the checksum, archive-listing, and `tar -xOf` commands above; show the verified results table in [FINAL_RESULTS.md](FINAL_RESULTS.md). State plainly that the demo is an offline evidence walkthrough. Do not use screenshots as substitutes for raw data or present MOCK/SYNTHETIC results as QNX measurements.

## Expected verified takeaways

- Guardian recorded 0/12,000 misses in its long validation (maximum 3,780 µs), and zero misses in five separate 1,200-sample fresh runs.
- Affinity's long validation recorded 19/12,000 misses, and one fresh run had a p99.9 of 220.3 ms.
- None and Sporadic had severe interference in their selected-configuration fresh runs and long validations.
- These are finite observations from selected, non-matched configurations; they are not hard-real-time guarantees.
- Guardian's archived long-run configuration uses seed `99999`; it is not the optimizer sampler seed. The source defaults the optimizer seed to `1`, and recovered evidence supports that sampler seed for `none`, `sporadic`, and `affinity` only. Guardian's original optimizer sampler seed and exact original matrix command remain unverified.
