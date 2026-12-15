# PayLink

PayLink is a digital wallet and bill payment system.

## Technology Stack

- Backend: Python (FastAPI)
- Database: PostgreSQL
- Architecture: Modular Monolith

## Project Structure

- src/: Backend application modules
- tests/: Automated tests
- docs/: Requirements, diagrams, decisions, and reports

## Getting Started

Create a local environment file and install the dependencies:

```powershell
Copy-Item .env.example .env
python -m pip install -r requirements.txt
```

Start the API from the project root:

```powershell
uvicorn src.main:app --reload --port 8000
```

The API health check is available at `http://localhost:8000/health`. Interactive
OpenAPI documentation is available at `http://localhost:8000/docs`.

## Biller API

Public catalog and inquiry endpoints:

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/billers` | List active billers |
| GET | `/billers/{biller_id}/services` | List active services and required fields |
| POST | `/bill-inquiries` | Validate biller input and create a bill inquiry |
| POST | `/integrations/topupnet/callback` | Accept a TopUpNet callback |

Admin catalog endpoints require a JWT for an active user with the `ADMIN` role:

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/admin/billers` | Add a biller |
| PATCH | `/admin/billers/{biller_id}` | Edit biller configuration |
| PATCH | `/admin/billers/{biller_id}/status` | Enable or disable a biller |
| POST | `/admin/biller-services` | Add a biller service |
| PATCH | `/admin/biller-services/{service_id}` | Edit service fields and amount limits |
| PATCH | `/admin/biller-services/{service_id}/status` | Enable or disable a service |

The request and response schemas, authentication requirements, and error
responses are published in the Swagger UI at `/docs`.

## Mock biller services

The repository includes three standalone FastAPI mock providers. They use the
same contracts as the production adapters and expose `/health` endpoints:

| Provider | Protocol | Default port | Dockerfile |
| --- | --- | --- | --- |
| ElectroCo v2 | REST/JSON | 8101 | `Dockerfile.electroco` |
| AquaCo | SOAP-style XML | 8102 | `Dockerfile.aquaco` |
| TopUpNet | REST/JSON and asynchronous callbacks | 8103 | `Dockerfile.topupnet` |

Run each mock provider in a separate terminal during local adapter testing:

```powershell
uvicorn mock_billers.electroco_service:app --port 8101
uvicorn mock_billers.aquaco_service:app --port 8102
uvicorn mock_billers.topupnet_service:app --port 8103
```

The corresponding API routes are:

- ElectroCo: `POST /v2/inquiries`, `POST /v2/payments`, `GET /v2/payments/status`
- AquaCo: `POST /soap/bills`
- TopUpNet: `POST /v1/topups/inquiry`, `POST /v1/topups`, `GET /v1/topups/status`

Set provider credentials and default adapter settings in `.env` using the
variables in `.env.example`. The biller `base_url` stored through the admin
catalog is used as the runtime endpoint. For resilience testing, set
`ELECTROCO_MOCK_DELAY_SECONDS` to a value greater than the adapter timeout;
leave it at `0` for normal development. Set `AQUACO_MOCK_REFUSE_PAYMENTS=true`
and optionally configure `AQUACO_MOCK_REFUSAL_REASON` to exercise a biller
refusal. Set `ELECTROCO_MOCK_SIGNING_SECRET` and
`ELECTROCO_MOCK_API_KEY` to enable ElectroCo v2 signature and API-key checks.
Set `TOPUPNET_MOCK_CALLBACKS_ENABLED=true` and configure
`TOPUPNET_CALLBACK_BASE_URL` to make the TopUpNet mock send a delayed success
callback to the PayLink API.
Adapter integration tests are in
`tests/test_mock_biller_integration.py`; the complete test suite runs with:

```powershell
python -m pytest
```
