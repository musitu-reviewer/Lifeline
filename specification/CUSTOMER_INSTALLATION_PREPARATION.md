# LIFELINE Hospitality V4 — customer installation preparation (not a release)

**Status: NOT AUTHORIZED FOR CUSTOMER INSTALLATION.** This is a controlled preparation checklist. Do not install the synthetic-only application on customer infrastructure, enter live data, enable payment processing, or claim fiscal/printer compliance.

## Candidate contents and provenance

The approved installation package must contain an exact reviewed source commit, immutable runtime and dependency digests, a full runtime SBOM and license review, both scanner reports, secret-scan results, exact-build application/browser/financial acceptance, encrypted restoration and rollback results, signed integrity manifest, release decision and approved installation instructions. Include no customer information, credentials, keys, raw database dumps or private historical artifacts in public repository or package.

## Site readiness

Record host OS/version and CPU, memory, disk, UPS, LAN and time synchronization. Identify supported OS/runtime and authenticated installer provenance. Record the actual Epson TM-T20III serial/firmware/driver/connection and operator-approved printer test. Obtain approved site configuration, guest-data retention, room tariffs, chart of accounts, opening balances, shift policy, payment/fiscal applicability and staff roles. No real guest or payment data is admitted until approval.

## Recovery and rollback

Retain independently secured encrypted backups and independently managed key custody. Test separate-host restore and financial reconciliation using synthetic data before release. Verify the exact prior supported build and rollback procedure; halt on identity, database, accounting, security or restoration mismatch. The new same-runner fresh-database probe is a bounded recovery regression and is not a separate-host restoration certificate.

## Required release review

All applicable G0–G11 gates in specification/RECOVERY_AND_RELEASE_GATES.md must close on the exact candidate. The customer and independent release reviewer must approve the delivery. Do not substitute the scoped Ubuntu package scan or historical publisher baseline for integrated runtime evidence. Hardware, offline voice, real site acceptance and independent key custody require their own evidence. Mark any absent evidence OPEN; do not ship solely to meet a date.
