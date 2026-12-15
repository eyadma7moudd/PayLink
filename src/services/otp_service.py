from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from src.core.otp import generate_otp, hash_otp, verify_otp
from src.models.otp_code import OTPCode

OTP_EXPIRATION_MINUTES = 5
MAX_OTP_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60


def create_otp(db: Session, user_id: UUID) -> str:
    """Generate and store a new OTP for a user."""

    # Invalidate previous unverified OTPs.
    db.execute(
        delete(OTPCode).where(
            OTPCode.user_id == user_id,
            OTPCode.verified.is_(False),
        )
    )

    otp = generate_otp()

    otp_record = OTPCode(
        user_id=user_id,
        code_hash=hash_otp(otp),
        attempts=0,
        expires_at=datetime.now(UTC)
        + timedelta(minutes=OTP_EXPIRATION_MINUTES),
        verified=False,
    )

    db.add(otp_record)
    db.flush()

    return otp


def verify_user_otp(db: Session, user_id: UUID, submitted_otp: str) -> bool:
    """Verify a user's OTP."""

    otp_record = db.scalar(
        select(OTPCode)
        .where(
            OTPCode.user_id == user_id,
            OTPCode.verified.is_(False),
        )
        .with_for_update()
    )

    if otp_record is None:
        return False

    if otp_record.expires_at <= datetime.now(UTC):
        return False

    if otp_record.attempts >= MAX_OTP_ATTEMPTS:
        return False

    if not verify_otp(submitted_otp, otp_record.code_hash):
        otp_record.attempts += 1
        db.flush()
        return False

    otp_record.verified = True
    db.flush()

    return True

def resend_otp(db: Session, user_id: UUID) -> str:
    """Resend an OTP while enforcing the resend cooldown."""

    previous_otp = db.scalar(
        select(OTPCode)
        .where(
            OTPCode.user_id == user_id,
            OTPCode.verified.is_(False),
        )
        .with_for_update()
    )

    if previous_otp is not None:
        otp_created_at = previous_otp.expires_at - timedelta(
            minutes=OTP_EXPIRATION_MINUTES
        )

        elapsed_seconds = (
            datetime.now(UTC) - otp_created_at
        ).total_seconds()

        if elapsed_seconds < OTP_RESEND_COOLDOWN_SECONDS:
            raise ValueError("Please wait before requesting another OTP.")

    return create_otp(db, user_id)