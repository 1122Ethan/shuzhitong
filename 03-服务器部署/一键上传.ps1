# 一键上传：把「要上传的文件」推到云服务器 /root

param(
    [string]$ServerIp = "<YOUR_SERVER_IP>",
    [string]$User = "root"
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$uploadDir = Join-Path $here "要上传的文件"

if (-not (Test-Path -LiteralPath $uploadDir)) {
    Write-Host "找不到目录：$uploadDir" -ForegroundColor Red
    exit 1
}

$files = Get-ChildItem -LiteralPath $uploadDir -File
if ($files.Count -eq 0) {
    Write-Host "目录里没有文件：$uploadDir" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "目标：${User}@${ServerIp}:/root/" -ForegroundColor Cyan
Write-Host "文件：$($files.Name -join ', ')" -ForegroundColor Cyan
Write-Host ""

foreach ($f in $files) {
    $kb = [math]::Round($f.Length / 1KB, 1)
    Write-Host "==> 上传 $($f.Name)（$kb KB）" -ForegroundColor Yellow
    scp -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL $f.FullName "${User}@${ServerIp}:/root/"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "上传失败：$($f.Name)。检查密码、网络、IP。" -ForegroundColor Red
        exit 1
    }
}

Write-Host ""
Write-Host "==> 校验服务器上的文件" -ForegroundColor Yellow
ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL "${User}@${ServerIp}" "ls -lh /root/setup-cloud.sh /root/01_schema.sql"

Write-Host ""
Write-Host "完成。下一步：" -ForegroundColor Green
Write-Host "  ssh ${User}@${ServerIp}" -ForegroundColor White
Write-Host "  cd /root && sed -i 's/\r`$//' setup-cloud.sh && nohup bash setup-cloud.sh > setup.log 2>&1 & tail -f setup.log" -ForegroundColor White
Write-Host ""
Write-Host "期望大小：setup-cloud.sh = 8138 字节，01_schema.sql = 13947 字节" -ForegroundColor Gray
