$ErrorActionPreference = 'Continue'
$repo = 'C:\cs-bot-repo'
$run  = 'C:\cs-bot'
$git  = 'C:\Program Files\Git\bin\git.exe'
$log  = 'C:\cs-bot\autoupdate.log'

# 定时任务以 SYSTEM 运行，让 git 信任仓库目录，规避 dubious ownership
$env:GIT_CONFIG_COUNT = '1'
$env:GIT_CONFIG_KEY_0 = 'safe.directory'
$env:GIT_CONFIG_VALUE_0 = '*'

function Write-Log($msg) {
  $line = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' ' + $msg
  Add-Content -Path $log -Value $line -Encoding UTF8
}

try {
  Write-Log 'TICK'
  if (-not (Test-Path $git)) { Write-Log 'ERROR git.exe missing'; exit 1 }
  if (-not (Test-Path $repo)) { Write-Log 'ERROR repo missing'; exit 1 }

  # 本地 HEAD 与 GitHub 权威远端 SHA 比较（ls-remote 直连远端，不依赖本地 ref 是否被 fetch 更新）
  $local = [string](& $git -C $repo rev-parse HEAD 2>&1).Trim()
  if ($LASTEXITCODE -ne 0) { Write-Log ('ERROR rev-parse ' + $local); exit 1 }

  $remoteLine = [string](& $git -C $repo ls-remote origin refs/heads/main 2>&1 | Select-Object -First 1)
  if (-not $remoteLine -or $remoteLine -match 'fatal|error|unable|Could not') {
    Write-Log ('ERROR ls-remote ' + $remoteLine)
    exit 1
  }
  $remote = ($remoteLine -split '\s+')[0]

  $shortLocal  = $local.Substring(0, 7)
  $shortRemote = $remote.Substring(0, 7)
  Write-Log ("CHECK local=$shortLocal remote=$shortRemote")

  if ($local -eq $remote) {
    Write-Log ('NO CHANGE ' + $shortLocal)
    exit 0
  }

  Write-Log ('NEW COMMIT ' + $shortLocal + ' -> ' + $shortRemote)

  # 1. 更新仓库到远端
  $pull = (& $git -C $repo pull --ff-only 2>&1)
  if ($LASTEXITCODE -ne 0) {
    Write-Log ('PULL FAILED ' + ($pull -join ' | '))
    exit 1
  }
  $head = [string](& $git -C $repo rev-parse HEAD).Trim()
  if ($head -ne $remote) { Write-Log ('HEAD MISMATCH after pull ' + $head); exit 1 }
  Write-Log 'PULL ok'

  # 2. 同步代码：只覆盖运行代码，逐文件复制，绝不删除运行态文件
  #    py 全部；public 仅 html/js/css。hero.mp4 / *.jpg / earth.gif / data / start.bat 均不碰。
  $srcPy = Join-Path $repo 'selfhosted'
  Get-ChildItem -Path $srcPy -Filter '*.py' -File | ForEach-Object {
    Copy-Item $_.FullName (Join-Path $run $_.Name) -Force
    Write-Log ('SYNC py ' + $_.Name)
  }
  $srcWeb = Join-Path $repo 'selfhosted\public'
  $dstWeb = Join-Path $run 'public'
  Get-ChildItem -Path $srcWeb -File | Where-Object { $_.Extension -in '.html', '.js', '.css' } | ForEach-Object {
    Copy-Item $_.FullName (Join-Path $dstWeb $_.Name) -Force
    Write-Log ('SYNC web ' + $_.Name)
  }

  # 3. 重启服务并确认端口
  Stop-ScheduledTask -TaskName 'cs-bot' -ErrorAction SilentlyContinue
  Start-Sleep -Seconds 2
  Start-ScheduledTask -TaskName 'cs-bot'
  Start-Sleep -Seconds 3
  $listen = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
  if ($listen) { Write-Log 'SERVICE OK' } else { Write-Log 'SERVICE FAILED - check err.log' }

  Write-Log ('UPDATE DONE ' + $head.Substring(0, 7))
}
catch {
  Write-Log ('ERROR ' + $_.Exception.Message)
}
