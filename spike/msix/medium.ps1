# EXPERIMENT. Run the main phase with the ordinary (not elevated) token of the same user.
$python = (Get-Command python).Source
$run = "C:\lsgspike\main.cmd"
"@cd /d $PWD`r`n@`"$python`" -X utf8 spike\msix\orchestrate.py main > C:\lsgspike\main.log 2>&1`r`n@echo done > C:\lsgspike\main.done" | Set-Content $run -Encoding ascii
$who = [Security.Principal.WindowsIdentity]::GetCurrent().Name
Register-ScheduledTask -TaskName lsgspike -Force -Action (New-ScheduledTaskAction -Execute $run) -Principal (New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited) | Out-Null
Start-ScheduledTask lsgspike
$end = (Get-Date).AddMinutes(25)
while (-not (Test-Path C:\lsgspike\main.done) -and (Get-Date) -lt $end) { Start-Sleep 3 }
Get-Content C:\lsgspike\main.log -Encoding utf8
Unregister-ScheduledTask lsgspike -Confirm:$false
