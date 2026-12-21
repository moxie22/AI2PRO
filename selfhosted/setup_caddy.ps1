# 规格 022 阶段三：安装 Caddy 为对外 8000 单入口，注册开机自启。
# 幂等：重复执行只覆盖 Caddyfile 与任务定义，不重复下载。
# 用法（服务器远程桌面管理员 PowerShell）：
#   powershell -ExecutionPolicy Bypass -File C:\cs-bot-repo\selfhosted\setup_caddy.ps1

$ErrorActionPreference = 'Stop'
$caddyDir = 'C:\cs-bot\caddy'
$webDir   = 'C:\cs-bot\web\dist'
$repo     = 'C:\cs-bot-repo\selfhosted'
$exe      = Join-Path $caddyDir 'caddy.exe'
$caddyfile = Join-Path $caddyDir 'Caddyfile'
$taskName = 'cs-caddy'

Write-Host '[1/5] 准备目录'
New-Item -ItemType Directory -Force -Path $caddyDir, $webDir | Out-Null

Write-Host '[2/5] 下载 Caddy（若不存在）'
if (-not (Test-Path $exe)) {
    # 国内网络直连 GitHub 大文件常被截断在约 9MB。用支持 Range 的镜像分段下载再拼接。
    $url = 'https://gh-proxy.com/https://github.com/caddyserver/caddy/releases/download/v2.8.4/caddy_2.8.4_windows_amd64.zip'
    $expected = 14853036
    $partSize = 5000000
    $zip = Join-Path $caddyDir 'caddy-full.zip'
    $parts = @()
    $start = 0
    while ($start -lt $expected) {
        $end = [Math]::Min($start + $partSize - 1, $expected - 1)
        $part = Join-Path $caddyDir ('part-' + $start + '.bin')
        curl.exe -sL -r "$start-$end" -o $part --connect-timeout 20 --max-time 180 $url
        if ((Get-Item $part).Length -ne ($end - $start + 1)) { throw "分段下载不完整：$part" }
        $parts += $part
        $start = $end + 1
    }
    $fs = [IO.File]::Create($zip)
    foreach ($p in $parts) { $b = [IO.File]::ReadAllBytes($p); $fs.Write($b, 0, $b.Length); Remove-Item $p -Force }
    $fs.Close()
    if ((Get-Item $zip).Length -ne $expected) { throw "拼接后大小不符：$( (Get-Item $zip).Length )" }
    Expand-Archive -Path $zip -DestinationPath $caddyDir -Force
    Remove-Item $zip -Force
}

Write-Host '[3/5] 部署 Caddyfile'
Copy-Item -Path (Join-Path $repo 'Caddyfile') -Destination $caddyfile -Force

Write-Host '[4/5] 校验配置'
& $exe validate --config $caddyfile
if ($LASTEXITCODE -ne 0) { throw 'Caddyfile 校验失败' }

Write-Host '[5/5] 注册开机自启任务'
$action = New-ScheduledTaskAction -Execute $exe `
    -Argument ('run --config "' + $caddyfile + '"') `
    -WorkingDirectory $caddyDir
$trigger = New-ScheduledTaskTrigger -AtStartup
$settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
}
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
Start-ScheduledTask -TaskName $taskName

Write-Host "Caddy 已启动，任务 $taskName 已注册开机自启。"
Write-Host "对外入口 http://<服务器公网IP>:8000 （静态 $webDir，API 反代 127.0.0.1:8100）"
