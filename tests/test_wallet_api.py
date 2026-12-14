from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user
from src.db.session import get_db
from src.main import app
from src.models.wallet import Wallet


@pytest.fixture
def client():
    user_id = uuid4()
    wallet_id = uuid4()
    wallet = Wallet(
        id=wallet_id,
        user_id=user_id,
        currency="EGP",
    )

    db = MagicMock()
    db.scalar.return_value = wallet

    current_user = SimpleNamespace(id=user_id)

    app.dependency_overrides[get_current_user] = lambda: current_user
    app.dependency_overrides[get_db] = lambda: db

    yield TestClient(app), wallet_id, db
    
    app.dependency_overrides.clear()


def test_wallet_balance_success(client, monkeypatch):
    from src.api import wallet as wallet_api
    client, wallet_id, _ = client

    monkeypatch.setattr(
        wallet_api,
        "get_wallet_balance",
        lambda db, wallet_id: {
            "available_balance": Decimal("150.00"),
            "held_balance": Decimal("50.00"),
        },
    )

    response = client.get("/wallet/balance")

    assert response.status_code == 200
    assert response.json() == {
        "wallet_id": str(wallet_id),
        "currency": "EGP",
        "available_balance": "150.00",
        "held_balance": "50.00",
    }

def test_wallet_balance_not_found(client):
    client, _, db = client
    db.scalar.return_value = None

    response = client.get("/wallet/balance")

    assert response.status_code == 404
    assert response.json() == {"detail": "Wallet not found."}

def test_wallet_history_success(client, monkeypatch):
    from src.api import wallet as wallet_api

    client, wallet_id, _ = client

    entry_id = uuid4()
    created_at = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)

    entry = SimpleNamespace(
        id=entry_id,
        reference="TOPUP-001",
        entry_type="CREDIT",
        bucket="AVAILABLE",
        amount=Decimal("100.00"),
        payment_id=None,
        top_up_id=uuid4(),
        hold_id=None,
        created_at=created_at,
    )

    monkeypatch.setattr(
        wallet_api,
        "get_wallet_history",
        lambda db, wallet_id, limit, offset: [entry],
    )

    response = client.get("/wallet/history")

    assert response.status_code == 200

    data = response.json()

    assert data["wallet_id"] == str(wallet_id)
    assert len(data["transactions"]) == 1

    transaction = data["transactions"][0]

    assert transaction["id"] == str(entry_id)
    assert transaction["reference"] == "TOPUP-001"
    assert transaction["entry_type"] == "CREDIT"
    assert transaction["bucket"] == "AVAILABLE"
    assert transaction["amount"] == "100.00"
    assert transaction["payment_id"] is None
    assert transaction["hold_id"] is None

def test_wallet_history_empty(client, monkeypatch):
    from src.api import wallet as wallet_api

    client, wallet_id, _ = client

    monkeypatch.setattr(
        wallet_api,
        "get_wallet_history",
        lambda db, wallet_id, limit, offset: [],
    )

    response = client.get("/wallet/history")

    assert response.status_code == 200
    assert response.json() == {
        "wallet_id": str(wallet_id),
        "transactions": [],
    }

def test_wallet_history_pagination(client, monkeypatch):
    from src.api import wallet as wallet_api

    test_client, _, _ = client
    captured = {}

    def fake_get_wallet_history(db, wallet_id, limit, offset):
        captured["limit"] = limit
        captured["offset"] = offset
        return []

    monkeypatch.setattr(
        wallet_api,
        "get_wallet_history",
        fake_get_wallet_history,
    )

    response = test_client.get("/wallet/history?limit=5&offset=10")

    assert response.status_code == 200
    assert captured["limit"] == 5
    assert captured["offset"] == 10

def test_wallet_history_not_found(client):
    test_client, _, db = client
    db.scalar.return_value = None

    response = test_client.get("/wallet/history")

    assert response.status_code == 404
    assert response.json() == {"detail": "Wallet not found."}