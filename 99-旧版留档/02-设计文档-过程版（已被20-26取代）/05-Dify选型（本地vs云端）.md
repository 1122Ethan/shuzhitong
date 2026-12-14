# Dify 选型：本地私有化 vs 云端 SaaS

> 结论先行：**本地私有化**。不只是"更符合公司"，在你这台机器上它的可行性也更高（32 核 / 31.3 GB 内存 / C 盘剩 125 GB）。
> 云端只留一个用途：**演示当天的备用录屏**，不作为主环境。

---

## 一、先把你机器的情况摆出来（实测）

| 项 | 实测值 | Dify 本地要求 | 判断 |
|---|---|---|---|
| CPU | 32 逻辑核心 | 2 核起 | 远超 |
| 内存 | 31.3 GB | 4 GB 起，8 GB 舒服 | 远超 |
| C 盘可用 | 124.8 GB | 约 15 GB（镜像 + 数据卷） | 够 |
| WSL2 | **未启用**（`wsl --install` 可装） | Docker Desktop 依赖它 | 唯一要补的一步 |
| Docker | 未安装 | 必须 | 装 Docker Desktop |
| 端口 80 | 大概率被 phpstudy 占用 | Dify 默认用 80 | 改 8080 即可 |

也就是说：**硬件不是瓶颈，你只差"启 WSL2 + 装 Docker"这两步，一次性约 1~2 小时。**

---

## 二、为什么"模拟现实公司需求"必须选本地

判断一个技术选型像不像真实公司，看三个问题：

| 检验问题 | 云端 SaaS | 本地私有化 |
|---|---|---|
| **订单/用户数据能不能出公司内网？** | 知识库、对话记录都在厂商服务器上 → 过不了合规 | 全部留在自己机器/内网 ✅ |
| **AI 服务怎么访问内部业务 API？** | 必须把 `127.0.0.1:8000` 通过 ngrok/cpolar 暴露到公网 → 安全上不可接受 | `host.docker.internal:8000` 内网直连 ✅ |
| **同事能不能一键复现这套东西？** | 依赖账号、额度、网络 | `docker compose up -d` + DSL 文件 ✅ |

电商公司接 Dify 做数据分析，标准姿势就是**私有化部署 + 数据不出域 + 模型走统一出口**。你答辩时说"我们私有化部署，知识库和业务库都在内网，只有问句和 schema 发到模型 API"，这就是企业级答案；说"我用的 cloud.dify.ai"，评委第一反应是"那客户数据不是给第三方了？"。

还有两个很现实的问题：

1. **免费额度会卡住演示**：云端免费版的对话条数、知识库容量有限，30 条评测 + 反复排练很容易撞上限，现场演示到一半提示"额度不足"是最难看的翻车。
2. **内网穿透本身就是减分项**：企业里没人会把内部 API 挂到公网隧道上。这个方案在 POC 阶段能跑，但一旦被问"你们生产怎么接的"，就答不上来。

---

## 三、可行性对比（不是好坏，是代价）

| 维度 | 云端 SaaS（cloud.dify.ai） | 本地私有化（docker compose） |
|---|---|---|
| 首次跑通 | 20 分钟 | 1.5~3 小时（含装 WSL2/Docker、拉镜像） |
| 机器要求 | 无 | WSL2 + 8 GB 内存 + 15 GB 磁盘 |
| 额度 | 免费版受限 | 无上限 |
| 调本机后端 | 需公网隧道（减分） | 内网直连 `host.docker.internal` |
| 数据合规 | 出域 | 不出内网 |
| 演示说服力 | "我试了下" | "我能交付一套部署包" |
| 故障点 | 网络、额度、隧道掉线 | Docker/WSL、端口冲突、镜像拉取慢 |
| 可迁移 | 难（应用在别人云上） | 简单（备份 `volumes/` 即搬家） |

**结论**：论"最快看到效果"是云端；论"这次项目的目标（模拟公司）"是本地。你时间够（5 天计划里 S9 只占半天），硬件够，没有任何理由选云端。

---

## 四、本地部署 Runbook（照着敲）

### 1. 启用 WSL2（管理员 PowerShell，重启一次）

```powershell
wsl --install
# 重启后验证
wsl -l -v          # 应看到 Ubuntu，VERSION = 2
```

### 2. 装 Docker Desktop

- 下载：<https://www.docker.com/products/docker-desktop/>（国内慢就用阿里云镜像站搜 "Docker Desktop"）
- 安装时勾选 **Use WSL 2 based engine**
- 启动后：Settings → Resources → WSL Integration → 打开 Ubuntu
- 验证：`docker --version`、`docker compose version`

### 3. （可选）给 WSL 限个内存，别让它吃满

新建 `C:\Users\Lenovo\.wslconfig`：

```ini
[wsl2]
memory=8GB
processors=8
swap=2GB
```

> 31 GB 内存其实不限也行，但限一下能保证你同时开 IDEA/浏览器时不卡。

### 4. 拉 Dify 代码

```powershell
cd D:\projects
git clone https://github.com/langgenius/dify.git
# 国内慢的话：git clone https://gitee.com/dify_ai/dify.git（镜像可能滞后几个版本）
cd dify\docker
copy .env.example .env
```

### 5. 改端口（**关键一步，否则起不来**）

phpstudy 的 nginx/apache 大概率占着 80。编辑 `dify\docker\.env`：

```ini
EXPOSE_NGINX_PORT=8080
EXPOSE_NGINX_SSL_PORT=8443
```

### 6. 起服务（首次拉镜像 4~6 GB，耐心）

```powershell
docker compose up -d
docker compose ps          # 等所有容器 healthy
```

镜像慢就在 Docker Desktop → Settings → Docker Engine 加加速器：

```json
{ "registry-mirrors": ["https://<你的ID>.mirror.aliyuncs.com"] }
```

### 7. 初始化

浏览器打开 <http://localhost:8080/install> → 设管理员邮箱和密码 → 登录。

### 8. 配模型（企业里这一步应指向"内部网关"）

设置 → 模型供应商 → **OpenAI-API-compatible**：

- Base URL：`https://api.deepseek.com/v1`（真实公司会填内部网关地址，比如 `https://llm-gateway.corp/v1`）
- 模型名：`deepseek-chat`

> 想演示"全离线、数据零出域"，就在宿主机跑 Ollama（`ollama run qwen2.5:7b`），Dify 里填 `http://host.docker.internal:11434/v1`。代价是 NL2SQL 准确率会掉，建议只作为"可选能力"讲，不作为主演示。

### 9. 接你的后端

HTTP 请求节点 URL 填：

```
http://host.docker.internal:8000/api/v1/ai/ask
```

`host.docker.internal` 是 Docker Desktop 提供的"宿主机别名"，容器里访问它就等于访问你的 `127.0.0.1`。**不要填 127.0.0.1**，那指的是容器自己。

### 10. 知识库 + 工作流

- 知识库：上传 `dify/kb-docs/` 的 5 篇 md，分段 500 / 重叠 50，检索用混合检索 + 重排
- 工作流：导入 `dify/workflow-数智通.yml`，检查节点变量名是否对得上
- 验收：同一句问句，Dify 里和本地 `curl` 直调，结论与图一致（连续测 3 条）

---

## 五、把"像公司"做足的 5 个细节（成本很低，加分明显）

1. **数据分层讲清楚**：Dify 里只有知识库和提示词；订单数据仍在 MySQL，NL2SQL 用只读账号 —— 这就是"数据不出域"的架构图。
2. **模型走统一出口**：`.env` 里 `LLM_BASE_URL` 指向一个"网关"地址，注释写"公司统一模型出口，可审计、可换模型、可限流"。
3. **DSL 进版本库**：导出的 `workflow.yml` 提交到 git，改一次留一条记录 —— 企业里这叫"编排即代码"。
4. **双环境**：`docker/.env` 与 `.env.prod` 分开，演示环境与"生产"配置不混。
5. **审计口径**：Dify 应用日志 + 后端 `audit_log` 表，能回答"谁在什么时候问了什么、查了哪些数"。

---

## 六、本地社区版的 Agent 能力边界（答辩会被追问）

先分清两个东西，很多人问"Agent 残缺"时把它们混为一谈：

- **Agent 应用**：一个能自己决定调哪个工具的对话机器人（ReAct / Function Calling 策略）。
- **工作流里的 Agent 节点**：在 Workflow 中插入一个"自主决策"的节点。

**结论：社区版不缺这两样，它们都是核心功能。** 官方定价页写得很清楚：社区版 = "All Core Features Released Under the Public Repository"，企业版额外才有的是多工作空间、SSO、高级安全管控（<https://dify.ai/pricing>）。真正的"残缺"来自四个**外部依赖**，不是 Dify 阉割：

| 你可能遇到的现象 | 真实原因 | 补法 | 对我们项目的影响 |
|---|---|---|---|
| Agent 节点里模型下拉框是空的，选不到 Ollama 模型 | Agent 节点只认**声明了 tool call / function calling 能力**的模型；本地小模型大多没声明 | 用 DeepSeek、通义、GPT 这类支持 function calling 的模型；或给自建模型打上 `function calling` 能力标签 | 无（我们主链路用 LLM 节点，不用 Agent 节点） |
| Ollama 模型在 Agent 里能选但不调工具 / 不流式 | 自建模型未正确声明流式工具调用，Dify 按"不支持"处理 | 换模型，或改用 LLM 节点 + HTTP 工具 | 无 |
| 插件市场转圈、装不上工具 | 插件市场要联网拉 `.difypkg` | 离线环境手动下载包再上传；内网配代理 | 无（HTTP 节点是自己写的，不依赖市场） |
| 内置工具（联网搜索、网页抓取）报错 | 工具本身要出公网 | 公司内网走代理，或换内部搜索 API | 无 |
| 代码节点里 `import pandas` 失败 | 代码跑在 `dify-sandbox` 容器，默认禁网、无三方库 | 自定义 sandbox 镜像，或把重活挪到 FastAPI 后端 | 低（我们把计算放后端） |

**顺带一句**：云端免费版反而更"残缺"——Sandbox 只有 200 条消息额度、5 个应用、50 篇文档 / 50MB 知识库（<https://dify.ai/pricing>）。30 条评测跑两遍就没了。这也是选本地的现实理由之一。

### 我们为什么不用 Agent 节点

数智通的链路是「意图识别 → 条件分支 → HTTP 查后端 / 知识检索 / 直答 → 解读」，全是**确定性编排**，没有一个节点需要模型"自己决定下一步"。三条理由：

1. **可控**：SQL 生成、拦截、执行每一步都可复现，出问题能定位到节点；Agent 自主决策会引入"这次为什么调了那个工具"的不可解释性。
2. **可审计**：企业要回答"这条结论是怎么来的"，工作流的路径是固定的，日志能对上；Agent 的思考链不稳定。
3. **可演示**：答辩现场 Agent 偶发死循环或空转是灾难，工作流不会。

课程大纲里那句"通过 Workflow 拆解任务，提高系统可控性与稳定性"，说的就是这个取舍——不是不会用 Agent，是在这个场景里**不该用**。

如果确实想加一个 Agent 演示（加分项，别放主链路）：接 DeepSeek，只挂 1~2 个工具（比如"查天气"或"查汇率"这种无害的），设超时和最大轮数，放在"扩展能力"页里讲。

---

## 七、风险与降级

| 风险 | 概率 | 处理 |
|---|---|---|
| WSL2 装不上（虚拟化被 BIOS 关闭） | 低 | 进 BIOS 开 VT-x/SVM；仍不行 → 走云端 |
| 镜像拉取太慢 | 中 | 配阿里云加速器；或 `docker pull` 分批拉 |
| 80/8080 端口冲突 | 中 | `.env` 换 8090；`netstat -ano \| findstr :8080` 查占用 |
| 内存被吃满、机器卡 | 低（31 GB） | `.wslconfig` 限 8 GB；关掉不用的容器 |
| 演示当天 Docker 起不来 | 中 | **双保险**：提前录一段 5 分钟演示视频；云端账号留一份只读应用 |
| 与 VMware/VirtualBox 冲突 | 中 | Hyper-V 与旧版 VMware 冲突，升级 VMware 或改云端 |

**降级路线**：本地装不上 → 云端 Dify + cpolar，功能照样全，只是演示话术改成"POC 阶段用 SaaS 快速验证，生产建议私有化"。别硬扛。

---

## 八、一句话回答"哪个可行性更高"

- **论"今天下午就想看到效果"**：云端（20 分钟）。
- **论"这次项目要模拟真实公司、还要能交付"**：本地（1~2 小时一次性投入，之后全是收益）。

你机器 32 核 / 31 GB / 125 GB 空闲，本地这条路没有硬件障碍；唯一成本是装 WSL2 + Docker 的两小时。**这两小时会在答辩时以"我们私有化部署"这句话赚回来。**
