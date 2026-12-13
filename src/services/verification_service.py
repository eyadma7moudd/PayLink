from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.user import User
from src.models.verification_request import VerificationRequest
from src.schemas.verification import VerificationRequestCreate


def submit_verification_request(
    db: Session,
    user_id: UUID,
    data: VerificationRequestCreate,
) -> VerificationRequest:
    user = db.scalar(
        select(User).where(User.id == user_id)
    )

    if user is None:
        raise ValueError("User not found.")

    if user.role != "CUSTOMER":
        raise ValueError("Only customers can request verification.")

    if user.status != "ACTIVE":
        raise ValueError("Account must be active.")

    if user.verification_level == "VERIFIED":
        raise ValueError("Account is already verified.")

    existing_request = db.scalar(
        select(VerificationRequest).where(
            VerificationRequest.user_id == user_id,
            VerificationRequest.status == "PENDING",
        )
    )

    if existing_request:
        raise ValueError("You already have a pending verification request.")

    verification_request = VerificationRequest(
        user_id=user_id,
        identity_type=data.identity_type,
        identity_number=data.identity_number,
        status="PENDING",
        submitted_at=datetime.now(UTC),
    )

    db.add(verification_request)
    db.flush()

    return verification_request


def review_verification_request(
    db: Session,
    request_id: UUID,
    admin_id: UUID,
    decision: str,
) -> VerificationRequest:
    admin = db.scalar(
        select(User).where(User.id == admin_id)
    )

    if admin is None or admin.role != "ADMIN":
        raise ValueError("Only administrators can review requests.")

    if admin.status != "ACTIVE":
        raise ValueError("Administrator account is not active.")

    if decision not in ("APPROVED", "REJECTED"):
        raise ValueError("Decision must be APPROVED or REJECTED.")

    verification_request = db.scalar(
        select(VerificationRequest)
        .where(VerificationRequest.id == request_id)
        .with_for_update()
    )

    if verification_request is None:
        raise ValueError("Verification request not found.")

    if verification_request.status != "PENDING":
        raise ValueError("This request has already been reviewed.")

    user = db.scalar(
        select(User).where(User.id == verification_request.user_id)
    )

    if user is None:
        raise ValueError("Customer not found.")

    verification_request.status = decision
    verification_request.reviewed_by = admin_id
    verification_request.reviewed_at = datetime.now(UTC)

    if decision == "APPROVED":
        user.verification_level = "VERIFIED"

    db.flush()

    return verification_request