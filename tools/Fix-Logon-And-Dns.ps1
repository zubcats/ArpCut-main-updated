#Requires -RunAsAdministrator
<#
.SYNOPSIS
  Repair Windows logon hang leftovers + DNS/network stack.

.DESCRIPTION
  Targets the AutoAdminLogon / PasswordLess / DNS breakage from a bad
  auto-sign-in + elevated Cursor startup setup.

  DOES NOT delete:
    - WinDivert, Npcap, ZubCut, Docker, Discord, or any apps
    - Personal files or project folders
    - Drivers or program installs

  Only adjusts Winlogon/PasswordLess registry values and resets TCP/IP/DNS
  client state. Writes a log to the Desktop.

.NOTES
  Run from an elevated PowerShell, or double-click Fix-Logon-And-Dns.cmd
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Continue'

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$logPath = Join-Path $env:USERPROFILE "Desktop\Fix-Logon-And-Dns-$stamp.log"
$transcriptStarted = $false

function Write-Step([string]$Message) {
    $line = "[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $Message
    Write-Host $line
    Add-Content -LiteralPath $logPath -Value $line -ErrorAction SilentlyContinue
}

try {
    Start-Transcript -LiteralPath $logPath -Force | Out-Null
    $transcriptStarted = $true
} catch {
    New-Item -ItemType File -Path $logPath -Force | Out-Null
}

Write-Host ''
Write-Host '=== Fix Logon + DNS (no deletes) ===' -ForegroundColor Cyan
Write-Step "Log: $logPath"
Write-Step "User: $env:USERNAME  Computer: $env:COMPUTERNAME"

# ---------------------------------------------------------------------------
# 1) Winlogon / auto-logon cleanup (registry values only)
# ---------------------------------------------------------------------------
$winlogon = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon'
Write-Step '--- Winlogon (before) ---'
try {
    $before = Get-ItemProperty -Path $winlogon
    Write-Step ("  AutoAdminLogon = {0}" -f $before.AutoAdminLogon)
    Write-Step ("  DefaultUserName = {0}" -f $before.DefaultUserName)
    Write-Step ("  DefaultPassword present = {0}" -f ($null -ne $before.DefaultPassword -and "$($before.DefaultPassword)" -ne ''))
    Write-Step ("  AutoLogonSID = {0}" -f $before.AutoLogonSID)
    Write-Step ("  Shell = {0}" -f $before.Shell)
    Write-Step ("  Userinit = {0}" -f $before.Userinit)
} catch {
    Write-Step "  WARN: could not read Winlogon: $($_.Exception.Message)"
}

Write-Step 'Disabling AutoAdminLogon (leave username; clear stored password/SID only)'
try {
    New-ItemProperty -Path $winlogon -Name AutoAdminLogon -PropertyType String -Value '0' -Force | Out-Null
} catch {
    Set-ItemProperty -Path $winlogon -Name AutoAdminLogon -Value '0' -ErrorAction SilentlyContinue
}

# Remove only the credential leftovers that keep auto-logon / hung logon alive.
# This does not delete files or apps.
foreach ($name in @('DefaultPassword', 'AutoLogonSID')) {
    try {
        if ($null -ne (Get-ItemProperty -Path $winlogon -Name $name -ErrorAction SilentlyContinue)) {
            Remove-ItemProperty -Path $winlogon -Name $name -ErrorAction Stop
            Write-Step "  Cleared Winlogon value: $name"
        } else {
            Write-Step "  $name already absent"
        }
    } catch {
        Write-Step "  WARN: could not clear $name : $($_.Exception.Message)"
    }
}

# Restore Shell / Userinit only if they were rewritten to something unsafe.
try {
    $wl = Get-ItemProperty -Path $winlogon
    $shell = [string]$wl.Shell
    $userinit = [string]$wl.Userinit
    if ($shell -and ($shell.Trim() -ne 'explorer.exe')) {
        Write-Step "  Shell was '$shell' — restoring explorer.exe"
        Set-ItemProperty -Path $winlogon -Name Shell -Value 'explorer.exe'
    } else {
        Write-Step '  Shell OK (explorer.exe)'
    }
    $normalized = ($userinit -replace '\s', '')
    if (-not $userinit -or ($normalized -notmatch '(?i)userinit\.exe')) {
        Write-Step "  Userinit was '$userinit' — restoring default"
        Set-ItemProperty -Path $winlogon -Name Userinit -Value 'C:\Windows\system32\userinit.exe,'
    } else {
        Write-Step '  Userinit OK'
    }
} catch {
    Write-Step "  WARN: Shell/Userinit check failed: $($_.Exception.Message)"
}

# ---------------------------------------------------------------------------
# 2) Revert PasswordLess tweak from the auto-login script
# ---------------------------------------------------------------------------
$pl = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\PasswordLess\Device'
Write-Step '--- PasswordLess Device ---'
try {
    if (-not (Test-Path -LiteralPath $pl)) {
        New-Item -Path $pl -Force | Out-Null
        Write-Step '  Created PasswordLess\Device key'
    }
    $cur = (Get-ItemProperty -Path $pl -ErrorAction SilentlyContinue).DevicePasswordLessBuildVersion
    Write-Step "  DevicePasswordLessBuildVersion before = $cur"
    New-ItemProperty -Path $pl -Name DevicePasswordLessBuildVersion -PropertyType DWord -Value 2 -Force | Out-Null
    Write-Step '  Set DevicePasswordLessBuildVersion = 2'
} catch {
    Write-Step "  WARN: PasswordLess restore failed: $($_.Exception.Message)"
}

# ---------------------------------------------------------------------------
# 3) DNS + TCP/IP client repair (no adapter deletion, no driver uninstall)
# ---------------------------------------------------------------------------
Write-Step '--- DNS / network stack ---'

try {
    Restart-Service -Name Dnscache -Force -ErrorAction Stop
    Write-Step '  Restarted Dnscache'
} catch {
    Write-Step "  WARN: Dnscache restart: $($_.Exception.Message)"
}

& ipconfig /flushdns | Out-Null
Write-Step '  ipconfig /flushdns'

& ipconfig /registerdns | Out-Null
Write-Step '  ipconfig /registerdns'

# Put every IP-enabled adapter back on DHCP DNS (fixes stuck static/bad DNS).
try {
    Get-DnsClientServerAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.ServerAddresses -and $_.InterfaceAlias } |
        ForEach-Object {
            $alias = $_.InterfaceAlias
            try {
                Set-DnsClientServerAddress -InterfaceAlias $alias -ResetServerAddresses -ErrorAction Stop
                Write-Step "  DHCP DNS restore: $alias"
            } catch {
                Write-Step "  WARN: DNS reset skipped for ${alias}: $($_.Exception.Message)"
            }
        }
} catch {
    Write-Step "  WARN: DNS client enumeration failed: $($_.Exception.Message)"
}

# Reliable public resolvers as a fallback on connected Ethernet/Wi-Fi only.
try {
    $connected = Get-NetAdapter -ErrorAction SilentlyContinue |
        Where-Object { $_.Status -eq 'Up' -and $_.HardwareInterface -eq $true }
    foreach ($nic in $connected) {
        try {
            Set-DnsClientServerAddress -InterfaceIndex $nic.ifIndex -ServerAddresses @('1.1.1.1', '8.8.8.8') -ErrorAction Stop
            Write-Step ("  Set DNS 1.1.1.1,8.8.8.8 on {0}" -f $nic.Name)
        } catch {
            Write-Step ("  WARN: could not set DNS on {0}: {1}" -f $nic.Name, $_.Exception.Message)
        }
    }
} catch {
    Write-Step "  WARN: adapter DNS fallback failed: $($_.Exception.Message)"
}

Write-Step '  netsh winsock reset'
& netsh winsock reset | ForEach-Object { Write-Step "    $_" }

Write-Step '  netsh int ip reset'
& netsh int ip reset | ForEach-Object { Write-Step "    $_" }

Write-Step '  netsh int ipv4 reset'
& netsh int ipv4 reset | ForEach-Object { Write-Step "    $_" }

try {
    & ipconfig /release | Out-Null
    Write-Step '  ipconfig /release'
} catch {
    Write-Step "  WARN: release: $($_.Exception.Message)"
}
try {
    & ipconfig /renew | Out-Null
    Write-Step '  ipconfig /renew'
} catch {
    Write-Step "  WARN: renew: $($_.Exception.Message)"
}

# Soft-disable Mobile Hotspot if it is holding ICS/DNS weirdness.
# Does not uninstall anything.
try {
    $hotspot = Get-Service -Name icssvc -ErrorAction SilentlyContinue
    if ($hotspot -and $hotspot.Status -eq 'Running') {
        Write-Step '  Mobile Hotspot service (icssvc) is running — leaving service installed; not deleting'
        Write-Step '  Tip: turn Mobile Hotspot OFF in Settings if internet is still broken'
    }
} catch { }

Write-Step '--- Connectivity probe ---'
foreach ($target in @('1.1.1.1', '8.8.8.8', 'google.com', 'cursor.com')) {
    try {
        $ok = Test-Connection -ComputerName $target -Count 1 -Quiet -ErrorAction SilentlyContinue
        Write-Step ("  ping {0} => {1}" -f $target, $(if ($ok) { 'OK' } else { 'FAIL' }))
    } catch {
        Write-Step ("  ping {0} => ERROR" -f $target)
    }
}

Write-Step '--- Winlogon (after) ---'
try {
    $after = Get-ItemProperty -Path $winlogon
    Write-Step ("  AutoAdminLogon = {0}" -f $after.AutoAdminLogon)
    Write-Step ("  DefaultUserName = {0}" -f $after.DefaultUserName)
    Write-Step ("  DefaultPassword present = {0}" -f ($null -ne (Get-ItemProperty -Path $winlogon -Name DefaultPassword -ErrorAction SilentlyContinue)))
    Write-Step ("  Shell = {0}" -f $after.Shell)
    Write-Step ("  Userinit = {0}" -f $after.Userinit)
} catch { }

Write-Host ''
Write-Host 'Done. WinDivert / Npcap / apps were NOT removed.' -ForegroundColor Green
Write-Host "Log saved to: $logPath" -ForegroundColor Green
Write-Host 'REBOOT once for winsock/ip reset to fully apply.' -ForegroundColor Yellow
Write-Host ''

if ($transcriptStarted) {
    try { Stop-Transcript | Out-Null } catch { }
}

$answer = Read-Host 'Reboot now? (Y/N)'
if ($answer -match '^(Y|y)') {
    shutdown.exe /r /t 5 /c 'Logon+DNS fix applied'
}
