# Private site preflight instructions — not an installation

Run the read-only PowerShell preflight on the customer-approved Windows workstation after the operator has authorized inspection. It does not install software, print, contact external services or change settings.

```powershell
powershell -NoProfile -File .\hardware\Windows-SitePreflight.ps1
```

If the existing organizational execution policy blocks the script, ask the authorized workstation administrator to review and run it under the site's policy; do not bypass controls. Keep the output private. Do not commit customer-specific output to this public repository.

The output intentionally excludes host/user names, serial numbers, local addresses and printer queue names. It only describes capabilities visible to the operating system. An installed driver, network link, audio device or UPS report does not establish physical functionality. Use the existing Epson smoke script only after exact device selection and permission; preserve physical evidence privately. Record actual site power, networking, firmware, approved paper width, printer self-test, disconnected-WAN behavior and accountant/customer acceptance separately.

A GitHub-hosted Windows preflight validates the script and output schema only. It cannot qualify a customer workstation, printer, microphone, speaker, UPS or fiscal interface.
