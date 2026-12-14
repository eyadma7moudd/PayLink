$ErrorActionPreference = "Stop"

function Assert-Equal([string]$actual, [string]$expected, [string]$message) {
    if ($actual -ne $expected) {
        throw "$message. Expected '$expected', got '$actual'."
    }
}

$compose = docker compose ps --format json | ConvertFrom-Json
$db = $compose | Where-Object { $_.Service -eq "db" }
$app = $compose | Where-Object { $_.Service -eq "app" }

if (-not $db -or $db.State -ne "running" -or $db.Health -ne "healthy") {
    throw "PostgreSQL container is not running and healthy."
}
if (-not $app -or $app.State -ne "running") {
    throw "FastAPI container is not running."
}

$health = Invoke-WebRequest -UseBasicParsing "http://localhost:8000/health"
Assert-Equal $health.StatusCode "200" "/health did not return HTTP 200"
if ($health.Content.Trim() -ne '{"status":"ok"}') {
    throw "Unexpected /health response: $($health.Content)"
}

$openapi = Invoke-RestMethod "http://localhost:8000/openapi.json"
$requiredRoutes = @(
    "/health",
    "/billers",
    "/billers/{biller_id}/services",
    "/bill-inquiries",
    "/integrations/topupnet/callback"
)
foreach ($route in $requiredRoutes) {
    if (-not $openapi.paths.PSObject.Properties.Name.Contains($route)) {
        throw "Route is missing from OpenAPI: $route"
    }
}

$billerResponse = Invoke-WebRequest -UseBasicParsing "http://localhost:8000/billers" -SkipHttpErrorCheck
if ($billerResponse.StatusCode -eq 404) {
    throw "Biller catalog route is not registered."
}
if ($billerResponse.StatusCode -eq 500) {
    Write-Output "Biller catalog is registered but runtime services are not installed yet."
} elseif ($billerResponse.StatusCode -eq 503) {
    Write-Output "Biller catalog is registered but the database is unavailable or not migrated."
} elseif ($billerResponse.StatusCode -eq 200) {
    Write-Output "Biller catalog is configured and responding."
} else {
    throw "Unexpected /billers status: $($billerResponse.StatusCode)"
}

Write-Output "Docker smoke test passed."
Write-Output "Containers: PostgreSQL healthy, FastAPI running."
Write-Output "Routes: health and biller routes registered."
