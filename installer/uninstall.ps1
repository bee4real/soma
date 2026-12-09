# Removes Soma from this laptop. Your study data in Documents\Soma is kept unless you choose to delete it.
$ErrorActionPreference = "SilentlyContinue"
$Dest = Join-Path $env:LOCALAPPDATA "Programs\Soma"
Write-Host ""
Write-Host "  Uninstalling Soma" -ForegroundColor Cyan
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" |
  Where-Object { $_.CommandLine -like "*Programs\Soma\run.py*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
$Programs = Join-Path ([Environment]::GetFolderPath("ApplicationData")) "Microsoft\Windows\Start Menu\Programs"
Remove-Item (Join-Path ([Environment]::GetFolderPath("Desktop")) "Soma.lnk"), (Join-Path $Programs "Soma.lnk"), (Join-Path $Programs "Startup\Soma.lnk") -Force
Remove-Item "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Soma" -Recurse -Force
Remove-Item (Join-Path $env:LOCALAPPDATA "Soma") -Recurse -Force
$data = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "Soma"
if (Test-Path $data) {
  $a = Read-Host "  Also delete your courses, notes and progress in $data ? Type YES to delete, or press Enter to keep them"
  if ($a -ceq "YES") { Remove-Item $data -Recurse -Force; Write-Host "  Study data deleted." }
  else { Write-Host "  Your study data was kept in $data" }
}
# The program folder can't delete itself while this script runs from it: finish from a temp copy.
$cmd = "Start-Sleep 2; Remove-Item -LiteralPath '$Dest' -Recurse -Force"
Start-Process powershell -ArgumentList "-NoProfile -WindowStyle Hidden -Command $cmd" -WorkingDirectory $env:TEMP
Write-Host "  Soma has been removed." -ForegroundColor Green
Start-Sleep 2
