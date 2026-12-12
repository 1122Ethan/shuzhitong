#!/usr/bin/env bash
# =====================================================================
#  数智通 · 云主机一键部署（Ubuntu 22.04 / 24.04）
#  用法：
#    sudo bash setup-cloud.sh
#    # 指定 Docker 镜像加速（可选，强烈建议）
#    sudo DOCKER_MIRROR=https://xxxx.mirror.aliyuncs.com bash setup-cloud.sh
#
#  做完什么：
#    换 apt 源 → 装 Docker → 拉 Dify 并启动(8080) → 装 MySQL 并建库
#    →（可选）导入 01_schema.sql →（可选）注册后端 systemd 服务
# =====================================================================
set -euo pipefail

DIFY_DIR=/opt/dify
APP_DIR=/opt/mall-ai
NGINX_PORT="${NGINX_PORT:-8080}"
MYSQL_DB="${MYSQL_DB:-mall}"
DOCKER_MIRROR="${DOCKER_MIRROR:-}"

log()  { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
ok()   { printf '  \033[1;32m[OK]\033[0m %s\n' "$*"; }
warn() { printf '  \033[1;33m[注意]\033[0m %s\n' "$*"; }
die()  { printf '  \033[1;31m[失败]\033[0m %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "请用 root 运行：sudo bash $0"

# ---------------------------------------------------------------- 0. 系统检查
log "0/7 检查系统"
. /etc/os-release
[ "${ID:-}" = "ubuntu" ] || die "只支持 Ubuntu，当前是 ${ID:-unknown}"
case "${VERSION_ID:-}" in
  22.04|24.04) ok "Ubuntu ${VERSION_ID}（${VERSION_CODENAME}）" ;;
  *) warn "未在 ${VERSION_ID} 上验证，继续但可能有差异" ;;
esac
MEM_MB=$(awk '/MemTotal/{printf "%d", $2/1024}' /proc/meminfo)
ok "内存 ${MEM_MB} MB，CPU $(nproc) 核"
[ "$MEM_MB" -lt 3800 ] && warn "内存 < 4GB，Dify 可能吃紧，建议至少 2C4G"

# ---------------------------------------------------------------- 1. 换源
log "1/7 换 apt 源（阿里云）"
cp -n /etc/apt/sources.list /etc/apt/sources.list.bak 2>/dev/null || true
if [ -f /etc/apt/sources.list.d/ubuntu.sources ]; then
  cp -n /etc/apt/sources.list.d/ubuntu.sources /etc/apt/sources.list.d/ubuntu.sources.bak 2>/dev/null || true
  sed -i 's@//.*archive.ubuntu.com@//mirrors.aliyun.com@g' /etc/apt/sources.list.d/ubuntu.sources
  sed -i 's@//.*security.ubuntu.com@//mirrors.aliyun.com@g' /etc/apt/sources.list.d/ubuntu.sources
else
  sed -i 's@//.*archive.ubuntu.com@//mirrors.aliyun.com@g' /etc/apt/sources.list
  sed -i 's@//.*security.ubuntu.com@//mirrors.aliyun.com@g' /etc/apt/sources.list
fi
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq && ok "apt 源已切换"

apt-get install -y -qq ca-certificates curl gnupg git unzip vim >/dev/null
ok "基础工具已装（git / curl / unzip / vim）"

# ---------------------------------------------------------------- 2. swap
log "2/7 检查 swap"
if [ "$(swapon --show --noheadings | wc -l)" -eq 0 ]; then
  if [ "$MEM_MB" -lt 7000 ]; then
    fallocate -l 2G /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=2048
    chmod 600 /swapfile; mkswap /swapfile >/dev/null; swapon /swapfile
    grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
    ok "已创建 2GB swap"
  else
    ok "内存充足，不需要 swap"
  fi
else
  ok "已有 swap"
fi

# ---------------------------------------------------------------- 3. Docker
log "3/7 安装 Docker（阿里云 docker-ce 源）"
if command -v docker >/dev/null 2>&1; then
  ok "Docker 已存在：$(docker --version)"
else
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://mirrors.aliyun.com/docker-ce/linux/ubuntu/gpg \
    | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  chmod a+r /etc/apt/keyrings/docker.gpg
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
https://mirrors.aliyun.com/docker-ce/linux/ubuntu ${VERSION_CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -qq
  apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-compose-plugin >/dev/null
  ok "Docker 已安装：$(docker --version)"
fi
systemctl enable --now docker >/dev/null 2>&1
ok "docker 服务已启动"

if [ -n "$DOCKER_MIRROR" ]; then
  mkdir -p /etc/docker
  cat > /etc/docker/daemon.json <<EOF
{ "registry-mirrors": ["$DOCKER_MIRROR"], "log-driver": "json-file", "log-opts": { "max-size": "50m", "max-file": "3" } }
EOF
  systemctl restart docker
  ok "已配置镜像加速 + 日志轮转：$DOCKER_MIRROR"
else
  warn "未配置镜像加速（可用 DOCKER_MIRROR=... 重跑），拉 Dify 镜像可能很慢"
fi

# ---------------------------------------------------------------- 4. Dify
log "4/7 部署 Dify"
if [ ! -d "$DIFY_DIR" ]; then
  git clone --depth 1 https://github.com/langgenius/dify.git "$DIFY_DIR" \
    || git clone --depth 1 https://gitee.com/dify_ai/dify.git "$DIFY_DIR"
fi
cd "$DIFY_DIR/docker"
[ -f .env ] || cp .env.example .env
sed -i "s/^EXPOSE_NGINX_PORT=.*/EXPOSE_NGINX_PORT=${NGINX_PORT}/" .env
sed -i 's/^EXPOSE_NGINX_SSL_PORT=.*/EXPOSE_NGINX_SSL_PORT=8443/' .env
ok "端口已设为 ${NGINX_PORT}"

log "    拉镜像并启动（首次 10~30 分钟，4~6 GB）..."
docker compose up -d
ok "容器已启动，当前状态："
docker compose ps

# ---------------------------------------------------------------- 5. MySQL
log "5/7 安装 MySQL 并建库"
if command -v mysql >/dev/null 2>&1; then
  ok "MySQL 已存在"
else
  apt-get install -y -qq mysql-server >/dev/null
  ok "MySQL 已安装：$(mysql --version | awk '{print $5}' | tr -d ',')"
fi
systemctl enable --now mysql >/dev/null 2>&1

mysql -e "CREATE DATABASE IF NOT EXISTS \`${MYSQL_DB}\` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;"
ok "数据库 ${MYSQL_DB} 已创建"

if [ -f /root/01_schema.sql ]; then
  mysql < /root/01_schema.sql
  ok "已导入 01_schema.sql"
  TABLES=$(mysql -N -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='${MYSQL_DB}' AND table_type='BASE TABLE';")
  VIEWS=$(mysql -N -e "SELECT COUNT(*) FROM information_schema.views WHERE table_schema='${MYSQL_DB}';")
  ok "当前：${TABLES} 张表 / ${VIEWS} 个视图"
else
  warn "未找到 /root/01_schema.sql，稍后上传后执行：mysql < /root/01_schema.sql"
fi

# ---------------------------------------------------------------- 6. 后端
log "6/7 检查后端项目"
if [ -f "${APP_DIR}/backend/app/main.py" ]; then
  apt-get install -y -qq python3 python3-venv python3-pip >/dev/null
  cd "${APP_DIR}/backend"
  [ -d .venv ] || python3 -m venv .venv
  ./.venv/bin/pip install -q --upgrade pip
  [ -f requirements.txt ] && ./.venv/bin/pip install -q -r requirements.txt \
    -i https://pypi.tuna.tsinghua.edu.cn/simple
  cat > /etc/systemd/system/mall-api.service <<EOF
[Unit]
Description=mall-ai FastAPI
After=network.target mysql.service

[Service]
Type=simple
User=root
WorkingDirectory=${APP_DIR}/backend
EnvironmentFile=-${APP_DIR}/backend/.env
ExecStart=${APP_DIR}/backend/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
  systemctl enable --now mall-api >/dev/null 2>&1
  ok "已注册 systemd 服务 mall-api（端口 8000）"
else
  warn "未找到 ${APP_DIR}/backend/app/main.py，跳过（后续把代码传上来再跑本脚本即可）"
fi

# ---------------------------------------------------------------- 7. 汇总
log "7/7 完成，访问信息"
PUBIP=$(curl -s --max-time 5 ifconfig.me 2>/dev/null || hostname -I | awk '{print $1}')
cat <<EOF

  Dify      : http://${PUBIP}:${NGINX_PORT}/install    ← 先设管理员账号
  FastAPI   : http://${PUBIP}:8000/docs                （若后端已部署）
  MySQL     : 127.0.0.1:3306  库 ${MYSQL_DB}  只读账号 mall_ro
  代码目录  : ${APP_DIR}
  Dify 目录 : ${DIFY_DIR}

  安全组只需放行：22（SSH）、${NGINX_PORT}（Dify）
  不要放行 3306 和 8000 到公网！

  下一步：
    1) 浏览器打开 Dify，设置管理员
    2) 模型供应商选 OpenAI-API-compatible，填 DeepSeek 的 base_url 和 key
    3) Dify 工作流的 HTTP 节点填：http://172.17.0.1:8000/api/v1/ai/ask
    4) 常用命令：
         docker compose -f ${DIFY_DIR}/docker/docker-compose.yaml ps
         systemctl status mall-api
         journalctl -u mall-api -f
EOF
