from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, require_admin
from src.db.session import get_db
from src.models.user import User
from src.models.verification_request import VerificationRequest
from src.schemas.verification import (
    AccountVerificationResponse,
    VerificationRequestCreate,
    VerificationRequestResponse,
    VerificationReviewRequest,
)
from src.services.verification_service import (
    review_verification_request,
    submit_verification_request,
)

router = APIRouter(
    prefix="/verification",
    tags=["Verification"],
)


@router.post(
    "/requests",
    response_model=VerificationRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_request(
    data: VerificationRequestCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        verification_request = submit_verification_request(
            db,
            current_user.id,
            data,
        )

        db.commit()
        db.refresh(verification_request)

        return verification_request

    except ValueError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error


@router.get(
    "/requests",
    response_model=list[VerificationRequestResponse],
)
def list_pending_requests(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    requests = db.scalars(
        select(VerificationRequest)
        .where(VerificationRequest.status == "PENDING")
        .order_by(VerificationRequest.submitted_at)
    ).all()

    return requests


@router.post(
    "/requests/{request_id}/review",
    response_model=VerificationRequestResponse,
)
def review_request(
    request_id: UUID,
    data: VerificationReviewRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        verification_request = review_verification_request(
            db,
            request_id,
            admin.id,
            data.decision,
        )

        db.commit()
        db.refresh(verification_request)

        return verification_request

    except ValueError as error:
        db.rollback()

        if str(error) == "Verification request not found.":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(error),
            ) from error

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error


@router.get(
    "/account",
    response_model=AccountVerificationResponse,
)
def get_account_verification(
    current_user: User = Depends(get_current_user),
):
    daily_limits = {
        "BASIC": 5000,
        "VERIFIED": 30000,
    }

    return {
        "verification_level": current_user.verification_level,
        "daily_payment_limit": daily_limits.get(
            current_user.verification_level,
            0,
        ),
    }