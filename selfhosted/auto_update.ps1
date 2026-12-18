$ErrorActionPreference = 'Stop'
$repo    = 'C:\cs-bot-repo'
$git     = 'C:\Program Files\Git\bin\git.exe'
$updater = 'C:\cs-bot\update.ps1'
$log     = 'C:\cs-bot\autoupdate.log'

function Write-Log($msg) {
  $line = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' ' + $msg
  Add-Content -Path $log -Value $line -Encoding UTF8
}

try {
  & $git -C $repo fetch origin 2>&1 | Out-Null
  if ($LASTEXITCODE -ne 0) { Write-Log 'FETCH FAILED'; exit 1 }

  $local  = (& $git -C $repo rev-parse HEAD).Trim()
  $remote = (& $git -C $repo rev-parse origin/main).Trim()

  if ($local -eq $remote) {
    Write-Log ('NO CHANGE ' + $local.Substring(0, 7))
    exit 0
  }

  Write-Log ('NEW COMMIT ' + $local.Substring(0, 7) + ' -> ' + $remote.Substring(0, 7))
  & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $updater 2>&1 | ForEach-Object { Write-Log $_ }
  Write-Log 'UPDATE DONE'
}
catch {
  Write-Log ('ERROR ' + $_.Exception.Message)
}
