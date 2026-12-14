# 数智通 · 前端工作台

Vue3 + Vite + ECharts。左侧对话，右侧图表/数据/SQL 三视图。

## 目录

```
frontend/
├── index.html
├── package.json
├── vite.config.js
├── src/
│   ├── main.js
│   ├── App.vue               # 布局 + 对话逻辑
│   ├── api.js                # 封装 /api/v1/ai/ask、/analysis/overview
│   ├── style.css
│   └── components/
│       ├── SpecChart.vue     # 吃后端 chart spec 画 ECharts（line/bar/pie）
│       ├── DataTable.vue     # 结果表格
│       ├── SqlDrawer.vue     # SQL 展示 + 复制
│       └── MetricCards.vue   # 顶部 5 个指标卡
└── deploy/
    ├── nginx.conf            # 静态站 + /api 反代
    └── deploy-web.sh         # 服务器端部署脚本
```

## 本地开发

```bash
cd frontend
npm install --registry=https://registry.npmmirror.com
npm run dev          # http://localhost:5173
```

`vite.config.js` 里已配置 `/api` 代理到 `http://127.0.0.1:8000`，
本地开发时后端需要有 SSH 隧道：

```bash
ssh -L 8000:127.0.0.1:8000 root@<YOUR_SERVER_IP>
```

## 构建

```bash
npm run build        # 产出 dist/
```

## 部署（服务器）

```bash
cd /root && bash deploy-web.sh
```

脚本会：
1. 解压 `mall-web.tar.gz` 到 `/opt/mall-web`
2. 写 nginx 配置（`/api` 反代到 `172.20.0.1:8000`）
3. 起 `mall-web` 容器映射 **8081**
4. 自检首页与反代

访问：`http://<YOUR_SERVER_IP>:8081`

## 前后端契约

`POST /api/v1/ai/ask` 返回：

```json
{
  "route": "data_query",
  "answer": "按天的GMV…",
  "sql": "SELECT …",
  "columns": ["日期", "GMV"],
  "rows": [["2026-11-01", 651158.37]],
  "chart": {
    "type": "line",
    "xField": "日期",
    "yField": "GMV",
    "series": [{ "name": "GMV", "data": [651158.37] }],
    "data": [{ "日期": "2026-11-01", "GMV": 651158.37 }],
    "unit": ""
  },
  "attempts": 1,
  "latency_ms": 1200,
  "trace_id": "abc123"
}
```

前端只认 `chart.type` 四选一：`line` / `bar` / `pie` / `table`（或 `none`）。
