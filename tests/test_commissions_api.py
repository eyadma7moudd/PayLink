from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user, require_admin
from src.db.session import get_db
from src.main import app
from src.models.commission import Commission


@pytest.fixture
def client():
    agent_id = uuid4()
    commission_id = uuid4()

    admin = SimpleNamespace(id=uuid4(), role="ADMIN")
    agent = SimpleNamespace(id=agent_id, role="AGENT")

    commission = Commission(
        id=commission_id,
        payment_id=uuid4(),
        agent_id=agent_id,
        amount=Decimal("4.00"),
        credited_at=datetime(2026, 12, 16, 12, 0, tzinfo=UTC),
    )

    db = MagicMock()
    db.get.return_value = commission
    db.scalar.return_value = 1
    db.scalars.return_value.all.return_value = [commission]

    app.dependency_overrides[require_admin] = lambda: admin
    app.dependency_overrides[get_current_user] = lambda: agent
    app.dependency_overrides[get_db] = lambda: db

    yield TestClient(app), db, commission, admin, agent

    app.dependency_overrides.clear()


def test_admin_can_list_commissions(client):
    test_client, _, commission, _, _ = client

    response = test_client.get("/commissions")

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 1
    assert len(data["commissions"]) == 1
    assert data["commissions"][0]["id"] == str(commission.id)
    assert data["commissions"][0]["amount"] == "4.00"


def test_admin_can_get_commission(client):
    test_client, db, commission, _, _ = client

    response = test_client.get(
        f"/commissions/{commission.id}"
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(commission.id)

    db.get.assert_called_once_with(Commission, commission.id)


def test_get_commission_not_found(client):
    test_client, db, _, _, _ = client
    db.get.return_value = None

    response = test_client.get(
        f"/commissions/{uuid4()}"
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Commission not found."
    }


def test_agent_can_list_own_commissions(client):
    test_client, _, commission, _, agent = client

    response = test_client.get("/agents/me/commissions")

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 1
    assert len(data["commissions"]) == 1
    assert data["commissions"][0]["agent_id"] == str(agent.id)
    assert data["commissions"][0]["id"] == str(commission.id)


def test_non_agent_cannot_access_agent_commissions(client):
    test_client, _, _, admin, _ = client

    app.dependency_overrides[get_current_user] = lambda: admin

    response = test_client.get("/agents/me/commissions")

    assert response.status_code == 403
    assert response.json() == {
        "detail": "Agent access required."
    }


def test_commission_pagination(client):
    test_client, db, _, _, _ = client

    response = test_client.get(
        "/commissions?limit=5&offset=10"
    )

    assert response.status_code == 200

    statement = db.scalars.call_args.args[0]

    assert statement._limit_clause.value == 5
    assert statement._offset_clause.value == 10


def test_agent_commission_pagination(client):
    test_client, db, _, _, _ = client

    response = test_client.get(
        "/agents/me/commissions?limit=5&offset=10"
    )

    assert response.status_code == 200

    statement = db.scalars.call_args.args[0]

    assert statement._limit_clause.value == 5
    assert statement._offset_clause.value == 10