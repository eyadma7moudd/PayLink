from fastapi.testclient import TestClient

from src.main import app

client = TestClient(app)


def test_health_check():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_custom_swagger_docs():
    response = client.get("/docs")

    assert response.status_code == 200
    assert "PayLink API - Swagger UI" in response.text
    assert "/openapi.json" in response.text
    assert "/static/swagger-ui-bundle.js" in response.text
    assert "/static/swagger-ui.css" in response.text

def test_openapi_schema():
    response = client.get("/openapi.json")

    assert response.status_code == 200

    schema = response.json()

    assert schema["info"]["title"] == "PayLink API"
    assert schema["info"]["version"] == "1.0.0"
    assert schema["openapi"] == "3.0.3"

    assert "/health" in schema["paths"]
    assert "/auth/register" in schema["paths"]
    assert "/auth/login" in schema["paths"]
    assert "/verification/requests" in schema["paths"]

def test_swagger_javascript_file():
    response = client.get("/static/swagger-ui-bundle.js")

    assert response.status_code == 200
    assert len(response.content) > 0


def test_swagger_css_file():
    response = client.get("/static/swagger-ui.css")

    assert response.status_code == 200
    assert len(response.content) > 0