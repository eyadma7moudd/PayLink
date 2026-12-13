import pytest

from src.core.config import settings
from src.core.otp import generate_otp, hash_otp, verify_otp


def test_generate_otp_returns_six_digits():
    otp = generate_otp()

    assert len(otp) == 6
    assert otp.isdigit()


def test_hash_otp_does_not_store_plain_code():
    otp = "083921"

    hashed_otp = hash_otp(otp)

    assert hashed_otp != otp
    assert len(hashed_otp) == 64


def test_same_otp_generates_same_hash():
    otp = "083921"

    assert hash_otp(otp) == hash_otp(otp)


def test_verify_correct_otp():
    otp = "083921"
    hashed_otp = hash_otp(otp)

    assert verify_otp(otp, hashed_otp) is True


def test_verify_incorrect_otp():
    hashed_otp = hash_otp("083921")

    assert verify_otp("123456", hashed_otp) is False


def test_hash_otp_fails_without_secret(monkeypatch):
    monkeypatch.setattr(settings, "OTP_SECRET_KEY", None)

    with pytest.raises(RuntimeError):
        hash_otp("083921")