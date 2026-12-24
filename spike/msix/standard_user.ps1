# EXPERIMENT. Same probes without administrator rights, on a throwaway machine only.
$W = 'C:\lsgspike'
@'
$W = 'C:\lsgspike'; $tag = $args[0]
function Ask($mode, $rest) {
  $out = "$W\$tag-$mode-$(Get-Random).json"
  $p = Get-AppxPackage LangStudyGuard.Spike
  Invoke-CommandInDesktopPackage -PackageFamilyName $p.PackageFamilyName -AppId App -Command "$($p.InstallLocation)\lsgprobe.exe" -Args "$mode $out $rest"
  $end = (Get-Date).AddSeconds(40); while (-not (Test-Path $out) -and (Get-Date) -lt $end) { Start-Sleep -Milliseconds 400 }
  Start-Sleep 1; if (Test-Path $out) { Get-Content $out -Raw } else { "no answer for $mode" }
}
"TAG $tag  user=$(whoami)  admin=$(([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole('Administrators'))"
whoami /groups | Select-String 'Mandatory Label'
if (-not (Get-AppxPackage LangStudyGuard.Spike)) { Add-AppxPackage -Register "$W\pkg-1.8.0.0\AppxManifest.xml" }
New-Item -ItemType Directory -Force "$env:APPDATA\lsg-files-$tag" | Out-Null
'direct' | Set-Content "$env:APPDATA\lsg-files-$tag\old.txt"; 'direct' | Set-Content "$env:APPDATA\lsg-files-$tag\settings.json"
Ask facts ''; Ask files "$env:APPDATA\lsg-files-$tag"; Ask startup on; Ask startup off
"real folder: " + ((Get-ChildItem "$env:APPDATA\lsg-files-$tag").Name -join ', ')
"new folder real: " + (Test-Path "$env:APPDATA\lsg-newdir")
"startup file real: " + (Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\lsg-test.url")
'@ | Set-Content "$W\std.ps1" -Encoding utf8
"=== restricted token of the same user"
runas /trustlevel:0x20000 "powershell -NoProfile -ExecutionPolicy Bypass -File $W\std.ps1 restricted *> $W\restricted.log" 2>&1
runas /trustlevel:0x20000 "cmd /c powershell -NoProfile -ExecutionPolicy Bypass -File $W\std.ps1 restricted > $W\restricted.log 2>&1" 2>&1
Start-Sleep 100; Get-Content "$W\restricted.log"
"=== a second, standard Windows account"
$secret = "Sp!ke-" + [guid]::NewGuid().ToString('N').Substring(0, 16)
$secure = ConvertTo-SecureString $secret -AsPlainText -Force
New-LocalUser lsgstd -Password $secure | Out-Null; Add-LocalGroupMember Users lsgstd -EA SilentlyContinue
$who = New-Object pscredential("$env:COMPUTERNAME\lsgstd", $secure)
Start-Process cmd -Credential $who -LoadUserProfile -WorkingDirectory C:\ -ArgumentList "/c powershell -NoProfile -ExecutionPolicy Bypass -File $W\std.ps1 second > $W\second.log 2>&1"
Start-Sleep 130; Get-Content "$W\second.log"
Remove-LocalUser lsgstd
exit 0
