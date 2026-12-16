# Build 02 — cashier, receipt custody and read-only Tari gateway

Continuation of verified Build 01, not a substitute for V4.0. All source is
synthetic-only, locked to `lifeline-v4.test`; no runtime deployment occurred.

Implemented:
- Frappe shift record with one synthetic USD cash account, one active cashier
  shift, opening count, native GL baseline, unique Payment Entry linkage,
  exact expected/count variance, unmapped GL delta and blocked review state.
- Native ERPNext payment path requires current shift and inserts unique
  payment linkage plus original receipt intent in the same proposed request
  transaction. Real MariaDB atomicity and concurrent native posting must be
  demonstrated. No new ledger or duplicated authoritative balances.
- Receipt intents with unique original and marked-copy sequence, operator
  claim, fresh attempt ID, stale-report denial, explicit quarantine, manager
  copy reason, staff-reported witness. Driver acknowledgement is disabled
  at the API until an authenticated actual bridge is integrated. No dispatch
  or actual physical printing is performed by this slice. Copy preview is
  textual only. Native print format can still be accessed separately on the
  synthetic site; production intent-enforcement has not been demonstrated.
- Checkout rejects missing/unsettled invoice. Extensions after billing
  are blocked until an approved tariff/charge workflow exists.
- Tari strictly parses a bounded, duplicate-key-rejecting JSON object; only
  parameter-free rooms.list_available and stays.list_due are admitted.
  Authenticated Frappe source and deterministic result rendering; no model
  inference, speech or external network call.
- Existing Desk page integrates shift, invoice, cash receipt, intent queue
  and read queries. Actual browser behavior untested.

Decisions for disposable fixture only: one cashier/one cash account, USD only,
full single cash payment, variance requires a reason and blocks new shift;
no review resolution yet. No tariff or merchant policies invented. No automatic
retry of a print attempt is exposed. The local policy primitive's reset event
is not authorized by the API; future retry support needs complete attempt
history and proven no submission. Manager can quarantine an unresolved attempt
without asserting physical outcome. Production approval absent.

Test provenance: 10 new dependency-independent tests and 13 prior ones replayed.
Initial red logs show missing-interface errors, not observed production behavior
assertion failures; do not describe this as complete strict TDD. Native API
and JS behavior have not been executed. TDD supporting reference was unavailable
in the installed skill catalog.

Next: actual disposable Frappe/ERPNext/MariaDB/Redis target, native role denial,
concurrent close/payment, direct-native cash mutation detection, reversal and
shift review, partial/split and FX, approved folios/tariffs, authenticated
QZ/Epson bridge and marked-copy actual output, two-second RQ wakeup and five-second
target, model artifacts and no-egress runtime, ASR/TTS and microphone tests.
No acceptance case or gate is promoted by this checkpoint.
