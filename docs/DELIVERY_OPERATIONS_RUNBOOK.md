# LIFELINE Hospitality V4 — internal operations and recovery runbook

**Status: synthetic qualification only; not a production installer.** The retained Docker image pair is a qualified internal baseline, not a provisioned customer server. Do not point this build at Redsun's live guests, books, printers, or payment accounts.

## Approved baseline and installation boundary

- Source revision: `19c495b8e5c788cd81bd2991dad1ff936eab44e827abc60c905df1954e327970`.
- Source qualification: https://github.com/musitu-reviewer/Lifeline/actions/runs/50294160897 (the backup receipt step failed after acceptance; its exact acceptance evidence is preserved).
- Independent recovery: https://github.com/musitu-reviewer/Lifeline/actions/runs/50315378845.
- Obtain the full image pair from the existing owner-controlled encrypted B2 repository, never from a public artifact or mutable tag. The recovery snapshot, package digest, both image IDs and archive digests are recorded in the adjacent manifest.
- Authorized staging host: isolated Linux x86-64 Docker environment, with available memory and disk checked before recovering the package. The prior test used separate application and model containers, loopback-only services, non-root application identity, and offline model execution. Physical sizing and performance must be measured on customer hardware. Do not run a privileged container or change the host's isolation policy.

## Internal restoration sequence

1. Retrieve the exact receipt and acceptance report from the preserved recovery checkpoint. Verify manifest checksums and provenance against the recorded GitHub runs.
2. Use the owner-controlled Restic repository and its separately held password, with a restricted recovery credential. Use authenticated read-only recovery, and restore to a fresh private directory. Check the recovered package length and SHA-256, both member archive hashes and exact Docker layer/config identities. The approved CI recovery uses `ci/reconcile_b2_snapshot.py` and `ci/b2_runtime_pair.py`; these are guarded CI tools, not arbitrary production shell entrypoints.
3. Load the verified archive pair with the original image registrations absent; compare actual image IDs to the manifest. Keep the application and model offline. Run non-root smoke and the approved synthetic native acceptance harness. Do not substitute packages, rebuild the image, or load a customer backup into this fixture.
4. Record recovery elapsed time, host identity, images, native record reconciliation and the resulting evidence hashes. A successful image load is not proof of restored financial data. Repeat the separate-host native database/attachment recovery on the exact pair before acceptance.
5. Keep the recovered plaintext archives in private temporary storage only. Do not delete the offsite snapshot or create a second permanent upload under the 10 GB constraint.

## Operator manual — synthetic training environment

Use the authenticated reception room board with the authorized Reception role. Select the approved synthetic guest, quote a stay, confirm room and duration, then check in. Read back the active stay and countdown after refresh. Extend, acknowledge overdue alerts, and check out through the authorized UI. Never use browser state alone as financial authority. If an action times out, retain the original request reference and reconcile server state before retrying. Do not create a new payment reference to force a response.

The cashier sequence is open shift, verify the active guest-bound folio, create the native invoice, post approved synthetic USD cash/tender, read back settlement and receipt intent, reconcile totals against native GL and close the shift only when differences are resolved. A bank transfer fixture is not provider settlement. No real payment, fiscal receipt, refund or physical printing is admitted by this candidate. Escalate any variance or unknown transaction outcome to the manager; preserve native records and evidence.

Tari is a local read-only room-status assistant. Verify spoken and text results against the authoritative room board. It must abstain from refunds, financial mutation and unsupported requests. Flow is qualified in bounded offline sessions, with tenant separation and no tools enabled in the accepted fixture. Do not enable external tools or data sharing without a separately reviewed production policy.

## Administrator manual and production conversion gate

The current source hard-locks the site to lifeline-v4.test, lifeline_synthetic_demo=1, UTC, a single synthetic guest/company/item and a synthetic selling price list. Setting a flag is not a production migration. Preserve the gate until a separate production admission implementation, permission model, approved account/guest/tariff mapping, fiscal and tax rules, customer-specific configuration and real-data acceptance are reviewed and qualified. Do not change or remove the guard merely to launch.

For the eventual customer deployment, validate named property and owner authority, unique site and tenant identity, restricted reception/manager users (no shared Administrator), reviewed account and payment mappings, currency/tax policy, clock and business-day handling, TLS, persistent database and site-file volumes, scheduler operation, local AI endpoint and least-privilege network policy. Provision secrets outside source and artifacts; never reuse CI credentials or fixture passwords. Require approved configuration and exact installer evidence before enabling any live workflow.

## Key custody and continuity

The existing Backup environment proves synthetic encrypted archive recovery, not production key custody. The owner must designate named custodians and a separate recovery location, establish restricted operational and read-only recovery identities, store encryption material outside the archive and CI logs, and demonstrate recovery after loss of the primary operator or machine. Test the actual procedure with a disposable encrypted backup before admitting customer data; record only key identifiers, custodian authorization and test outcome, never secret values. Maintain an independent offline copy of recovery instructions and checkpoint identities. Rotate/revoke credentials under an approved, tested procedure; do not destroy the sole working key or alter the retained snapshot.

Before opening the hotel system, agree RPO/RTO and support escalation with Redsun, schedule backup and reconciliation checks, and rehearse a clean-host restore using synthetic state. During outage, suspend uncertain payments and preserve a numbered manual exception log; reconcile native ledger and receipts before re-entering anything.

## Upgrade and rollback

Admit two exact qualified versions, encrypted pre-upgrade state and a tested rollback procedure before migration. Require actual success, controlled post-migration failure (86), and controlled interrupted acceptance (143) evidence with fresh native schemas, unchanged ledger and attachments, zero duplicate records, zero shift variance, and actual model readback. The active qualification is run 50319366587. Unit tests are not proof of executed rollback. Restore the previously accepted runtime and its pre-upgrade state; freeze new postings until independent reconciliation. Never roll back a live database without approved maintenance, preserved state, and customer/financial authority.

## Release boundary

This document and adjacent manifest are an internal delivery dossier only. Full commercial release requires completed exact-image mount and independent native recovery, verified full-runtime rollback, legal notices and redistribution rights, approved production configuration and installer, physical devices, customer acceptance and authorized release decision. No approval or commercial license grant is implied.
