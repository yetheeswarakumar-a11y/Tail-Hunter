# Evidence Archive Provenance

## Files and integrity

- Archive: [`results/real/matrix_20261215_full_backup.tar.gz`](../results/real/matrix_20261215_full_backup.tar.gz)
- Checksum: [`results/real/matrix_20261215_full_backup.sha256`](../results/real/matrix_20261215_full_backup.sha256)
- Expected SHA-256: `1478afc595478e379736e86fa08427c560ebff0296143eb102b4cb817b1411ae`

The archive contains the `none`, `sporadic`, `affinity`, and `guardian` experiment trees and associated matrix evidence. Its member listing includes 30 TPE trial directories, 30 Random trial directories, five fresh-run directories, long-validation files, and result metadata for each defense. The archive was listed without extraction. Its SHA-256 was recomputed and matched the expected checksum above.

To recheck integrity on Windows:

```powershell
Get-FileHash .\results\real\matrix_20261215_full_backup.tar.gz -Algorithm SHA256
```

Compare the result with the expected SHA-256 above or verify the supplied checksum file with `sha256sum -c results/real/matrix_20261215_full_backup.sha256` in an environment that provides `sha256sum`. To inspect member names without extracting, use `tar -tzf results/real/matrix_20261215_full_backup.tar.gz`.

## Directly archived evidence

The archived measurements are empirical QNX periodic timer wake-up lateness in microseconds. They are not end-to-end sensor-to-alert response measurements, a certified hard-real-time guarantee, or evidence of certification. A deadline miss is lateness strictly greater than 5,000 µs.

The matrix configurations record `crash_at_ms=0`; crash injection was disabled, so this matrix does not evaluate crash recovery. The archive's Guardian optimizer evidence includes a TPE trial with p99.9 lateness of `243,459.587 µs`. That outlier did not recur in the five fresh runs of the selected Guardian configuration or its long validation. These are finite observations; the evidence does not establish a cause or guarantee future behavior.

Guardian's archived long-validation configuration records seed `99999`. This is distinct from optimizer sampler seed `1`. Recovered source defaults and shell history support sampler seed `1` for three defenses, but Guardian's exact original matrix command was not recovered; do not infer its executed sampler seed from the long-validation seed.

## Person A-reported environment observations

Person A reported QNX 8.0.0 and a `pidin syspage` value of `nsec_inc:000f4240`. Interpreted as hexadecimal, this is a 1,000,000 ns (1 ms) system clock increment. It does not specify hardware timer precision, actual wake-up accuracy, or a hard-real-time guarantee.

Person A also reported QEMU arguments including `-smp 2 -m 1G`. The recovered invocation had no explicit KVM accelerator option, and `/dev/kvm` was not readable by Person A. Although archived `result.json` files contain the phrase “no KVM,” actual KVM acceleration status was not independently measured and remains unverified.

These environment details are reported observations, not independently retained measurements in the archive.

## Unresolved provenance

- The exact Guardian matrix CLI command and its optimizer sampler seed were not recovered.
- The exact source working-tree revision at experiment execution time is unverified. A candidate repository revision does not establish which working tree was executed.
- The archive and checksum establish file integrity and provide retained evidence; they do not independently establish the full execution environment or source provenance.
