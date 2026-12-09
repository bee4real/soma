# Soma installer. Run "Install Soma.bat" (it starts this). Works on any Windows 10/11 laptop.
# - Installs Python for this user if it's missing (no admin needed)
# - Copies Soma to %LOCALAPPDATA%\Programs\Soma and sets up its private Python space
# - Adds Soma to the desktop, the Start menu and Settings > Apps (so it can be uninstalled)
# Your study data lives in Documents\Soma and is never touched by installing or updating.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Src  = Split-Path -Parent $PSScriptRoot
$Dest = Join-Path $env:LOCALAPPDATA "Programs\Soma"
$Version = (Select-String -Path (Join-Path $Src "soma\__init__.py") -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value

function Say($msg, $color = "Gray") { Write-Host "  $msg" -ForegroundColor $color }
function Fail($msg) {
  Write-Host ""; Say $msg "Red"; Write-Host ""
  Read-Host "  Press Enter to close"; exit 1
}

Clear-Host
Write-Host ""
Write-Host "  Installing Soma $Version, your free AI study app" -ForegroundColor Cyan
Write-Host "  ------------------------------------------------" -ForegroundColor DarkCyan
Write-Host ""

# 1. Close Soma if it's running (so files can be replaced)
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -and $_.CommandLine -like "*Programs\Soma\run.py*" } |
  ForEach-Object { Say "Closing the Soma that's already running..."; Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

# 2. Find a suitable Python (3.10 or newer, with tkinter for the bubble)
function Test-Python($exe, [string[]]$pre = @()) {
  try {
    $out = & $exe @pre -c "import sys, tkinter, venv; print('%d.%d' % sys.version_info[:2])" 2>$null
    if ($LASTEXITCODE -eq 0 -and $out) {
      $v = [version]($out | Select-Object -Last 1)
      if ($v -ge [version]"3.10") { return $true }
    }
  } catch {}
  return $false
}
function Find-Python {
  $cands = @()
  foreach ($v in "3.13", "3.12", "3.14", "3.11", "3.10") {
    foreach ($root in "$env:LOCALAPPDATA\Programs\Python", "$env:ProgramFiles", "${env:ProgramFiles(x86)}") {
      $p = Join-Path $root ("Python" + $v.Replace(".", "") + "\python.exe")
      if (Test-Path $p) { $cands += ,@($p) }
    }
  }
  if (Get-Command py -ErrorAction SilentlyContinue) { foreach ($v in "-3.13", "-3.12", "-3") { $cands += ,@("py", $v) } }
  $py = Get-Command python -ErrorAction SilentlyContinue
  if ($py -and $py.Source -notlike "*WindowsApps*") { $cands += ,@($py.Source) }
  foreach ($c in $cands) {
    $exe = $c[0]; $pre = @(); if ($c.Count -gt 1) { $pre = $c[1..($c.Count - 1)] }
    if (Test-Python $exe $pre) {
      if ($exe -eq "py") { return (& py @pre -c "import sys; print(sys.executable)").Trim() }
      return $exe
    }
  }
  return $null
}

Say "Looking for Python..."
$Python = Find-Python
if (-not $Python) {
  Say "Python isn't installed yet. Installing it for you (about 30 MB, a minute or two)..." "Yellow"
  $done = $false
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    try {
      winget install -e --id Python.Python.3.13 --scope user --silent --accept-package-agreements --accept-source-agreements --disable-interactivity | Out-Null
      $Python = Find-Python; if ($Python) { $done = $true }
    } catch {}
  }
  if (-not $done) {
    try {
      $index = (Invoke-WebRequest "https://www.python.org/ftp/python/" -UseBasicParsing).Content
      $versions = [regex]::Matches($index, 'href="(3\.1[23]\.\d+)/"') | ForEach-Object { [version]$_.Groups[1].Value } | Sort-Object -Descending
      $url = $null
      foreach ($v in $versions) {
        $try = "https://www.python.org/ftp/python/$v/python-$v-amd64.exe"
        try { Invoke-WebRequest $try -Method Head -UseBasicParsing | Out-Null; $url = $try; break } catch {}
      }
      if (-not $url) { throw "no installer found" }
      $exe = Join-Path $env:TEMP "python-installer.exe"
      Say "Downloading $url"
      Invoke-WebRequest $url -OutFile $exe -UseBasicParsing
      Start-Process $exe -ArgumentList "/quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_tcltk=1 Include_test=0 SimpleInstall=1" -Wait
      Remove-Item $exe -ErrorAction SilentlyContinue
      $Python = Find-Python
    } catch {}
  }
  if (-not $Python) {
    Start-Process "https://www.python.org/downloads/windows/"
    Fail "Couldn't install Python automatically. A web page has opened: download Python, run it, tick 'Add python.exe to PATH', then run Install Soma again."
  }
}
Say "Using Python: $Python" "Green"

# 3. Copy Soma's files
Say "Copying Soma to $Dest ..."
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
if ((Resolve-Path $Src).Path -ne (Resolve-Path $Dest).Path) {
  robocopy $Src $Dest /E /NFL /NDL /NJH /NJS /NP /XD .venv __pycache__ .git tests tools /XF *.pyc | Out-Null
  if ($LASTEXITCODE -ge 8) { Fail "Couldn't copy Soma's files (robocopy error $LASTEXITCODE)." }
}

# 4. Private Python space with what Soma needs
$Venv = Join-Path $Dest ".venv"
$VPy = Join-Path $Venv "Scripts\python.exe"
if ((Test-Path $VPy) -and -not (Test-Python $VPy)) { Remove-Item -Recurse -Force $Venv }
if (-not (Test-Path $VPy)) {
  Say "Creating Soma's private Python space..."
  & $Python -m venv $Venv
  if ($LASTEXITCODE -ne 0) { Fail "Couldn't create Soma's Python space." }
}
Say "Installing what Soma needs (a minute or two the first time)..."
& $VPy -m pip install --upgrade pip --disable-pip-version-check -q 2>$null | Out-Null
& $VPy -m pip install -r (Join-Path $Dest "requirements.txt") --disable-pip-version-check -q
if ($LASTEXITCODE -ne 0) { Fail "Installing failed. Check the internet connection and run Install Soma again." }
& $VPy -c "import requests, pypdf, docx, pptx, pypdfium2, PIL, tkinter" 2>$null
if ($LASTEXITCODE -ne 0) { Fail "Some parts didn't install properly. Run Install Soma again." }

# 5. Shortcuts: desktop, Start menu, uninstall entry
$PyW = Join-Path $Venv "Scripts\pythonw.exe"
$Run = Join-Path $Dest "run.py"
$Icon = Join-Path $Dest "soma\ui\soma-aurora.ico"
$Shell = New-Object -ComObject WScript.Shell
function Make-Link($path, $target, $arguments, $desc) {
  $s = $Shell.CreateShortcut($path)
  $s.TargetPath = $target; $s.Arguments = $arguments; $s.WorkingDirectory = $Dest
  $s.IconLocation = $Icon; $s.Description = $desc; $s.Save()
}
$Desktop = [Environment]::GetFolderPath("Desktop")
$Programs = Join-Path ([Environment]::GetFolderPath("ApplicationData")) "Microsoft\Windows\Start Menu\Programs"
Make-Link (Join-Path $Desktop "Soma.lnk") $PyW "`"$Run`"" "Soma, your AI study app"
Make-Link (Join-Path $Programs "Soma.lnk") $PyW "`"$Run`"" "Soma, your AI study app"
$Startup = Join-Path $Programs "Startup\Soma.lnk"
if (Test-Path $Startup) { Make-Link $Startup $PyW "`"$Run`" --startup" "Soma" }

$Uninst = Join-Path $Dest "installer\uninstall.ps1"
$Key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Soma"
New-Item -Path $Key -Force | Out-Null
$props = @{
  DisplayName = "Soma (AI study app)"; DisplayVersion = $Version; Publisher = "Soma"; DisplayIcon = $Icon
  InstallLocation = $Dest; NoModify = 1; NoRepair = 1
  UninstallString = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$Uninst`""
}
foreach ($k in $props.Keys) { Set-ItemProperty -Path $Key -Name $k -Value $props[$k] }
Set-ItemProperty -Path $Key -Name EstimatedSize -Value ([int]((Get-ChildItem $Dest -Recurse -File | Measure-Object Length -Sum).Sum / 1KB)) -Type DWord

Write-Host ""
Say "Soma is installed!" "Green"
Say "Open it any time from the Soma icon on your desktop or Start menu."
Say "Shortcut keys: Ctrl+Shift+S opens Soma, Ctrl+Shift+Q opens Quick ask."
Say "Your notes and progress are kept in Documents\Soma."
Write-Host ""
Start-Process $PyW -ArgumentList "`"$Run`"" -WorkingDirectory $Dest
Start-Sleep -Seconds 3
