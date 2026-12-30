$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) { throw 'Set up .venv using README.md first.' }
if (!$env:API_URL -and !(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue)) {
    $backend = Start-Process -FilePath $python -ArgumentList '-m uvicorn app.api:app' -WindowStyle Hidden -PassThru
    for ($i = 0; $i -lt 30; $i++) {
        if ($backend.HasExited) { throw 'API startup failed. Run .venv/Scripts/python -m uvicorn app.api:app for details.' }
        try {
            $null = Invoke-RestMethod http://127.0.0.1:8000/health -TimeoutSec 1
            break
        } catch { Start-Sleep -Milliseconds 500 }
    }
}
& $python -m streamlit run frontend/main.py --server.address 127.0.0.1 --server.headless true
