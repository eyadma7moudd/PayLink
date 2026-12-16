from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from src.account_controls.dependencies import (
    get_account_control_service,
    get_admin_stats_service,
)
from src.account_controls.ports import AccountNotFoundError
from src.account_controls.schemas import (
    AccountStatusOut,
    BlockAccountBody,
    DailyAdminStatsOut,
    UnblockAccountBody,
)
from src.account_controls.service import AccountControlService, AdminStatsService
from src.api.dependencies import require_admin
from src.models.user import User as CurrentUser
from src.payments.dependencies import ADMIN, SUPPORT, require_roles

router = APIRouter(tags=["account-controls"])

ControlSvc = Annotated[AccountControlService, Depends(get_account_control_service)]
StatsSvc = Annotated[AdminStatsService, Depends(get_admin_stats_service)]
StaffUser = Annotated[CurrentUser, Depends(require_roles(SUPPORT, ADMIN))]
AdminUser = Annotated[CurrentUser, Depends(require_admin)]


@router.post("/accounts/{user_id}/block", response_model=AccountStatusOut)
def block_account(
    user_id: UUID,
    body: BlockAccountBody,
    staff: StaffUser,
    service: ControlSvc,
):
    """Block a customer account (FR-21)."""
    try:
        view = service.block_account(
            user_id=user_id,
            actor_id=staff.id,
            reason=body.reason,
            blocked_until=body.blocked_until,
        )
    except AccountNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Account not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return AccountStatusOut.model_validate(view)


@router.post("/accounts/{user_id}/unblock", response_model=AccountStatusOut)
def unblock_account(
    user_id: UUID,
    staff: StaffUser,
    service: ControlSvc,
    body: UnblockAccountBody | None = None,
):
    """Unblock a customer account (FR-21)."""
    try:
        view = service.unblock_account(
            user_id=user_id,
            actor_id=staff.id,
            reason=body.reason if body else "Support unblock",
        )
    except AccountNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Account not found") from exc
    return AccountStatusOut.model_validate(view)


@router.get("/admin/stats/daily", response_model=DailyAdminStatsOut)
def daily_admin_stats(
    admin: AdminUser,
    service: StatsSvc,
    target_date: Annotated[date | None, Query(alias="date")] = None,
):
    """View daily totals: payments, fees, commissions, and failures per biller (FR-28)."""
    stats = service.daily_stats(target_date)
    return DailyAdminStatsOut.model_validate(stats)
