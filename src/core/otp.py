import hashlib
import hmac
import secrets

from src.core.config import settings


def generate_otp() -> str:
    """Generate a cryptographically secure six-digit OTP."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(otp: str) -> str:
    """Hash an OTP using HMAC-SHA256."""
    if not settings.OTP_SECRET_KEY:
        raise RuntimeError("OTP_SECRET_KEY is not configured.")

    return hmac.new(
        settings.OTP_SECRET_KEY.encode(),
        otp.encode(),
        hashlib.sha256,
    ).hexdigest()


def verify_otp(otp: str, stored_hash: str) -> bool:
    """Verify an OTP against its stored hash."""
    calculated_hash = hash_otp(otp)
    return hmac.compare_digest(calculated_hash, stored_hash)