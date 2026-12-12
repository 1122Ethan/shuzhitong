#!/usr/bin/env bash
# =====================================================================
#  前端部署：解压 dist → 起 nginx 容器（8081）→ 反代 /api 到后端
#  用法：bash deploy-web.sh
# =====================================================================
set -euo pipefail

WEB_ROOT=/opt/mall-web
PKG=/root/mall-web.tar.gz
PORT=8081

log() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
ok()  { printf '  \033[1;32m[OK]\033[0m %s\n' "$*"; }
die() { printf '  \033[1;31m[失败]\033[0m %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "请用 root 运行"
[ -f "$PKG" ] || die "找不到 $PKG，请先运行 push-web.bat"

log "1/4 解压前端静态文件"
rm -rf "$WEB_ROOT" && mkdir -p "$WEB_ROOT"
tar -xzf "$PKG" -C "$WEB_ROOT"
[ -f "$WEB_ROOT/index.html" ] || die "解压后没有 index.html"
ok "静态文件已就位（$(find "$WEB_ROOT" -type f | wc -l) 个文件）"

log "2/4 写入 nginx 配置"
cat > "$WEB_ROOT/nginx.conf" <<'CONF'
server {
    listen 80;
    server_name _;
    root /usr/share/nginx/html;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }

    location /api/ {
        proxy_pass http://172.20.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_read_timeout 60s;
    }

    location /healthz {
        proxy_pass http://172.20.0.1:8000/healthz;
    }
}
CONF
ok "nginx.conf 已写入"

log "3/4 启动 nginx 容器（端口 $PORT）"
docker rm -f mall-web >/dev/null 2>&1 || true
docker run -d --name mall-web --restart always \
  -p "${PORT}:80" \
  -v "$WEB_ROOT":/usr/share/nginx/html:ro \
  -v "$WEB_ROOT/nginx.conf":/etc/nginx/conf.d/default.conf:ro \
  nginx:alpine >/dev/null
sleep 3
docker ps --filter name=mall-web --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'

log "4/4 自检"
echo -n "  页面      : "
curl -s -o /dev/null -w "%{http_code}\n" "http://127.0.0.1:${PORT}/"
echo -n "  反代后端  : "
curl -s "http://127.0.0.1:${PORT}/healthz" || echo "（后端无响应）"
echo ""
echo ""
echo "完成。浏览器访问：http://<公网IP>:${PORT}"
