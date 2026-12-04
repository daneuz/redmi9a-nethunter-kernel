<#
.SYNOPSIS
  Локальная сборка ядра Kali NetHunter для Xiaomi Redmi 9A (dandelion) через WSL2.
  Все исходники компилируются внутри нативной ext4 в WSL2 (~/nh-dandelion-build),
  а готовый прошиваемый AnyKernel3 ZIP автоматически копируется в папку .\dist\ на Windows.
#>
param(
    [ValidateSet("aosp-4.19", "miui-4.9")]
    [string]$RomTarget = "aosp-4.19",

    [switch]$EnableKsu,
    [switch]$EnableRtl8812au
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$DistDir = Join-Path $ProjectRoot "dist"
New-Item -ItemType Directory -Force -Path $DistDir | Out-Null

Write-Host "=== Проверка окружения WSL2 ===" -ForegroundColor Cyan
$wslCheck = & wsl.exe -l -q 2>$null
if ($LASTEXITCODE -ne 0 -or -not $wslCheck) {
    Write-Host "[!] WSL2 с Ubuntu ещё не установлен на этом ПК." -ForegroundColor Yellow
    Write-Host "    Для установки выполни в PowerShell от имени Администратора:" -ForegroundColor Yellow
    Write-Host "      wsl --install -d Ubuntu-24.04" -ForegroundColor Green
    Write-Host "    После перезагрузки запусти этот скрипт повторно, ЛИБО собери ядро в облаке за 10 минут через GitHub Actions (см. README.md)!" -ForegroundColor Cyan
    exit 1
}

# Преобразуем Windows-путь проекта в /mnt/<drive>/...
$WinPathNormalized = $ProjectRoot -replace '\\', '/'
$WslProjectPath = (& wsl.exe wslpath -a "$WinPathNormalized").Trim()

$KsuVal = if ($EnableKsu) { "true" } else { "false" }
$RtlVal = if ($EnableRtl8812au) { "true" } else { "false" }

$BashBootstrap = @"
set -euo pipefail
echo '[WSL] Установка пакетов для кросс-компиляции ARM64...'
sudo apt-get update
sudo apt-get install -y --no-install-recommends \
  bc bison build-essential ca-certificates cpio curl \
  device-tree-compiler flex git kmod libelf-dev libncurses-dev \
  libtinfo6 libncurses6 libssl-dev lld llvm clang \
  gcc-aarch64-linux-gnu binutils-aarch64-linux-gnu \
  python3 python-is-python3 rsync xz-utils zip zlib1g-dev
if [ ! -e /usr/lib/x86_64-linux-gnu/libtinfo.so.5 ] && [ -e /usr/lib/x86_64-linux-gnu/libtinfo.so.6 ]; then
  sudo ln -s /usr/lib/x86_64-linux-gnu/libtinfo.so.6 /usr/lib/x86_64-linux-gnu/libtinfo.so.5
fi

STAGE_DIR="`$HOME/nh-dandelion-builder-src"
OUT_DIST="`$HOME/nh-dandelion-dist"
rm -rf "`$STAGE_DIR" "`$OUT_DIST"
mkdir -p "`$STAGE_DIR" "`$OUT_DIST"

rsync -a --exclude='dist/' --exclude='.git/' '$WslProjectPath/' "`$STAGE_DIR/"
sed -i 's/\r`$//' "`$STAGE_DIR"/scripts/*.sh "`$STAGE_DIR"/scripts/*.py "`$STAGE_DIR"/configs/*.fragment "`$STAGE_DIR"/anykernel3_template/anykernel.sh
chmod +x "`$STAGE_DIR"/scripts/build_nethunter_dandelion.sh "`$STAGE_DIR"/scripts/*.py

ROM_TARGET='$RomTarget' \
ENABLE_KSU='$KsuVal' \
ENABLE_RTL8812AU='$RtlVal' \
WORK_DIR="`$HOME/nh-dandelion-build" \
DIST_DIR="`$OUT_DIST" \
"`$STAGE_DIR/scripts/build_nethunter_dandelion.sh"

mkdir -p '$WslProjectPath/dist'
cp -f "`$OUT_DIST"/* '$WslProjectPath/dist/'
"@

$BashBootstrapLf = $BashBootstrap -replace "`r`n", "`n"
& wsl.exe bash -lc $BashBootstrapLf

Write-Host "`n=== Готово! Артефакты скопированы в: $DistDir ===" -ForegroundColor Green
Get-ChildItem $DistDir | Format-Table Name, Length, LastWriteTime -AutoSize
