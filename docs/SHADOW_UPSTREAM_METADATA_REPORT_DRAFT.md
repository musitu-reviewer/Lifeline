# Shadow vulnerability-data discrepancy — maintainer report draft (not submitted)

## Scope

Ubuntu 26.04 LTS, source package shadow, binary packages passwd and login.defs, CVE-2026-150246.

## Observed discrepancy

The signed Ubuntu archive supplied version 1:4.17.4-2ubuntu3.2. The qualification independently confirmed package bytes against signed APT metadata, installed integrity and positive scanner inventory coverage. The Ubuntu security notice referenced by the qualification is USN-9867-1.

Both unfiltered scanners continue to flag the two binary packages as HIGH. The Canonical OSV record last reported modified 2026-12-15T12:00:00Z and contains an introduced event without a fixed event for Ubuntu 26.04 LTS.

Please confirm the corrected version and synchronize the applicable machine-readable vulnerability records if the signed update is the intended fix. No assertion of vulnerability absence is made solely from a version string.

## Reproducible defensive evidence

- Signed package qualification: https://github.com/musitu-reviewer/Lifeline/actions/runs/50025995506
- Completed cumulative qualification: https://github.com/musitu-reviewer/Lifeline/actions/runs/50017140217
- Dependency solver diagnostic: https://github.com/musitu-reviewer/Lifeline/actions/runs/50034377241
- Canonical OSV record: https://github.com/canonical/ubuntu-security-notices/blob/main/osv/cve/2026/UBUNTU-CVE-2026-150246.json
- Ubuntu notice: https://ubuntu.com/security/notices/USN-9867-1

The solver confirms removal would remove MariaDB, Redis and Python OpenCV from the application configuration. No package removal, finding suppression, ignore entry or release exception was made. This draft is a request for metadata verification, not a vulnerability disclosure or a release approval.
