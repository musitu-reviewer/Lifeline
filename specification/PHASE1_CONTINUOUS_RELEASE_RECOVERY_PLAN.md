# Phase 1 continuous release recovery plan — 2026-12-17

Status: plan, not release authorization. Baseline: 58c95432d2f60fa0bc72f6d3a7fa718b75ac73e69eb0ec6cec11092dc9907708. Recover actual latest HEAD before any write; preserve concurrent changes.

## Single release candidate and staged execution

1. Stop feature expansion and redundant cumulative builds. Establish immutable source/input manifest, app and model identities, and separate qualification-harness revision. Maintain one active cumulative candidate. Test targeted corrections before a fresh candidate; any image-byte change invalidates prior exact-image acceptance.
2. Banking browser: run bounded synthetic asset preflight on the assembled runtime. Identify the two failing banking assets and HTTP status using safe static-path diagnostics only. Compare built output manifest and served bytes, correct packaging/routing, test actual banking account and statement rendering, reload, zero mutations and ledger reconciliation. Reconcile PR 26; reproduce red/green before cumulative admission.
3. Speech: isolated synthetic readback run 50100682673 passed 16 input and 16 output matches with loopback only. Transfer the pinned ASR/TTS executables, models and notices into the final architecture; qualify runtime image security and exact image identity, actual recognition/readback/synthesis, no financial mutations or external network. Physical mic/speaker remain NOT_RUN until actual tests.
4. Run one final cumulative application/model build, then execute independent native, security, browser, Flow and Tari gates against the same exact pair. Record all statuses, require zero failed stages, retain unfiltered scanner evidence and approved narrow risk policy. No re-use of publisher scoped PASS as final-image PASS.
5. Only after all gates pass, generate exact application/model archives, check byte and layer identity, delete disposable registrations, restore both images, repeat native and model acceptance and Flow session tests. Exercise same-wheel and full-runtime upgrade success/failure with encrypted restore and financial reconciliation. Retain actual archives only on an authorized private facility. Do not upload proprietary or unreviewed model/application archives to public artifacts.

## Parallel tracks

- License/source obligations: exact paired inventories, package and model upstream license terms, notices, source-offer requirements and unresolved/custom terms. Produce evidence for authorized distribution review; no invented clearance.
- Physical tests: authorized separate hosts, actual reception workstation, printer, microphone/speaker, unplug/reconnect and independent-host recovery. Synthetic cloud machines do not establish physical acceptance.
- Key custody: authorized custodian performs actual key generation, encrypted storage/recovery and denial checks; record nonsecret evidence, never place keys in repository or chat.
- Release evidence: one checkpoint per meaningful change, exact source/image IDs, immutable artifact hashes, command results, actual failures and blockers.

## Continuity

Use GitHub Actions dependency graph and bounded fail-closed stages rather than waiting for chat turns. Private persistent build retention and cross-job image transport are proposed and need implementation and authorization; do not assume existing availability. A separate hourly recovery automation was attempted but rejected by the account's five-active-task limit. Do not pause another task without user authorization. Do not claim a continuous ChatGPT worker is active. Once a slot is available, a bounded hourly task can recover HEAD, inspect finished runs, make targeted safe changes, verify and preserve results; no production deployment, new spending or protection changes.

## Stop conditions

Stop on actual external authorization, missing hardware, unavailable authorized storage/runner, legal review, or exhausted feasible work. Production remains NO-GO until all required final-image and physical/legal/custody gates pass. Owner security policy and existing enforced repository protections remain unchanged.
