from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from src.core.config import settings
from src.db.session import get_db
from src.schemas.auth import LoginRequest, RegisterRequest, VerifyOTPRequest
from src.services.auth_service import (
    login_user,
    register_user,
    resend_registration_otp,
    verify_registration_otp,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    data: RegisterRequest,
    db: Session = Depends(get_db),
):
    try:
        user, otp = register_user(db, data)

        db.commit()

        return {
            "message": "Registration successful. Please verify your phone number.",
            "user_id": str(user.id),
            "phone_number": user.phone_number,
            "otp": otp,
        }

    except ValueError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error

    except Exception:
        db.rollback()
        raise

@router.post("/verify-otp")
def verify_otp_endpoint(
    user_id: UUID,
    data: VerifyOTPRequest,
    db: Session = Depends(get_db),
):
    try:
        is_valid = verify_registration_otp(
            db,
            user_id,
            data.otp,
        )

        if not is_valid:
            # Save the failed attempt counter.
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired OTP.",
            )

        db.commit()

        return {
            "message": "Phone number verified successfully.",
            "user_id": str(user_id),
            "status": "ACTIVE",
        }

    except ValueError as error:
        db.rollback()

        if str(error) == "User not found.":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(error),
            ) from error

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error

    except Exception:
        db.rollback()
        raise

@router.post("/resend-otp")
def resend_otp_endpoint(
    user_id: UUID,
    db: Session = Depends(get_db),
):
    try:
        otp = resend_registration_otp(db, user_id)

        db.commit()

        return {
            "message": "OTP resent successfully.",
            "user_id": str(user_id),
            "otp": otp,
        }

    except ValueError as error:
        db.rollback()

        message = str(error)

        if message == "User not found.":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=message,
            ) from error

        if message == "User is not awaiting verification.":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=message,
            ) from error

        if message == "Please wait before requesting another OTP.":
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=message,
            ) from error

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message,
        ) from error

    except Exception:
        db.rollback()
        raise

@router.post("/login")
def login(
    data: LoginRequest,
    db: Session = Depends(get_db),
):
    try:
        user, token = login_user(db, data)

        return {
            "message": "Login successful.",
            "access_token": token,
            "token_type": "bearer",
            "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            "user": {
                "id": str(user.id),
                "full_name": user.full_name,
                "phone_number": user.phone_number,
                "role": user.role,
                "verification_level": user.verification_level,
            },
        }

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error),
        ) from error