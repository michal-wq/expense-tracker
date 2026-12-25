# Security scan

CI scans every built image with [Trivy](https://trivy.dev/) 0.77.0. How the scan
runs, locally and in CI, is described in the
[README](../README.md#continuous-integration).

## Threshold

The build fails on **CRITICAL or HIGH** findings **that have a fix**. These are
serious, and we can solve them by updating. Findings without a fix do not block,
because there is no update to install and they would stop every build. We check
them by hand, as below.

## Result of 25 December 2026

| Scan | CRITICAL | HIGH | Exit code |
| --- | --- | --- | --- |
| CI gate (only findings with a fix) | 0 | 0 | 0, passed |
| All findings | 2 | 87 | not a gate |

The 89 findings are 33 different CVEs, because Trivy counts each affected package.
All are in Debian 12 packages of the base image and none has a fix. The Python
packages have none. Full output:
[trivy-report.txt](evidence/trivy-report.txt).

## The three most severe findings

Selected by severity, then by the highest CVSS score in the report data.

| CVE | Package | Severity (CVSS) | Fixed version |
| --- | --- | --- | --- |
| [CVE-2023-45853](https://avd.aquasec.com/nvd/cve-2023-45853) | `zlib1g` 1:1.2.13.dfsg-1+deb12u1 | CRITICAL (9.8) | none, Debian will not fix it |
| [CVE-2025-7458](https://avd.aquasec.com/nvd/cve-2025-7458) | `libsqlite3-0` 3.40.1-2+deb12u2 | CRITICAL (9.1) | none |
| [CVE-2026-16742](https://avd.aquasec.com/nvd/cve-2026-16742) | `libsystemd0`, `libudev1` 252.39-1~deb12u2 | HIGH (8.8) | none |

**CVE-2023-45853, zlib: not exploitable here.** The bug is in MiniZip, an extra
tool for writing ZIP files. The application does load zlib, but the vulnerable
function is not contained in the installed library (checked in the image).
*Decision: accept.*

**CVE-2025-7458, SQLite: not exploitable here.** An attacker must be able to run
their own SQL in SQLite. The application uses PostgreSQL or memory, never SQLite,
and the running process does not load the library. *Decision: accept.*

**CVE-2026-16742, systemd: not exploitable here.** The bug is in the service
`systemd-homed`, which is not installed in the image. Only two systemd libraries
are, and the application does not load them. *Decision: accept.*

In addition, the container runs as the non-root user `appuser`.

## Limits and follow-up

- The assessment covers three findings, not all 33 CVEs.
- Trivy finds Debian and Python packages. It does not check the C libraries
  bundled inside the `psycopg-binary` package, such as libpq.
- As soon as Debian publishes a fix, the CI gate reports the finding and the
  image must be rebuilt.
