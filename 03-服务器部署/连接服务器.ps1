# 连接服务器（交互式 SSH）

param(
    [string]$ServerIp = "<YOUR_SERVER_IP>",
    [string]$User = "root"
)

Write-Host "连接 ${User}@${ServerIp} ..." -ForegroundColor Cyan
Write-Host "常用命令：" -ForegroundColor Gray
Write-Host "  cd /opt/dify/docker && docker compose ps     # 看 Dify 容器" -ForegroundColor Gray
Write-Host "  systemctl status mall-api                    # 看后端" -ForegroundColor Gray
Write-Host "  tail -f /root/setup.log                      # 看部署日志" -ForegroundColor Gray
Write-Host ""

ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL "${User}@${ServerIp}"
