# =====================================================================
#  一键装 Dify 本地环境（WSL2 + Docker Desktop + Dify + 端口改 8080）
#  用法（必须【以管理员身份】运行 PowerShell）：
#     powershell -ExecutionPolicy Bypass -File .\一键装Dify.ps1
#  分阶段执行（出问题好定位）：
#     -Phase check    只体检，不改动
#     -Phase wsl      启用 WSL2（需重启）
#     -Phase docker   装 Docker Desktop（重启后跑这个）
#     -Phase dify     拉 Dify 并启动（普通权限即可）
# =====================================================================

param(
    [ValidateSet('check', 'wsl', 'docker', 'dify', 'all')]
    [string]$Phase = 'all',
    [string]$InstallDir = 'D:\projects',
    [int]$NginxPort = 8080
)

$ErrorActionPreference = 'Continue'
$OutputEncoding = New-Object System.Text.UTF8Encoding($false)
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }

$utf8 = New-Object System.Text.UTF8Encoding($false)

function Say($msg, $color = 'Cyan') { Write-Host $msg -ForegroundColor $color }
function Ok($msg) { Write-Host "  [OK]   $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "  [注意] $msg" -ForegroundColor Yellow }
function Bad($msg) { Write-Host "  [缺]   $msg" -ForegroundColor Red }

# 执行外部命令并吞掉 stderr 噪音，返回 @(输出, 退出码)
function Native($exe, [string[]]$argv) {
    $out = & $exe @argv 2>&1 | Out-String
    return @($out, $LASTEXITCODE)
}

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $p = New-Object Security.Principal.WindowsPrincipal($id)
    return $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Have($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

function Test-Port($port) {
    try { return (Test-NetConnection -ComputerName 127.0.0.1 -Port $port -InformationLevel Quiet -WarningAction SilentlyContinue) }
    catch { return $false }
}

function DockerReady {
    if (-not (Have docker)) { return $false }
    $r = Native 'docker' @('info', '--format', '{{.ServerVersion}}')
    return ($r[1] -eq 0 -and $r[0].Trim().Length -gt 0)
}

# ---------------------------------------------------------------------
function Step-Check {
    Say "`n=== 体检 ===" 'Cyan'
    if (Test-Admin) { Ok "管理员权限：是" } else { Warn "管理员权限：否（装 WSL/Docker 需要提权）" }

    $osVer = [Environment]::OSVersion.Version
    Say " 系统：Windows build $($osVer.Build)（Docker Desktop 需 19044+）"

    if (Have wsl) {
        $r = Native 'wsl' @('--status')
        if ($r[1] -eq 0) { Ok "WSL 已启用" } else { Bad "WSL 未启用 → 跑 -Phase wsl" }
    }
    else { Bad "没有 wsl 命令 → 系统版本过低，或需手动开启" }

    if (Have docker) {
        $r = Native 'docker' @('--version')
        if ($r[1] -eq 0) { Ok ($r[0].Trim()) } else { Warn "docker 命令在但不可用" }
        if (DockerReady) { Ok "Docker 引擎运行中" } else { Warn "Docker 引擎未运行（打开 Docker Desktop）" }
    }
    else { Bad "Docker 未安装 → 跑 -Phase docker" }

    if (Have git) { Ok ((Native 'git' @('--version'))[0].Trim()) } else { Warn "Git 未装（脚本会改用 zip 下载 Dify）" }
    if (Have python) { Ok ((Native 'python' @('--version'))[0].Trim()) } else { Warn "Python 未装（Dify 不需要，但商城后端需要）" }

    Say " 端口占用：" 'Cyan'
    foreach ($p in 80, 8080, 3306) {
        if (Test-Port $p) { Warn "  $p 被占用" } else { Ok "  $p 空闲" }
    }
    Say " 磁盘剩余：" 'Cyan'
    try {
        [System.IO.DriveInfo]::GetDrives() | Where-Object { $_.IsReady -and $_.DriveType -eq 'Fixed' } |
            ForEach-Object { Say ("   {0} {1:N1} GB" -f $_.Name, ($_.AvailableFreeSpace / 1GB)) }
    }
    catch { Warn "  磁盘信息读取失败" }
}

# ---------------------------------------------------------------------
function Step-Wsl {
    if (-not (Test-Admin)) {
        Bad "启用 WSL2 必须管理员权限。请：开始菜单搜 PowerShell → 右键 → 以管理员身份运行"
        return
    }
    Say "`n=== 1/3 启用 WSL2 ===" 'Cyan'

    Say " 开启「适用于 Linux 的 Windows 子系统」..." 'Cyan'
    $r = Native 'dism.exe' @('/online', '/enable-feature', '/featurename:Microsoft-Windows-Subsystem-Linux', '/all', '/norestart')
    Say "   退出码 $($r[1])（3010 = 需要重启，正常）"

    Say " 开启「虚拟机平台」..." 'Cyan'
    $r = Native 'dism.exe' @('/online', '/enable-feature', '/featurename:VirtualMachinePlatform', '/all', '/norestart')
    Say "   退出码 $($r[1])（3010 = 需要重启，正常）"

    Say " 设置 WSL 默认版本为 2 ..." 'Cyan'
    Native 'wsl' @('--set-default-version', '2') | Out-Null

    Say " 更新 WSL 内核（可能几分钟，失败也不影响，重启后再跑一次）..." 'Cyan'
    $r = Native 'wsl' @('--update')
    if ($r[1] -eq 0) { Ok "WSL 内核已更新" } else { Warn "wsl --update 返回 $($r[1])，重启后再执行一次本阶段" }

    Ok "WSL2 功能已开启"
    Say "`n>>> 现在必须重启电脑 <<<" 'Red'
    Say "重启后，用【管理员】PowerShell 执行：" 'Yellow'
    Say "    .\一键装Dify.ps1 -Phase docker" 'White'
}

# ---------------------------------------------------------------------
function Step-Docker {
    if (-not (Test-Admin)) { Bad "安装 Docker Desktop 必须管理员权限"; return }
    Say "`n=== 2/3 安装 Docker Desktop ===" 'Cyan'

    if (DockerReady) {
        Ok "Docker 引擎已在运行，跳过安装"
    }
    else {
        if (-not (Have docker)) {
            $dir = Join-Path $InstallDir '_installers'
            New-Item -ItemType Directory -Force -Path $dir | Out-Null
            $exe = Join-Path $dir 'DockerDesktopInstaller.exe'

            if (-not (Test-Path $exe)) {
                $url = 'https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe'
                Say " 下载 Docker Desktop（约 600 MB；慢的话手动下载放到 $exe）..." 'Cyan'
                if (Have curl.exe) { & curl.exe -L --retry 3 --retry-delay 5 -o $exe $url }
                else { (New-Object System.Net.WebClient).DownloadFile($url, $exe) }
            }
            if (-not (Test-Path $exe)) {
                Bad "下载失败。请手动下载 https://www.docker.com/products/docker-desktop/ 存为 $exe 后重跑"
                return
            }

            Say " 静默安装（3~8 分钟，别关窗口）..." 'Cyan'
            $p = Start-Process -FilePath $exe -ArgumentList 'install', '--quiet', '--accept-license', '--backend=wsl-2' -Wait -PassThru
            if ($p.ExitCode -ne 0) {
                Warn "安装器退出码 $($p.ExitCode)。若提示需要重启，先重启再跑 -Phase docker"
            }
        }

        $wslcfg = Join-Path $env:USERPROFILE '.wslconfig'
        if (-not (Test-Path $wslcfg)) {
            [System.IO.File]::WriteAllText($wslcfg, "[wsl2]`r`nmemory=8GB`r`nprocessors=8`r`nswap=2GB`r`n", $utf8)
            Ok "已写 $wslcfg（WSL 限 8GB 内存）"
        }

        $dd = 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
        if (Test-Path $dd) { Start-Process $dd | Out-Null } else { Warn "找不到 Docker Desktop.exe，请手动启动一次" }
    }

    Say " 等待 Docker 引擎就绪（最长 5 分钟）..." 'Cyan'
    $ready = $false
    for ($i = 1; $i -le 60; $i++) {
        if (DockerReady) { $ready = $true; break }
        Start-Sleep -Seconds 5
        Write-Host "." -NoNewline
    }
    Write-Host ""
    if (-not $ready) {
        Bad "Docker 引擎没起来。手动打开 Docker Desktop，接受协议、等鲸鱼图标变绿后重跑本阶段"
        return
    }
    Ok "Docker 引擎就绪"
    Say "`n下一步（管理员或普通权限都行）：.\一键装Dify.ps1 -Phase dify" 'Yellow'
}

# ---------------------------------------------------------------------
function Step-Dify {
    Say "`n=== 3/3 部署 Dify ===" 'Cyan'
    if (-not (DockerReady)) { Bad "Docker 引擎没运行，先启动 Docker Desktop，再跑 -Phase docker 检查"; return }

    $root = Join-Path $InstallDir 'dify'
    if (-not (Test-Path $root)) {
        New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
        if (Have git) {
            Say " git clone Dify（浅克隆，约 30 MB）..." 'Cyan'
            Push-Location $InstallDir
            & git clone --depth 1 https://github.com/langgenius/dify.git
            Pop-Location
        }
        else {
            $zip = Join-Path $InstallDir 'dify.zip'
            Say " 下载 Dify 源码包（约 30 MB）..." 'Cyan'
            & curl.exe -L --retry 3 -o $zip 'https://github.com/langgenius/dify/archive/refs/heads/main.zip'
            Expand-Archive -Path $zip -DestinationPath $InstallDir -Force
            if (Test-Path (Join-Path $InstallDir 'dify-main')) { Rename-Item (Join-Path $InstallDir 'dify-main') 'dify' }
        }
    }
    if (-not (Test-Path $root)) { Bad "Dify 源码没就绪，请手动 clone 到 $root"; return }
    Ok "源码目录：$root"

    $dockerDir = Join-Path $root 'docker'
    $envFile = Join-Path $dockerDir '.env'
    if (-not (Test-Path $envFile)) { Copy-Item (Join-Path $dockerDir '.env.example') $envFile; Ok "生成 .env" }

    $conf = [System.IO.File]::ReadAllText($envFile, [System.Text.Encoding]::UTF8)
    $conf = [regex]::Replace($conf, '(?m)^EXPOSE_NGINX_PORT=.*$', "EXPOSE_NGINX_PORT=$NginxPort")
    $conf = [regex]::Replace($conf, '(?m)^EXPOSE_NGINX_SSL_PORT=.*$', 'EXPOSE_NGINX_SSL_PORT=8443')
    [System.IO.File]::WriteAllText($envFile, $conf, $utf8)
    Ok "端口已设为 http://localhost:$NginxPort"

    Say " 拉镜像并启动（首次 4~6 GB，10~30 分钟）..." 'Cyan'
    Push-Location $dockerDir
    & docker compose up -d
    $code = $LASTEXITCODE
    Pop-Location
    if ($code -ne 0) {
        Bad "compose 启动失败"
        Say "   * 镜像拉不动：Docker Desktop → Settings → Docker Engine 加 registry-mirrors" 'Yellow'
        Say "   * 端口冲突：本脚本加 -NginxPort 8090 重跑" 'Yellow'
        return
    }

    Say " 等待 Dify 就绪（最长 3 分钟）..." 'Cyan'
    $up = $false
    for ($i = 1; $i -le 36; $i++) {
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:$NginxPort/console/api/setup" -UseBasicParsing -TimeoutSec 5
            if ($r.StatusCode -eq 200) { $up = $true; break }
        }
        catch { }
        Start-Sleep -Seconds 5
        Write-Host "." -NoNewline
    }
    Write-Host ""

    if ($up) {
        Ok "Dify 已启动"
        Say "`n浏览器：http://localhost:$NginxPort/install  （设置管理员账号）" 'Green'
        Say "模型供应商：OpenAI-API-compatible → Base URL https://api.deepseek.com/v1 → 模型 deepseek-chat" 'Yellow'
        Say "工作流 HTTP 节点：http://host.docker.internal:8000/api/v1/ai/ask" 'Yellow'
        Start-Process "http://localhost:$NginxPort/install"
    }
    else {
        Warn "容器已起但页面未响应，再等 1~2 分钟后手动打开 http://localhost:$NginxPort"
        Say "  排查：cd $dockerDir; docker compose ps; docker compose logs --tail 100 api" 'Yellow'
    }
}

# ---------------------------------------------------------------------
switch ($Phase) {
    'check' { Step-Check }
    'wsl' { Step-Wsl }
    'docker' { Step-Docker }
    'dify' { Step-Dify }
    'all' {
        Step-Check
        Step-Wsl
        Say "`n（重启电脑后执行：.\一键装Dify.ps1 -Phase docker）" 'Yellow'
    }
}
