# LIFELINE Hospitality V4 — production key custody ceremony (preparation only)

Status: NOT EXECUTED. No production secret was created, transferred, recovered or inspected. The procedure below requires an authorized Redsun host and named customer-appointed custodians; it is not a custody certificate.

## Preconditions

Record the approved runtime image IDs, reviewed installer revision, accepted recovery objectives, designated primary and recovery custodians, approved encrypted storage and private evidence location. Do not enter customer data before the applicable admission gates pass. Require distinct accounts and explicit approval for production key creation. Use the independently reviewed backup engine and its documented cryptographic defaults. Never pass secrets on command lines, in chat, public CI, source control, screenshots or package manifests.

## Ceremony

1. On the authorized host, an authorized administrator initializes the runtime credentials and backup encryption secret using an approved cryptographically secure generator or credential manager. No default or synthetic key may be reused. Never export plaintext keys to the delivery package.
2. Keep the operational backup credential in a restricted approved secret store, and the separately protected recovery copy under the customer-appointed recovery custodian. The encrypted backups must not share the same sole custody or failure domain as the recovery credential. Establish explicit access grants, revocation and break-glass authorization. Record only opaque credential reference identifiers and access-policy metadata in the private custody register.
3. Create an encrypted synthetic test backup using the production-intended storage and approved backup engine. Record its digest, size, source image identities and date; never record the key. Confirm a wrong credential and tampered archive fail without exposing plaintext.
4. On a separate authorized recovery host, the recovery custodian independently obtains the approved recovery credential through the documented access procedure, verifies the encrypted artifact digest, restores into a fresh isolated site and reconciles the ledger and attachment inventory. Preserve evidence of the distinct host privately, along with timing, recovery point and replay results.
5. Confirm primary operational access, recovery access, access-denial for an unapproved account, revocation of temporary ceremony access, and removal of transient decrypted synthetic artifacts. Do not delete the only valid backup or rotate a credential before verifying recoverability.
6. Obtain named customer custodian and independent reviewer sign-off. Record PASS only if the actual recovery and access evidence exists. Otherwise record FAIL or NOT_RUN and keep the production release blocked.

## Rotation and incident procedure

Suspend new posting if credential compromise or uncertain recovery threatens financial integrity. Preserve encrypted evidence; do not publish or transfer secrets in incident reports. With customer authorization, establish a replacement credential, verify new encrypted backup and separate-host restoration, retain approved recovery access to any historical backup until its retention period ends, and revoke obsolete operational access. Record reviewer, dates and evidence references without recording the secret.

## Private evidence register fields

Release source commit; app/model image identities; custodian and reviewer identities; host evidence references; opaque vault references; backup ciphertext digest and size; backup and restore timestamps; recovery point and duration; wrong-credential/tamper denial; ledger/attachment reconciliation; access-denial and revocation outcomes; customer authorization; independent reviewer decision. All fields remain NOT_RUN until actual evidence is collected.
