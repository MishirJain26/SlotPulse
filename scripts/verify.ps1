$ErrorActionPreference = "Stop"

Set-Location (Split-Path -Parent $PSScriptRoot)
$env:PYTHONPATH = "."

Write-Host "1. Bytecode compile check..."
python -m compileall -q config.py app.py db

Write-Host "2. Import & DB scaffold check..."
python -c "import config, app; from db.client import MongoClientManager; from db.indexes import ensure_indexes; print('imports OK')"

Write-Host "3. Flask /health smoke check..."
python -c "import app; client = app.app.test_client(); r = client.get('/health'); assert r.status_code == 200, r.status_code; print('health OK:', r.get_json())"

if (Test-Path "tests") {
    Write-Host "4. Running pytest..."
    pytest
}

Write-Host "VERIFY PASSED"
