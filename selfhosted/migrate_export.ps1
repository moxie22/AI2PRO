# Export the running Windows ECS deployment into a portable migration bundle.
# Run on the Windows ECS with Administrator privileges.
# Usage:
#   powershell -ExecutionPolicy Bypass -File migrate_export.ps1 -RootPassword '<mysql-root-password>'
param(
    [Parameter(Mandatory = $true)][string]$RootPassword,
    [string]$MySQLBin = 'C:\mysql-8.0.28-winx64\bin',
    [string]$RepoDir = 'C:\cs-bot-repo',
    [string]$RunDir = 'C:\cs-bot',
    [string]$OutDir = 'C:\cs-bot\migrate'
)

$ErrorActionPreference = 'Stop'
$dumpExe = Join-Path $MySQLBin 'mysqldump.exe'
if (-not (Test-Path $dumpExe)) { throw "mysqldump not found: $dumpExe" }

if (Test-Path $OutDir) { Remove-Item $OutDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $OutDir 'data') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $OutDir 'models') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $OutDir 'files') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $OutDir 'web\dist') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $OutDir 'services') | Out-Null

$env:MYSQL_PWD = $RootPassword
try {
    $sql = Join-Path $OutDir 'cs_bot.sql'
    & $dumpExe -uroot --single-transaction --routines --triggers `
        --default-character-set=utf8mb4 --databases cs_bot --result-file=$sql
    if ($LASTEXITCODE -ne 0) { throw "mysqldump failed: $LASTEXITCODE" }
    Write-Output ("DUMP  {0}  {1:N0} bytes" -f $sql, (Get-Item $sql).Length)
} finally {
    Remove-Item Env:MYSQL_PWD -ErrorAction SilentlyContinue
}

$envFile = Join-Path $RepoDir 'selfhosted\.env'
if (Test-Path $envFile) {
    Copy-Item $envFile (Join-Path $OutDir 'env.txt') -Force
    Write-Output 'ENV   env.txt (contains secrets, keep private)'
} else {
    throw "Missing .env: $envFile"
}

$pairs = @(
    @{ Src = (Join-Path $RepoDir 'selfhosted\data'); Dst = (Join-Path $OutDir 'data') },
    @{ Src = (Join-Path $RunDir 'models');            Dst = (Join-Path $OutDir 'models') },
    @{ Src = (Join-Path $RunDir 'files');             Dst = (Join-Path $OutDir 'files') },
    @{ Src = (Join-Path $RunDir 'web\dist');          Dst = (Join-Path $OutDir 'web\dist') }
)
foreach ($p in $pairs) {
    if (-not (Test-Path $p.Src)) { Write-Output ("SKIP  {0} (missing)" -f $p.Src); continue }
    Copy-Item (Join-Path $p.Src '*') $p.Dst -Recurse -Force -ErrorAction SilentlyContinue
    $m = Get-ChildItem $p.Dst -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum
    Write-Output ("COPY  {0} -> {1}  ({2} files, {3:N1} MB)" -f $p.Src, $p.Dst, $m.Count, ($m.Sum / 1MB))
}

$changelog = Join-Path $RepoDir 'selfhosted\services\changelog_data.json'
if (Test-Path $changelog) {
    Copy-Item $changelog (Join-Path $OutDir 'services\changelog_data.json') -Force
    Write-Output 'COPY  services/changelog_data.json'
}

$tar = 'C:\Windows\System32\tar.exe'
$archive = Join-Path $RunDir 'cs-bot-migrate.tar.gz'
if (Test-Path $tar) {
    & $tar -czf $archive -C $OutDir .
    if ($LASTEXITCODE -ne 0) { throw "tar failed: $LASTEXITCODE" }
    Write-Output ("BUNDLE {0}  {1:N1} MB" -f $archive, ((Get-Item $archive).Length / 1MB))
} else {
    Write-Output "BUNDLE skipped (tar.exe not found); copy $OutDir manually"
}
Write-Output 'EXPORT DONE'
