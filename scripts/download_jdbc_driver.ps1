$ErrorActionPreference = "Stop"
$Version = "42.7.7"
$Destination = Join-Path $PSScriptRoot "..\docker\nifi\drivers"
New-Item -ItemType Directory -Force -Path $Destination | Out-Null
$Url = "https://jdbc.postgresql.org/download/postgresql-$Version.jar"
$Output = Join-Path $Destination "postgresql-$Version.jar"
Invoke-WebRequest -Uri $Url -OutFile $Output
Write-Host "Downloaded $Output"
