from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch
from uuid import uuid4

from src.models.otp_code import OTPCode
from src.services.otp_service import create_otp, verify_user_otp


def make_otp_record(
    expired=False,
    attempts=0,
    verified=False,
):
    return MagicMock(
        spec=OTPCode,
        user_id=uuid4(),
        code_hash="stored_hash",
        attempts=attempts,
        expires_at=(
            datetime.now(UTC) - timedelta(minutes=1)
            if expired
            else datetime.now(UTC) + timedelta(minutes=5)
        ),
        verified=verified,
    )


@patch("src.services.otp_service.hash_otp")
@patch("src.services.otp_service.generate_otp")
def test_create_otp(mock_generate, mock_hash):
    db = MagicMock()
    user_id = uuid4()

    mock_generate.return_value = "083921"
    mock_hash.return_value = "hashed_code"

    result = create_otp(db, user_id)

    assert result == "083921"
    db.execute.assert_called_once()
    db.add.assert_called_once()

    otp_record = db.add.call_args[0][0]

    assert otp_record.user_id == user_id
    assert otp_record.code_hash == "hashed_code"
    assert otp_record.attempts == 0
    assert otp_record.verified is False
    assert otp_record.expires_at > datetime.now(UTC)


def test_verify_otp_no_record():
    db = MagicMock()
    db.scalar.return_value = None

    result = verify_user_otp(db, uuid4(), "083921")

    assert result is False


def test_verify_otp_expired():
    db = MagicMock()
    db.scalar.return_value = make_otp_record(expired=True)

    result = verify_user_otp(db, uuid4(), "083921")

    assert result is False


def test_verify_otp_max_attempts():
    db = MagicMock()
    db.scalar.return_value = make_otp_record(attempts=5)

    result = verify_user_otp(db, uuid4(), "083921")

    assert result is False


@patch("src.services.otp_service.verify_otp", return_value=False)
def test_verify_otp_wrong_code(mock_verify):
    db = MagicMock()
    otp_record = make_otp_record()
    db.scalar.return_value = otp_record

    result = verify_user_otp(db, uuid4(), "123456")

    assert result is False
    assert otp_record.attempts == 1
    db.flush.assert_called_once()


@patch("src.services.otp_service.verify_otp", return_value=True)
def test_verify_otp_correct_code(mock_verify):
    db = MagicMock()
    otp_record = make_otp_record()
    db.scalar.return_value = otp_record

    result = verify_user_otp(db, uuid4(), "083921")

    assert result is True
    assert otp_record.verified is True
    db.flush.assert_called_once()