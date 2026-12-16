# Target qualification — no live data or payments

## 1. Provision mature stack on a disposable machine
Use upstream https://github.com/frappe/frappe_docker and its production
custom-app deployment documentation. Build the supplied local app into the
private image alongside ERPNext. Do not use the development `pwd.yml` as a
production setup. Do not publish the private app to the currently public Forge
repository. Confirm no chargeable services will be used.

Record `bench version`, `bench --site lifeline-v4.test list-apps`, MariaDB and
Redis versions, image digests, upstream commit hashes, SBOM and license review.
Candidate tags are not a lock. Obtain exact digests before proceeding.
Keep the site accessible only within the isolated test environment and use TLS
for browser qualification. Set the synthetic site's system timezone to UTC.
The Desk page displays CAT (Africa/Harare).

## 2. Site configuration and native fixture
Create a fresh site named exactly `lifeline-v4.test`. Install ERPNext and the
local custom app, after creating the two roles `Lifeline Reception` and
`Lifeline Manager` in the site (page metadata references them). Set
`lifeline_synthetic_demo` to the JSON integer 1 only on this disposable site.
Create two distinct synthetic staff identities ending in `@example.test`;
assign the matching role and minimal native ERPNext permissions required
for the intended invoice/payment operations. Never grant blanket System Manager
to reception staff. Ensure native Desk accounts can only access permitted data.
Create a READY test room with code `TEST-01`.

The `lifeline_accounting_fixture` site config object must contain exactly:
`company`, `customer`, `item`, `income_account`, `receivable_account`,
`cash_account`, `cost_center`, `cash_mode`, `rate_minor`.
Use a synthetic USD company named `LIFELINE SYNTHETIC`, customer identifier
`LIFELINE SYNTHETIC GUEST`, non-stock item `LIFELINE SYNTHETIC STAY`, explicitly
configured native accounts and cash Mode of Payment. The fixture amount is a
positive decimal-digit string of minor units, e.g. `"1500"` (not CUSTOMER_REDACTED pricing).
Ensure company currency, receivable/cash account types and default tax/rounding
are appropriate for the no-tax fixture. Do not alter real accounts.
If ERPNext auto-naming does not produce these identifiers, reconcile the fixture
using the actual supported naming configuration; do not bypass the guard.

## 3. Run actual site qualification
Use the exact disposable site and role accounts:
```
bench --site lifeline-v4.test execute lifeline_hospitality.qualification.smoke --kwargs '{"room":"TEST-01","receptionist":"reception@example.test","manager":"manager@example.test"}'
```
The runner requests rollback, but separately verify native transaction atomicity
and any hook commits from an independent DB connection before trusting it.
It exercises a synthetic single-currency invoice/payment, replay, extension,
checkout, housekeeping. A failure is evidence; repair the real integration
rather than bypassing controls. Run actual API concurrency and role-denial tests,
including old stay identity after a room is reused, same-key concurrent requests,
and native accounting failures before and after response loss. Verify no hidden
commits, no duplicate GL, and exact expected native Payment Ledger/GL rows.

Open `/app/lifeline-reception` as each role in the disposable site's browser.
Native invoice/payment list shortcuts are not an integrated cashier UI.
The initial native scheduler uses minute cadence; V4's <=5-second alert SLO
is NOT met or qualified. Use the supported Frappe worker mechanism and measured
target configuration to close that gap without introducing a competing scheduler.

## 4. Actual Epson hardware
Inspect exact interface/PSU/firmware, use Epson's official driver, capture vendor
self-test, run hardware/Epson-TMT20III-Smoke.ps1 in Windows PowerShell.
Discovery only by default. With physical operator consent, select the exact
installed printer and run with `-PrintTest -PrinterName "<actual name>"`.
The smoke uses the Windows driver; API acceptance is not physical output.
Use the included synthetic Payment Entry print format and the qualified native
print path. QZ signing/trusted origins, durable print intent, copy audit, paper-out,
power interruption, WAN isolation, auto-cut and actual output must be tested.
No cash drawer operation until compatible hardware and authority are established.
No fiscal claim from this printer.

## 5. Remaining implementation
Complete approved tariff and folio mapping, advances/partial/split tender/FX,
reversal and shift counts, reconciliation, receipt intent persistence and safe
dispatch, accurate scheduling, audio fallback, isolated local speech/LLM/Tari,
customer hardware and configuration, security, restore and release review.
Do not move proprietary experimental replacement infrastructure onto the critical path.


## Build 02 supplemental target checks
Use the updated smoke runner, which opens a synthetic USD shift with a $10
opening count, extends before billing, posts one exact full payment, verifies
receipt intent, reconciles counted cash, checks Tari's read path, and checks
out only after settlement. Do not run old Build 01 calls with the new payment
signature: `receive_cash(..., request_id, shift_id)` requires a shift.

Additional independent connection checks: one active shift under concurrent
open; close vs payment race; no unauthorized cashier or direct DocType write;
native GL account delta vs linked payments; independent native cash mutation
and reversal while shift open/closed; variance reason and review lock; complete
rollback of native posting plus shift link and receipt intent; repeated payment
request returns same receipt ID; concurrent claim and stale attempts rejected;
manager quarantine, marked copy without financial posting; read-only Tari
invalid/duplicate keys and role denial. Receipt claim currently prepares a
test preview only: never treat staff reporting as driver telemetry, and never
enable automatic printing without a qualified bridge. Manager review resolution
and complete fiscal integration remain unimplemented.


## Build 03 native qualification — fresh disposable site only
The original Build 01/02 instructions above are historical; this supplement takes precedence for changed interfaces and fixtures. No real site, physical hardware or production authority.
- Add native USD Bank account and distinct Mode of Payment (with correct company account mapping), configure `lifeline_bank_fixture` exactly `{"account":"<synthetic native bank account>","mode":"<synthetic native mode>"}`. Manager must have native create/read/submit and account permissions, not blanket Administrator. Optional manager-approved native Item Price configuration `lifeline_approved_item_price` exactly `{"name":"<synthetic Item Price>","amount_minor":"1500"}`; amount is a test example, never CUSTOMER_REDACTED pricing. Migrate new DocTypes/fields on a fresh synthetic site. Keep `lifeline_synthetic_demo=1` only on lifeline-v4.test; local model and QZ flags absent by default.
- Run original full settlement smoke using a new room, then run `bench --site lifeline-v4.test execute lifeline_hospitality.qualification.smoke_tenders --kwargs '{"room":"TEST-02","manager":"manager@example.test"}'`. This is a native partial then split test; verify actual DB state before/after rollback via independent connection. Verify no hidden native hook commits; concurrent same-key and conflicting payload, response-loss readback, one leg failure rolls back both postings plus receipts, stale stay and shift rejection, true GL and Payment Ledger rows. Native Cash and Bank balances and receipts must match; recorded bank tender is not bank settlement evidence.
- Approved tariffs: approve actual customer rate/duration in separate authorization; test valid Item Price, expired price, modified same-ID rate, changed tax, changed quote version, and billed stay immutability. Build 03 provides synthetic flat price only; full duration and paid extension pricing not admitted.
- Multi-currency: create approved synthetic USD/ZWG currency and separate native accounts with supported precision, controlled exchange rate source and date, post native ERPNext invoice/Payment Entry using standard form. Record invoice currency, account currency, base amounts, rates, exact GL/Payment Ledger rows and rounding. Verify partial, split, realized FX, reversals, settlement, and separate cash count per currency. Reject unauthorized rate and cross-account mismatch. Do not enable LIFELINE FX posting before this proof. No actual exchange rates asserted.
- Refund: use standard ERPNext Sales Invoice Return/Credit Note and native Payment Entry Pay/refund as appropriate to fixture, manager approval with original document references and exact approved amount; verify negative/reversal entries and original balances, duplicate/over-refund denial, shift and receipt/fiscal consequences, audit trail and actual atomicity. Refund adapter remains disabled/unimplemented. Never use journal manipulation to fake refund or erase original payment.
- Fast alerts: start short-queue worker; in disposable site operator console run `bench --site lifeline-v4.test execute lifeline_hospitality.due_trigger.run --kwargs '{"seconds":120}'` concurrently with browser. Start stays with synthetic near deadlines; record UTC due and first durable creation via `bench --site lifeline-v4.test execute lifeline_hospitality.qualification.measure_due --kwargs '{"room":"TEST-01"}'`, record UI first visible timestamp using synchronized clocks and physical chime witness separately. Test at least 20 rooms, concurrent collection, extension before deadline, ack, worker loss/Redis restart, catchup, clock change. Max actual healthy due-to-visible lag <=5s; do not treat the configured polling cadence or DB-only lag as proof. Minute scheduler remains fallback.
- QZ: install verified local QZ Tray and vendor JS on isolated workstation. Configure supported signed trust/approved private origin using official QZ instructions and local CA/certificate under operator custody. Silent printing may require a paid certificate or own trusted root; no unauthorized purchase or disabled trust checks. Configure `lifeline_qz_probe` exactly `{"enabled":1,"printer":"<exact installed EPSON TM-T20III queue>"}` only after trust verification. Use a manager's own synthetic receipt intent and one-use QZ action; inspect physical print, cut and matching amount, verify client ack vs paper, failure/quarantine, duplicate denial, copy and no duplicate GL. Do not enable arbitrary signing endpoints or change QZ settings to bypass prompts. The app does not supply signed trust credentials; external qualification mandatory. Native print permission paths must also be denied or audited.
- Tari: provision exact pinned compatible llama-server GGUF, tokenizer/template and license; run service at 127.0.0.1:8088 with OS-level egress denial, no secrets/DB access, CPU/RAM limits. Enable `lifeline_local_model_probe=1` only for synthetic site. Test allowed query, malformed model output, hostile input, unauthorized role, service loss, latency, offline restart. Run `python hardware/offline_voice_probe.py <local pinned manifest.json> --synthetic-isolated-host` in separate no-egress test host with approved Whisper/Piper/ffmpeg files. The manifest expects exact keys whisper_cli, whisper_model, piper_cli, piper_voice, piper_voice_config, ffmpeg, each a local absolute path and sha256. Test live microphone and speech output, no raw retention, actual 100-question intent suite and combined load. The supplied eSpeak WAV is fallback synthesis evidence only.
- Independent acceptance: run exact-source SBOM/license/dependency/secret scans and independent human code/security review; independently verify MariaDB consistent backup/restic encryption, restore on clean separate host, balances/receipt intents/due alerts/role denial, outage/recovery/rollback and actual physical Epson plus customer hardware and staff acceptance. Obtain approved fiscal applicability and commercial signoff; no release on self-authored evidence.


## Approved duration tariff candidate (synthetic only)

A fresh native migration adds the read-only stay tariff snapshot. Set the site-local
`lifeline_duration_tariffs` object only after explicit synthetic fixture approval:
`version`, `currency` (USD), `hourly_minor`, `overnight_minor`, `max_hourly_hours`
(integer 1–48), `overnight_start` and `overnight_checkout` (Harare HH:MM, checkout
next local day), and `grace_minutes` (integer 0–120). No live customer rates are
provided. Reception previews a server quote (120-second expiry), explicitly
confirms the guest and exact quote, and the server validates it again before
saving the immutable stay snapshot. Invoice creation uses that snapshot rather
than repricing from current configuration. Priced extensions remain denied until
an approved incremental charge and native transaction acceptance exist. The
legacy unpriced synthetic fixture remains available only when duration config
is absent. Grace is informational; expiry never vacates a room. The
`smoke_duration_tariffs` runner uses deliberately synthetic rates, not customer
prices. It verifies the native hourly and overnight invoices and rollback.

Tari's explicit offline text button is a limited deterministic read-only mode
without ASR, TTS, local LLM, internet or mutation. Full offline voice/model
qualification remains a separate acceptance gate.
