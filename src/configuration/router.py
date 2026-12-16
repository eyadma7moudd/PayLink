from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from src.api.dependencies import require_admin
from src.configuration.schemas import (
    ConfigSettingCreate,
    ConfigSettingResponse,
)
from src.configuration.service import ConfigurationService
from src.db.session import get_db
from src.models.user import User

router = APIRouter(
    prefix="/admin/config",
    tags=["Admin Configuration"],
)


@router.get(
    "",
    response_model=list[ConfigSettingResponse],
)
def get_all_config_settings(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    service = ConfigurationService(db)
    return service.get_all_settings()


@router.get(
    "/{setting_key}",
    response_model=ConfigSettingResponse,
)
def get_config_setting(
    setting_key: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    service = ConfigurationService(db)

    setting = service.get_setting(setting_key.upper())

    if setting is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Configuration setting not found.",
        )

    return setting


@router.put(
    "/{setting_key}",
    response_model=ConfigSettingResponse,
)
def update_config_setting(
    setting_key: str,
    data: ConfigSettingCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    service = ConfigurationService(db)

    try:
        return service.set_setting(
            setting_key=setting_key,
            setting_value=data.setting_value,
            updated_by=admin.id,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc