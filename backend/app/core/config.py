from pydantic import PositiveInt
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./apex.db"
    SESSION_IDLE_DAYS: PositiveInt = 30
    SESSION_ABSOLUTE_DAYS: PositiveInt = 90

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
