from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+psycopg://username:password@localhost:5432/paylink"
    ELECTROCO_BASE_URL: str = "http://localhost:8101"
    ELECTROCO_API_KEY: str = ""
    ELECTROCO_SIGNING_SECRET: str = ""
    AQUACO_BASE_URL: str = "http://localhost:8102"
    TOPUPNET_BASE_URL: str = "http://localhost:8103"
    TOPUPNET_API_KEY: str = ""
    INQUIRY_TTL_MINUTES: int = 10

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
