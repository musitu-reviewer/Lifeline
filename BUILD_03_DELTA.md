# Build 03 — constrained cumulative continuation, NOT RELEASE

Recovered Build 02 exact ZIP and all 72 internal SHA-256 entries. Its original V4 blueprint and acceptance.json are preserved. The app remains hard-locked to a disposable synthetic site; no production or provider calls. No repository upload. The private GitLab latest observed pipeline jobs failed before runner allocation (ci_quota_exceeded); public Engineering Forge was not used to publish private source.

## Changes
- Native Payment Entry factory now receives explicit partial amounts; verifies posted receivable delta, scoped debit/credit GL, native document status and exact receipt linkage. Two-leg USD cash + manager-recorded synthetic bank candidate; not proof of provider settlement. Both legs share the app request transaction; actual native atomicity and concurrent replay still need target tests. Shift links validate both tender types but only cash enters physical cash count. Bank settlement reconciliation not implemented.
- Optional explicitly approved native Item Price identifier and amount in site config; validates selling flag, USD, item and validity dates; snapshot billed amount and reference on stay. Fallback remains old synthetic fixed price, not customer tariff approval. Duration pricing, real manager publication/quote lifecycle, billed extensions and customer rates remain open.
- Fixed ASCII ESC/POS receipt bytes with no user control sequences, marked copies, explicit currency and non-fiscal label. One-use actor/attempt-bound QZ transport admission with no replay; opt-in manager-only synthetic print, secure localhost websocket, existing QZ user trust prompts, client-reported spool acknowledgement, no blind print retry. This is NOT a certificate-authenticated/silent-print deployment. QZ library, approved trust, actual workstation, print output, driver and cut are NOT verified. Existing native print permission exposure also requires review.
- Native Frappe RQ short-queue one-second wakeup candidate (operator-managed, bounded time); two-second visible browser polling and optional local chime. Durable occurrence semantics retained. Native scheduling, worker recovery, queue lag and <=5s end-to-end delivery NOT measured.
- Loopback-only llama.cpp typed intent gateway, default disabled, two read tools only; mock HTTP boundary tests prove local selection/allowlist behavior, NOT model inference. Pinned upstream Whisper/Piper/ffmpeg synthetic CLI probe supplied, NOT run. Actual local eSpeak fallback generated a synthetic WAV, duration 2.646s, 22050Hz mono, no live playback. General ASR, primary Piper, actual LLM, microphone, voice session and model isolation NOT verified.
- No new GL, database, identity engine, or generic scheduler.

## Financial limits
Real FX and refunds are not implemented in the LIFELINE cashier adapter. Use native ERPNext standard documents on a disposable site to establish exact accounting behavior first; do not enable live posting. No invented exchange rate, tax or CUSTOMER_REDACTED price. Refund/credit-note operations and cross-currency shift reconciliation require actual native acceptance and approved business configuration. The fixture remains USD only. No advances, paid extensions or refund workflow release claims.

## Evidence
35/35 local component tests (23 retained, 12 added). Missing-function/module red errors were observed; these are not a full strict behavioral TDD cycle. Native framework, QZ, model and browser integration were not executed. Actual integrated acceptance 0/66; release gates 0/12. Limited syntax checks are not independent security review. Preserve unresolved acceptance statuses. No authorized private runner with confirmed zero additional expenditure, actual printer host, or independent approval available.

## Migration
Use fresh disposable site. New stay fields and receipt transport-admission timestamp require native migrate. Legacy billed stays without billed_minor are denied; old replay hashes changed by payment/invoice payload evolution. Never silently migrate in-flight commands, print attempts, or financial history. Preserve existing Build 02 for comparison/rollback; do not deploy over live data. Reconcile any old synthetic candidate site before upgrade.

## Reproduce
From the extracted package:
`PYTHONPATH=lifeline_hospitality PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p 'test*.py' -v`
Run only with synthetic data. See TARGET_QUALIFICATION.md for native host sequence.
