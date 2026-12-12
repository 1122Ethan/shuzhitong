# 02 · 数据库层 `app/db/session.py`

> 这是项目和 MySQL 之间的"电话线"。它建两个连接池：一个能读能写（业务用），一个只能读（AI 生成的 SQL 用）。
> 学完这步你会：**SQLAlchemy 引擎 + 连接池 + lru_cache + 双引擎设计**。

---

## 一、这个文件解决什么问题

```text
没有 session.py：
  每个文件都写 pymysql.connect(host=..., user=..., password=...)  密码散落各处
  连接用完忘了关 → 连接数爆掉

有了 session.py：
  别的文件只写  with engine().connect() as conn:  ...
  连接池自动复用、自动回收、密码只在一处
```

**一句话**：把"怎么连数据库"封装起来，业务代码只管用。

---

## 二、和你学过的 pymysql 对比

你 ⑥ 数据库课学的是这样：

```python
import pymysql
conn = pymysql.connect(host='127.0.0.1', port=3306, user='root',
                       password='xxx', database='mall')
cur = conn.cursor()
cur.execute("SELECT COUNT(*) FROM orders")
print(cur.fetchone())
conn.close()
```

本项目用的是 SQLAlchemy（更工程化）：

```python
from app.db.session import engine
with engine().connect() as conn:
    conn.execute(text("SELECT COUNT(*) FROM orders")).scalar()
```

| 对比项 | pymysql（你学的） | SQLAlchemy（项目用） |
|---|---|---|
| 连接管理 | 手动 connect / close | **连接池自动管理** |
| 密码位置 | 每次 connect 都要写 | 只在 `config.py` 一处 |
| 换数据库 | 要改所有代码 | 只改连接串 |
| 断线重连 | 自己处理 | `pool_pre_ping` 自动探活 |

**不是取代你学的，是在你学的之上加了一层"自动管理"。**

---

## 三、完整代码（照着敲进 `跟着敲/mall-ai/app/db/session.py`）

```python
"""数据库连接：读写引擎（项目库）+ 只读引擎（NL2SQL 专用）。

为什么要两个引擎：
- 读写引擎给业务接口用（下单、退款、分析）；
- 只读引擎给 AI 生成的 SQL 用，账号 mall_ro 只有 SELECT 权限，
  守卫被绕过也写不了库——这是最后一道门。
"""
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.core.config import settings


def _url(user: str, password: str) -> str:
    return (
        f"mysql+pymysql://{user}:{password}@{settings.db_host}:{settings.db_port}/"
        f"{settings.db_name}?charset=utf8mb4"
    )


@lru_cache(maxsize=1)
def engine() -> Engine:
    return create_engine(
        _url(settings.db_user, settings.db_password),
        pool_pre_ping=True,
        pool_size=5,
        pool_recycle=1800,
    )


@lru_cache(maxsize=1)
def ro_engine() -> Engine:
    return create_engine(
        _url(settings.db_ro_user or settings.db_user,
             settings.db_ro_password or settings.db_password),
        pool_pre_ping=True,
        pool_size=5,
        pool_recycle=1800,
    )


TRACE_DDL = """
CREATE TABLE IF NOT EXISTS ai_trace (
  id           BIGINT PRIMARY KEY AUTO_INCREMENT,
  trace_id     CHAR(12)    NOT NULL,
  session_id   VARCHAR(64),
  question     TEXT,
  route        VARCHAR(16),
  sql_text     TEXT,
  attempts     TINYINT,
  guard_result VARCHAR(32),
  fallback     TINYINT DEFAULT 0,
  truncated    TINYINT DEFAULT 0,
  rows_count   INT,
  tokens_in    INT,
  tokens_out   INT,
  latency_ms   INT,
  cache_hit    TINYINT DEFAULT 0,
  error        TEXT,
  created_at   DATETIME NOT NULL,
  KEY idx_trace (trace_id),
  KEY idx_time (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='每次 AI 调用全链路'
"""


def ensure_trace_table() -> None:
    """启动时保证 ai_trace 存在（正式项目用 Alembic 迁移，这里为 MVP 简化）。"""
    with engine().begin() as conn:
        conn.execute(text(TRACE_DDL))
```

---

## 四、逐段讲解

### 1. 导入

```python
from functools import lru_cache
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from app.core.config import settings
```

- `lru_cache`：标准库的缓存装饰器（你 ② 学过装饰器，这就是一个现成的）
- `create_engine`：SQLAlchemy 造"引擎"（连接池）的工厂函数
- `text`：把**原生 SQL 字符串**包成 SQLAlchemy 能执行的对象
- `Engine`：类型注解用（`-> Engine`），IDE 能提示方法
- `settings`：第 01 课那个单例，这里拿数据库地址密码

### 2. `_url()` —— 拼连接串

```python
def _url(user: str, password: str) -> str:
    return (
        f"mysql+pymysql://{user}:{password}@{settings.db_host}:{settings.db_port}/"
        f"{settings.db_name}?charset=utf8mb4"
    )
```

拼出来的样子：

```
mysql+pymysql://root:密码@127.0.0.1:3306/mall?charset=utf8mb4
 └─方言─┘ └驱动┘   └用户┘└密码┘ └─主机─┘└端口┘└库名┘└──参数──┘
```

| 部分 | 含义 |
|---|---|
| `mysql+pymysql` | 用 MySQL 方言 + pymysql 驱动（就是你 ⑥ 学的那个库） |
| `charset=utf8mb4` | 支持中文和 emoji，不设会乱码 |

**注意 `_url` 带下划线前缀**：这是 Python 约定，表示"模块内部私有函数，外部别直接调"。

### 3. `@lru_cache(maxsize=1)` —— 只建一次

```python
@lru_cache(maxsize=1)
def engine() -> Engine:
    ...
```

**这是本文件第一个重点。**

不加缓存会怎样：每调一次 `engine()` 就新建一个连接池 → 调 100 次就是 100 个池 → MySQL 连接数爆掉（`Too many connections`）。

加了缓存后：**第一次调用真正建池，之后每次直接返回同一个池**。

`maxsize=1` 表示只缓存 1 个结果（因为有 1 组参数，够用）。

> 这就是你 ② 学的闭包 + 装饰器的实际用法：`lru_cache` 内部用一个字典记住上次的结果。

### 4. `engine()` —— 读写引擎

```python
return create_engine(
    _url(settings.db_user, settings.db_password),   # 读写账号
    pool_pre_ping=True,
    pool_size=5,
    pool_recycle=1800,
)
```

三个参数都值得记：

| 参数 | 值 | 干什么 |
|---|---|---|
| `pool_pre_ping` | True | 每次取连接前先发个 `SELECT 1` 探活；连接被 MySQL 超时踢掉时自动重连，避免报 `MySQL server has gone away` |
| `pool_size` | 5 | 池里常驻 5 个连接，够 2C4G 小服务器用 |
| `pool_recycle` | 1800 | 连接活过 30 分钟就强制换新（MySQL 默认 8 小时断开，提前换更稳） |

### 5. `ro_engine()` —— 只读引擎（**项目灵魂之一**）

```python
@lru_cache(maxsize=1)
def ro_engine() -> Engine:
    return create_engine(
        _url(settings.db_ro_user or settings.db_user,
             settings.db_ro_password or settings.db_password),
        ...
    )
```

和 `engine()` 唯一区别：**用的是 `mall_ro` 账号**（只有 SELECT 权限）。

那个 `or` 是什么意思：

```python
settings.db_ro_user or settings.db_user
```

如果 `.env` 里没配只读账号（空字符串），就退回用读写账号。**空字符串在 Python 里是"假"，所以 `or` 会取右边**——这是容错设计。

**为什么必须有两个引擎**（面试常问）：

```text
AI 生成的 SQL 有风险（可能被诱导写 DELETE）
         ↓
第 1 道锁：sql_guard.py 用 sqlglot 检查，拦掉写操作
         ↓
第 1 道锁被绕过怎么办？
         ↓
第 2 道锁：ro_engine() 用 mall_ro 账号，数据库层面就写不了
```

这叫**纵深防御**（defense in depth）——两道独立的锁，一道破了还有一道。

### 6. `TRACE_DDL` —— 建留痕表

```python
TRACE_DDL = """
CREATE TABLE IF NOT EXISTS ai_trace (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  trace_id CHAR(12) NOT NULL,
  question TEXT,
  route VARCHAR(16),
  sql_text TEXT,
  attempts TINYINT,
  ...
) ENGINE=InnoDB ...
"""
```

这就是一段 SQL 字符串（你 ⑥ 学的建表语句），存成常量。

关键字段：

| 字段 | 记什么 | 有什么用 |
|---|---|---|
| `trace_id` | 每次调用的唯一编号 | 用户说"刚才答错了"，凭它查 |
| `question` | 用户原话 | 看用户都在问什么 |
| `route` | 走了哪条分支 | 意图识别准不准 |
| `sql_text` | 生成的 SQL | 复盘 |
| `attempts` | 重试了几轮 | 衡量模型稳定性 |
| `guard_result` | 守卫通过还是拒绝 | 算拦截率 |
| `tokens_in/out` | 消耗的 token | 算钱 |
| `latency_ms` | 耗时 | 算 P95 |

`CREATE TABLE IF NOT EXISTS`：表已存在就不报错，可以重复执行。

### 7. `ensure_trace_table()` —— 启动时建表

```python
def ensure_trace_table() -> None:
    with engine().begin() as conn:
        conn.execute(text(TRACE_DDL))
```

- `with ... as conn:` —— 上下文管理器，**退出时自动提交/关闭**（你 ① 学的 `__enter__`/`__exit__`）
- `engine().begin()` 开一个事务，正常结束自动 commit
- `text(TRACE_DDL)` 把字符串 SQL 包成可执行对象

这个函数会在 `main.py` 启动时调用一次，保证表一定存在。

> 为什么不用手动去 MySQL 建表？因为"启动即自愈"——换台机器部署，起来就自动建好。

---

## 五、这 3 个问题（答案在上面的讲解里）

1. `@lru_cache(maxsize=1)` 去掉会出什么问题？
2. `ro_engine()` 和 `engine()` 差在哪一行？为什么要两个？
3. `pool_pre_ping=True` 防的是什么报错？

---

## 六、敲完验证

先确认第 01 课 `config.py` 已经敲好了（`session.py` 要 import 它）。

然后敲个临时脚本验证：

```python
# 临时验证脚本
from app.db.session import engine, ro_engine
from sqlalchemy import text

# 1. 读写引擎能连
with engine().connect() as conn:
    print("读写引擎:", conn.execute(text("SELECT VERSION()")).scalar())

# 2. 只读引擎能连
with ro_engine().connect() as conn:
    print("只读引擎:", conn.execute(text("SELECT 1")).scalar())

# 3. 两次调用返回同一个对象（缓存生效）
print("缓存生效:", engine() is engine())   # True

# 4. 只读账号写不了库（应该报错）
try:
    with ro_engine().begin() as conn:
        conn.execute(text("DELETE FROM orders WHERE id=1"))
    print("只读账号能写 —— 有问题！")
except Exception as exc:
    print("只读账号被拒绝（正常）:", str(exc)[:80])
```

**期望输出**：

```
读写引擎: 8.0.xx
只读引擎: 1
缓存生效: True
只读账号被拒绝（正常）: (1142, "DELETE command denied to user 'mall_ro'@'localhost' ...")
```

第 4 条最关键——它证明**第 2 道锁真的在**。

---

> 敲完进入 `03-模型调用-llm.py.md`。
