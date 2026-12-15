from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+psycopg://username:password@localhost:5432/paylink"
    ELECTROCO_BASE_URL: str = "http://localhost:8101"
    ELECTROCO_API_KEY: str = ""
    ELECTROCO_SIGNING_SECRET: str = ""
    AQUACO_BASE_URL: str = "http://localhost:8102"
    TOPUPNET_BASE_URL: str = "http://localhost:8103"
    TOPUPNET_API_KEY: str = ""
    TOPUPNET_CALLBACK_BASE_URL: str = "http://localhost:8000"
    INQUIRY_TTL_MINUTES: int = 10
    OTP_SECRET_KEY: str | None = None

    # JWT authentication settings
    JWT_SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )


settings = Settings()
