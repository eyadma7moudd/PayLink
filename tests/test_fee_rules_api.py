from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user, require_admin
from src.db.session import get_db
from src.main import app
from src.models.biller import Biller
from src.models.fee_rule import FeeRule


@pytest.fixture
def client():
    admin = SimpleNamespace(id=uuid4(), role="ADMIN")
    biller_id = uuid4()
    fee_rule_id = uuid4()

    biller = Biller(
        id=biller_id,
        code="ELECTRICITY",
        name="Electricity",
        protocol="REST",
        base_url="https://example.com",
    )

    fee_rule = FeeRule(
        id=fee_rule_id,
        biller_id=biller_id,
        strategy_type="FIXED",
        parameters={"fee": "2.50"},
        updated_at=datetime.now(UTC),
    )

    db = MagicMock()
    db.get.return_value = fee_rule
    db.scalar.return_value = fee_rule
    db.scalars.return_value.all.return_value = [fee_rule]

    app.dependency_overrides[require_admin] = lambda: admin
    app.dependency_overrides[get_db] = lambda: db

    yield TestClient(app), db, biller, fee_rule

    app.dependency_overrides.clear()


def test_list_fee_rules(client):
    test_client, _, _, fee_rule = client

    response = test_client.get("/fees/rules")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == str(fee_rule.id)


def test_get_fee_rule_success(client):
    test_client, db, _, fee_rule = client

    response = test_client.get(f"/fees/rules/{fee_rule.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(fee_rule.id)
    db.get.assert_called_with(FeeRule, fee_rule.id)


def test_get_fee_rule_not_found(client):
    test_client, db, _, _ = client
    db.get.return_value = None

    response = test_client.get(f"/fees/rules/{uuid4()}")

    assert response.status_code == 404
    assert response.json() == {"detail": "Fee rule not found."}


def test_create_fee_rule_success(client):
    test_client, db, biller, _ = client
    db.get.return_value = biller
    db.scalar.return_value = None

    new_id = uuid4()

    def refresh_fee_rule(rule):
        rule.id = new_id

    db.refresh.side_effect = refresh_fee_rule

    response = test_client.post(
        "/fees/rules",
        json={
            "biller_id": str(biller.id),
            "strategy_type": "FIXED",
            "parameters": {"fee": "2.50"},
        },
    )

    assert response.status_code == 201
    assert response.json()["id"] == str(new_id)
    assert response.json()["parameters"] == {"fee": "2.50"}
    db.add.assert_called_once()
    db.commit.assert_called_once()


def test_create_fee_rule_biller_not_found(client):
    test_client, db, _, _ = client
    db.get.return_value = None

    response = test_client.post(
        "/fees/rules",
        json={
            "biller_id": str(uuid4()),
            "strategy_type": "FIXED",
            "parameters": {"fee": "2.50"},
        },
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Biller not found."}


def test_create_fee_rule_duplicate(client):
    test_client, db, biller, fee_rule = client
    db.get.return_value = biller
    db.scalar.return_value = fee_rule

    response = test_client.post(
        "/fees/rules",
        json={
            "biller_id": str(biller.id),
            "strategy_type": "FIXED",
            "parameters": {"fee": "2.50"},
        },
    )

    assert response.status_code == 409


def test_create_fee_rule_invalid_parameters(client):
    test_client, db, biller, _ = client
    db.get.return_value = biller
    db.scalar.return_value = None

    response = test_client.post(
        "/fees/rules",
        json={
            "biller_id": str(biller.id),
            "strategy_type": "PERCENTAGE",
            "parameters": {"rate": "0.015"},
        },
    )

    assert response.status_code == 400


def test_update_fee_rule_success(client):
    test_client, db, _, fee_rule = client

    response = test_client.put(
        f"/fees/rules/{fee_rule.id}",
        json={
            "strategy_type": "PERCENTAGE",
            "parameters": {
                "rate": "0.015",
                "minimum": "1.00",
            },
        },
    )

    assert response.status_code == 200
    assert response.json()["strategy_type"] == "PERCENTAGE"
    assert response.json()["parameters"]["rate"] == "0.015"
    db.commit.assert_called_once()


def test_update_fee_rule_not_found(client):
    test_client, db, _, _ = client
    db.get.return_value = None

    response = test_client.put(
        f"/fees/rules/{uuid4()}",
        json={
            "strategy_type": "FIXED",
            "parameters": {"fee": "2.50"},
        },
    )

    assert response.status_code == 404


def test_delete_fee_rule_success(client):
    test_client, db, _, fee_rule = client

    response = test_client.delete(f"/fees/rules/{fee_rule.id}")

    assert response.status_code == 204
    db.delete.assert_called_once_with(fee_rule)
    db.commit.assert_called_once()


def test_delete_fee_rule_not_found(client):
    test_client, db, _, _ = client
    db.get.return_value = None

    response = test_client.delete(f"/fees/rules/{uuid4()}")

    assert response.status_code == 404


def test_non_admin_cannot_access_fee_rules(client):
    test_client, _, _, _ = client

    # Remove the admin override so the real require_admin runs.
    app.dependency_overrides.pop(require_admin, None)

    # Authenticate as an agent.
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=uuid4(),
        role="AGENT",
    )

    response = test_client.get("/fees/rules")

    assert response.status_code == 403
    assert response.json() == {
        "detail": "Administrator access required."
    }