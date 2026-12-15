from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.security import hash_password, verify_password
from src.core.token import create_access_token
from src.models.user import User
from src.schemas.auth import LoginRequest, RegisterRequest
from src.services.otp_service import (
    create_otp,
    resend_otp,
    verify_user_otp,
)
from src.services.wallet_service import create_wallet


def register_user(db: Session, data: RegisterRequest) -> tuple[User, str]:
    """Register a new customer and generate an OTP."""

    # 1. Check whether the phone number is already registered.
    existing_user = db.scalar(
        select(User).where(User.phone_number == data.phone_number)
    )

    if existing_user:
        raise ValueError("Phone number is already registered.")

    # 2. Create a new customer account.
    user = User(
        full_name=data.full_name,
        phone_number=data.phone_number,
        email=str(data.email),
        password_hash=hash_password(data.password),
        role="CUSTOMER",
        status="PENDING",
        verification_level="BASIC",
    )

    db.add(user)
    db.flush()
    create_wallet(db, user.id)

    # 3. Generate and store an OTP for phone verification.
    otp = create_otp(db, user.id)

    return user, otp

def verify_registration_otp(
    db: Session,
    user_id: UUID,
    submitted_otp: str,
) -> bool:
    user = db.scalar(
        select(User).where(User.id == user_id)
    )

    if user is None:
        raise ValueError("User not found.")

    if user.status != "PENDING":
        raise ValueError("User is not awaiting verification.")

    is_valid = verify_user_otp(db, user_id, submitted_otp)

    if not is_valid:
        return False

    user.status = "ACTIVE"
    db.flush()

    return True

def login_user(db: Session, data: LoginRequest) -> tuple[User, str]:
    user = db.scalar(
        select(User).where(User.phone_number == data.phone_number)
    )

    if user is None or not verify_password(
        data.password,
        user.password_hash,
    ):
        raise ValueError("Invalid phone number or password.")

    if user.status != "ACTIVE":
        raise ValueError("Account is not active. Please verify your phone number.")

    token = create_access_token(str(user.id))

    return user, token

def resend_registration_otp(db: Session, user_id: UUID) -> str:
    """Resend an OTP for a pending user."""

    user = db.scalar(
        select(User).where(User.id == user_id)
    )

    if user is None:
        raise ValueError("User not found.")

    if user.status != "PENDING":
        raise ValueError("User is not awaiting verification.")

    return resend_otp(db, user_id)