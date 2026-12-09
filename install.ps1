# XDC-PQ-devnet installer for Windows (PowerShell 5.1 or 7). Runs install.sh inside WSL.
#
#   irm https://raw.githubusercontent.com/XDCIndia/XDC-PQ-devnet/main/install.ps1 | iex
#
# Options, set before running (all optional):
#   $env:XPQ_ARGS = "--up"           arguments for install.sh (--up, --explorer, --masternodes N)
#   $env:XPQ_WSL_DISTRO = "Ubuntu"   WSL distribution to use (default: first Ubuntu/Debian one)
#   $env:XPQ_DIR, $env:XPQ_PORT_BASE, $env:XPQ_HOME   passed through to xpq
#   $env:XPQ_DRYRUN = "1"            only print what would run

# Native tools (wsl, curl, go) write progress to stderr; Windows PowerShell 5.1 would turn that
# into a terminating error under 'Stop'. Exit codes are checked explicitly instead.
$ErrorActionPreference = 'Continue'
$InstallUrl = 'https://raw.githubusercontent.com/XDCIndia/XDC-PQ-devnet/main/install.sh'

function Say($m) { Write-Host "==> $m" -ForegroundColor Cyan }

if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    Write-Host "WSL is not installed. In an administrator PowerShell run:  wsl --install -d Ubuntu"
    Write-Host "then restart Windows, open Ubuntu once to create your user, and run this installer again."
    return
}

# wsl -l -q prints UTF-16; strip the NULs it leaves in PowerShell strings.
$distros = @(wsl.exe -l -q 2>$null | ForEach-Object { ($_ -replace "`0", '').Trim() } | Where-Object { $_ })
$distro = $env:XPQ_WSL_DISTRO
if (-not $distro) { $distro = $distros | Where-Object { $_ -match '^(Ubuntu|Debian)' } | Select-Object -First 1 }
if (-not $distro) { $distro = $distros | Where-Object { $_ -notmatch '^docker-desktop' } | Select-Object -First 1 }
if (-not $distro) {
    Write-Host "No Linux distribution found in WSL (docker-desktop does not count)."
    Write-Host "In an administrator PowerShell run:  wsl --install -d Ubuntu   then run this installer again."
    return
}
Say "Using WSL distribution '$distro'"

# Pass XPQ_* settings into WSL as shell assignments.
$envPrefix = ''
foreach ($name in 'XPQ_DIR', 'XPQ_PORT_BASE', 'XPQ_HOME', 'XPQ_GO_VERSION') {
    $v = [Environment]::GetEnvironmentVariable($name)
    if ($v) {
        # keep the value literal, but let a leading ~ mean the Linux home directory
        $v = $v -replace '[`"$\\]', ''
        if ($v -match '^~(/|$)') { $v = '$HOME' + $v.Substring(1) }
        $envPrefix += "$name=`"$v`" "
    }
}
$installArgs = ''
if ($env:XPQ_ARGS) {
    # only the installer's own options: --up, --explorer, --masternodes N
    $keep = $env:XPQ_ARGS -split '\s+' | Where-Object { $_ -match '^(--up|--explorer|--masternodes|[0-9]+)$' }
    $installArgs = ($keep -join ' ')
}

$depsCmd = 'command -v git >/dev/null && command -v curl >/dev/null && command -v python3 >/dev/null'
$runCmd = "curl -fsSL $InstallUrl | ${envPrefix}bash -s -- $installArgs"

if ($env:XPQ_DRYRUN -eq '1') {
    Say "dry run; would check:  $depsCmd"
    Say "dry run; would run:    wsl -d $distro -- bash -lc `"$runCmd`""
    return
}

wsl.exe -d $distro -- bash -lc $depsCmd
if ($LASTEXITCODE -ne 0) {
    Say "Installing git, curl and python3 in $distro (asks for your Linux password)"
    wsl.exe -d $distro -- bash -lc "sudo apt-get update -qq && sudo apt-get install -y -qq git curl python3 ca-certificates"
    if ($LASTEXITCODE -ne 0) { Write-Host "Could not install the packages; install git, curl and python3 in $distro and re-run."; return }
}

wsl.exe -d $distro -- bash -lc $runCmd
if ($LASTEXITCODE -ne 0) { Write-Host "install.sh failed (exit $LASTEXITCODE); see the messages above."; return }

$dir = if ($env:XPQ_DIR) { $env:XPQ_DIR } else { '~/xdc-pq-devnet' }
Write-Host ""
Write-Host "From PowerShell, run xpq commands through WSL, for example:"
Write-Host "  wsl -d $distro -- bash -lc 'cd $dir && ./xpq up'"
Write-Host "  wsl -d $distro -- bash -lc 'cd $dir && ./xpq status'"
Write-Host "or open a Linux shell with:  wsl -d $distro"
