from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.config_setting import ConfigSetting


def get_setting(
    db: Session,
    setting_key: str,
) -> ConfigSetting | None:
    """Retrieve a configuration setting by its key."""

    return db.get(ConfigSetting, setting_key)


def get_all_settings(
    db: Session,
) -> list[ConfigSetting]:
    """Retrieve all configuration settings."""

    statement = select(ConfigSetting).order_by(
        ConfigSetting.setting_key
    )

    return list(db.scalars(statement).all())


def create_or_update_setting(
    db: Session,
    setting_key: str,
    setting_value: str,
    updated_by,
) -> ConfigSetting:
    """Create a setting or update its existing value."""

    setting = db.get(ConfigSetting, setting_key)

    if setting is None:
        setting = ConfigSetting(
            setting_key=setting_key,
            setting_value=setting_value,
            updated_by=updated_by,
        )
        db.add(setting)

    else:
        setting.setting_value = setting_value
        setting.updated_by = updated_by

    db.flush()

    return setting