from PIL import Image, ImageDraw, ImageFont
import os

OUT = os.path.dirname(os.path.abspath(__file__))
FONT_R = "C:/Windows/Fonts/msyh.ttc"
FONT_B = "C:/Windows/Fonts/msyhbd.ttc"

def F(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT_R, size)

INK = (31, 41, 55)
MUTED = (107, 114, 128)
LINE = (216, 224, 240)
BLUE = (47, 91, 234)
GREEN = (16, 185, 129)
AMBER = (217, 119, 6)
INDIGO = (99, 102, 241)
BG = (247, 249, 252)

def wrap(text, font, maxw, draw):
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur); cur = ""; continue
        if draw.textlength(cur + ch, font=font) <= maxw:
            cur += ch
        else:
            lines.append(cur); cur = ch
    if cur:
        lines.append(cur)
    return lines

def card(draw, box, radius=18, fill="white", outline=LINE, width=2, shadow=True):
    x0, y0, x1, y1 = box
    if shadow:
        draw.rounded_rectangle((x0 + 3, y0 + 6, x1 + 3, y1 + 6), radius=radius, fill=(225, 231, 242))
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)

def text_block(draw, x, y, text, font, color=INK, maxw=None, lh=None):
    lh = lh or int(font.size * 1.55)
    lines = wrap(text, font, maxw, draw) if maxw else text.split("\n")
    for i, ln in enumerate(lines):
        draw.text((x, y + i * lh), ln, font=font, fill=color)
    return y + len(lines) * lh

def arrow(draw, x0, y0, x1, y1, color=(148, 163, 184), w=3, dash=False, head=True):
    if not dash:
        draw.line((x0, y0, x1, y1), fill=color, width=w)
    else:
        import math
        total = math.hypot(x1 - x0, y1 - y0)
        if total == 0:
            return
        ux, uy = (x1 - x0) / total, (y1 - y0) / total
        pos, on = 0, True
        while pos < total:
            seg = min(12, total - pos)
            if on:
                draw.line((x0 + ux * pos, y0 + uy * pos, x0 + ux * (pos + seg), y0 + uy * (pos + seg)),
                          fill=color, width=w)
            pos += seg
            on = not on
    if head:
        import math
        ang = math.atan2(y1 - y0, x1 - x0)
        size = 11
        p1 = (x1, y1)
        p2 = (x1 - size * math.cos(ang - 0.45), y1 - size * math.sin(ang - 0.45))
        p3 = (x1 - size * math.cos(ang + 0.45), y1 - size * math.sin(ang + 0.45))
        draw.polygon([p1, p2, p3], fill=color)

# ---------------- flow.png ----------------
W, H = 1800, 960
img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)

d.text((50, 34), "数智通：一次提问的完整链路", font=F(42, True), fill=INK)
d.text((52, 90), "从大白话到可溯源的图表 —— 每一步都有兜底", font=F(21), fill=MUTED)

cards = [
    ("①", "用户提问", "前端分析工作台", ["对话输入 / 示例问句", "携带 session_id", "等待骨架屏 + 重试"], BLUE),
    ("②", "意图识别", "Dify LLM 节点", ["判 qa / rag / data", "抽槽位：指标·维度·时间", "输出严格 JSON"], BLUE),
    ("③", "分支执行", "Dify 条件分支", ["查库 NL2SQL", "查知识库 RAG", "直答 / 反问澄清"], BLUE),
    ("④", "安全取数", "FastAPI + MySQL", ["sqlglot 守卫：只读单条", "mall_ro 只读账号", "5s 超时 + 行数截断"], BLUE),
    ("⑤", "解读呈现", "LLM + ECharts", ["结论三段式", "图表 spec 自动选型", "SQL 抽屉可溯源"], BLUE),
]

cw, gap = 316, 30
x = 50
top, hgt = 130, 250
for i, (num, title, sub, bullets, color) in enumerate(cards):
    box = (x, top, x + cw, top + hgt)
    card(d, box)
    d.rounded_rectangle((x, top, x + cw, top + 8), radius=4, fill=color)
    d.ellipse((x + 20, top + 28, x + 64, top + 72), fill=color)
    nf = F(24, True)
    nw = d.textlength(num, font=nf)
    d.text((x + 42 - nw / 2, top + 36), num, font=nf, fill="white")
    d.text((x + 78, top + 34), title, font=F(28, True), fill=INK)
    d.text((x + 22, top + 88), sub, font=F(19), fill=color)
    yb = top + 128
    for b in bullets:
        d.ellipse((x + 24, yb + 9, x + 32, yb + 17), fill=(203, 213, 225))
        yb = text_block(d, x + 44, yb, b, F(20), MUTED, maxw=cw - 70)
        yb += 12
    if i < len(cards) - 1:
        arrow(d, x + cw + 3, top + hgt // 2, x + cw + gap - 5, top + hgt // 2, (148, 163, 184), 4)
    x += cw + gap

base = [
    ("MySQL 业务库", "14 张业务表 + 2 张分析宽表", "字段中文注释直接当 schema 知识", GREEN),
    ("知识库（RAG）", "表结构 / 口径 / 业务规则 / 问法 / 拒答", "混合检索 + 重排，答案带引用", GREEN),
    ("指标口径", "GMV·客单价·退款率 唯一真源", "代码 / 知识库 / 提示词三处同源", GREEN),
    ("评测集", "30 条问句 + 期望路由", "拦截率、准确率、P95 全量回归", GREEN),
]
d.text((50, 416), "数据与知识底座", font=F(22, True), fill=(55, 65, 81))
d.text((236, 419), "（S1 / S2 / S9 产出，被 ②③④ 直接消费）", font=F(18), fill=MUTED)

bw = 390
by = 458
x = 50
for i, (t, l1, l2, color) in enumerate(base):
    box = (x, by, x + bw, by + 150)
    card(d, box, radius=16, fill=(255, 255, 255))
    d.rounded_rectangle((x + 18, by + 18, x + 24, by + 132), radius=3, fill=color)
    d.text((x + 36, by + 16), t, font=F(23, True), fill=INK)
    text_block(d, x + 36, by + 54, l1, F(19), MUTED, maxw=bw - 56)
    text_block(d, x + 36, by + 104, l2, F(18), (120, 128, 140), maxw=bw - 56)
    x += bw + 26

# 底座卡片通过左侧标签说明"被 ②③④ 消费"，不画连线以免指向歧义

d.text((50, 646), "用户拿到的四样东西", font=F(22, True), fill=(55, 65, 81))
outs = ["结论文本（2~4 句）", "ECharts 图表", "可折叠结果表", "SQL + 引用来源"]
ow = 390
x = 50
for t in outs:
    card(d, (x, 690, x + ow, 764), radius=14, fill=(238, 242, 255), outline=(199, 210, 254))
    tw = d.textlength(t, font=F(22, True))
    d.text((x + (ow - tw) / 2, 712), t, font=F(22, True), fill=(55, 48, 163))
    x += ow + 26

kpis = [("SQL 违规拦截", "100%"), ("30 条评测通过", "≥85%"), ("单问 P95", "<6s"), ("换机复现", "15min")]
kx = 50
for name, val in kpis:
    card(d, (kx, 800, kx + 405, 890), radius=16, fill="white")
    d.text((kx + 24, 816), name, font=F(19), fill=MUTED)
    d.text((kx + 24, 842), val, font=F(34, True), fill=BLUE)
    kx += 418

d.text((50, 912), "注：③ 与 ⑤ 之间不经过 Dify 拼 SQL —— 生成、校验、执行全在后端收口，Dify 只负责路由与说话。",
       font=F(18), fill=(120, 128, 140))

img.save(os.path.join(OUT, "flow.png"))
print("flow ok")

# ---------------- roadmap.png ----------------
W2, H2 = 1800, 840
img2 = Image.new("RGB", (W2, H2), BG)
d2 = ImageDraw.Draw(img2)
d2.text((50, 34), "建设路线：11 个阶段，5 天可跑通", font=F(42, True), fill=INK)
d2.text((52, 90), "每阶段都有硬验收，不通过不准进入下一阶段", font=F(21), fill=MUTED)

groups = [
    (50, 560, "数据底座", "S0 – S5 ｜ 先让数据真、准、有故事", GREEN,
     [("S0", "需求冻结", "8 条问句定路由"),
      ("S1", "建表 + 注释", "14 表 / 迁移一次过"),
      ("S2", "造数 10 万单", "618·双11 峰值"),
      ("S3", "后端骨架", "/healthz 200"),
      ("S4", "下单支付退款", "不超卖 · 幂等"),
      ("S5", "后台 + 权限", "401 / 403 可复现")],
     "数据故意造得不均匀：品类客单价差异大、服饰退款率高、大促有峰值 —— 后面才有'为什么'可讲。"),
    (650, 420, "智能内核", "S6 – S7 ｜ 让它会写 SQL、会解释", AMBER,
     [("S6", "分析 API", "6 接口 <300ms"),
      ("S7", "NL2SQL 四段", "守卫 + 重试 + 图表")],
     "S6 是 S7 的'标准答案库'：先有口径正确的聚合接口，NL2SQL 才有 few-shot 可参照。"),
    (1110, 640, "产品化", "S8 – S10 ｜ 能点开、能演示、能交付", INDIGO,
     [("S8", "管理后台 + 工作台", "对话 · 图表 · SQL 抽屉"),
      ("S9", "Dify 编排 + 知识库", "DSL 可导入"),
      ("S10", "Compose + 评测", "换机 15min 复现")],
     "前端认 chart spec，Dify 认 HTTP —— 都不碰 SQL。"),
]

for gx, gw, title, sub, color, items, note in groups:
    card(d2, (gx, 130, gx + gw, 730), radius=20, fill="white")
    d2.rounded_rectangle((gx, 130, gx + gw, 138), radius=4, fill=color)
    d2.text((gx + 26, 158), title, font=F(30, True), fill=color)
    d2.text((gx + 26, 204), sub, font=F(19), fill=MUTED)
    item_h = 78 if len(items) >= 6 else (130 if len(items) == 3 else 144)
    stack_h = item_h * len(items)
    y = 250 + max(0, (470 - stack_h) // 2)
    for code, name, note_i in items:
        card(d2, (gx + 22, y, gx + gw - 22, y + item_h - 14), radius=12, fill=(249, 250, 252), outline=(226, 232, 240))
        d2.rounded_rectangle((gx + 22, y, gx + 96, y + item_h - 14), radius=12, fill=color)
        cw_ = d2.textlength(code, font=F(24, True))
        d2.text((gx + 22 + (74 - cw_) / 2, y + (item_h - 14) / 2 - 18), code, font=F(24, True), fill="white")
        d2.text((gx + 112, y + (item_h - 14) / 2 - 36), name, font=F(26, True), fill=INK)
        d2.text((gx + 112, y + (item_h - 14) / 2 + 4), note_i, font=F(18), fill=MUTED)
        y += item_h
    if len(items) < 6:
        text_block(d2, gx + 26, y + 12, note, F(17), (120, 128, 140), maxw=gw - 52)

arrow(d2, 50, 780, 1750, 780, (148, 163, 184), 4)
for lab, pos in [("第 1 天", 90), ("第 2 天", 470), ("第 3 天", 850), ("第 4 天", 1230), ("第 5 天", 1610)]:
    d2.line((pos, 770, pos, 790), fill=(148, 163, 184), width=3)
    d2.text((pos - 30, 792), lab, font=F(18), fill=MUTED)

img2.save(os.path.join(OUT, "roadmap.png"))
print("roadmap ok")
