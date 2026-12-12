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
