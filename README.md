# PayLink

PayLink is a digital wallet and bill payment system that allows customers to pay electricity, water, mobile top-up, and internet bills using digital wallets.

## Technology Stack

- Backend: Python 3.12, FastAPI
- Database: PostgreSQL 16
- ORM: SQLAlchemy
- Database migrations: Alembic
- Configuration: Pydantic Settings
- Deployment: Docker and Docker Compose
- Architecture: Modular Monolith

## Project Structure

- `src/`: Backend application modules
- `tests/`: Automated tests
- `mock_billers/`: Mock biller integrations
- `scripts/`: Development and deployment scripts
- `alembic/`: Database migrations
- `docs/`: Requirements, architecture, decisions, and deployment documentation

## Getting Started

### Prerequisites

- Docker Desktop
- Docker Compose
- Git

### 1. Clone the repository

```powershell
git clone <repository-url>
cd PayLink
```

### 2. Configure environment variables

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Update `.env` with appropriate local configuration and secure secrets.

Never commit `.env` or expose its secret values.

### 3. Build and start the application

```powershell
docker compose up -d --build
```

Docker Compose starts five services:

| Service | Description |
|---|---|
| `app` | FastAPI application |
| `db` | PostgreSQL database |
| `electroco` | ElectroCo mock biller |
| `aquaco` | AquaCo mock biller |
| `topupnet` | TopUpNet mock biller |

The application waits for its dependencies to become healthy before starting.

Alembic migrations are automatically applied when the application starts.

### 4. Verify the deployment

Check container status:

```powershell
docker compose ps
```

Check application health:

```powershell
Invoke-RestMethod http://localhost:8000/health
```

Check application and database readiness:

```powershell
Invoke-RestMethod http://localhost:8000/health/ready
```

Open the interactive API documentation:

`http://localhost:8000/docs`

### 5. Initialize demo data

Run the development seed script:

```powershell
docker compose exec app python -m scripts.dev_setup
```

This initializes demo users, wallets, and biller data.

**Important:** Demo credentials are for local development only. Never use predictable demo passwords in production.

## Environment Configuration

Application configuration is managed through Pydantic Settings.

Important environment variables include:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection |
| `JWT_SECRET_KEY` | JWT signing secret |
| `OTP_SECRET_KEY` | OTP security secret |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token lifetime |
| `ELECTROCO_BASE_URL` | ElectroCo service URL |
| `AQUACO_BASE_URL` | AquaCo service URL |
| `TOPUPNET_BASE_URL` | TopUpNet service URL |
| `TOPUPNET_CALLBACK_BASE_URL` | TopUpNet callback destination |

Additional mock-provider configuration is documented in `.env.example`.

## Configuration Management — FR-24

Administrators can manage application configuration settings.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/admin/config` | List configuration settings |
| GET | `/admin/config/{setting_key}` | Retrieve a setting |
| PUT | `/admin/config/{setting_key}` | Create or update a setting |

These endpoints require an authenticated administrator.

Configuration settings are stored in the `config_settings` table.

## Audit Logging — FR-25

PayLink provides a shared audit logging mechanism through:

```python
from src.audit.service import record
```

The `record()` helper allows application modules to record auditable actions within their existing database transactions.

Audit records are stored in the `audit_logs` table.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/admin/audit` | List audit records |
| GET | `/admin/audit/{audit_id}` | Retrieve an audit record |

These endpoints require an authenticated administrator.

## Biller API

Public catalog and inquiry endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/billers` | List active billers |
| GET | `/billers/{biller_id}/services` | List active services and required fields |
| POST | `/bill-inquiries` | Validate biller input and create an inquiry |
| POST | `/integrations/topupnet/callback` | Accept a TopUpNet callback |

Admin catalog endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/admin/billers` | Add a biller |
| PATCH | `/admin/billers/{biller_id}` | Edit biller configuration |
| PATCH | `/admin/billers/{biller_id}/status` | Enable or disable a biller |
| POST | `/admin/biller-services` | Add a biller service |
| PATCH | `/admin/biller-services/{service_id}` | Edit service fields and amount limits |
| PATCH | `/admin/biller-services/{service_id}/status` | Enable or disable a service |

Administrative endpoints require an authenticated user with the `ADMIN` role.

The complete API specification is available through Swagger UI at `/docs`.

## Mock Biller Services

The repository includes three FastAPI mock providers:

| Provider | Protocol | Port | Dockerfile |
|---|---|---|---|
| ElectroCo v2 | REST/JSON | 8101 | `Dockerfile.electroco` |
| AquaCo | SOAP-style XML | 8102 | `Dockerfile.aquaco` |
| TopUpNet | REST/JSON and asynchronous callbacks | 8103 | `Dockerfile.topupnet` |

All three providers expose `/health` endpoints.

Their Docker containers communicate with the application through the internal Docker Compose network.

For standalone adapter development, the mock providers can also be started individually:

```powershell
uvicorn mock_billers.electroco_service:app --port 8101
uvicorn mock_billers.aquaco_service:app --port 8102
uvicorn mock_billers.topupnet_service:app --port 8103
```

### Mock Provider Configuration

Mock provider settings are configured through `.env`.

- `ELECTROCO_MOCK_DELAY_SECONDS`: Simulates delayed ElectroCo responses.
- `ELECTROCO_MOCK_API_KEY`: Enables ElectroCo API-key validation.
- `ELECTROCO_MOCK_SIGNING_SECRET`: Enables ElectroCo signature validation.
- `AQUACO_MOCK_REFUSE_PAYMENTS`: Simulates AquaCo payment refusals.
- `AQUACO_MOCK_REFUSAL_REASON`: Configures the refusal reason.
- `TOPUPNET_MOCK_CALLBACKS_ENABLED`: Enables asynchronous callbacks.
- `TOPUPNET_MOCK_CALLBACK_DELAY_SECONDS`: Configures callback delay.

## Database Migrations

Alembic manages database schema changes.

The application automatically runs:

```powershell
alembic upgrade head
```

during container startup.

To inspect the current migration revision:

```powershell
docker compose exec app alembic current
```

To inspect migration history:

```powershell
docker compose exec app alembic history
```

## Testing

Run the automated test suite locally:

```powershell
python -m pytest
```

Run Ruff:

```powershell
ruff check src tests
```

Run the Docker deployment smoke test:

```powershell
.\scripts\docker-smoke-test.ps1
```

## Stopping the Application

Stop the containers:

```powershell
docker compose stop
```

Or remove the containers without deleting the database volume:

```powershell
docker compose down
```

**Warning:** Avoid `docker compose down -v` unless you intentionally want to delete the persistent PostgreSQL data.

## Deployment Documentation

Additional deployment information is available in:

- `docs/deployment-comparison.md`
- `docs/deployment-rollback.md`
- `docs/docker-smoke-test.md`