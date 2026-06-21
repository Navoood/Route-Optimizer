# Setup virtual environment for the routing platform

$portablePython = "C:\Users\navod.tavari\logistics_runtimes\python\tools\python.exe"
if (!(Test-Path $portablePython)) {
    Write-Error "Portable Python not found! Please run the portable runtimes installation first."
    exit 1
}

Write-Host "Creating virtual environment (.venv) using portable Python..."
& $portablePython -m venv .venv
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to create virtual environment."
    exit 1
}
Write-Host "Virtual environment created."

$venvPython = ".\.venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    Write-Host "Upgrading pip..."
    & $venvPython -m pip install --upgrade pip
    
    Write-Host "Installing requirements..."
    & $venvPython -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Failed to install dependencies."
        exit 1
    }
    Write-Host "`nEnvironment setup complete. Launch with: .\.venv\Scripts\streamlit.exe run app.py"
} else {
    Write-Error "Could not locate virtual environment python."
    exit 1
}
