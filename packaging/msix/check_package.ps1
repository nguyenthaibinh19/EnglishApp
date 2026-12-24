# Installs the test package, opens the app, runs the Windows App Certification Kit and uninstalls.
# ONLY for a throwaway machine such as a GitHub-hosted runner. Synthetic data only.
param([string]$Output = "dist-store")
$ErrorActionPreference = 'Stop'
if (-not $env:GITHUB_ACTIONS) { throw 'Only for a throwaway runner.' }
function Check($what, $ok) {
  Write-Host ("{0}  {1}" -f $(if ($ok) { 'PASS' } else { 'FAIL' }), $what)
  if (-not $ok) { $script:failed = $true }
}
$record = Get-Content "$Output/package-record.json" | ConvertFrom-Json
$direct = "$env:APPDATA\langstudyguard"
$link = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\langstudyguard.lnk"

Add-AppxPackage -AllowUnsigned -Path "$Output/$($record.file)"
$package = Get-AppxPackage $record.package_name
Check "installed as $($package.PackageFullName)" ($package.Version -eq $record.package_version)
$state = "$env:LOCALAPPDATA\Packages\$($package.PackageFamilyName)\LocalState\langstudyguard"

Start-Process "shell:AppsFolder\$($package.PackageFamilyName)!App"
Start-Sleep 25
$app = Get-Process langstudyguard -ErrorAction SilentlyContinue
Check 'the app is open with a window' ([bool]($app | Where-Object MainWindowTitle))
Check 'its data is in LocalState' (Test-Path "$state\languages")
Check 'no data in the folder of the direct app' (-not (Test-Path $direct))
Check 'no copy of the EXE outside the package' (-not (Test-Path "$env:LOCALAPPDATA\langstudyguard\langstudyguard.exe"))
Check 'no Startup shortcut' (-not (Test-Path $link))
$app | Stop-Process -Force

$loose = Start-Process "$Output/langstudyguard-store/langstudyguard.exe" -PassThru
Start-Sleep 8
Check 'the Store build outside its package wrote nothing' (-not (Test-Path $direct))
if (-not $loose.HasExited) { Stop-Process -Id $loose.Id -Force }
Get-Process langstudyguard -ErrorAction SilentlyContinue | Stop-Process -Force

$kit = 'C:\Program Files (x86)\Windows Kits\10\App Certification Kit\appcert.exe'
$report = Join-Path (Resolve-Path $Output) 'wack.xml'
& $kit reset | Out-Null
& $kit test -packagefullname $package.PackageFullName -reportoutputpath $report | Out-Null
[xml]$xml = Get-Content $report
Write-Host "Certification kit: $($xml.REPORT.OVERALL_RESULT)"
foreach ($test in $xml.SelectNodes('//TEST')) {
  $result = $test.RESULT.InnerText
  Write-Host ("  {0,-8} {1}{2}" -f $result, $test.NAME, $(if ($test.OPTIONAL -eq 'TRUE') { ' (optional)' }))
  if ($result -ne 'PASS') { $test.SelectNodes('.//MESSAGE') | Select-Object -First 5 | ForEach-Object { Write-Host "           $($_.TEXT)" } }
  if ($result -eq 'FAIL' -and $test.OPTIONAL -ne 'TRUE') { $failed = $true }
}
Check 'no required certification test failed' (-not $failed)

$package | Remove-AppxPackage
Start-Sleep 3
Check 'uninstall removed the app and its data' (-not (Test-Path $state) -and -not (Get-AppxPackage $record.package_name))
if ($failed) { exit 1 }
