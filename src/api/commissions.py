from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, require_admin
from src.db.session import get_db
from src.models.commission import Commission
from src.models.user import User
from src.schemas.commission import (
    CommissionListResponse,
    CommissionResponse,
)

router = APIRouter(tags=["Commissions"])


@router.get(
    "/commissions",
    response_model=CommissionListResponse,
)
def list_commissions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    total = db.scalar(
        select(func.count()).select_from(Commission)
    )

    commissions = db.scalars(
        select(Commission)
        .order_by(Commission.credited_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    return CommissionListResponse(
        commissions=commissions,
        total=total or 0,
    )


@router.get(
    "/commissions/{commission_id}",
    response_model=CommissionResponse,
)
def get_commission(
    commission_id: UUID,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    commission = db.get(Commission, commission_id)

    if commission is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Commission not found.",
        )

    return commission


@router.get(
    "/agents/me/commissions",
    response_model=CommissionListResponse,
)
def list_agent_commissions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "AGENT":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agent access required.",
        )

    conditions = Commission.agent_id == current_user.id

    total = db.scalar(
        select(func.count())
        .select_from(Commission)
        .where(conditions)
    )

    commissions = db.scalars(
        select(Commission)
        .where(conditions)
        .order_by(Commission.credited_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    return CommissionListResponse(
        commissions=commissions,
        total=total or 0,
    )