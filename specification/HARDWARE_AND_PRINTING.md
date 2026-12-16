# CUSTOMER_REDACTED physical infrastructure — mandatory integration contract

## 1. Identified asset
Owner-provided photographs show Epson TM-T20III (011), regulatory model M267D, rear DB-25 serial connector and modular drawer-kick connector. Epson official product page specifies USB + serial for the 011. Actual firmware, cable, USB port accessibility, serial configuration, operating system, paper width and condition remain unverified. Do not publish equipment serial numbers or customer photographs. Keep the customer's printer; do not purchase replacements without approval.

## 2. Supported deployment
Primary path: Windows reception workstation → Epson Advanced Printer Driver 6 supported for its actual OS → USB or correctly specified RS-232 cable → Epson TM-T20III. Use USB where physically available and supported; otherwise vendor-supported serial settings/cable, confirmed by manual and self-test. The drawer-kick socket is NOT a network port; never connect to Ethernet. Verify approved supply rating/connector, inspect damage, use correct thermal paper, no unsafe disassembly or electrical modifications. 80mm primary format; 58mm only when correct paper guide/width and layout verified.
ERPNext/Frappe raw print format via installed QZ Tray, using an explicitly mapped local printer. No new device driver. QZ signing/trust must be configured according to vendor docs; do not bypass prompts or trust checks. Free interactive printing is acceptable; silent printing only after approved certificate/trust terms. Fallback: approved OS printer driver and browser/OS print dialog using validated fixed-width receipt template; automatic cutting/status may differ and require test. If a Linux reception workstation is actually present, use qualified Epson-supported driver/spooler path, not Windows assumptions. No hardware bridging through public network.
Print service runs at printer-connected workstation, not the site server unless physically attached there; server reaches the local browser over LAN. Provision all local assets and trust prerequisites before disconnecting WAN.

## 3. Physical setup and self-test
1. Photograph model and ports for private asset record; verify supply, cable, connector and paper width against Epson instructions.
2. Use vendor self-test procedure with paper installed (commonly hold Feed while switching on; confirm in model manual); inspect output, print quality, firmware and interface settings. Do not factory reset or update firmware without reason and approval.
3. Install verified compatible Epson driver and utility from official source, record hashes/version. Detect printer and run OS test page. Check paper feed and cut.
4. Install verified QZ Tray, map printer through Frappe raw printing, approve local origin and certificate; no public access, no arbitrary unauthenticated raw commands.
5. Print synthetic receipt, compare each field and rounding to committed accounting document; disconnect WAN and repeat. Test paper-out/disconnection and safe operator recovery, not forced damage. Do not assume printer is fiscal.

## 4. Receipt and financial boundaries
Use immutable reference to submitted Sales Invoice/Payment Entry or approved collection document. Receipts distinguish collection, invoice and settlement. Include approved business identity, receipt/document ID, business date/time, authorized cashier/shift, room/stay reference as permitted, approved items/rates, currency explicitly on amounts, tender/received/change and applicable tax only from accounting authority. USD and ZWG test where approved. Fiscal identification, QR/signature and status only from approved fiscal authority; no invented number, no false fiscal receipt. Synthetic output marked DEMO — NOT A FISCAL RECEIPT. Avoid guest names/PII by default. ASCII-safe currency labels, width/wrap, local codepage or qualified raster/driver path for Unicode; escape control characters so names cannot inject ESC/POS commands. Fixed allowlisted commands and bounded length.
Printing is not a financial transaction. Receipt intent created after/atomically with committed accounting operation (actual framework boundary tested). Distinct print intent ID, receipt ID, copy number, workstation, actor, template version, state and timestamps. No ledger mutation on print, retry, paper out or reprint. Original receipt ID remains stable. Reprints explicitly labelled COPY, reason logged and permission checked. Driver acceptance is not proof paper emerged. DISPATCHING interrupted or ambiguous acknowledgement => UNKNOWN; operator checks physical output before marked-copy reprint. No automatic blind retry of an unknown physical print. Safe retries only for provably unsubmitted jobs. Display paper-out/unavailable when trustworthy status exists, otherwise visible operator verification. Optional compatible cash drawer only with authorization, qualified voltage/cable and distinct approved operation; no automatic opening from arbitrary AI or guest text.

## 5. Site readiness record
Actual OS/version/architecture, RAM/SSD/CPU, printer interface & cable, driver and firmware, paper width, power supply, physical print sample, local LAN and WAN-isolation proof, UPS, speaker/mic, cashier account, fiscal obligation/approved integration, local print trust and rollback. Customer owns original hardware and approves testing. Keep G11 OPEN until mandatory physical acceptance; drawer may be signed N/A if absent. See acceptance.json HW-01–HW-14.

## 6. Sources
Epson product: https://www.epson.co.uk/en_GB/products/printers/pos-printers/pos-printers/pc-pos-printers/epson-tm-t20iii-%28011%29%3A-usb-%2B-serial%2C-ps%2C-blk%2C-eu/p/28149
Epson support: https://epson.com/Support/Point-of-Sale/Thermal-Printers/Epson-TM-T20III-Series/s/SPT_C31CH51001
ERPNext raw printing: https://docs.frappe.io/erpnext/raw-printing
QZ signing: https://qz.io/docs/signing
ZIMRA fiscalisation: https://zimra.co.zw/domestic-taxes/corporate/fiscalisation-explained
