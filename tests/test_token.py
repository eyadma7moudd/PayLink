from datetime import UTC, datetime, timedelta

import jwt
import pytest

from src.core.config import settings
from src.core.token import (
    create_access_token,
    decode_access_token,
)


def test_create_access_token():
    token = create_access_token("user-123")

    assert isinstance(token, str)

    payload = decode_access_token(token)

    assert payload["sub"] == "user-123"
    assert "exp" in payload


def test_decode_expired_token():
    expired_payload = {
        "sub": "user-123",
        "exp": datetime.now(UTC) - timedelta(minutes=1),
    }

    token = jwt.encode(
        expired_payload,
        settings.JWT_SECRET_KEY,
        algorithm="HS256",
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


def test_decode_invalid_token():
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token("invalid.token.value")