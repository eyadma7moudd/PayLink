from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from src.api.dependencies import get_current_user, require_admin
from src.core.config import settings
from src.core.token import create_access_token
from src.models.user import User


@pytest.fixture
def active_customer():
    return User(
        id=uuid4(),
        full_name="Test Customer",
        phone_number="01012345678",
        email="customer@example.com",
        password_hash="hashed_password",
        role="CUSTOMER",
        status="ACTIVE",
        verification_level="BASIC",
    )


@pytest.fixture
def active_admin():
    return User(
        id=uuid4(),
        full_name="Test Admin",
        phone_number="01098765432",
        email="admin@example.com",
        password_hash="hashed_password",
        role="ADMIN",
        status="ACTIVE",
        verification_level="BASIC",
    )


def make_credentials(user_id):
    token = create_access_token(str(user_id))

    return HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials=token,
    )


def test_get_current_user_success(active_customer):
    db = MagicMock()
    db.scalar.return_value = active_customer

    credentials = make_credentials(active_customer.id)

    result = get_current_user(credentials, db)

    assert result == active_customer


def test_get_current_user_missing_token():
    db = MagicMock()

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(None, db)

    assert exc_info.value.status_code == 401


def test_get_current_user_invalid_token():
    db = MagicMock()

    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials="invalid.token.value",
    )

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(credentials, db)

    assert exc_info.value.status_code == 401
    db.scalar.assert_not_called()


def test_get_current_user_inactive_account(active_customer):
    db = MagicMock()
    active_customer.status = "PENDING"
    db.scalar.return_value = active_customer

    credentials = make_credentials(active_customer.id)

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(credentials, db)

    assert exc_info.value.status_code == 401


def test_require_admin_success(active_admin):
    result = require_admin(active_admin)

    assert result == active_admin


def test_require_admin_customer_forbidden(active_customer):
    with pytest.raises(HTTPException) as exc_info:
        require_admin(active_customer)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "Administrator access required."

def test_get_current_user_expired_token():
    db = MagicMock()

    expired_payload = {
        "sub": str(uuid4()),
        "exp": datetime.now(UTC) - timedelta(minutes=1),
    }

    expired_token = jwt.encode(
        expired_payload,
        settings.JWT_SECRET_KEY,
        algorithm="HS256",
    )

    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials=expired_token,
    )

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(credentials, db)

    assert exc_info.value.status_code == 401
    db.scalar.assert_not_called()