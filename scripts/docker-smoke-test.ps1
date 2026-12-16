$ErrorActionPreference = "Stop"

function Assert-Condition([bool]$condition, [string]$message) {
    if (-not $condition) {
        throw $message
    }
}

Write-Host "`n=== PayLink Docker Deployment Smoke Test ===" -ForegroundColor Cyan

# 1. Check all six Docker Compose services
Write-Host "`n[1/5] Checking Docker containers..."

$composeOutput = docker compose ps --format json

if ($LASTEXITCODE -ne 0) {
    throw "Unable to retrieve Docker Compose container status."
}

$containers = @($composeOutput | ConvertFrom-Json)

$requiredServices = @(
    "app",
    "reconciliation",
    "db",
    "electroco",
    "aquaco",
    "topupnet"
)

foreach ($serviceName in $requiredServices) {
    $container = $containers |
        Where-Object { $_.Service -eq $serviceName } |
        Select-Object -First 1

    Assert-Condition ($null -ne $container) "Service '$serviceName' is missing."

    Assert-Condition (
        $container.State -eq "running"
    ) "Service '$serviceName' is not running."

    Assert-Condition (
        $container.Health -eq "healthy"
    ) "Service '$serviceName' is not healthy."

    Write-Host "  $serviceName : healthy" -ForegroundColor Green
}

# 2. Check application health
Write-Host "`n[2/5] Checking application health..."

$health = Invoke-RestMethod `
    -Uri "http://localhost:8000/health" `
    -Method Get

Assert-Condition (
    $health.status -eq "ok"
) "Application health check failed."

Write-Host "  Application liveness: OK" -ForegroundColor Green

# 3. Check database readiness
Write-Host "`n[3/5] Checking database readiness..."

$readiness = Invoke-RestMethod `
    -Uri "http://localhost:8000/health/ready" `
    -Method Get

Assert-Condition (
    $readiness.status -eq "ok"
) "Application readiness check failed."

Assert-Condition (
    $readiness.database -eq "connected"
) "Database connection is unavailable."

Write-Host "  Database connection: OK" -ForegroundColor Green

# 4. Check API routes through OpenAPI
Write-Host "`n[4/5] Checking API routes..."

$openapi = Invoke-RestMethod `
    -Uri "http://localhost:8000/openapi.json" `
    -Method Get

$requiredRoutes = @(
    "/health",
    "/health/ready",
    "/billers",
    "/billers/{biller_id}/services",
    "/bill-inquiries",
    "/payments",
    "/wallet/balance",
    "/admin/config",
    "/admin/config/{setting_key}",
    "/admin/audit",
    "/admin/audit/{audit_id}",
    "/integrations/topupnet/callback"
)

foreach ($route in $requiredRoutes) {
    Assert-Condition (
        $openapi.paths.PSObject.Properties.Name -contains $route
    ) "Required API route is missing: $route"

    Write-Host "  $route : registered" -ForegroundColor Green
}

# 5. Check biller catalog
Write-Host "`n[5/5] Checking biller catalog..."

$billerResponse = Invoke-RestMethod `
    -Uri "http://localhost:8000/billers" `
    -Method Get

Assert-Condition (
    $null -ne $billerResponse
) "Biller catalog returned an empty response."

Write-Host "  Biller catalog: responding" -ForegroundColor Green

Write-Host "`n========================================" -ForegroundColor Cyan
Write-Host "PAYLINK DOCKER SMOKE TEST PASSED" -ForegroundColor Green
Write-Host "All six containers are healthy."
Write-Host "Application and database are ready."
Write-Host "Required API routes are registered."
Write-Host "Biller catalog is responding."
Write-Host "========================================`n" -ForegroundColor Cyan
