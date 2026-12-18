from pydantic import EmailStr, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    postgres_user: str = "library"
    postgres_password: SecretStr
    postgres_db: str = "library"
    postgres_host: str = "db"
    postgres_port: int = 5432
    jwt_secret: SecretStr = Field(min_length=32)
    access_minutes: int = Field(default=15, ge=1)
    refresh_days: int = Field(default=7, ge=1)
    admin_email: EmailStr
    admin_password: SecretStr = Field(min_length=12)
    cors_origins: list[str] = ["http://localhost:3000"]
    s3_endpoint: str = "http://minio:9000"
    s3_bucket: str = "library-scans"
    minio_root_user: str = "library"
    minio_root_password: SecretStr = Field(min_length=12)
    loan_days: int = Field(default=14, ge=1, le=365)
    daily_fine_rub: int = Field(default=10, ge=0, le=10000)

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )
