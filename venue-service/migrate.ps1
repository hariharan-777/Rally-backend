# Applies pending Flyway migrations to the database in ../.env.local without serving the app.
# Usage (from anywhere):  powershell -File C:\Users\harih\Rally-backend\venue-service\migrate.ps1
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot   # the app reads ../.env.local relative to this folder

$jar = Join-Path $PSScriptRoot 'venue-service-0.0.1-SNAPSHOT.jar'
$migrations = Join-Path $PSScriptRoot 'src\main\resources\db\migration'

java -jar $jar `
  --spring.main.web-application-type=none `
  "--spring.flyway.locations=filesystem:$migrations" `
  --logging.level.org.flywaydb=INFO

if ($LASTEXITCODE -ne 0) { Write-Error "Migration failed (exit $LASTEXITCODE)"; exit $LASTEXITCODE }
Write-Host "Migrations up to date."
