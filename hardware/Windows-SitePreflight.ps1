# Read-only site inventory. Run locally only after operator permission.
# No installation, printing, credential access, network probes or device changes.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'

function Read-Optional([scriptblock]$Probe) {
    try { return @{status='OBSERVED'; value=(& $Probe)} }
    catch { return @{status='NOT_AVAILABLE'; value=$null} }
}
$os=Get-CimInstance Win32_OperatingSystem
$machine=Get-CimInstance Win32_ComputerSystem
$cpu=@(Get-CimInstance Win32_Processor)
$storage=Read-Optional {
    @(Get-Volume | Where-Object {$_.DriveType -eq 'Fixed' -and $_.Size -gt 0} |
      ForEach-Object { @{size_bytes=[int64]$_.Size; free_bytes=[int64]$_.SizeRemaining; filesystem=[string]$_.FileSystem} })
}
$lan=Read-Optional {
    $adapters=@(Get-NetAdapter -Physical)
    @{physical_adapters=$adapters.Count; link_up=@($adapters | Where-Object {$_.Status -eq 'Up'}).Count}
}
$printer=Read-Optional {
    $p=@(Get-Printer | Where-Object {$_.DriverName -match '(?i)EPSON.*TM.?T20.?III'})
    @($p | ForEach-Object {
        $port='OTHER_OR_UNKNOWN'
        if ($_.PortName -match '^USB[0-9]+$') {$port='USB'}
        elseif ($_.PortName -match '^COM[0-9]+:?$') {$port='SERIAL'}
        @{driver=[string]$_.DriverName; port_class=$port; reported_status=[string]$_.PrinterStatus}
    })
}
$qz=Read-Optional {
    $roots=@('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*')
    $found=@(Get-ItemProperty $roots -ErrorAction SilentlyContinue |
       Where-Object {$_.DisplayName -match '^QZ Tray(?:\s|$)'} |
       ForEach-Object { [string]$_.DisplayVersion } | Sort-Object -Unique)
    @{registered_versions=$found}
}
$audio=Read-Optional { @{reported_sound_devices=@(Get-CimInstance Win32_SoundDevice).Count} }
$ups=Read-Optional { @{reported_ups_devices=@(Get-CimInstance Win32_UninterruptiblePowerSupply).Count} }

# Do not include computer/user names, serial numbers, MAC/IP addresses, drive
# labels, printer names, device instance IDs, credentials or raw error strings.
[ordered]@{
    classification='READ_ONLY_WINDOWS_SITE_PREFLIGHT_NOT_ACCEPTANCE'
    os=@{caption=[string]$os.Caption; version=[string]$os.Version; architecture=[string]$os.OSArchitecture}
    hardware=@{logical_processors=[int]$machine.NumberOfLogicalProcessors; memory_bytes=[int64]$machine.TotalPhysicalMemory; cpu=@($cpu | ForEach-Object { @{model=[string]$_.Name; cores=[int]$_.NumberOfCores; logical_processors=[int]$_.NumberOfLogicalProcessors} })}
    storage=$storage
    local_network=$lan
    epson_driver=$printer
    qz_tray=$qz
    audio=$audio
    ups=$ups
    physical_printer='NOT_RUN'
    wan_isolation='NOT_RUN'
    physical_audio='NOT_RUN'
    fiscal_approval='NOT_RUN'
    production_installation='NOT_AUTHORIZED'
    release_authorized=$false
} | ConvertTo-Json -Depth 8
