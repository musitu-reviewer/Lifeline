# LIFELINE Hospitality V4 — administrator runtime and recovery guide

**NOT AUTHORIZED FOR PRODUCTION INSTALLATION.** This runbook is a controlled preparation artifact. The current native site is synthetic-only. The exact release image, separate-host restoration and customer approval must be established before an installation handoff.

## 1. Admission and package receipt

Obtain the independent release record and signed integrity manifest. Record the immutable source revision, application image ID, model image ID, archive hashes and byte sizes, dependency manifests, SBOMs, license review and exact-image acceptance evidence. Reject mutable tags as evidence of identity. Independently verify every manifest entry, compare all declared image identities and review both scanner inventories. Critical findings, unrelated high findings, ignored findings, secret findings and missing required scanner coverage must all be zero. The owner has approved only the two exact Ubuntu Shadow findings recorded in recovery/phase1-shadow-risk-owner-acceptance-20261217.json. Do not accept arbitrary high findings by count, suppress them, or treat the exception as independent security review. Verify the raw scanner identities and exact-image signed package provenance, obtain independent review, and retain the strict live gate until the narrow reviewed implementation is qualified. The Tari model sidecar remains subject to the zero-high gate.

The archive transfer is not equivalent to installation approval. Do not reconstruct an image from a different base, dependency snapshot or model and reuse another image's acceptance evidence. Do not redistribute unapproved components, production keys or customer records.

## 2. Site and identity preparation

Use the private site preflight in hardware/SITE_PREFLIGHT.md and hardware/Windows-SitePreflight.ps1 only on an authorized host. Confirm the supported platform, storage capacity, reliable power and time synchronization, local connectivity and approved printer/audio devices. Record device evidence privately. Prepare a distinct authorized receptionist, cashier/manager and administrator identity with least privilege. Confirm chart of accounts, room identifiers and tariffs, currency, shift policy, guest-data retention, audit retention and jurisdiction-specific fiscal obligations with the accountable customer representative. Keep all credentials outside repository files, images, configuration templates and public artifacts.

Do not use the synthetic opt-in or modify the native role gate to admit a production site. The production site-admission process must be independently reviewed and expressly authorized.

## 3. Installation rehearsal

The exact qualified runtime must first be installed on a disposable, isolated qualification host. Verify the archive hashes before loading. Record the image IDs after load; do not rely on matching names. In the dedicated CI archive rehearsal, removal of the original disposable image registrations, reload, identity comparison and non-root smoke are mandatory. See ci/qualify_final_runtime_package.sh. Never perform the destructive CI archive regression against an installed customer runtime or unrelated images.

Use the existing guarded native initialization harness for synthetic qualification only. Verify database/cache readiness, native Frappe/ERPNext application installation, Desk assets, permissions, ledger integrity, reception browser, offline Tari and Flow worker/scheduler behavior on the same immutable candidate. Require no network access for offline qualification paths and preserve the restricted runtime identities. Do not expose local database or model ports to untrusted networks. The operational service topology and approved deployment instructions must be part of the final package, not inferred from CI scripts.

## 4. Backup and restore

For every approved backup operation, record source application/model IDs, database schema/application revision, backup time and encrypted archive digest, attachment manifest and authorization. Store the encrypted archive and independently controlled recovery key in distinct approved custody locations. Do not publish secrets, unencrypted dumps, private attachments or encryption keys.

Use the native synthetic database and attachment recovery evidence to establish the recovery procedure. Verify the ciphertext integrity before restoration; fail closed on tamper or key mismatch. Restore into a fresh isolated database and site, not over a live database. Reconcile invoice/payment IDs, ledger vectors, shift totals, stay and guest bindings, and original receipt intents. Verify public/private attachments and their native access boundaries. Validate the same request replay does not create a duplicate. Record the independent host, actual restore results, recovery time, accepted recovery point and reviewer.

A same-runner fresh-database restore is not proof of recovery on another physical host. Separate-host restoration and actual key custody remain open until witnessed and independently approved.

## 5. Upgrade and rollback

Before any authorized upgrade, establish a maintenance window and suspend financial posting. Capture the exact prior qualified runtime identities, configuration revision, encrypted database and attachment backup, and financial reconciliation. Retain the prior qualified artifacts.

Run the upgrade and database migration on a disposable restored site first. Verify the complete native acceptance suite, including invoice/receipt and shift reconciliation, authoritative Tari and durable alerts. Exercise a controlled failed-upgrade scenario on the synthetic fixture; establish that the prior runtime and data can be restored from the preserved artifacts. Confirm no duplicate payments after restart and replay.

If an upgrade fails or evidence differs, stop new writes. Restore the exact previously approved runtime and its compatible database and attachments under the reviewed procedure. Reconcile all acknowledged and uncertain commands before resuming. Never replace a missing backup with an empty schema, a different version or guessed financial records. The current application-only rollback proof does not qualify a full-runtime rollback.

## 6. Daily operation and incident handling

Check native service health and disk capacity, verify the latest backup and durable alert feed, and reconcile cashier shifts and unresolved payment/receipt intents. Review access and administrative changes. Use the reception guide in RECEPTION_OPERATOR_ACCEPTANCE_GUIDE.md for operator procedures.

An unavailable model must not interrupt the authoritative cash ledger or authorize a mutation. An unavailable database means the financial interface must fail closed. Escalate ambiguous payment acknowledgements for exact-key reconciliation; do not create a second payment. Mark interrupted print attempts unknown until witnessed; only an authorized manager may reconcile or request a marked copy.

Capture bounded evidence with timestamps and immutable build IDs. Preserve independent review, do not weaken gates, and avoid disclosing customer data in support logs.

## 7. Release and customer handoff

The final customer installer, exact full-image upgrade/rollback, separate-host recovery, physical device tests, fiscal/provider checks, production admission and production key custody are not established by this document. Record each gate PASS, FAIL, or NOT RUN. Attach actual verified evidence to the release dossier and require both independent release and customer authorization. Do not install solely to meet a deadline.
