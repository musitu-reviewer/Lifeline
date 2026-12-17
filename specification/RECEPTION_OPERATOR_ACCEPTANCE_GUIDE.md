# LIFELINE Hospitality V4 — reception operator acceptance guide

**SYNTHETIC TRAINING ONLY — NOT A COMMERCIAL RELEASE.** Use an authorized disposable site with fictional guests, rooms and transactions. This guide describes controls in the current Reception implementation; it does not enable live hotel operations, physical printing, fiscal receipts or bank settlement.

## Before a reception shift

1. Sign in to the approved synthetic native ERPNext site using your own authorized reception account. Do not share an administrator account.
2. Open **LIFELINE Reception — synthetic qualification**. Verify that the banner says SYNTHETIC ONLY and the room board refreshes. An unavailable or denied site is not an offline financial ledger; stop posting.
3. Select **Refresh** and confirm the room states, server read time and cashier status. If a request is unresolved, use the recovery procedure below before another transaction.
4. In **USD cashier shift — synthetic**, enter opening cash in USD minor units and select **Open shift**. Example: 1000 means USD 10.00, not USD 1,000. An existing open shift must not be duplicated. A shift requiring review blocks opening another.

## Guest arrival and stay

- Select a clean available room and an admitted fictional guest. Do not start a stay for an occupied or unready room.
- Where duration tariffs are enabled, choose the approved hourly or overnight mode, enter whole hours where applicable, and select **Preview approved tariff**. Read the currency, amount, deadline and quote expiry; changing the selection invalidates the quote. Do not invent a tariff if the preview fails.
- Select **Start stay** only after confirming the guest and approved quote. Refresh and check OCCUPIED, correct guest binding, deadline and revision.
- Countdown and overdue status are read from the authoritative site. Overdue does not make a room available. If countdown says stay changed or unavailable, refresh rather than relying on the stale display.
- Before billing, a permitted extension requires the current stay revision. When the approved incremental extension option is enabled, a manager must preview the extra charge, check the total and then confirm; an expired or changed quote must be requested again.

## Native folio and cashiering

1. Select **View native folio**. UNBILLED means there is no linked native invoice. OUTSTANDING or SETTLED must correspond to the current linked native invoice. If folio read fails, reconcile before relying on its balance.
2. Select **Create synthetic invoice** only for the intended current stay. Verify the native Sales Invoice number, USD amount and outstanding balance in **Native Sales Invoices**.
3. Confirm that an open shift is active. Enter the intended amount in USD minor units; select **Receive synthetic cash payment**. Verify the payment identifier and refreshed native folio. A partial amount must leave the expected balance outstanding; never mark it settled by hand.
4. A permitted manager-only **record cash + bank** action records evidence in the synthetic ledger; it is not authorization, clearing or proof of a live bank settlement. Do not use it for real money.
5. Reconcile native **Payment Entries**, invoice outstanding amount and the receipt intent. If a payment acknowledgement is lost, use the same unresolved request rather than initiating a new payment.

## Receipts and checkout

- A receipt intent starts PENDING. **Claim test preview** claims the synthetic preview. It is not physical or fiscal evidence. Manager-only QZ test printing requires a separately authorized device and a one-use action.
- Only select physical receipt confirmation after the actual authorized operator has witnessed the receipt. If printing was interrupted or its outcome is not known, mark outcome unknown, then follow manager quarantine/reconciliation. Never claim a receipt was printed based on the driver response alone. A marked copy is a separate managed action, not another payment.
- After confirming the stay and native settlement, select **Checkout → dirty**. Verify the room becomes dirty and not immediately available. A manager performs the permitted housekeeping transitions before the room can return to available.
- At shift end, enter counted cash in minor units, provide an accurate discrepancy reason where required, and select **Count and close shift**. Reconcile against authoritative shift totals; do not force a matching count. A review state needs an authorized manager decision.

## Tari and durable alerts

Tari room availability and due-room controls are read-only. The offline text and local-model probes have a deliberately limited intent set. Confirm returned rooms against the native board. Abstention or unavailable output is not permission to make a financial decision; Tari does not authorize or perform payments/refunds.

Select **Enable local alert chime** if the browser permits audio. The visual durable alert feed remains authoritative if audio is unavailable. Acknowledge only the intended occurrence. A browser chime is not proof that the physical speaker works.

## Lost acknowledgements and interruptions

- Do not re-enter an uncertain payment, invoice, shift or checkout as a new action.
- Keep the existing unresolved request; select **Retry unresolved request** after reconnecting. Compare the returned identity against the native document and shift.
- Stop and escalate if the session, guest, stay revision, amount or receipt status differs; never clear an unresolved action to work around the safeguard.
- On a disconnected site, do not use local spreadsheets, guessed balances or separate receipt numbering as a substitute for this ledger. Escalate to the authorized administrator.

## Acceptance witness record

Record the exact build/image ID, synthetic site identifier, role, date, operation, expected and actual outcome, native voucher/readback reference and screenshot reference (synthetic data only). Mark each scenario PASS, FAIL, or NOT RUN. Keep physical printer/audio, independent recovery and fiscal/provider acceptance separate. Customer acceptance and independent release approval remain open until the final qualified image and authorized site are established.
