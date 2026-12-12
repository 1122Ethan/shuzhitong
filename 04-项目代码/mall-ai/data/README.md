# data 目录说明

## ⚠️ 本项目不包含真实用户数据

原始数据涉及个人信息（手机号、地址、消费记录），**不能公开**。

## 你需要自己准备数据

### 方式 1：用你自己的电商数据

按 `db/01_schema.sql` 的字段格式准备 CSV，至少包含：

```
user_id, user_name, phone, sex, age, platform, region, province,
city, channel_id, channel_name, created_at, order_cnt, qty, gmv, pay
```

### 方式 2：生成模拟数据

写一个脚本生成假数据（推荐用 `Faker`）：

```python
import csv, random
from faker import Faker

fake = Faker('zh_CN')
with open('users.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['user_id','nickname','phone','sex','age','platform','system',
                'region','province','city','channel_id','channel_name',
                'created_at','order_cnt','qty','gmv','pay'])
    for i in range(1, 10001):
        w.writerow([i, fake.name(), fake.phone_number(),
                    random.choice(['男','女']), random.randint(18,60),
                    random.choice(['iOS','Android','MiniProgram']),
                    random.choice(['iOS 17','Android 14']),
                    random.choice(['华东','华北','华南']),
                    fake.province(), fake.city(),
                    1, random.choice(['自然搜索','广告','社交']),
                    '2026-01-01', random.randint(1,5),
                    random.randint(1,10), random.randint(100,5000),
                    random.randint(100,4000)])
```

## 数据用途

`scripts/seed.py` 会读取 `users.csv`，按每个用户的 `order_cnt` 拆订单，
生成订单明细、支付、退款、评价、行为日志等数据。

## 字段含义

见 `db/01_schema.sql` 里的字段注释，或 `kb/01-表结构说明.md`。
