from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = (
        "postgresql+psycopg://username:password@localhost:5432/paylink"
    )

    # ElectroCo configuration
    ELECTROCO_BASE_URL: str = "http://localhost:8101"
    ELECTROCO_API_KEY: str = ""
    ELECTROCO_SIGNING_SECRET: str = ""

    # AquaCo configuration
    AQUACO_BASE_URL: str = "http://localhost:8102"

    # TopUpNet configuration
    TOPUPNET_BASE_URL: str = "http://localhost:8103"
    TOPUPNET_API_KEY: str = ""
    TOPUPNET_CALLBACK_BASE_URL: str = "http://localhost:8000"

    # General settings
    INQUIRY_TTL_MINUTES: int = Field(default=10, gt=0)

    # Authentication settings
    JWT_SECRET_KEY: str
    OTP_SECRET_KEY: str | None = None
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, gt=0)

    # ElectroCo mock settings
    electroco_mock_delay_seconds: float = Field(default=0.0, ge=0)

    # AquaCo mock settings
    aquaco_mock_refuse_payments: bool = False
    aquaco_mock_refusal_reason: str = "AquaCo rejected the payment"

    # TopUpNet mock settings
    topupnet_mock_callbacks_enabled: bool = False
    topupnet_mock_callback_delay_seconds: float = Field(default=0.0, ge=0)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()