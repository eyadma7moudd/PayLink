from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import require_admin
from src.db.session import get_db
from src.main import app


@pytest.fixture
def client():
    admin = SimpleNamespace(
        id=uuid4(),
        role="ADMIN",
    )

    db = MagicMock()

    app.dependency_overrides[require_admin] = lambda: admin
    app.dependency_overrides[get_db] = lambda: db

    yield TestClient(app), db

    app.dependency_overrides.clear()


def test_admin_create_agent_success(client, monkeypatch):
    from src.api import agents as agents_api

    test_client, db = client

    agent_id = uuid4()

    agent = SimpleNamespace(
        id=agent_id,
        full_name="Test Agent",
        phone_number="01012345678",
        email="agent@example.com",
        role="AGENT",
        status="ACTIVE",
    )

    def fake_create_agent(db, data):
        return agent

    monkeypatch.setattr(
        agents_api,
        "create_agent",
        fake_create_agent,
    )

    response = test_client.post(
        "/agents",
        json={
            "full_name": "Test Agent",
            "phone_number": "01012345678",
            "email": "agent@example.com",
            "password": "StrongPass123",
        },
    )

    assert response.status_code == 201
    assert response.json()["message"] == "Agent created successfully."
    assert response.json()["agent"]["id"] == str(agent_id)
    assert response.json()["agent"]["role"] == "AGENT"
    assert response.json()["agent"]["status"] == "ACTIVE"

    db.commit.assert_called_once()

def test_create_agent_duplicate_details(client, monkeypatch):
    from src.api import agents as agents_api

    test_client, db = client

    def fake_create_agent(db, data):
        raise ValueError("Phone number or email is already registered.")

    monkeypatch.setattr(
        agents_api,
        "create_agent",
        fake_create_agent,
    )

    response = test_client.post(
        "/agents",
        json={
            "full_name": "Another Agent",
            "phone_number": "01012345678",
            "email": "existing@example.com",
            "password": "StrongPass123",
        },
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Phone number or email is already registered."
    }

    db.rollback.assert_called_once()

def test_create_agent_invalid_request(client):
    test_client, db = client

    response = test_client.post(
        "/agents",
        json={
            "full_name": "A",
            "phone_number": "01012345678",
            "email": "invalid-email",
            "password": "123",
        },
    )

    assert response.status_code == 422
    db.commit.assert_not_called()