# 本地连云端数据库：SSH 隧道（不把 3306 暴露到公网）

param(
    [string]$ServerIp = "<YOUR_SERVER_IP>",
    [string]$User = "root",
    [int]$LocalPort = 13306
)

Write-Host ""
Write-Host "隧道已开：127.0.0.1:$LocalPort  →  ${ServerIp}:3306" -ForegroundColor Cyan
Write-Host "（这个窗口要一直开着，Ctrl+C 关闭隧道）" -ForegroundColor Yellow
Write-Host ""
Write-Host "用 Navicat / DBeaver 连：" -ForegroundColor Gray
Write-Host "  主机 127.0.0.1   端口 $LocalPort" -ForegroundColor Gray
Write-Host "  用户 mall_ro     密码 CHANGE_ME_RO_PASSWORD   库 mall" -ForegroundColor Gray
Write-Host ""

ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL -L "${LocalPort}:127.0.0.1:3306" "${User}@${ServerIp}" -N
