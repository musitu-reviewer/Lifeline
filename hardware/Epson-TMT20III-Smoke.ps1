# Requires a Windows workstation with the official Epson driver already installed.
# Read-only discovery unless -PrintTest and exact -PrinterName are explicitly supplied.
[CmdletBinding()]
param([string]$PrinterName,[switch]$PrintTest)
$ErrorActionPreference = "Stop"
$devices = @(Get-Printer | Select-Object Name,DriverName,PortName,PrinterStatus)
$devices | ConvertTo-Json -Depth 3
if (-not $PrintTest) { return }
if ([string]::IsNullOrWhiteSpace($PrinterName)) { throw "Select exact installed printer name." }
$p = @(Get-Printer | Where-Object { $_.Name -ceq $PrinterName })
if ($p.Count -ne 1 -or $p[0].DriverName -notmatch '(?i)EPSON.*TM.?T20.?III') {
    throw "Exact TM-T20III driver not confirmed. No print submitted."
}
if ($p[0].PortName -match '^(FILE:|PORTPROMPT:|WSD|IP_)') {
    throw "This test is limited to the locally attached, verified USB or serial device."
}
if ($p[0].PortName -notmatch '^(USB[0-9]+|COM[0-9]+:?)$') {
    throw "Unrecognised port. Verify supported Epson port manually before printing."
}
Add-Type -AssemblyName System.Drawing
$doc = New-Object System.Drawing.Printing.PrintDocument
$font = New-Object System.Drawing.Font("Consolas", 9)
$doc.PrinterSettings.PrinterName = $PrinterName
$doc.DocumentName = "LIFELINE-SYNTHETIC-PRINT-CHECK"
if (-not $doc.PrinterSettings.IsValid) { throw "Invalid printer selection." }
$doc.PrintController = New-Object System.Drawing.Printing.StandardPrintController
$doc.add_PrintPage({
    param($sender,$e)
    $e.Graphics.DrawString("LIFELINE TEST`nNOT FISCAL`nEpson TM-T20III`nUSD 15.00 (synthetic)`nRef: HARDWARE-TEST`nNo accounting posting.",$font,[System.Drawing.Brushes]::Black,4,4)
    $e.HasMorePages = $false
})
try {
    $doc.Print()
    Write-Output "Submitted to Windows printing API; inspect physical paper and cutter. Submission is not proof of physical output."
} finally {
    $doc.Dispose()
    $font.Dispose()
}
