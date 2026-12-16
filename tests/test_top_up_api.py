from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user
from src.db.session import get_db
from src.main import app


@pytest.fixture
def setup_client():
    user_id = uuid4()
    wallet_id = uuid4()

    db = MagicMock()

    current_user = SimpleNamespace(
        id=user_id,
        role="CUSTOMER",
        status="ACTIVE",
    )

    app.dependency_overrides[get_current_user] = lambda: current_user
    app.dependency_overrides[get_db] = lambda: db

    yield TestClient(app), db, current_user, wallet_id

    app.dependency_overrides.clear()


def test_customer_card_top_up_success(setup_client, monkeypatch):
    from src.api import wallet as wallet_api

    client, db, current_user, wallet_id = setup_client

    wallet = SimpleNamespace(
        id=wallet_id,
        user_id=current_user.id,
        currency="EGP",
    )

    top_up = SimpleNamespace(
        id=uuid4(),
        wallet_id=wallet_id,
        agent_id=None,
        method="CARD",
        amount=Decimal("100.00"),
        status="COMPLETED",
    )

    db.scalar.return_value = wallet

    monkeypatch.setattr(
        wallet_api,
        "process_top_up",
        lambda db, wallet, current_user, amount, method: top_up,
        raising=False,
    )

    response = client.post(
        "/wallet/top-ups",
        json={
            "amount": "100.00",
            "method": "CARD",
        },
    )

    assert response.status_code == 201
    assert response.json()["status"] == "COMPLETED"
    assert response.json()["amount"] == "100.00"


def test_customer_cannot_use_cash_top_up(setup_client):
    client, _, _, _ = setup_client

    response = client.post(
        "/wallet/top-ups",
        json={
            "amount": "100.00",
            "method": "CASH",
        },
    )

    assert response.status_code == 403


def test_customer_cannot_top_up_another_wallet(setup_client):
    client, _, _, _ = setup_client

    response = client.post(
        "/wallet/top-ups",
        json={
            "amount": "100.00",
            "method": "CARD",
            "target_user_id": str(uuid4()),
        },
    )

    assert response.status_code == 403


@pytest.mark.parametrize("amount", ["0", "-10", "-0.01"])
def test_top_up_rejects_invalid_amount(setup_client, amount):
    client, _, _, _ = setup_client

    response = client.post(
        "/wallet/top-ups",
        json={
            "amount": amount,
            "method": "CARD",
        },
    )

    assert response.status_code == 422


def test_agent_cannot_use_card_top_up(setup_client):
    client, _, current_user, _ = setup_client

    current_user.role = "AGENT"

    response = client.post(
        "/wallet/top-ups",
        json={
            "amount": "100.00",
            "method": "CARD",
        },
    )

    assert response.status_code == 403

def test_agent_cash_top_up_success(setup_client, monkeypatch):
    from src.api import wallet as wallet_api

    client, db, current_user, wallet_id = setup_client
    current_user.role = "AGENT"

    target_user_id = uuid4()

    db.get.return_value = SimpleNamespace(
    id=target_user_id,
    role="CUSTOMER",
    status="ACTIVE",
)

    wallet = SimpleNamespace(
        id=wallet_id,
        user_id=target_user_id,
        currency="EGP",
    )

    top_up = SimpleNamespace(
        id=uuid4(),
        wallet_id=wallet_id,
        agent_id=current_user.id,
        method="CASH",
        amount=Decimal("100.00"),
        status="COMPLETED",
    )

    db.scalar.return_value = wallet

    monkeypatch.setattr(
        wallet_api,
        "process_top_up",
        lambda db, wallet, current_user, amount, method: top_up,
        raising=False,
    )

    response = client.post(
        "/wallet/top-ups",
        json={
            "amount": "100.00",
            "method": "CASH",
            "target_user_id": str(target_user_id),
        },
    )

    assert response.status_code == 201
    assert response.json()["status"] == "COMPLETED"
    assert response.json()["method"] == "CASH"

def test_card_payment_failure_returns_bad_request(
    setup_client, monkeypatch
):
    from src.api import wallet as wallet_api

    client, db, current_user, wallet_id = setup_client

    wallet = SimpleNamespace(
        id=wallet_id,
        user_id=current_user.id,
        currency="EGP",
    )

    db.scalar.return_value = wallet

    def fail_card_payment(db, wallet, current_user, amount, method):
        raise ValueError("Card payment failed.")

    monkeypatch.setattr(
        wallet_api,
        "process_top_up",
        fail_card_payment,
        raising=False,
    )

    response = client.post(
        "/wallet/top-ups",
        json={
            "amount": "100.00",
            "method": "CARD",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Card payment failed."

def test_database_commit_failure_rolls_back(setup_client, monkeypatch):
    from src.api import wallet as wallet_api

    client, db, current_user, wallet_id = setup_client

    wallet = SimpleNamespace(
        id=wallet_id,
        user_id=current_user.id,
        currency="EGP",
    )

    top_up = SimpleNamespace(
        id=uuid4(),
        wallet_id=wallet_id,
        agent_id=None,
        method="CARD",
        amount=Decimal("100.00"),
        status="COMPLETED",
    )

    db.scalar.return_value = wallet
    db.commit.side_effect = RuntimeError("Database commit failed.")

    monkeypatch.setattr(
        wallet_api,
        "process_top_up",
        lambda db, wallet, current_user, amount, method: top_up,
    )

    with pytest.raises(RuntimeError, match="Database commit failed"):
        client.post(
            "/wallet/top-ups",
            json={"amount": "100.00", "method": "CARD"},
        )

    db.rollback.assert_called_once()