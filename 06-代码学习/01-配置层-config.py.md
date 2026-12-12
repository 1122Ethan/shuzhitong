# 01 · 配置层 `app/core/config.py`

> 这是整个项目最底层的文件。它把 `.env` 里的配置读成对象，后面所有文件都从这里拿配置。
> 学完这步你会：**类型注解 + Pydantic 配置类 + 计算属性**。

---

## 一、这个文件解决什么问题

```text
没有 config.py：
  每个文件里 os.getenv("DB_HOST")、os.getenv("DB_PORT")… 到处散落，还得自己判断空值、转类型

有了 config.py：
  别的文件只写  settings.db_host / settings.db_port
  类型对、有默认值、缺关键配置能早发现
```

**一句话**：配置和代码分离，密钥绝不写死在代码里。

---

## 二、完整代码（照着敲）

```python
"""配置：全部从环境变量 / .env 读取，缺关键项启动即报错。"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # 数据库
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_name: str = "mall"
    db_user: str = "root"
    db_password: str = ""

    # 只读账号
    db_ro_user: str = "mall_ro"
    db_ro_password: str = ""

    # 大模型
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"

    # 应用
    app_env: str = "dev"
    app_port: int = 8000

    @property
    def llm_ready(self) -> bool:
        return bool(self.llm_base_url and self.llm_api_key)


settings = Settings()
```

---

## 三、逐段讲解

### 1. 导入（新知识：Pydantic）

```python
from pydantic_settings import BaseSettings, SettingsConfigDict
```

- **Pydantic** 是数据校验库，你 8 门课没学过。
- `BaseSettings`：专门读配置的基类，自动把 `.env` 和环境变量填进字段。
- `SettingsConfigDict`：用来写"配置的配置"。

### 2. 定义类（旧知识：OOP 继承）

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
```

- `class Settings(BaseSettings)` —— 继承，你 ① 学过。
- `env_file=".env"`：去读项目根目录的 `.env` 文件。
- `extra="ignore"`：`.env` 里出现没定义的键就忽略，不报错。

### 3. 字段（新知识：类型注解）

```python
db_host: str = "127.0.0.1"
db_port: int = 3306
```

- `变量: 类型 = 默认值`，这是**类型注解**。
- `db_port: int = 3306`：端口是 int，默认 3306。
- Pydantic 会按字段名（忽略大小写）自动从 `.env` 找 `DB_PORT`。

### 4. 计算属性（旧知识：@property）

```python
@property
def llm_ready(self) -> bool:
    return bool(self.llm_base_url and self.llm_api_key)
```

- `@property` 是装饰器（② 学过），`self` 是实例（① 学过）。
- `llm_ready` 不存值，而是**判断**：key 和地址都填了才算"模型可用"。

### 5. 单例（模块级实例）

```python
settings = Settings()
```

- 模块加载时立刻创建一份。全项目 `from app.core.config import settings` 都用这一份。

---

## 四、这 3 个问题，答案在讲解里，答不上回头看

1. `db_port: int = 3306` 里的 `: int` 是什么？起什么作用？
2. `BaseSettings` 帮你干了哪件事（省掉了什么手动活）？
3. `llm_ready` 为什么不写成普通字段 `llm_ready: bool = False`，而用 `@property`？

---

## 五、敲完验证

在项目根目录放一个 `.env`，写：

```
DB_HOST=127.0.0.1
DB_PORT=3306
LLM_API_KEY=sk-test123
```

然后敲个临时脚本验证：

```python
from app.core.config import settings
print(settings.db_host)      # 127.0.0.1
print(settings.db_port)      # 3306
print(settings.llm_ready)    # True（因为填了 key）
```

> 敲完这一份，进入 `02-数据库层-session.py.md`。
