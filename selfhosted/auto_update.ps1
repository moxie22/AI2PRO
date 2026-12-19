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

function Get-Hash($path) {
  if (-not (Test-Path $path)) { return '' }
  try { return (Get-FileHash -Path $path -Algorithm SHA256).Hash } catch { return '' }
}

try {
  Write-Log 'TICK'
  if (-not (Test-Path $git))  { Write-Log 'ERROR git.exe missing'; exit 1 }
  if (-not (Test-Path $repo)) { Write-Log 'ERROR repo missing'; exit 1 }

  $local = [string](& $git -C $repo rev-parse HEAD 2>&1).Trim()
  if ($LASTEXITCODE -ne 0) { Write-Log ('ERROR rev-parse ' + $local); exit 1 }
  Write-Log ('HEAD local=' + $local.Substring(0, 7))

  # 每次先 pull 到远端最新（已是最新则为空操作，幂等）
  $pull = (& $git -C $repo pull --ff-only 2>&1)
  if ($LASTEXITCODE -ne 0) {
    Write-Log ('PULL FAILED ' + ($pull -join ' | '))
    exit 1
  }
  $head = [string](& $git -C $repo rev-parse HEAD).Trim()
  Write-Log ('HEAD now=' + $head.Substring(0, 7))

  # 以「文件内容」为准逐文件比对：仓库与运行目录不一致就覆盖。
  # 不依赖 git SHA 早退 —— 重装命令已 pull 到最新时，SHA 相同但服务目录仍是旧文件。
  # 白名单：py 全部；public 仅 html/js/css。hero.mp4 / *.jpg / earth.gif / data / start.bat 均不碰。
  $changed = $false

  $srcPy = Join-Path $repo 'selfhosted'
  foreach ($f in (Get-ChildItem -Path $srcPy -Filter '*.py' -File)) {
    $dst = Join-Path $run $f.Name
    if ((Get-Hash $f.FullName) -ne (Get-Hash $dst)) {
      Copy-Item $f.FullName $dst -Force
      $changed = $true
      Write-Log ('SYNC py ' + $f.Name)
    }
  }

  $srcWeb = Join-Path $repo 'selfhosted\public'
  $dstWeb = Join-Path $run 'public'
  foreach ($f in (Get-ChildItem -Path $srcWeb -File | Where-Object { $_.Extension -in '.html', '.js', '.css' })) {
    $dst = Join-Path $dstWeb $f.Name
    if ((Get-Hash $f.FullName) -ne (Get-Hash $dst)) {
      Copy-Item $f.FullName $dst -Force
      $changed = $true
      Write-Log ('SYNC web ' + $f.Name)
    }
  }

  # 示例数据按需放行：只同步仓库内的 *.example.json，运行态 products.json 一律不碰。
  # 运行目录可能尚无 data 子目录，先建好再按文件内容比对。
  $srcData = Join-Path $repo 'selfhosted\data'
  $dstData = Join-Path $run 'data'
  if (Test-Path $srcData) {
    if (-not (Test-Path $dstData)) { New-Item -ItemType Directory -Path $dstData -Force | Out-Null }
    foreach ($f in (Get-ChildItem -Path $srcData -File -Filter '*.example.json')) {
      $dst = Join-Path $dstData $f.Name
      if ((Get-Hash $f.FullName) -ne (Get-Hash $dst)) {
        Copy-Item $f.FullName $dst -Force
        $changed = $true
        Write-Log ('SYNC data ' + $f.Name)
      }
    }
  }

  if (-not $changed) {
    Write-Log ('NO CHANGE ' + $head.Substring(0, 7))
    exit 0
  }

  # 有文件变化才重启服务
  Write-Log 'RESTART'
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
