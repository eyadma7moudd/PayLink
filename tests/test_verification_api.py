from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user, require_admin
from src.db.session import get_db
from src.main import app
from src.models.user import User
from src.models.verification_request import VerificationRequest

client = TestClient(app)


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
        verification_level=None,
    )


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def override_dependencies(active_customer, mock_db):
    def override_customer():
        return active_customer

    def override_db():
        yield mock_db

    app.dependency_overrides[get_current_user] = override_customer
    app.dependency_overrides[get_db] = override_db

    yield

    app.dependency_overrides.clear()

def test_get_basic_account_verification(
    active_customer,
    override_dependencies,
):
    response = client.get("/verification/account")

    assert response.status_code == 200
    assert response.json() == {
        "verification_level": "BASIC",
        "daily_payment_limit": 5000,
    }

def test_get_verified_account_verification(
    active_customer,
    override_dependencies,
):
    active_customer.verification_level = "VERIFIED"

    response = client.get("/verification/account")

    assert response.status_code == 200
    assert response.json() == {
        "verification_level": "VERIFIED",
        "daily_payment_limit": 30000,
    }

def test_submit_verification_request(
    active_customer,
    mock_db,
    override_dependencies,
    monkeypatch,
):
    from src.api import verification

    request_id = uuid4()

    def mock_submit(db, user_id, data):
        assert user_id == active_customer.id
        assert data.identity_type == "NATIONAL_ID"
        assert data.identity_number == "12345678901234"

        return VerificationRequest(
            id=request_id,
            user_id=user_id,
            identity_type=data.identity_type,
            identity_number=data.identity_number,
            status="PENDING",
            submitted_at=__import__("datetime").datetime.now(
                __import__("datetime").UTC
            ),
            reviewed_at=None,
        )

    monkeypatch.setattr(
        verification,
        "submit_verification_request",
        mock_submit,
    )

    response = client.post(
        "/verification/requests",
        json={
            "identity_type": "NATIONAL_ID",
            "identity_number": "12345678901234",
        },
    )

    assert response.status_code == 201
    assert response.json()["status"] == "PENDING"
    assert response.json()["identity_type"] == "NATIONAL_ID"
    assert "identity_number" not in response.json()

    mock_db.commit.assert_called_once()
    mock_db.refresh.assert_called_once()

def test_submit_duplicate_verification_request(
    active_customer,
    mock_db,
    override_dependencies,
    monkeypatch,
):
    from src.api import verification

    def mock_submit(db, user_id, data):
        raise ValueError(
            "You already have a pending verification request."
        )

    monkeypatch.setattr(
        verification,
        "submit_verification_request",
        mock_submit,
    )

    response = client.post(
        "/verification/requests",
        json={
            "identity_type": "NATIONAL_ID",
            "identity_number": "12345678901234",
        },
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "You already have a pending verification request."
    }

    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()

def test_customer_cannot_list_pending_requests(
    override_dependencies,
):
    response = client.get("/verification/requests")

    assert response.status_code == 403
    assert response.json() == {
        "detail": "Administrator access required."
    }

def test_admin_can_list_pending_requests(
    active_admin,
    mock_db,
    override_dependencies,
):
    app.dependency_overrides[require_admin] = lambda: active_admin

    mock_request = VerificationRequest(
        id=uuid4(),
        user_id=uuid4(),
        identity_type="NATIONAL_ID",
        identity_number="12345678901234",
        status="PENDING",
        submitted_at=datetime.now(UTC),
        reviewed_at=None,
    )

    mock_db.scalars.return_value.all.return_value = [mock_request]

    response = client.get("/verification/requests")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["status"] == "PENDING"
    assert response.json()[0]["identity_type"] == "NATIONAL_ID"
    assert "identity_number" not in response.json()[0]

def test_admin_can_approve_verification_request(
    active_admin,
    mock_db,
    override_dependencies,
    monkeypatch,
):
    from src.api import verification

    app.dependency_overrides[require_admin] = lambda: active_admin

    request_id = uuid4()

    mock_request = VerificationRequest(
        id=request_id,
        user_id=uuid4(),
        identity_type="NATIONAL_ID",
        identity_number="12345678901234",
        status="APPROVED",
        submitted_at=datetime.now(UTC),
        reviewed_at=datetime.now(UTC),
    )

    def mock_review(db, request_id_arg, admin_id, decision):
        assert request_id_arg == request_id
        assert admin_id == active_admin.id
        assert decision == "APPROVED"

        return mock_request

    monkeypatch.setattr(
        verification,
        "review_verification_request",
        mock_review,
    )

    response = client.post(
        f"/verification/requests/{request_id}/review",
        json={"decision": "APPROVED"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "APPROVED"
    assert response.json()["reviewed_at"] is not None

    mock_db.commit.assert_called_once()
    mock_db.refresh.assert_called_once()

def test_admin_can_reject_verification_request(
    active_admin,
    mock_db,
    override_dependencies,
    monkeypatch,
):
    from src.api import verification

    app.dependency_overrides[require_admin] = lambda: active_admin

    request_id = uuid4()

    mock_request = VerificationRequest(
        id=request_id,
        user_id=uuid4(),
        identity_type="NATIONAL_ID",
        identity_number="12345678901234",
        status="REJECTED",
        submitted_at=datetime.now(UTC),
        reviewed_at=datetime.now(UTC),
    )

    def mock_review(db, request_id_arg, admin_id, decision):
        assert request_id_arg == request_id
        assert admin_id == active_admin.id
        assert decision == "REJECTED"

        return mock_request

    monkeypatch.setattr(
        verification,
        "review_verification_request",
        mock_review,
    )

    response = client.post(
        f"/verification/requests/{request_id}/review",
        json={"decision": "REJECTED"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "REJECTED"
    assert response.json()["reviewed_at"] is not None

    mock_db.commit.assert_called_once()
    mock_db.refresh.assert_called_once()

def test_admin_review_nonexistent_request(
    active_admin,
    mock_db,
    override_dependencies,
    monkeypatch,
):
    from src.api import verification

    app.dependency_overrides[require_admin] = lambda: active_admin

    def mock_review(db, request_id, admin_id, decision):
        raise ValueError("Verification request not found.")

    monkeypatch.setattr(
        verification,
        "review_verification_request",
        mock_review,
    )

    request_id = uuid4()

    response = client.post(
        f"/verification/requests/{request_id}/review",
        json={"decision": "APPROVED"},
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Verification request not found."
    }

    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()