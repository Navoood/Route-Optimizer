# Download and extract portable Python and Node.js to bypass UAC/Admin requirements

$runtimeDir = "C:\Users\navod.tavari\logistics_runtimes"
if (!(Test-Path $runtimeDir)) {
    New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null
    Write-Host "Created runtime directory at: $runtimeDir"
}

$pythonZip = Join-Path $runtimeDir "python.zip"
$pythonExtract = Join-Path $runtimeDir "python"
$nodeZip = Join-Path $runtimeDir "node.zip"
$nodeExtract = Join-Path $runtimeDir "node"

# 1. Portable Python (NuGet package has full standard library and pip)
if (!(Test-Path (Join-Path $pythonExtract "tools\python.exe"))) {
    Write-Host "Downloading portable Python 3.11.9..."
    $pythonUrl = "https://www.nuget.org/api/v2/package/python/3.11.9"
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $pythonUrl -OutFile $pythonZip -UserAgent "Mozilla/5.0"
        Write-Host "Extracting Python..."
        Expand-Archive -Path $pythonZip -DestinationPath $pythonExtract -Force
        Remove-Item -Path $pythonZip -Force
        Write-Host "Python extraction complete."
    } catch {
        Write-Error "Failed to set up Python: $_"
        exit 1
    }
} else {
    Write-Host "Portable Python already exists."
}

# 2. Portable Node.js
if (!(Test-Path (Join-Path $nodeExtract "node-v20.12.2-win-x64\node.exe"))) {
    Write-Host "Downloading portable Node.js v20.12.2..."
    $nodeUrl = "https://nodejs.org/dist/v20.12.2/node-v20.12.2-win-x64.zip"
    try {
        Invoke-WebRequest -Uri $nodeUrl -OutFile $nodeZip -UserAgent "Mozilla/5.0"
        Write-Host "Extracting Node.js..."
        Expand-Archive -Path $nodeZip -DestinationPath $nodeExtract -Force
        Remove-Item -Path $nodeZip -Force
        Write-Host "Node.js extraction complete."
    } catch {
        Write-Error "Failed to set up Node.js: $_"
        exit 1
    }
} else {
    Write-Host "Portable Node.js already exists."
}

# 3. Verification
$pythonExe = Join-Path $pythonExtract "tools\python.exe"
$nodeExe = Join-Path $nodeExtract "node-v20.12.2-win-x64\node.exe"

Write-Host "`n--- Verification ---"
if (Test-Path $pythonExe) {
    Write-Host "Python Exe Path: $pythonExe"
    & $pythonExe --version
} else {
    Write-Error "Python verification failed!"
}

if (Test-Path $nodeExe) {
    Write-Host "Node Exe Path: $nodeExe"
    & $nodeExe --version
} else {
    Write-Error "Node verification failed!"
}
