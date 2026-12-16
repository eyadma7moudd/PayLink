from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from src.audit.service import record
from src.configuration import repository


class ConfigurationService:

    def __init__(self, db: Session):
        self.db = db

    def get_setting(self, setting_key: str) -> str | None:
        setting = repository.get_setting(
            self.db,
            setting_key,
        )

        return setting.setting_value if setting else None

    def get_all_settings(self):
        return repository.get_all_settings(self.db)

    def set_setting(
        self,
        setting_key: str,
        setting_value: str,
        updated_by,
    ):
        setting_key = setting_key.strip().upper()
        setting_value = setting_value.strip()

        if not setting_key:
            raise ValueError("Setting key cannot be empty.")

        if len(setting_key) > 50:
            raise ValueError("Setting key cannot exceed 50 characters.")

        if len(setting_value) > 100:
            raise ValueError("Setting value cannot exceed 100 characters.")

        if not setting_value:
            raise ValueError("Setting value cannot be empty.")

        try:
            setting = repository.create_or_update_setting(
                db=self.db,
                setting_key=setting_key,
                setting_value=setting_value,
                updated_by=updated_by,
            )

            record(
                self.db,
                action="CONFIG_UPDATED",
                entity_type="CONFIG_SETTING",
                entity_id=setting_key,
                actor_id=updated_by,
                details={
                    "setting_key": setting_key,
                },
            )

            self.db.commit()

        except Exception:
            self.db.rollback()
            raise

        self.db.refresh(setting)

        return setting

    def get_decimal(
        self,
        setting_key: str,
        default: Decimal | None = None,
    ) -> Decimal:
        value = self.get_setting(setting_key)

        if value is None:
            if default is not None:
                return default

            raise ValueError(
                f"Configuration setting '{setting_key}' was not found."
            )

        try:
            return Decimal(value)
        except InvalidOperation:
            raise ValueError(
                f"Configuration setting '{setting_key}' "
                "must contain a valid decimal."
            ) from None

    def get_integer(
        self,
        setting_key: str,
        default: int | None = None,
    ) -> int:
        value = self.get_setting(setting_key)

        if value is None:
            if default is not None:
                return default

            raise ValueError(
                f"Configuration setting '{setting_key}' was not found."
            )

        try:
            return int(value)
        except ValueError:
            raise ValueError(
                f"Configuration setting '{setting_key}' "
                "must contain a valid integer."
            ) from None