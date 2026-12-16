# PayLink Deployment Rollback Guide

## 1. Purpose

This document describes how to recover PayLink after an unsuccessful deployment.

It covers:

- Application container rollback.
- PostgreSQL database backup.
- Database restoration.
- Alembic migration rollback.
- Post-rollback verification.

The deployment uses Docker Compose, FastAPI, PostgreSQL 16, and Alembic.

## 2. Important Safety Rules

Before performing a rollback:

1. Identify whether the problem is caused by the application or database.
2. Preserve the current database before making changes.
3. Do not delete the PostgreSQL Docker volume.
4. Do not downgrade database migrations without checking their compatibility.
5. Keep the previous working application image available.

**Never use `docker compose down -v` during a normal rollback.** It removes persistent volumes and can permanently delete database data.

## 3. Application Rollback

Application rollback restores a previously working Docker image.

### Step 1: Preserve the current working image

Before deploying a new application version, tag the current image:

```powershell
docker image tag paylink-app:latest paylink-app:previous
```

### Step 2: Deploy the new version

```powershell
docker compose up -d --build
```

### Step 3: Check the deployment

```powershell
docker compose ps
docker compose logs app
```

If the new version fails, continue with the rollback.

### Step 4: Restore the previous image

```powershell
docker image tag paylink-app:previous paylink-app:latest
```

### Step 5: Restart using the previous image

Because the Compose configuration uses `build: .`, temporarily override the app service to use the restored image:

```powershell
docker compose stop app
docker compose rm -f app
docker run -d `
    --name paylink_app `
    --network paylink_default `
    -p 8000:8000 `
    --env-file .env `
    paylink-app:latest
```

**Note:** This is an illustrative standalone rollback command. Verify the actual Compose network name and required environment variables before using it. The preferred production approach is to deploy a previously tagged image through a Compose configuration that references that image.

### Step 6: Verify the application

```powershell
docker ps
docker logs paylink_app
```

Check the health endpoints:

```powershell
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod http://localhost:8000/health/ready
```

The application should return successful responses.

**Important:** Application rollback does not automatically reverse database migrations.

## 4. Database Backup

Before applying database migrations or performing a database rollback, create a backup.

From the project root:

```powershell
cmd /c "docker compose exec -T db pg_dump -U paylink_user -d paylink > paylink_backup.sql"
```

Verify that the backup file exists and is not empty:

```powershell
if (-not (Test-Path paylink_backup.sql)) {
    throw "Database backup file was not created."
}

if ((Get-Item paylink_backup.sql).Length -eq 0) {
    throw "Database backup file is empty."
}

Write-Host "Database backup created successfully."
```

Keep backups in a secure location and do not commit them to Git.

## 5. Database Restoration

Database restoration should only be performed when necessary because it replaces database contents.

First, stop the application:

```powershell
docker compose stop app
```

For a full restoration, use a separate recovery database or follow an approved maintenance procedure.

Example restoration into a fresh database:

```powershell
docker compose exec -T db createdb -U paylink_user paylink_recovery
```

Restore the backup:

```powershell
cmd /c "docker compose exec -T db psql -U paylink_user -d paylink_recovery < paylink_backup.sql"
```

Verify the restored database before switching the application to it.

Do not overwrite the existing production database until the backup has been validated and the restoration plan approved.

## 6. Alembic Migration Rollback

Alembic manages database schema versions.

Check the current revision:

```powershell
docker compose exec app alembic current
```

Review migration history:

```powershell
docker compose exec app alembic history
```

To downgrade by one migration:

```powershell
docker compose exec app alembic downgrade -1
```

To upgrade again:

```powershell
docker compose exec app alembic upgrade head
```

**Warning:** A migration downgrade may remove tables, columns, or data. Inspect the migration's downgrade implementation and create a database backup before executing it.

Application rollback and database migration rollback must be coordinated. An older application version may not work with a newer database schema.

## 7. Post-Rollback Verification

After recovery, verify the following:

| Check | Command |
|---|---|
| Container status | `docker compose ps` |
| Application logs | `docker compose logs app` |
| Database logs | `docker compose logs db` |
| Application liveness | `Invoke-RestMethod http://localhost:8000/health` |
| Application readiness | `Invoke-RestMethod http://localhost:8000/health/ready` |
| Alembic revision | `docker compose exec app alembic current` |
| API documentation | Open `http://localhost:8000/docs` |

The rollback is considered successful when:

- The application container is healthy.
- PostgreSQL is healthy.
- The readiness endpoint succeeds.
- The application can access the database.
- The expected API endpoints are available.

## 8. Recovery Checklist

Before declaring recovery complete:

- [ ] Previous application image restored.
- [ ] Database backup preserved.
- [ ] Database schema verified.
- [ ] Application container healthy.
- [ ] Database container healthy.
- [ ] Readiness endpoint successful.
- [ ] API documentation accessible.
- [ ] Application logs reviewed.
- [ ] Recovery actions documented.