from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.db.session import get_db
from src.main import app

client = TestClient(app)


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def override_dependencies(mock_db):
    def override_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_db

    yield

    app.dependency_overrides.clear()

def test_resend_otp_success(
    mock_db,
    override_dependencies,
    monkeypatch,
):
    from src.api import auth

    user_id = uuid4()

    def mock_resend(db, requested_user_id):
        return "083921"

    monkeypatch.setattr(
        auth,
        "resend_registration_otp",
        mock_resend,
    )

    response = client.post(
        f"/auth/resend-otp?user_id={user_id}"
    )

    assert response.status_code == 200
    assert response.json() == {
        "message": "OTP resent successfully.",
        "user_id": str(user_id),
        "otp": "083921",
    }

    mock_db.commit.assert_called_once()

def test_resend_otp_user_not_found(
    mock_db,
    override_dependencies,
    monkeypatch,
):
    from src.api import auth

    user_id = uuid4()

    def mock_resend(db, requested_user_id):
        raise ValueError("User not found.")

    monkeypatch.setattr(
        auth,
        "resend_registration_otp",
        mock_resend,
    )

    response = client.post(
        f"/auth/resend-otp?user_id={user_id}"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "User not found."
    mock_db.rollback.assert_called_once()

def test_resend_otp_user_already_active(
    mock_db,
    override_dependencies,
    monkeypatch,
):
    from src.api import auth

    user_id = uuid4()

    def mock_resend(db, requested_user_id):
        raise ValueError("User is not awaiting verification.")

    monkeypatch.setattr(
        auth,
        "resend_registration_otp",
        mock_resend,
    )

    response = client.post(
        f"/auth/resend-otp?user_id={user_id}"
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "User is not awaiting verification."
    )
    mock_db.rollback.assert_called_once()

def test_resend_otp_cooldown(
    mock_db,
    override_dependencies,
    monkeypatch,
):
    from src.api import auth

    user_id = uuid4()

    def mock_resend(db, requested_user_id):
        raise ValueError(
            "Please wait before requesting another OTP."
        )

    monkeypatch.setattr(
        auth,
        "resend_registration_otp",
        mock_resend,
    )

    response = client.post(
        f"/auth/resend-otp?user_id={user_id}"
    )

    assert response.status_code == 429
    assert response.json()["detail"] == (
        "Please wait before requesting another OTP."
    )
    mock_db.rollback.assert_called_once()