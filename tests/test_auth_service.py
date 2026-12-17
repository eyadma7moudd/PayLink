from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from src.models.user import User
from src.models.wallet import Wallet
from src.schemas.auth import LoginRequest, RegisterRequest
from src.services.auth_service import (
    login_user,
    register_user,
    verify_registration_otp,
)


@pytest.fixture
def registration_data():
    return RegisterRequest(
        full_name="Test User",
        phone_number="01012345678",
        email="test@example.com",
        password="StrongPassword123!",
    )


@patch("src.services.auth_service.create_otp", return_value="123456")
@patch("src.services.auth_service.hash_password", return_value="hashed_password")
def test_register_user_success(mock_hash, mock_otp, registration_data):
    db = MagicMock()
    db.scalar.return_value = None

    user_id = uuid4()

    def assign_user_id(*args, **kwargs):
        user = db.add.call_args.args[0]
        user.id = user_id

    db.flush.side_effect = assign_user_id

    user, otp = register_user(db, registration_data)

    assert isinstance(user, User)
    assert user.full_name == "Test User"
    assert user.phone_number == "01012345678"
    assert user.email == "test@example.com"
    assert user.password_hash == "hashed_password"
    assert user.role == "CUSTOMER"
    assert user.status == "PENDING"
    assert user.verification_level == "BASIC"
    assert otp == "123456"

    assert db.add.call_count == 2

    added_user = db.add.call_args_list[0].args[0]
    added_wallet = db.add.call_args_list[1].args[0]

    assert added_user is user
    assert isinstance(added_wallet, Wallet)
    assert added_wallet.user_id == user_id
    assert added_wallet.currency == "EGP"
    db.flush.assert_called_once()
    mock_hash.assert_called_once_with("StrongPassword123!")
    mock_otp.assert_called_once_with(db, user.id)


def test_register_user_duplicate_phone(registration_data):
    db = MagicMock()
    db.scalar.return_value = User(
        id=uuid4(),
        full_name="Existing User",
        phone_number="01012345678",
        email="existing@example.com",
        password_hash="hashed_password",
        role="CUSTOMER",
        status="ACTIVE",
        verification_level="BASIC",
    )

    with pytest.raises(ValueError, match="Phone number is already registered"):
        register_user(db, registration_data)

    db.add.assert_not_called()
    db.flush.assert_not_called()

@patch("src.services.auth_service.verify_user_otp", return_value=True)
def test_verify_registration_otp_success(mock_verify):
    db = MagicMock()

    user = User(
        id=uuid4(),
        full_name="Test User",
        phone_number="01012345678",
        email="test@example.com",
        password_hash="hashed_password",
        role="CUSTOMER",
        status="PENDING",
        verification_level="BASIC",
    )

    db.scalar.return_value = user

    result = verify_registration_otp(db, user.id, "123456")

    assert result is True
    assert user.status == "ACTIVE"
    db.flush.assert_called_once()
    mock_verify.assert_called_once_with(db, user.id, "123456")


@patch("src.services.auth_service.verify_user_otp", return_value=False)
def test_verify_registration_otp_invalid(mock_verify):
    db = MagicMock()

    user = User(
        id=uuid4(),
        full_name="Test User",
        phone_number="01012345678",
        email="test@example.com",
        password_hash="hashed_password",
        role="CUSTOMER",
        status="PENDING",
        verification_level="BASIC",
    )

    db.scalar.return_value = user

    result = verify_registration_otp(db, user.id, "000000")

    assert result is False
    assert user.status == "PENDING"
    db.flush.assert_not_called()


def test_verify_registration_otp_user_not_found():
    db = MagicMock()
    db.scalar.return_value = None

    with pytest.raises(ValueError, match="User not found"):
        verify_registration_otp(db, uuid4(), "123456")


@patch("src.services.auth_service.verify_user_otp")
def test_verify_registration_otp_already_active(mock_verify):
    db = MagicMock()

    user = User(
        id=uuid4(),
        full_name="Test User",
        phone_number="01012345678",
        email="test@example.com",
        password_hash="hashed_password",
        role="CUSTOMER",
        status="ACTIVE",
        verification_level="BASIC",
    )

    db.scalar.return_value = user

    with pytest.raises(
        ValueError,
        match="User is not awaiting verification",
    ):
        verify_registration_otp(db, user.id, "123456")

    mock_verify.assert_not_called()
    db.flush.assert_not_called()

@pytest.fixture
def login_data():
    return LoginRequest(
        phone_number="01012345678",
        password="StrongPassword123",
    )


@patch("src.services.auth_service.create_access_token")
@patch("src.services.auth_service.verify_password", return_value=True)
def test_login_user_success(
    mock_verify, mock_token, login_data
):
    db = MagicMock()

    user = User(
        id=uuid4(),
        full_name="Test User",
        phone_number="01012345678",
        email="test@example.com",
        password_hash="hashed_password",
        role="CUSTOMER",
        status="ACTIVE",
        verification_level="BASIC",
    )

    db.scalar.return_value = user
    mock_token.return_value = "fake.jwt.token"

    result_user, token = login_user(db, login_data)

    assert result_user == user
    assert token == "fake.jwt.token"

    mock_verify.assert_called_once_with(
        "StrongPassword123",
        "hashed_password",
    )
    mock_token.assert_called_once_with(str(user.id))


@patch(
    "src.services.auth_service.verify_password",
    return_value=False,
)
def test_login_user_wrong_password(mock_verify, login_data):
    db = MagicMock()

    user = User(
        id=uuid4(),
        full_name="Test User",
        phone_number="01012345678",
        email="test@example.com",
        password_hash="hashed_password",
        role="CUSTOMER",
        status="ACTIVE",
        verification_level="BASIC",
    )

    db.scalar.return_value = user

    with pytest.raises(
        ValueError,
        match="Invalid phone number or password",
    ):
        login_user(db, login_data)


def test_login_user_unknown_phone(login_data):
    db = MagicMock()
    db.scalar.return_value = None

    with pytest.raises(
        ValueError,
        match="Invalid phone number or password",
    ):
        login_user(db, login_data)


@patch("src.services.auth_service.create_access_token")
@patch("src.services.auth_service.verify_password", return_value=True)
def test_login_user_unverified_account(
    mock_verify, mock_token, login_data
):
    db = MagicMock()

    user = User(
        id=uuid4(),
        full_name="Test User",
        phone_number="01012345678",
        email="test@example.com",
        password_hash="hashed_password",
        role="CUSTOMER",
        status="PENDING",
        verification_level="BASIC",
    )

    db.scalar.return_value = user

    with pytest.raises(
        ValueError,
        match="Account is not active",
    ):
        login_user(db, login_data)

    mock_token.assert_not_called()