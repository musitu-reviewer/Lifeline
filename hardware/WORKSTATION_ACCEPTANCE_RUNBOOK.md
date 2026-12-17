# Reception workstation and Epson physical acceptance runbook

Status: PROCEDURE ONLY — no physical test has been executed or signed off by this document. G4/G6/G11 remain open. Apply the V4 acceptance matrix unchanged. Use an isolated synthetic site and never post real money during qualification. Do not publish customer details, printer serials, staff identifiers, credentials, raw audio, or site/network details.

## 1. Admission and preparation

- Obtain customer permission for the isolated test, maintenance window and workstation. Identify the exact release candidate commit, image digests, dependency lock and receipt template revision. Record the CI run/artifact IDs and confirm the candidate's financial fixture is qualified for this exercise.
- Record Windows edition/build/architecture, CPU, RAM, free storage, network isolation method, UPS availability, local browser version, QZ version, Epson driver version, model M267D, firmware, USB or supported RS-232 interface, cable and paper width. Store identifiable records privately.
- Inspect the exact TM-T20III (011) model, correct power supply, paper and cable against the vendor documentation in specification/HARDWARE_AND_PRINTING.md. Do not use the drawer-kick connector as Ethernet. Do not change firmware or purchase equipment without approval.
- Follow the model-specific Epson self-test instructions. Record an actual legible self-test and inspect the mechanism. Install only the applicable official Epson driver, verify the downloaded installer hash and publisher, and map the exact local queue.
- Install approved QZ Tray and configure the approved local origin and signing/trust chain. Do not bypass certificate prompts or expose a print service publicly. Verify that all necessary assets are available offline.

## 2. Workstation smoke test

From the verified checkout in Windows PowerShell, first enumerate printer queues without printing:
```powershell
.\hardware\Epson-TMT20III-Smoke.ps1
```
After selecting the exact verified local Epson queue, with paper installed and operator approval:
```powershell
.\hardware\Epson-TMT20III-Smoke.ps1 -PrinterName 'EXACT LOCAL QUEUE NAME' -PrintTest
```
Do not relax PowerShell execution policy to run untrusted code. An API submission alone is not physical acceptance. Inspect the actual paper, legibility, feed and cutter separately. This smoke utility uses Windows drawing/printing, not the integrated ESC/POS transport, and cannot close HW-02, HW-06 or G11 by itself.

## 3. Integrated test matrix

For every case record candidate revision, environment, pre/post ERPNext document counts and identifiers (synthetic only), receipt intent and attempt IDs, operator observations, timings, result and evidence hash. Use the native Sales Invoice/Payment Entry readback for amounts. Never repeat an accounting operation to recover paper output.

| Case | Operator procedure | Pass evidence |
|---|---|---|
| HW-01 | Inspect physical asset; execute vendor self-test | Private inventory and actual self-test |
| HW-02 | Select authorized queue, submit one integrated synthetic receipt | Physical paper and exact queue/transport record; distinguish spool acknowledgment |
| HW-03 | Isolate WAN without interrupting the local LAN; controlled reboot and repeat on synthetic site | Local login, ledger readback, receipt and physical paper; no cloud dependency |
| HW-04 | Use approved synthetic USD and ZWG fixtures, split tenders/change/tax as specified | Every amount reconciles to native documents; explicit currency and non-fiscal label; absent capability is BLOCKED |
| HW-05 | Use approved bounded long/Unicode text and 80 mm paper; 58 mm only if configured | Legibility, wrapping, totals and approved encoding |
| HW-06 | Run authorized integrated cut | Actual clean cut; unchanged ledger counts |
| HW-07 | Use vendor-safe paper-out/cover-open test | Visible failure or unknown; no duplicate ledger postings; reconcile before copy |
| HW-08 | Controlled printer connection interruption before/during dispatch per vendor guidance | Clear status, no blind retry, unchanged ledger |
| HW-09 | Interrupt print client in isolated dispatch/ack interval | Durable ambiguous intent; inspect paper before operator-authorized marked copy |
| HW-10 | Replay original intent and request an authorized marked copy | Same receipt reference; new audited copy attempt; no duplicate financial document |
| HW-11 | Controlled restart with pending print intent; no abrupt unsafe electrical action | Restored ledger and intent; ambiguous state reviewed before any reprint |
| HW-12 | Confirm denied untrusted origin, unauthorized print request and safely rendered synthetic input using approved acceptance harness | Denial/safe output and trusted local QZ path; no unauthorized commands |
| HW-13 | If compatible drawer installed, confirm vendor voltage/cable and test only authorized opening | Physical authorized opening; otherwise independent signed N/A |
| HW-14 | Accountant and customer review exact physical receipts and fiscal applicability | Written approval of applicable workflow; no false fiscal claim |

If a capability or fixture is missing, record BLOCKED and continue independent cases. Do not promote a demo receipt into a fiscal receipt. Never use live guest records for this run.

## 4. Operator exception handling

- If a payment request outcome is unknown, stop new financial submissions; reconcile the same request and native ledger. Do not start a new payment to make printing work.
- If print outcome is ambiguous, stop automated retry. Inspect paper and the durable intent, reconcile the actual output, and obtain an authorized marked-copy action if needed.
- If the printer is unavailable, retain the committed receipt reference and tell the shift manager. A transport error does not reverse a payment.
- If LAN/database or workstation recovery fails, stop the synthetic scenario and preserve evidence; never manually edit balances or change release gates.
- If physical paper, approval or required fixture is absent, classify the case as BLOCKED/NOT_RUN. The driver and spooler cannot attest that paper emerged.

## 5. Staff acceptance and handover

Run UX-01 with actual staff on the qualified workstation: observe payment, receipt handling and shift close; record median payment time, critical errors and training time. Run UX-02 using a seeded currency-specific discrepancy and reconcile against native ledger, with an authorized manager recording the reason. Run UX-03 with keyboard operation at 1024x768 and 360px. For actual use, give each employee their own authorized role; no shared administrator credentials. Tari remains advisory and must not approve payments, refunds or printer operations.

Keep HW-01–HW-14, UX-01–UX-03 and G11/G6 open until actual evidence and applicable independent approval are recorded. Keep the signed site acceptance record outside the public repository. Publish only redacted evidence references and checksums. This procedure does not authorize deployment, fiscalisation, live payments or commercial release.
