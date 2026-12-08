from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "BCL ARENA"
    database_url: str = "postgresql+psycopg://bcl:bclpass@localhost:5432/bcl_arena"
    secret_key: str = "change-this-to-a-long-random-secret-key"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 720
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000"

    admin_email: str = "technical123@gmail.com"
    admin_password: str = "123456789"
    admin_name: str = "BCL Admin"

    @property
    def cors_origins_list(self) -> List[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
