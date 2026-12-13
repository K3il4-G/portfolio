# Builds last month's food-inspection report. Meant for Windows Task Scheduler.
#
# Register it once (runs on the 3rd of every month at 8:00), from PowerShell:
#   schtasks /Create /SC MONTHLY /D 3 /ST 08:00 /TN "Chicago inspections report" `
#     /TR "powershell -NoProfile -ExecutionPolicy Bypass -File \"<full path>\schedule\run_monthly_report.ps1\""
#
# Each run appends one line to reports\run-log.txt, so a failed month is easy to spot.
$here = Split-Path -Parent $PSScriptRoot
$python = Join-Path $here "..\..\.venv\Scripts\python.exe"
Set-Location $here
$stamp = Get-Date -Format "yyyy-MM-dd HH:mm"
$out = & $python report.py 2>&1 | Out-String
$status = if ($LASTEXITCODE -eq 0) { "OK" } else { "FAILED" }
Add-Content -Path (Join-Path $here "reports\run-log.txt") -Value "$stamp  $status  $($out.Trim())"
exit $LASTEXITCODE
