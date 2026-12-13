# Docker Smoke Test

Start the containers from the project root:

```powershell
docker compose up -d --build
```

Run the smoke test:

```powershell
.\scripts\docker-smoke-test.ps1
```

The script verifies that PostgreSQL is healthy, FastAPI is running, `/health`
returns the expected response, and the biller routes are registered in the
OpenAPI document.

It does not run migrations or call external billers. The biller data routes can
remain unavailable until the database migration and runtime service wiring are
provided.
