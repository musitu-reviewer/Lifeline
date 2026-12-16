# LIFELINE Hospitality V4 — P1 independent host qualification

Status: OPEN. This is an execution protocol, not acceptance evidence or release authorization.

Baseline for this protocol: integration/hospitality-v4-github-20261216 at 23f9bcb028f00bf168b38dbeee8df2691301b02e96080ad5ac06873c50327211. Use the eventual accepted candidate, not an earlier image or a mutable tag. Preserve existing P0 and independent review gates.

## Admission
- Record approved source commit, exact application image ID, model sidecar identity, signed or independently verified archive digest, combined evidence manifest digest and distribution approval.
- Require both scanners to report zero critical and zero high findings without exclusions, and require the exact-image financial, browser, recovery and Tari acceptance results.
- Use two independently provisioned, authorized physical hosts with synthetic records only. Do not use live customer data or payment credentials. Record pseudonymous host identifiers, OS, architecture, runtime version and UTC timestamps. An independent reviewer must verify that these are distinct hosts rather than two containers or namespaces on one machine.
- Retain the preceding approved installation and rollback package, its digest and compatible data schema. Do not proceed to a migration without a reviewed restoration plan.
- Agree on measurable RPO and RTO with the owner before execution. Do not invent or silently relax thresholds.

## P0: actual storage mounting on final environment
On the intended runtime host, use the approved storage configuration and an isolated disposable test volume. Verify kernel mount metadata for the actual target, expected filesystem and mount options. Independently read a synthetic sentinel through the mounted path, verify the expected service identity can read/write only its permitted storage, and verify persistence across service restart. Stop the disposable service, unmount and confirm the mount is absent; remount and verify the sentinel digest. Do not alter host security policy or classify a bind mount or a different VM's result as proof of the required storage mount. Record redacted mount metadata, test exit statuses, image identity and timestamps. If host policy prevents the operation, leave the gate open.

## P1: production encryption-key custody
- Use an owner-approved production key-management facility with restricted access, auditable operations, recovery arrangements and documented custodians. Keep raw keys, recovery secrets and tokens out of source, CI, artifacts and this protocol.
- Establish the actual production key identifier and version via redacted metadata. Confirm separate administrative and runtime roles; verify that the authorized backup identity can encrypt/decrypt an approved synthetic fixture and an unauthorized test identity is denied.
- Verify the independent recovery identity's authorized access on the recovery host and demonstrate a controlled version/rotation rehearsal and recovery of an older encrypted fixture. Retain key versions needed by approved retention policy. Do not revoke or replace live keys as a test.
- Record audit event identifiers, key-version metadata, access test outcomes and custodian/reviewer approvals. Never publish plaintext keys or backup contents.

## P1: independent physical-host disaster recovery
1. On host A, install the exact accepted package, seed a synthetic stay, invoice, payment, receipt intent, shift and attachment. Record application-level readbacks, attachment checksums, ledger totals and replay identifiers.
2. Create the approved encrypted backup, including all required database, attachment and configuration state. Record the ciphertext digest and backup timestamp. Verify a corrupted disposable copy is rejected. Keep the original intact.
3. Make host A unavailable to the exercise without deleting its retained copy. On independent host B, start from an empty authorized runtime, verify the package digest, provision the intended storage mount and recover the backup using approved custody.
4. Verify database and attachment restoration, application startup, access controls, balances, ledger totals, receipt counts, attachment bytes and shift/stay state against the source readbacks. Replay the synthetic requests and verify no duplicate postings or receipt intents. Reconcile readbacks independently rather than relying solely on a backup command exit code.
5. Record actual RPO and RTO, measured against the pre-agreed thresholds. Preserve timestamped evidence from both hosts and the independent review. This is not qualified if source access was necessary for recovery or any comparison fails.

## P1: installation and rollback
- On a clean authorized host, install the accepted artifact by digest with approved configuration and secrets supplied externally. Verify non-root application identity, required services, persistent storage, application login, browser cashier flow and local Tari gateway. Verify restart persistence and backup capability.
- On a disposable fixture with the preceding approved release, take a verified encrypted snapshot and perform the supported upgrade. Reconcile synthetic finance, attachments and authorization after migration.
- Rehearse rollback using the preceding immutable package plus its compatible preserved snapshot; do not assume a database downgrade is supported. Independently verify version, schema, financial state, attachment hashes, login and replay idempotency after rollback. Rehearse re-upgrade if supported.
- Record the actual package identities, installer exit results, before/after readbacks, recovery elapsed time, failure handling and the operator/reviewer decision.

## Evidence and disposition
Retain a private, access-controlled evidence directory containing a SHA-256 manifest of redacted reports, candidate identities, mount readbacks, backup/restore and attachment checks, financial reconciliation, key-custody audit references, installation/rollback results and operator/reviewer approvals. Do not publish customer data, keys, backup payloads or unrestricted host identifiers. A manifest proves integrity, not the truth of a self-reported result: an independent reviewer must inspect the actual execution records.

Mark each gate PASS only after its own observed tests and review pass. Mark missing infrastructure, inaccessible keys, unsigned approvals, failed checks and unexecuted steps OPEN or FAIL. Same-daemon archive reimport and synthetic CI tests do not establish physical-host recovery, production key custody or production rollback. Release authorization remains a separate owner and independent-review decision.
