# 01 · 云服务器与 Dify 部署

> 目标：一台能公网访问的 2C4G 服务器，跑起 Dify（8080），配好 DeepSeek 和硅基流动（embedding）。

---

## 1. 买服务器

| 项 | 选择 |
|---|---|
| 云厂商 | 阿里云轻量应用服务器 |
| 规格 | 2 vCPU / 4GB / 50GB |
| 系统 | Ubuntu 24.04 LTS |
| 地域 | 上海 |

**安全组放行端口**：`22`、`80`、`443`、`ICMP`、`8080/8081`。

> ⚠️ 该控制台要求起始端口 < 结束端口，填 `8080/8081`，不能填 `8080/8080`（会报 InvalidPortValueNotSupported）。

---

## 2. SSH 登录

```powershell
ssh root@<你的公网IP>
```

---

## 3. 初始化（对应 `03-服务器部署\要上传的文件\setup-cloud.sh`）

```bash
# 换阿里云源（国内快）
sed -i 's|archive.ubuntu.com|mirrors.aliyun.com|g' /etc/apt/sources.list
apt-get update && apt-get upgrade -y
apt-get install -y curl git vim unzip

# 2G swap（2C4G 跑 Dify 必加）
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
sysctl -w vm.swappiness=60

# Docker（阿里云 docker-ce 源，别用官网脚本）
curl -fsSL https://mirrors.aliyun.com/docker-ce/linux/ubuntu/gpg | gpg --dearmor -o /usr/share/keyrings/docker-archive-keyring.gpg
echo "deb [arch=amd64 signed-by=/usr/share/keyrings/docker-archive-keyring.gpg] https://mirrors.aliyun.com/docker-ce/linux/ubuntu $(lsb_release -cs) stable" > /etc/apt/sources.list.d/docker.list
apt-get update && apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
```

## 4. 镜像加速（关键，否则所有 pull 超时）

```bash
mkdir -p /etc/docker
cat > /etc/docker/daemon.json <<'EOF'
{ "registry-mirrors": ["https://docker.m.daocloud.io", "https://docker.1ms.run"] }
EOF
systemctl restart docker
docker info | grep -A2 "Registry Mirrors"
```

## 5. 部署 Dify

```bash
cd /opt && git clone https://github.com/langgenius/dify.git
cd dify/docker && cp .env.example .env

# 关键：改端口。80 需要 ICP 备案，公网打不开
sed -i 's/^EXPOSE_NGINX_PORT=.*/EXPOSE_NGINX_PORT=8080/' .env

docker compose up -d
```

**等 2~3 分钟**，然后立即停掉非核心容器（2C4G 必做）：

```bash
docker compose stop worker_beat agent_backend local_sandbox ssrf_proxy agent_ssrf_proxy api_websocket
```

**容器保命清单**：

| 容器 | 能不能停 |
|---|---|
| `api / web / nginx / db_postgres / redis` | ❌ 核心 |
| `worker` | ❌ 文档索引靠它 |
| `plugin_daemon` | ❌ 知识库、模型供应商都依赖 |
| `weaviate` | ⚠️ 向量库（高质量索引要用） |
| 其余 | ✅ 可停 |

## 6. 特殊镜像：weaviate（不在 Docker Hub）

```bash
docker pull docker.m.daocloud.io/semitechnologies/weaviate:1.39.13
docker tag docker.m.daocloud.io/semitechnologies/weaviate:1.39.13 cr.weaviate.io/semitechnologies/weaviate:1.39.13
```

## 7. 验证 Dify

浏览器打开 `http://<公网IP>:8080`，首次进入创建管理员账号。

---

## 8. 配模型（Dify 控制台）

**① DeepSeek（对话模型）**

集成 → 模型供应商 → DeepSeek → 填 API Key → 模型选 `deepseek-chat`。

**② 硅基流动（embedding + rerank，RAG 必需）**

1. 注册 `https://cloud.siliconflow.cn`，实名后创建 API Key
2. 集成 → 模型供应商 → 硅基流动 / SiliconFlow → 填 Key
3. 确认能看到两类模型：
   - Embedding：`BAAI/bge-m3`
   - Rerank：`BAAI/bge-reranker-v2-m3`

---

## 验收

| 检查 | 命令/操作 | 期望 |
|---|---|---|
| Dify 可访问 | 浏览器 :8080 | 登录页 |
| 容器状态 | `cd /opt/dify/docker && docker compose ps` | api/web 等核心 Up |
| 内存 | `free -h` | available ≥ 500M |
| 模型可用 | 集成页 | DeepSeek + bge-m3 都在 |

---

> 下一步：[02-数据库与真实数据](02-数据库与真实数据.md)
