# Setup and start OSRM for Karnataka, India

$scriptDir = $PSScriptRoot
if ([string]::IsNullOrEmpty($scriptDir)) {
    $scriptDir = Get-Location
}
$osrmDataDir = Join-Path $scriptDir "osrm_data"

# Create data directory if it doesn't exist
if (!(Test-Path $osrmDataDir)) {
    New-Item -ItemType Directory -Force -Path $osrmDataDir | Out-Null
    Write-Host "Created directory: $osrmDataDir"
}

# Verify Docker is running
docker info >$null 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Error "Docker is not running. Please start Docker Desktop first!"
    exit 1
}

$osmFile = Join-Path $osrmDataDir "karnataka-latest.osm.pbf"
$osrmFile = Join-Path $osrmDataDir "karnataka-latest.osrm"

# Download the Karnataka pbf file if it doesn't exist
if (!(Test-Path $osmFile)) {
    Write-Host "Downloading Karnataka OSM data (~220MB) from Geofabrik..."
    $url = "https://download.geofabrik.de/asia/india/karnataka-latest.osm.pbf"
    try {
        # Enable TLS 1.2
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $url -OutFile $osmFile -UserAgent "Mozilla/5.0"
        Write-Host "Download completed successfully."
    } catch {
        Write-Error "Failed to download OSM file: $_"
        exit 1
    }
} else {
    Write-Host "OSM file found at $osmFile"
}

# Process OSM data if not already processed
if (!(Test-Path $osrmFile)) {
    Write-Host "Extracting OSRM road graph (Car profile)..."
    docker run --rm -v "${osrmDataDir}:/data" osrm/osrm-routed osrm-extract -p /usr/local/share/osrm/profiles/car.lua /data/karnataka-latest.osm.pbf
    if ($LASTEXITCODE -ne 0) { Write-Error "Extraction failed"; exit 1 }

    Write-Host "Partitioning OSRM graph..."
    docker run --rm -v "${osrmDataDir}:/data" osrm/osrm-routed osrm-partition /data/karnataka-latest.osrm
    if ($LASTEXITCODE -ne 0) { Write-Error "Partitioning failed"; exit 1 }

    Write-Host "Customizing OSRM graph (speeds/weights)..."
    docker run --rm -v "${osrmDataDir}:/data" osrm/osrm-routed osrm-customize /data/karnataka-latest.osrm
    if ($LASTEXITCODE -ne 0) { Write-Error "Customization failed"; exit 1 }
    
    Write-Host "Compilation complete."
} else {
    Write-Host "OSRM compiled files already exist."
}

# Start OSRM using Docker Compose
Write-Host "Starting OSRM container via docker-compose..."
docker-compose up -d
Write-Host "OSRM container started. Listening on http://localhost:5000"
