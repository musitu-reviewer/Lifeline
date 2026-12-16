# Normative integration contracts — V4
These are proposed contracts to implement, not existing functionality. Prefer native Frappe document and permission APIs. Use a single site database; no new generic ledger, identity system or scheduler.

| Seam | Authority | Required behavior |
|---|---|---|
| Staff/session | Frappe | Individual roles; scope server-derived; CSRF, session revoke, manager approval, no shared accounts or voice identity. |
| Stay/room | LIFELINE DocTypes on MariaDB | Lock room within transaction; no overlap; explicit checkout, revisioned extension, canonical payload including due time; overdue not vacant. |
| Accounting | ERPNext standard submitted documents | Validate exact amount/currency; atomic command binding with native postings or qualified unique upstream ID/readback; allocation, advances, reversal and shift reconciliation; no direct GL writes. |
| Command | Durable Hospitality Command record | unique site+operation+key; immutable canonical digest; changed payload conflict; stable committed or unknown state; quarantine unknown before retry. |
| Due processing | Frappe RQ, DB-backed occurrences | bounded due scan, indexed UTC deadlines, current revision check in transaction; unique occurrence key; Redis restart recovery; generation check for stale async effect claims. |
| Alert/audio | Durable intent plus local display/chime | one logical occurrence, audible output not exactly-once; ack separate; authorized privacy, mute, escalation. |
| Provider | Approved merchant adapter only | manual recorded-only initial, authenticated status/amount/reference if later integrated, settlement separate, no blind charge retries. |
| Fiscal | Approved existing fiscal workflow or verified FDMS interface | fiscal status independent; no invented signature/QR; no live noncompliance. |
| Printing | Frappe print format + QZ/OS spooler | committed source, stable receipt ID, separate dispatch and copy intent; no automatic ledger writes, ambiguous print marked unknown. |
| Tari | Local isolated speech + LLM | allowlisted typed reads/drafts, scoped session, deterministic numeric renderer, no network or SQL/shell/credentials; UI confirmation. |
| Recovery | Bench/MariaDB consistent backup + restic | include file/config/migration hashes, reconcile balances, pending commands, alerts and print/fiscal states; no blind ledger rollback. |

## Implementation rules
- Use unique constraints and transactional row locks; prove actual Frappe document submission does not prematurely commit within the intended transaction. Do not rely on Redis or browser storage for authoritative finance or deadlines.
- Where independently committed effects exist, use durable intent, verified unique reference and readback. Never claim arbitrary exactly-once delivery.
- Verify API error codes, replay and invalid input; no unauthenticated printer or arbitrary raw bytes; permissions checked server side; no raw audio retained by default.
- Reuse proven LIFELINE source only with compatible interfaces, exact hash/license and focused tests. Historical MUSITU/MFT candidates are optional differentiation/R&D, not required infrastructure.
- Security scan, independent review and rollback per acceptance. No production authorization.
