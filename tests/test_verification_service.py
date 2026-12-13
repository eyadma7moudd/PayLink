from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from src.models.user import User
from src.models.verification_request import VerificationRequest
from src.schemas.verification import VerificationRequestCreate
from src.services.verification_service import (
    review_verification_request,
    submit_verification_request,
)


@pytest.fixture
def customer():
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
def admin():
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


@pytest.fixture
def verification_data():
    return VerificationRequestCreate(
        identity_type="NATIONAL_ID",
        identity_number="12345678901234",
    )


def test_submit_verification_request_success(
    customer, verification_data
):
    db = MagicMock()
    db.scalar.side_effect = [customer, None]

    result = submit_verification_request(
        db, customer.id, verification_data
    )

    assert isinstance(result, VerificationRequest)
    assert result.user_id == customer.id
    assert result.identity_type == "NATIONAL_ID"
    assert result.identity_number == "12345678901234"
    assert result.status == "PENDING"
    assert result.reviewed_by is None
    assert result.reviewed_at is None
    assert isinstance(result.submitted_at, datetime)

    db.add.assert_called_once_with(result)
    db.flush.assert_called_once()


def test_submit_verification_request_duplicate_pending(
    customer, verification_data
):
    db = MagicMock()
    existing_request = VerificationRequest(
        id=uuid4(),
        user_id=customer.id,
        identity_type="NATIONAL_ID",
        identity_number="12345678901234",
        status="PENDING",
        submitted_at=datetime.now(UTC),
    )

    db.scalar.side_effect = [customer, existing_request]

    with pytest.raises(
        ValueError,
        match="already have a pending verification request",
    ):
        submit_verification_request(
            db, customer.id, verification_data
        )

    db.add.assert_not_called()
    db.flush.assert_not_called()


def test_submit_verification_request_non_customer(
    verification_data,
):
    db = MagicMock()
    agent = User(
        id=uuid4(),
        full_name="Test Agent",
        phone_number="01011111111",
        email="agent@example.com",
        password_hash="hashed_password",
        role="AGENT",
        status="ACTIVE",
        verification_level="BASIC",
    )

    db.scalar.return_value = agent

    with pytest.raises(
        ValueError,
        match="Only customers can request verification",
    ):
        submit_verification_request(
            db, agent.id, verification_data
        )

    db.add.assert_not_called()


def test_review_verification_request_approval(
    customer, admin
):
    db = MagicMock()

    verification_request = VerificationRequest(
        id=uuid4(),
        user_id=customer.id,
        identity_type="NATIONAL_ID",
        identity_number="12345678901234",
        status="PENDING",
        submitted_at=datetime.now(UTC),
    )

    db.scalar.side_effect = [
        admin,
        verification_request,
        customer,
    ]

    result = review_verification_request(
        db,
        verification_request.id,
        admin.id,
        "APPROVED",
    )

    assert result.status == "APPROVED"
    assert result.reviewed_by == admin.id
    assert result.reviewed_at is not None
    assert customer.verification_level == "VERIFIED"

    db.flush.assert_called_once()


def test_review_verification_request_rejection(
    customer, admin
):
    db = MagicMock()

    verification_request = VerificationRequest(
        id=uuid4(),
        user_id=customer.id,
        identity_type="NATIONAL_ID",
        identity_number="12345678901234",
        status="PENDING",
        submitted_at=datetime.now(UTC),
    )

    db.scalar.side_effect = [
        admin,
        verification_request,
        customer,
    ]

    result = review_verification_request(
        db,
        verification_request.id,
        admin.id,
        "REJECTED",
    )

    assert result.status == "REJECTED"
    assert result.reviewed_by == admin.id
    assert result.reviewed_at is not None

    # Rejection must not upgrade the customer.
    assert customer.verification_level == "BASIC"

    db.flush.assert_called_once()


def test_review_verification_request_non_admin(
    customer,
):
    db = MagicMock()

    db.scalar.return_value = customer

    with pytest.raises(
        ValueError,
        match="Only administrators can review requests",
    ):
        review_verification_request(
            db,
            uuid4(),
            customer.id,
            "APPROVED",
        )

    db.flush.assert_not_called()


def test_review_verification_request_already_reviewed(
    customer, admin
):
    db = MagicMock()

    verification_request = VerificationRequest(
        id=uuid4(),
        user_id=customer.id,
        identity_type="NATIONAL_ID",
        identity_number="12345678901234",
        status="APPROVED",
        submitted_at=datetime.now(UTC),
        reviewed_by=admin.id,
        reviewed_at=datetime.now(UTC),
    )

    db.scalar.side_effect = [
        admin,
        verification_request,
    ]

    with pytest.raises(
        ValueError,
        match="already been reviewed",
    ):
        review_verification_request(
            db,
            verification_request.id,
            admin.id,
            "REJECTED",
        )

    db.flush.assert_not_called()

def test_submit_verification_request_user_not_found(verification_data):
    db = MagicMock()
    db.scalar.return_value = None

    with pytest.raises(ValueError, match="User not found"):
        submit_verification_request(
            db,
            uuid4(),
            verification_data,
        )

    db.add.assert_not_called()
    db.flush.assert_not_called()

def test_submit_verification_request_inactive_customer(
    customer, verification_data
):
    db = MagicMock()
    customer.status = "PENDING"
    db.scalar.return_value = customer

    with pytest.raises(ValueError, match="Account must be active"):
        submit_verification_request(
            db,
            customer.id,
            verification_data,
        )

    db.add.assert_not_called()
    db.flush.assert_not_called()

def test_submit_verification_request_already_verified(
    customer, verification_data
):
    db = MagicMock()
    customer.verification_level = "VERIFIED"
    db.scalar.return_value = customer

    with pytest.raises(ValueError, match="already verified"):
        submit_verification_request(
            db,
            customer.id,
            verification_data,
        )

    db.add.assert_not_called()
    db.flush.assert_not_called()

def test_review_verification_request_inactive_admin(
    admin,
):
    db = MagicMock()
    admin.status = "PENDING"
    db.scalar.return_value = admin

    with pytest.raises(
        ValueError,
        match="Administrator account is not active",
    ):
        review_verification_request(
            db,
            uuid4(),
            admin.id,
            "APPROVED",
        )

    db.flush.assert_not_called()

def test_review_verification_request_invalid_decision(admin):
    db = MagicMock()
    db.scalar.return_value = admin

    with pytest.raises(
        ValueError,
        match="Decision must be APPROVED or REJECTED",
    ):
        review_verification_request(
            db,
            uuid4(),
            admin.id,
            "PENDING",
        )

    db.flush.assert_not_called()

def test_review_verification_request_not_found(admin):
    db = MagicMock()
    db.scalar.side_effect = [admin, None]

    with pytest.raises(
        ValueError,
        match="Verification request not found",
    ):
        review_verification_request(
            db,
            uuid4(),
            admin.id,
            "APPROVED",
        )

    db.flush.assert_not_called()

def test_review_verification_request_customer_not_found(admin):
    db = MagicMock()

    verification_request = VerificationRequest(
        id=uuid4(),
        user_id=uuid4(),
        identity_type="NATIONAL_ID",
        identity_number="12345678901234",
        status="PENDING",
        submitted_at=datetime.now(UTC),
    )

    db.scalar.side_effect = [
        admin,
        verification_request,
        None,
    ]

    with pytest.raises(
        ValueError,
        match="Customer not found",
    ):
        review_verification_request(
            db,
            verification_request.id,
            admin.id,
            "APPROVED",
        )

    db.flush.assert_not_called()