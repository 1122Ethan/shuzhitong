# Linux 开发环境手册（Windows 开发者版）

> **文档信息**
>
> | 项 | 内容 |
> |---|---|
> | 适用对象 | 在 Windows 上做 Linux 开发、部署服务的人 |
> | 解决问题 | 分清 WSL / 虚拟机 / 云主机，知道 Ubuntu 版本怎么选，能排掉 90% 的环境故障 |
> | 关联项目 | 数智通（商城数据底座 + Dify 电商智能分析） |
> | 维护方式 | 环境一变就更新「故障速查」一节 |
>
> 导入飞书：飞书云文档 → 新建 → 导入文档 → 选本 Markdown 文件。

---

## 一、先分清三层，不然一定乱

同一个"Linux"背后其实是三层东西，混在一起才会觉得概念打架：

1. **第一层：Linux 跑在哪**
   - WSL2（Windows 自带）
   - VMware / VirtualBox（桌面虚拟机）
   - 云主机 / 物理服务器

2. **第二层：跑的是哪个 Linux**
   - Ubuntu 22.04 LTS / 24.04 LTS
   - Debian、CentOS Stream、Alpine 等发行版
   - 同一个 Ubuntu 还分 desktop 版和 server 版

3. **第三层：在上面装什么**
   - Docker、MySQL、Python、nginx
   - 以及更上层的框架：ROS2、K8s、Dify

**判断方法**：问自己"我在选什么？"

- 选"怎么跑 Linux" → 第一层
- 选"装哪个 Linux" → 第二层
- 选"装什么软件" → 第三层

---

## 二、WSL2 和 VMware 到底差在哪

| 维度 | WSL2 | VMware Workstation |
|---|---|---|
| 本质 | 微软做的轻量虚拟机 + 深度集成层，跑真 Linux 内核 | 完整虚拟机，模拟一台 PC（BIOS、磁盘、网卡全虚拟） |
| 安装 Linux | 一条命令，2 分钟 | 要 ISO，装系统 20 分钟 |
| 启动 | 秒级 | 30 秒~1 分钟 |
| 内存 | 动态占用，用完还给 Windows | 固定分配，关了才释放 |
| 访问 Windows 文件 | 直接 `/mnt/d/...`，复制粘贴无缝 | 共享文件夹，要装 VMware Tools |
| 网络 | 与 Windows 共享，`localhost` 基本互通 | 独立虚拟网卡，要配 NAT 或桥接 |
| 图形界面 | 有（WSLg），偏轻 | 完整桌面 |
| 快照回滚 | 弱（靠导出 tar） | 强，随时拍快照 |
| 适合 | 日常开发、跑 Docker、写代码 | 装多个系统、做隔离实验、接硬件 |

**一句话**：WSL 是"在家里隔一个房间"，VMware 是"在院子里另盖一栋房"。前者方便，后者隔离彻底。

---

## 三、Ubuntu 版本怎么选

### 版本号怎么读

`Ubuntu 24.04 LTS` 拆成三段：

| 段 | 含义 |
|---|---|
| Ubuntu | 发行版名字 |
| 24.04 | 2024 年 4 月发布 |
| LTS | Long Term Support，长期支持：标准支持 5 年，安全更新持续给 |

### 两个主流版本

| 版本 | 代号 | 发布时间 | 标准支持到 | 配套 ROS2 | 建议 |
|---|---|---|---|---|---|
| Ubuntu 22.04 | Jammy | 2022-04 | 2027-04 | Humble | 保守选它，教程最多 |
| Ubuntu 24.04 | Noble | 2024-04 | 2029-04 | Jazzy | 新项目选它，支持更久 |

### 为什么服务器都用 LTS

- 非 LTS 版本只支持 9 个月，升级频繁
- LTS 的软件版本稳定，Docker、MySQL、Python 都经过验证
- 企业采购和云厂商镜像默认都是 LTS

### 常见误区

- ❌ "版本越新越好" → 新版本可能缺驱动、缺教程
- ❌ "desktop 和 server 是两个系统" → 是同一个系统，只是预装软件不同
- ✅ 正确做法：**服务器一律 LTS，桌面版用于需要图形排查的场合**

---

## 四、WSL2 上手（30 分钟）

### 4.1 安装

管理员 PowerShell：

```powershell
wsl --install                  # 默认装 Ubuntu
wsl --install -d Ubuntu-24.04  # 指定版本
wsl --update                   # 更新内核（国内常失败，可用 --web-download）
```

装完必须重启一次。

### 4.2 常用管理命令

```powershell
wsl --list --verbose      # 看已装发行版和状态
wsl --status              # 看默认版本
wsl --shutdown            # 关掉所有 WSL 实例
wsl --export Ubuntu-24.04 D:\backup\ubuntu.tar    # 备份
wsl --import MyUbuntu D:\wsl\myubuntu D:\backup\ubuntu.tar  # 还原
```

### 4.3 文件互访

| 方向 | 路径 |
|---|---|
| WSL 访问 Windows | `/mnt/c/...`、`/mnt/d/...` |
| Windows 访问 WSL | 资源管理器输入 `\\wsl$\Ubuntu-24.04` |
| 建议 | **代码放 Linux 侧**（`~/code`），性能好；只在需要共享时用 `/mnt/d` |

### 4.4 开启 systemd（要用 Docker、MySQL 服务时需要）

新建或编辑 `/etc/wsl.conf`：

```ini
[boot]
systemd=true
```

然后 `wsl --shutdown` 再进。

### 4.5 限制内存（避免吃满 Windows）

`C:\Users\<用户名>\.wslconfig`：

```ini
[wsl2]
memory=8GB
processors=8
swap=2GB
```

---

## 五、Linux 必会命令（按任务记，不按字母记）

### 5.1 找东西

```bash
pwd                       # 当前目录
ls -lh                    # 列表，带大小
cd /opt && ls             # 进目录
find . -name "*.py"       # 按名字找
grep -rn "关键词" .        # 按内容找
df -h                     # 磁盘还剩多少
du -sh *                  # 当前目录谁占空间
```

### 5.2 看进程与服务

```bash
ps aux | grep uvicorn     # 看进程
top                       # 实时资源
systemctl status docker   # 服务状态
systemctl restart docker  # 重启服务
journalctl -u docker -n 100 --no-pager   # 看服务日志最后 100 行
```

### 5.3 网络

```bash
ip a                      # 看 IP
ss -lntp                  # 看监听端口
curl -I http://127.0.0.1:8000/healthz   # 测接口
ping -c 4 baidu.com       # 测连通
```

### 5.4 权限

```bash
chmod +x run.sh           # 加执行权限
chmod 600 .env            # 只有自己能读写
chown -R $USER:$USER /opt/mall-ai
sudo -i                   # 切 root（谨慎）
```

### 5.5 包管理

```bash
sudo apt update           # 更新索引
sudo apt install -y git   # 装包
apt list --installed | grep docker
sudo apt remove --purge 包名
```

### 5.6 装 Python 环境

```bash
sudo apt install -y python3 python3-venv python3-pip
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

---

## 六、换源：国内必做的一步

### Ubuntu 22.04（`/etc/apt/sources.list`）

```bash
sudo cp /etc/apt/sources.list /etc/apt/sources.list.bak
sudo sed -i 's@//.*archive.ubuntu.com@//mirrors.tuna.tsinghua.edu.cn@g' /etc/apt/sources.list
sudo sed -i 's@//.*security.ubuntu.com@//mirrors.tuna.tsinghua.edu.cn@g' /etc/apt/sources.list
sudo apt update
```

### Ubuntu 24.04（deb822 格式，`/etc/apt/sources.list.d/ubuntu.sources`）

```bash
sudo cp /etc/apt/sources.list.d/ubuntu.sources /etc/apt/sources.list.d/ubuntu.sources.bak
sudo sed -i 's@//.*archive.ubuntu.com@//mirrors.tuna.tsinghua.edu.cn@g' /etc/apt/sources.list.d/ubuntu.sources
sudo sed -i 's@//.*security.ubuntu.com@//mirrors.tuna.tsinghua.edu.cn@g' /etc/apt/sources.list.d/ubuntu.sources
sudo apt update
```

### pip / npm

```bash
pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple
npm config set registry https://registry.npmmirror.com
```

---

## 七、Docker 装在哪、为什么

Docker 是"第三层"的软件，需要第一层（Linux 环境）和第二层（发行版）先就位。

| 方案 | 装法 | 适合 |
|---|---|---|
| Docker Desktop | Windows 安装包，自动建 WSL 发行版 | 本机开发（注意商业授权） |
| Docker Engine（apt） | 在 Ubuntu 里 `apt install docker-ce` | 云主机、VM 里的 Ubuntu |
| 官方脚本 | `curl -fsSL https://get.docker.com \| sh` | 快速体验（国内常失败） |

**国内推荐**：用阿里云的 docker-ce 源，不依赖 docker.com：

```bash
sudo apt install -y ca-certificates curl gnupg
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://mirrors.aliyun.com/docker-ce/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://mirrors.aliyun.com/docker-ce/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" | sudo tee /etc/apt/sources.list.d/docker.list
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker $USER && newgrp docker
docker compose version
```

---

## 八、故障速查（都是真实踩过的）

| 现象 | 原因 | 解决 |
|---|---|---|
| `Could not open required defaults file`（MySQL 启动失败） | 路径含中文 | 数据目录放纯英文路径，如 `D:\qwen-ecom\mysql` |
| `无法加载文件 xxx.ps1，因为在此系统上禁止运行脚本` | PowerShell 执行策略 Restricted | `Set-ExecutionPolicy -Scope Process Bypass -Force` |
| `curl: (35) Recv failure: Connection was reset` | 目标域名被阻断（如 desktop.docker.com） | 换网络（手机热点）、用国内镜像源、或改云主机部署 |
| `指定的可执行文件不是此操作系统平台的有效应用程序` | 下载到的 exe 是错误页/半截文件 | 删掉重新下，确认文件大小对 |
| `Cannot connect to the Docker daemon` | 引擎没启动 / 用户不在 docker 组 | `systemctl start docker`；`usermod -aG docker $USER` 后重登 |
| 端口被占用 | 旧进程没退 | `ss -lntp \| grep 8080` 查 PID，`kill -9` |
| 脚本报 `bad interpreter: /bin/bash^M` | Windows 换行符 CRLF | `dos2unix script.sh` 或 `git config --global core.autocrlf input` |
| 时间差 8 小时 | 时区没设 | `sudo timedatectl set-timezone Asia/Shanghai` |
| 磁盘满（`No space left on device`） | 镜像/日志堆积 | `docker system prune -a`；配日志轮转 |
| WSL 吃满内存 | 默认不限制 | `.wslconfig` 里设 `memory=8GB` |
| `Permission denied` 写文件 | 属主不对 | `sudo chown -R $USER:$USER 目录` |
| pip/npm 极慢 | 走官方源 | 换清华 / npmmirror |

---

## 九、这套环境怎么服务本项目

数智通（Dify + MySQL + FastAPI）只需要第二层（Ubuntu）和第三层（Docker），不关心第一层是 WSL 还是云主机。

| 环节 | 环境 | 说明 |
|---|---|---|
| 写代码、跑单测 | 本地 WSL2 | 改一次跑一次，不依赖网络 |
| 部署、演示、截图 | 云主机 Ubuntu 22.04 | 有公网 IP、安全组、快照 |
| 数据库 | 两边各一份，种子固定 | 保证评测数字一致 |
| 对外访问 | `http://<公网IP>:8080` | 只开 22 和 8080 |
| 服务托管 | systemd（`uvicorn`）+ docker compose（Dify） | 重启自愈 |

**代码零改动**，只调整两处：

1. Dify 的 HTTP 节点地址：`host.docker.internal:8000` → 同机 `172.17.0.1:8000` 或公网 IP
2. 启动方式：`start.ps1` → systemd + compose

---

## 十、面试可说的三句话

1. "本地开发用 WSL2 跑 Docker，代码放 Linux 侧，性能比 `/mnt/d` 好很多。"
2. "部署在 2C4G 的 Ubuntu 22.04 上，Dify 用 compose，后端用 systemd 托管，安全组只开 22 和 8080。"
3. "踩过的坑里最难的是国内拉镜像被重置，最后改用阿里云的 docker-ce 源，绕开了 docker.com。"

---

## 附录：命令速查

| 任务 | 命令 |
|---|---|
| 看发行版 | `cat /etc/os-release` |
| 看内核 | `uname -r` |
| 看内存 | `free -h` |
| 看磁盘 | `df -h` |
| 看时区 | `timedatectl` |
| 看端口 | `ss -lntp` |
| 看服务日志 | `journalctl -u <服务名> -f` |
| 看 Docker 容器 | `docker ps -a` |
| 看容器资源 | `docker stats` |
| 进容器 | `docker exec -it <容器名> bash` |
| 清镜像 | `docker system prune -a` |
| 测接口 | `curl -i http://127.0.0.1:8000/healthz` |
| 改文件属主 | `sudo chown -R $USER:$USER <目录>` |
| 换 apt 源后刷新 | `sudo apt update` |
