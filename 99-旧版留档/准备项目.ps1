# 一键准备项目骨架
# 用法：把本文件和 4 个 md 放在同一目录，右键"使用 PowerShell 运行"，或：
#   powershell -ExecutionPolicy Bypass -File .\准备项目.ps1 -Target "D:\projects\mall-ai"

param(
    [string]$Target = "D:\projects\mall-ai"
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Write-Utf8($path, $content) {
    $dir = Split-Path -Parent $path
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    [System.IO.File]::WriteAllText($path, $content, $utf8)
}

Write-Host "==> 目标目录：$Target" -ForegroundColor Cyan

# ---------- 1. 环境检查 ----------
Write-Host "`n[1/4] 检查开发环境" -ForegroundColor Yellow
$report = @()

$py = Get-Command python -ErrorAction SilentlyContinue
if ($py) { $report += "  [OK]   Python: $((& python --version) 2>&1)" }
else { $report += "  [缺]   Python 未安装 —— 装 3.11：https://www.python.org/downloads/ （勾选 Add python.exe to PATH）" }

$node = Get-Command node -ErrorAction SilentlyContinue
if ($node) { $report += "  [OK]   Node: $((& node --version) 2>&1)" }
else { $report += "  [缺]   Node 未安装 —— 装 LTS：https://nodejs.org/zh-cn" }

$git = Get-Command git -ErrorAction SilentlyContinue
if ($git) { $report += "  [OK]   Git: $((& git --version) 2>&1)" }
else { $report += "  [可选] Git 未安装 —— 建议装：https://npmmirror.com/mirrors/git-for-windows/" }

$mysql = Get-Command mysql -ErrorAction SilentlyContinue
if ($mysql) { $report += "  [OK]   MySQL 客户端: $($mysql.Source)" }
else { $report += "  [缺]   找不到 mysql 命令 —— 用 phpstudy 自带的即可，或把 bin 目录加进 PATH" }

$port = Test-NetConnection -ComputerName 127.0.0.1 -Port 3306 -InformationLevel Quiet -WarningAction SilentlyContinue
if ($port) { $report += "  [OK]   MySQL 3306 端口在监听（服务已启动）" }
else { $report += "  [注意] 3306 未监听 —— 打开 phpstudy，点 MySQL 的【启动】" }

$report | ForEach-Object { Write-Host $_ }

# ---------- 2. 建目录 ----------
Write-Host "`n[2/4] 创建目录结构" -ForegroundColor Yellow
$dirs = @(
    "$Target\backend\app\core", "$Target\backend\app\models", "$Target\backend\app\schemas",
    "$Target\backend\app\api\v1", "$Target\backend\app\services", "$Target\backend\app\ai",
    "$Target\backend\app\db", "$Target\backend\alembic", "$Target\backend\scripts",
    "$Target\backend\tests", "$Target\frontend\src", "$Target\dify\kb-docs",
    "$Target\dify\eval", "$Target\docs\prompts", "$Target\docs\tests"
)
foreach ($d in $dirs) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
    Write-Host "  + $d"
}

# ---------- 3. 复制提示词 ----------
Write-Host "`n[3/4] 复制提示词到 docs\prompts" -ForegroundColor Yellow
$mds = Get-ChildItem -Path $here -Filter "*.md" | Where-Object { $_.Name -match "^\d{2}-" }
if ($mds.Count -eq 0) {
    Write-Host "  [警告] 同目录下没找到 00-/01-/02-/03- 开头的 md 文件，跳过复制" -ForegroundColor Red
} else {
    foreach ($m in $mds) {
        Copy-Item $m.FullName -Destination "$Target\docs\prompts\" -Force
        Write-Host "  + $($m.Name)"
    }
}

# ---------- 4. 生成配置与说明 ----------
Write-Host "`n[4/4] 生成 .env.example 与 README" -ForegroundColor Yellow

$envExample = @'
# ==== 数据库（phpstudy 自带 MySQL 8.0.12）====
DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=mall
DB_USER=root
DB_PASSWORD=root
# 只读账号（S1 建库时创建，供 NL2SQL 使用）
DB_RO_USER=mall_ro
DB_RO_PASSWORD=mall_ro_2026

# ==== 应用 ====
APP_ENV=dev
APP_PORT=8000
SECRET_KEY=please-change-me
TIMEZONE=Asia/Shanghai

# ==== 大模型（OpenAI 兼容接口，DeepSeek 示例）====
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=sk-你的key
LLM_MODEL=deepseek-chat

# ==== Dify ====
DIFY_BASE_URL=
DIFY_API_KEY=

# ==== 前端 ====
VITE_API_BASE=http://127.0.0.1:8000
'@
Write-Utf8 "$Target\.env.example" $envExample
Write-Host "  + .env.example"

$readme = @'
# mall-ai ｜ 商城数据底座 + 数智通（Dify 电商智能分析）

## 先读这三份
- `docs/prompts/00-主提示词（整段粘贴）.md`  —— 整段粘给 AI，让它先做 S0
- `docs/prompts/01-分阶段实施提示词.md`      —— 每个阶段的续跑提示词与验收标准
- `docs/prompts/02-契约与Dify编排.md`        —— 表结构 / 指标口径 / 接口 / 工作流
- `docs/prompts/03-实现流程与功能说明（交接版）.md` —— 全局地图，卡住时回来看

## 环境事实（告诉 AI，别让它按 Docker 写）
- Windows + 本机 MySQL 8.0.12（phpstudy），无 Docker
- Node 已装，Python 用 venv，数据库排序规则 utf8mb4_general_ci（8.0.12 不支持 0900_ai_ci）
- 部署阶段用 PowerShell 一键脚本代替 docker compose

## 每个阶段的固定动作
1. 复制对应阶段的提示词块给 AI
2. 先看它给的 3~8 行计划，确认后再让它写代码
3. 跑该阶段的验收命令（见 01 文件里每块的"验证"）
4. 过了再进下一阶段；没过用 01 文件末尾的"纠偏话术"

## 启动顺序（S1 完成后才有意义）
```
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
alembic upgrade head
uvicorn app.main:app --reload
```
'@
Write-Utf8 "$Target\README.md" $readme
Write-Host "  + README.md"

Write-Host "`n完成。下一步：" -ForegroundColor Green
Write-Host "  1) 打开 phpstudy 启动 MySQL，确认 3306 监听"
Write-Host "  2) 用 AI 编辑器打开 $Target"
Write-Host "  3) 把 docs\prompts\00 整段粘给 AI，只说：先做 S0"
